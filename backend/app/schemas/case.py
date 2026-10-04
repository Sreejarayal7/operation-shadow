import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=5000)

    _strip_title = field_validator("title", mode="before")(_strip)
    _strip_description = field_validator("description", mode="before")(_strip)


class CaseUpdate(BaseModel):
    """Every field is optional. Only the fields that are sent are changed."""

    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    status: Literal["active", "archived"] | None = None

    _strip_title = field_validator("title", mode="before")(_strip)
    _strip_description = field_validator("description", mode="before")(_strip)


class CaseOut(BaseModel):
    id: uuid.UUID
    case_code: str
    title: str
    description: str | None
    status: str
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    # The signed-in user's role in this case (owner, analyst or viewer).
    my_role: str


class CaseListOut(BaseModel):
    items: list[CaseOut]
    total: int
    limit: int
    offset: int