import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class EntityMention(Base):
    __tablename__ = "entity_mentions"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('PERSON', 'LOCATION', 'ORG', 'PHONE', 'VEHICLE')",
            name="ck_entity_mentions_type",
        ),
        # 'spacy' = pretrained NER, 'rule' = our regex rules,
        # 'structured' = read directly from a structured field (no text offsets).
        CheckConstraint(
            "extractor IN ('spacy', 'rule', 'structured')",
            name="ck_entity_mentions_extractor",
        ),
        CheckConstraint(
            "start_char IS NULL OR end_char IS NULL OR end_char >= start_char",
            name="ck_entity_mentions_offsets",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence.id", ondelete="CASCADE"), index=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    entity_type: Mapped[str] = mapped_column(String(20))
    # Exactly as written in the evidence. Never edited.
    surface_text: Mapped[str] = mapped_column(String(500))
    start_char: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_char: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extractor: Mapped[str] = mapped_column(String(20))
    # spaCy's small model gives no confidence score, so this is usually empty.
    # We leave it empty rather than invent a number.
    extractor_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )