import uuid
from datetime import datetime

from pydantic import BaseModel


class TimelineEntity(BaseModel):
    id: uuid.UUID
    entity_type: str
    label: str


class TimelineItem(BaseModel):
    id: uuid.UUID  # the evidence id
    title: str
    evidence_type: str
    event_time: datetime | None  # None means the time is not known
    time_certainty: str  # exact, approximate or unknown
    time_warning: str | None  # for example a date in the future
    location_text: str | None
    source: str
    status: str
    mention_count: int
    entities: list[TimelineEntity]
    entities_truncated: bool


class TimelineOut(BaseModel):
    items: list[TimelineItem]
    total: int
    undated_total: int  # items with no time among the matches (they are listed last)
    limit: int
    offset: int
    # When filtering by a record: the exact record ids that were used.
    filter_entity_ids: list[uuid.UUID]