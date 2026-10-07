import uuid

from pydantic import BaseModel


class MentionOut(BaseModel):
    id: uuid.UUID
    entity_id: uuid.UUID
    entity_type: str
    surface_text: str  # exactly as written in the evidence
    normalized_value: str
    start_char: int | None  # None when the value came from a form field, not from the text
    end_char: int | None
    extractor: str  # 'spacy', 'rule' or 'structured'
    # Always empty for now: the small pretrained model gives no confidence score.
    extractor_confidence: float | None


class MentionListOut(BaseModel):
    evidence_status: str
    items: list[MentionOut]