import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('incident_report', 'witness_statement', "
            "'vehicle_sighting', 'location_sighting')",
            name="ck_evidence_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'processed', 'failed')",
            name="ck_evidence_status",
        ),
        CheckConstraint(
            "time_certainty IN ('exact', 'approximate', 'unknown')",
            name="ck_evidence_time_certainty",
        ),
        CheckConstraint(
            "source IN ('manual', 'upload', 'dataset', 'synthetic')",
            name="ck_evidence_source",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(300))

    # raw_text is never modified after saving. normalized_text is filled by the NLP step.
    raw_text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Time may be missing or uncertain; the timeline must show that honestly.
    event_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    time_certainty: Mapped[str] = mapped_column(
        String(20), default="unknown", server_default="unknown"
    )
    location_text: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Structured extras (e.g. plate seen, camera id). "meta" because "metadata"
    # is a reserved name in SQLAlchemy models.
    meta: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )

    # Where the evidence came from, so synthetic or dataset data is never mistaken for real.
    source: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual")
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stored_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # The dataset record this evidence was made from, so it can be traced to its source row.
    dataset_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dataset_records.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Processing status tracking for the NLP job.
    status: Mapped[str] = mapped_column(
        String(20), default="queued", server_default="queued", index=True
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )