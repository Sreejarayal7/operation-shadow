import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditEventOut(BaseModel):
    id: int
    action: str
    target_type: str | None
    target_id: uuid.UUID | None
    actor_email: str | None
    actor_name: str | None
    detail: dict[str, Any]
    row_hash: str
    created_at: datetime


class AuditListOut(BaseModel):
    items: list[AuditEventOut]
    total: int
    limit: int
    offset: int


class ChainStatus(BaseModel):
    intact: bool
    events_checked: int