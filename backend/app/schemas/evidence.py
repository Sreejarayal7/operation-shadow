import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

EvidenceType = Literal["incident_report", "witness_statement", "vehicle_sighting", "location_sighting"]
TimeCertainty = Literal["exact", "approximate", "unknown"]

TEXT_TYPES = ("incident_report", "witness_statement")
MIN_TEXT_LENGTH = 10


def _clean(value: object) -> object:
    """Trim spaces; an empty string becomes None."""
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


class EvidenceCreate(BaseModel):
    evidence_type: EvidenceType
    title: str = Field(min_length=3, max_length=300)
    # Required for reports and statements; optional notes for sightings.
    raw_text: str | None = Field(default=None, max_length=50_000)
    event_time: datetime | None = None
    time_certainty: TimeCertainty | None = None
    location_text: str | None = Field(default=None, max_length=300)
    # Only for vehicle sightings.
    vehicle_plate: str | None = Field(default=None, max_length=20)
    vehicle_description: str | None = Field(default=None, max_length=200)

    _clean_fields = field_validator(
        "title",
        "raw_text",
        "location_text",
        "vehicle_plate",
        "vehicle_description",
        mode="before",
    )(_clean)

    @model_validator(mode="after")
    def check_rules(self) -> "EvidenceCreate":
        # Time rules: no time means "unknown"; a given time must say how sure it is.
        if self.event_time is None:
            self.time_certainty = "unknown"
        else:
            if self.time_certainty is None or self.time_certainty == "unknown":
                raise ValueError("Say whether the time is exact or approximate.")
            if self.event_time.tzinfo is None:
                # A time without a timezone is treated as UTC.
                self.event_time = self.event_time.replace(tzinfo=timezone.utc)

        # Content rules per evidence type.
        if self.evidence_type in TEXT_TYPES:
            if not self.raw_text or len(self.raw_text) < MIN_TEXT_LENGTH:
                raise ValueError(
                    f"Text of at least {MIN_TEXT_LENGTH} characters is required for reports and statements."
                )
        if self.evidence_type == "vehicle_sighting" and not (
            self.vehicle_plate or self.vehicle_description
        ):
            raise ValueError("Enter a plate or a vehicle description.")
        if self.evidence_type == "location_sighting" and not self.location_text:
            raise ValueError("A location is required for a location sighting.")
        if self.evidence_type != "vehicle_sighting" and (
            self.vehicle_plate or self.vehicle_description
        ):
            raise ValueError("Vehicle details only apply to vehicle sightings.")
        return self


class EvidenceUpdate(BaseModel):
    """Every field is optional. Only the fields that are sent are changed."""

    title: str | None = Field(default=None, min_length=3, max_length=300)
    raw_text: str | None = Field(default=None, min_length=MIN_TEXT_LENGTH, max_length=50_000)
    event_time: datetime | None = None
    time_certainty: TimeCertainty | None = None
    location_text: str | None = Field(default=None, max_length=300)

    _clean_fields = field_validator("title", "raw_text", "location_text", mode="before")(_clean)


class EvidenceOut(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    evidence_type: str
    title: str
    raw_text: str
    event_time: datetime | None
    time_certainty: str
    location_text: str | None
    meta: dict[str, Any]
    source: str
    original_filename: str | None
    status: str
    processing_error: str | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class EvidenceListOut(BaseModel):
    items: list[EvidenceOut]
    total: int
    limit: int
    offset: int