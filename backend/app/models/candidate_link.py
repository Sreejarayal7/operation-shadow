import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class CandidateLink(Base):
    __tablename__ = "candidate_links"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'accepted', 'rejected')", name="ck_candidate_links_status"),
        # Stored as a fraction from 0 to 1. This is string similarity only,
        # not a probability that the two records are the same person.
        CheckConstraint("similarity_score >= 0 AND similarity_score <= 1", name="ck_candidate_links_score"),
        # Always store the smaller id first, so (A, B) and (B, A) cannot both exist.
        CheckConstraint("entity_a_id < entity_b_id", name="ck_candidate_links_order"),
        # Pending rows have no decision. Decided rows must record who and when.
        CheckConstraint(
            "(status = 'pending' AND decided_by IS NULL AND decided_at IS NULL) OR "
            "(status <> 'pending' AND decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="ck_candidate_links_decision",
        ),
        UniqueConstraint("entity_a_id", "entity_b_id", name="uq_candidate_links_pair"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    entity_a_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    entity_b_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    similarity_score: Mapped[float] = mapped_column(Float)
    # Per-attribute comparison details, original and normalized strings, weights used.
    explanation: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Which thresholds and weights produced this suggestion, so results can be reproduced.
    config_version: Mapped[str] = mapped_column(String(50))

    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", index=True
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )