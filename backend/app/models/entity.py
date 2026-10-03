import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('PERSON', 'LOCATION', 'ORG', 'PHONE', 'VEHICLE')",
            name="ck_entities_type",
        ),
        # One record per distinct normalized value and type inside a case.
        UniqueConstraint("case_id", "entity_type", "normalized_value", name="uq_entities_case_type_value"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    entity_type: Mapped[str] = mapped_column(String(20), index=True)
    # First spelling seen, kept for display. Never overwritten by normalization.
    canonical_value: Mapped[str] = mapped_column(String(500))
    # Cleaned form used for comparison (lowercase, punctuation removed, etc.).
    normalized_value: Mapped[str] = mapped_column(String(500), index=True)
    # Extra attributes used by matching, e.g. date of birth or postcode when a dataset has them.
    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )