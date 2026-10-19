import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ImportRunOut(BaseModel):
    id: uuid.UUID
    status: str
    total_records: int
    imported_records: int
    failed_records: int
    errors: list[Any]
    details: dict[str, Any]
    started_at: datetime
    finished_at: datetime | None


class DatasetOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    source_name: str
    source_url: str | None
    license_note: str | None
    is_synthetic: bool
    created_at: datetime
    total_records: int
    splits: dict[str, int]
    last_import: ImportRunOut | None


class FileSplitCount(BaseModel):
    source_file: str
    split: str | None
    count: int


class DatasetUsage(BaseModel):
    """Counts for the signed-in user's own cases only."""

    cases: int
    evidence_items: int
    evidence_by_status: dict[str, int]
    mentions_by_type: dict[str, int]
    candidate_links_by_status: dict[str, int]  # in cases that contain dataset evidence


class DatasetDetailOut(DatasetOut):
    by_file_and_split: list[FileSplitCount]
    usage: DatasetUsage


class DatasetRecordOut(BaseModel):
    id: uuid.UUID
    record_key: str
    source_file: str
    source_record_id: str
    split: str | None
    payload: dict[str, Any]  # the cleaned fields
    raw_payload: dict[str, Any]  # the original row (without soc_sec_id)


class DatasetRecordListOut(BaseModel):
    items: list[DatasetRecordOut]
    total: int
    limit: int
    offset: int


class RecordUsage(BaseModel):
    evidence_id: uuid.UUID
    evidence_title: str
    case_id: uuid.UUID
    case_title: str


class DatasetRecordDetailOut(DatasetRecordOut):
    used_in: list[RecordUsage]


class EvaluationRowOut(BaseModel):
    id: uuid.UUID
    split: str
    method: str
    threshold: float | None
    metrics: dict[str, Any]
    result_file: str
    result_sha256: str
    details: dict[str, Any]
    created_at: datetime


class EvaluationListOut(BaseModel):
    items: list[EvaluationRowOut]
    note: str