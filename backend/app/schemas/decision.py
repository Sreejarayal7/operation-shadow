from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _clean(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


class DecisionRequest(BaseModel):
    decision: Literal["accept", "reject"]
    # Must be sent as true. It is the explicit confirmation of the analyst's choice.
    confirm: Literal[True]
    note: str | None = Field(default=None, max_length=1000)

    _clean_note = field_validator("note", mode="before")(_clean)


class ReconsiderRequest(BaseModel):
    confirm: Literal[True]
    # A reason is required, so the change can be explained later.
    note: str = Field(min_length=3, max_length=1000)

    _clean_note = field_validator("note", mode="before")(_clean)