import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def must_differ(self):
        if self.new_password == self.current_password:
            raise ValueError("New password must be different from the current one")
        return self


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    current: bool


class SessionListOut(BaseModel):
    items: list[SessionOut]


class RevokedOut(BaseModel):
    revoked: int