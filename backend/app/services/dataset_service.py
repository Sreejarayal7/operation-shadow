import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.case import Case
from app.models.case_member import CaseMember
from app.models.dataset import Dataset, DatasetRecord, EvaluationRun, ImportRun
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence

# Columns of the original file that are never sent to the browser.
HIDDEN_RAW_FIELDS = {"soc_sec_id"}

EVALUATION_NOTE = (
    "These numbers were produced by the evaluation scripts on the stated split and are stored "
    "unchanged. The test split was scored once, with settings chosen on the development split. "
    "Febrl4 is synthetic, so they describe a benchmark and not real investigative work."
)


def _escape_like(text_value: str) -> str:
    return text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def visible_raw(raw_payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in raw_payload.items() if key not in HIDDEN_RAW_FIELDS}


def list_datasets(db: Session) -> list[Dataset]:
    return list(db.scalars(select(Dataset).order_by(Dataset.name)))


def get_dataset(db: Session, dataset_id: uuid.UUID) -> Dataset | None:
    return db.get(Dataset, dataset_id)


def split_counts(db: Session, dataset_id: uuid.UUID) -> tuple[int, dict[str, int]]:
    rows = db.execute(
        select(DatasetRecord.split, func.count())
        .where(DatasetRecord.dataset_id == dataset_id)
        .group_by(DatasetRecord.split)
    ).all()
    splits = {(split or "unassigned"): count for split, count in rows}
    return sum(splits.values()), splits


def file_split_counts(db: Session, dataset_id: uuid.UUID) -> list[tuple[str, str | None, int]]:
    rows = db.execute(
        select(DatasetRecord.source_file, DatasetRecord.split, func.count())
        .where(DatasetRecord.dataset_id == dataset_id)
        .group_by(DatasetRecord.source_file, DatasetRecord.split)
        .order_by(DatasetRecord.source_file, DatasetRecord.split)
    ).all()
    return [(source_file, split, count) for source_file, split, count in rows]


def latest_import(db: Session, dataset_id: uuid.UUID) -> ImportRun | None:
    return db.scalar(
        select(ImportRun)
        .where(ImportRun.dataset_id == dataset_id)
        .order_by(ImportRun.started_at.desc())
        .limit(1)
    )


def list_imports(db: Session, dataset_id: uuid.UUID, limit: int) -> list[ImportRun]:
    return list(
        db.scalars(
            select(ImportRun)
            .where(ImportRun.dataset_id == dataset_id)
            .order_by(ImportRun.started_at.desc())
            .limit(limit)
        )
    )


def usage_stats(db: Session, dataset_id: uuid.UUID, user_id: uuid.UUID) -> dict[str, Any]:
    """Counts across the user's own cases only, so other people's cases are never revealed."""
    own_cases = select(CaseMember.case_id).where(CaseMember.user_id == user_id)
    dataset_records = select(DatasetRecord.id).where(DatasetRecord.dataset_id == dataset_id)
    conditions = (Evidence.dataset_record_id.in_(dataset_records), Evidence.case_id.in_(own_cases))

    evidence_by_status = dict(
        db.execute(select(Evidence.status, func.count()).where(*conditions).group_by(Evidence.status)).all()
    )
    cases = db.scalar(select(func.count(func.distinct(Evidence.case_id))).where(*conditions)) or 0
    mentions_by_type = dict(
        db.execute(
            select(EntityMention.entity_type, func.count())
            .join(Evidence, Evidence.id == EntityMention.evidence_id)
            .where(*conditions)
            .group_by(EntityMention.entity_type)
        ).all()
    )
    case_ids = select(Evidence.case_id).where(*conditions)
    links_by_status = dict(
        db.execute(
            select(CandidateLink.status, func.count())
            .where(CandidateLink.case_id.in_(case_ids))
            .group_by(CandidateLink.status)
        ).all()
    )
    return {
        "cases": cases,
        "evidence_items": sum(evidence_by_status.values()),
        "evidence_by_status": evidence_by_status,
        "mentions_by_type": mentions_by_type,
        "candidate_links_by_status": links_by_status,
    }


def list_records(
    db: Session,
    dataset_id: uuid.UUID,
    q: str | None,
    split: str | None,
    source_file: str | None,
    limit: int,
    offset: int,
) -> tuple[list[DatasetRecord], int]:
    conditions = [DatasetRecord.dataset_id == dataset_id]
    if split:
        conditions.append(DatasetRecord.split == split)
    if source_file:
        conditions.append(DatasetRecord.source_file == source_file)
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        payload = DatasetRecord.payload
        conditions.append(
            or_(
                DatasetRecord.record_key.ilike(pattern, escape="\\"),
                payload["given_name"].astext.ilike(pattern, escape="\\"),
                payload["surname"].astext.ilike(pattern, escape="\\"),
                payload["suburb"].astext.ilike(pattern, escape="\\"),
                payload["postcode"].astext.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(DatasetRecord).where(*conditions)) or 0
    records = list(
        db.scalars(
            select(DatasetRecord)
            .where(*conditions)
            .order_by(DatasetRecord.record_key)
            .limit(limit)
            .offset(offset)
        )
    )
    return records, total


def get_record(db: Session, dataset_id: uuid.UUID, record_key: str) -> DatasetRecord | None:
    return db.scalar(
        select(DatasetRecord).where(DatasetRecord.dataset_id == dataset_id, DatasetRecord.record_key == record_key)
    )


def record_usage(db: Session, record_id: uuid.UUID, user_id: uuid.UUID) -> list[dict[str, Any]]:
    """Evidence made from this record, in the user's own cases only."""
    own_cases = select(CaseMember.case_id).where(CaseMember.user_id == user_id)
    rows = db.execute(
        select(Evidence.id, Evidence.title, Case.id, Case.title)
        .join(Case, Case.id == Evidence.case_id)
        .where(Evidence.dataset_record_id == record_id, Evidence.case_id.in_(own_cases))
        .order_by(Case.title, Evidence.title)
    ).all()
    return [
        {"evidence_id": evidence_id, "evidence_title": evidence_title, "case_id": case_id, "case_title": case_title}
        for evidence_id, evidence_title, case_id, case_title in rows
    ]


def list_evaluations(db: Session, dataset_id: uuid.UUID, split: str | None) -> list[EvaluationRun]:
    conditions = [EvaluationRun.dataset_id == dataset_id]
    if split:
        conditions.append(EvaluationRun.split == split)
    return list(
        db.scalars(
            select(EvaluationRun)
            .where(*conditions)
            .order_by(EvaluationRun.split, EvaluationRun.method, EvaluationRun.threshold)
        )
    )