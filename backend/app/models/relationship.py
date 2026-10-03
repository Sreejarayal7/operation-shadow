import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Relationship(Base):
    __tablename__ = "relationships"
    __table_args__ = (
        # Only one relationship type exists for now: an analyst judged two entity
        # records to refer to the same real-world thing.
        CheckConstraint("relation_type IN ('SAME_AS')", name="ck_relationships_type"),
        CheckConstraint("entity_a_id < entity_b_id", name="ck_relationships_order"),
        # Revocation needs both who and when, or neither.
        CheckConstraint(
            "(revoked_by IS NULL AND revoked_at IS NULL) OR "
            "(revoked_by IS NOT NULL AND revoked_at IS NOT NULL)",
            name="ck_relationships_revocation",
        ),
        # One relationship per accepted candidate link.
        UniqueConstraint("candidate_link_id", name="uq_relationships_candidate_link"),
        UniqueConstraint("entity_a_id", "entity_b_id", name="uq_relationships_pair"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    candidate_link_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("candidate_links.id", ondelete="RESTRICT")
    )
    relation_type: Mapped[str] = mapped_column(String(20), default="SAME_AS", server_default="SAME_AS")
    entity_a_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    entity_b_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Set when an analyst reconsiders an earlier acceptance. The graph ignores revoked rows.
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)