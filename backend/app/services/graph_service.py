import uuid
from itertools import combinations
from typing import Any

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.relationship import Relationship

# An evidence item with more entities than this would create a huge tangle of edges.
MAX_ENTITIES_PER_EVIDENCE = 12


def build_graph(
    db: Session,
    case_id: uuid.UUID,
    types: set[str] | None,
    include_suggestions: bool,
    include_cooccurrence: bool,
    max_nodes: int,
) -> dict[str, Any]:
    rows = db.execute(
        select(
            Entity,
            func.count(EntityMention.id),
            func.count(func.distinct(EntityMention.evidence_id)),
        )
        .outerjoin(EntityMention, EntityMention.entity_id == Entity.id)
        .where(Entity.case_id == case_id)
        .group_by(Entity.id)
    ).all()

    confirmed_rows = db.execute(
        select(Relationship, CandidateLink)
        .join(CandidateLink, CandidateLink.id == Relationship.candidate_link_id)
        .where(Relationship.case_id == case_id, Relationship.revoked_at.is_(None))
    ).all()
    linked_ids: set[uuid.UUID] = set()
    for relationship, _ in confirmed_rows:
        linked_ids.update((relationship.entity_a_id, relationship.entity_b_id))

    # Nodes: entities that appear in evidence, or that a confirmed link refers to.
    nodes: dict[uuid.UUID, dict[str, Any]] = {}
    for entity, mention_count, evidence_count in rows:
        if types is not None and entity.entity_type not in types:
            continue
        if mention_count == 0 and entity.id not in linked_ids:
            continue
        nodes[entity.id] = {
            "id": entity.id,
            "entity_type": entity.entity_type,
            "label": entity.canonical_value,
            "normalized_value": entity.normalized_value,
            "mention_count": mention_count,
            "evidence_count": evidence_count,
            "confirmed_links": 0,
            "group": None,
        }

    edges: list[dict[str, Any]] = []

    # 1. Confirmed links: only accepted, not revoked.
    confirmed_pairs: list[tuple[uuid.UUID, uuid.UUID]] = []
    for relationship, link in confirmed_rows:
        if relationship.entity_a_id in nodes and relationship.entity_b_id in nodes:
            confirmed_pairs.append((relationship.entity_a_id, relationship.entity_b_id))
            edges.append(
                {
                    "id": f"rel:{relationship.id}",
                    "source": relationship.entity_a_id,
                    "target": relationship.entity_b_id,
                    "kind": "confirmed",
                    "status": "accepted",
                    "candidate_id": link.id,
                    "relationship_id": relationship.id,
                    "score": link.similarity_score,
                    "weight": None,
                    "evidence_ids": [],
                    "decided_at": link.decided_at or relationship.created_at,
                    "note": link.decision_note,
                }
            )

    # 2. Suggestions, only when asked for. They are never treated as facts.
    if include_suggestions:
        suggestions = db.scalars(
            select(CandidateLink).where(
                CandidateLink.case_id == case_id,
                CandidateLink.status.in_(("pending", "rejected")),
            )
        )
        for link in suggestions:
            if link.entity_a_id in nodes and link.entity_b_id in nodes:
                edges.append(
                    {
                        "id": f"cand:{link.id}",
                        "source": link.entity_a_id,
                        "target": link.entity_b_id,
                        "kind": "suggested" if link.status == "pending" else "rejected",
                        "status": link.status,
                        "candidate_id": link.id,
                        "relationship_id": None,
                        "score": link.similarity_score,
                        "weight": None,
                        "evidence_ids": [],
                        "decided_at": link.decided_at,
                        "note": link.decision_note,
                    }
                )

    # 3. Mentioned together in the same evidence item (a fact about the documents).
    skipped_evidence = 0
    if include_cooccurrence and nodes:
        per_evidence: dict[uuid.UUID, set[uuid.UUID]] = {}
        mention_rows = db.execute(
            select(EntityMention.evidence_id, EntityMention.entity_id).where(
                EntityMention.entity_id.in_(list(nodes))
            )
        ).all()
        for evidence_id, entity_id in mention_rows:
            per_evidence.setdefault(evidence_id, set()).add(entity_id)

        pairs: dict[tuple[uuid.UUID, uuid.UUID], list[uuid.UUID]] = {}
        for evidence_id, members in per_evidence.items():
            if len(members) > MAX_ENTITIES_PER_EVIDENCE:
                skipped_evidence += 1
                continue
            for first, second in combinations(sorted(members), 2):
                pairs.setdefault((first, second), []).append(evidence_id)
        for (first, second), evidence_ids in pairs.items():
            edges.append(
                {
                    "id": f"co:{first}:{second}",
                    "source": first,
                    "target": second,
                    "kind": "co_mention",
                    "status": None,
                    "candidate_id": None,
                    "relationship_id": None,
                    "score": None,
                    "weight": len(evidence_ids),
                    "evidence_ids": evidence_ids,
                    "decided_at": None,
                    "note": None,
                }
            )

    # Groups: records joined by confirmed links.
    confirmed_graph = nx.Graph()
    confirmed_graph.add_nodes_from(nodes)
    confirmed_graph.add_edges_from(confirmed_pairs)
    components = sorted(
        (component for component in nx.connected_components(confirmed_graph) if len(component) >= 2),
        key=lambda component: (-len(component), min(str(node) for node in component)),
    )
    for number, component in enumerate(components, start=1):
        for node_id in component:
            nodes[node_id]["group"] = number
    for node_id, data in nodes.items():
        data["confirmed_links"] = confirmed_graph.degree(node_id)

    # Keep the graph readable: if there are too many nodes, keep the best connected ones.
    total_nodes = len(nodes)
    truncated = total_nodes > max_nodes
    if truncated:
        full_graph = nx.Graph()
        full_graph.add_nodes_from(nodes)
        full_graph.add_edges_from((edge["source"], edge["target"]) for edge in edges)
        ranked = sorted(
            nodes.values(),
            key=lambda data: (
                -data["confirmed_links"],
                -full_graph.degree(data["id"]),
                -data["mention_count"],
                str(data["id"]),
            ),
        )
        keep = {data["id"] for data in ranked[:max_nodes]}
        nodes = {node_id: data for node_id, data in nodes.items() if node_id in keep}
        edges = [edge for edge in edges if edge["source"] in keep and edge["target"] in keep]

    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "total_nodes": total_nodes,
        "shown_nodes": len(nodes),
        "truncated": truncated,
        "groups": len(components),
        "skipped_evidence": skipped_evidence,
    }