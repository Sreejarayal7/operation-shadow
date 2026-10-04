import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, field_validator


class MemberAdd(BaseModel):
    email: EmailStr
    # "owner" cannot be assigned here; the creator of a case is its owner.
    case_role: Literal["analyst", "viewer"] = "analyst"

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    case_role: str
    added_at: datetime