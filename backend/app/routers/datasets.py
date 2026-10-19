import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.dataset import Dataset, DatasetRecord
from app.models.user import User
from app.schemas.dataset import (
    DatasetDetailOut,
    DatasetOut,
    DatasetRecordDetailOut,
    DatasetRecordListOut,
    DatasetRecordOut,
    DatasetUsage,
    EvaluationListOut,
    EvaluationRowOut,
    FileSplitCount,
    ImportRunOut,
    RecordUsage,
)
from app.services import dataset_service as service

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _import_out(run) -> ImportRunOut | None:
    return ImportRunOut.model_validate(run, from_attributes=True) if run is not None else None


def _dataset_out(db: Session, dataset: Dataset) -> dict:
    total, splits = service.split_counts(db, dataset.id)
    return {
        "id": dataset.id,
        "name": dataset.name,
        "description": dataset.description,
        "source_name": dataset.source_name,
        "source_url": dataset.source_url,
        "license_note": dataset.license_note,
        "is_synthetic": dataset.is_synthetic,
        "created_at": dataset.created_at,
        "total_records": total,
        "splits": splits,
        "last_import": _import_out(service.latest_import(db, dataset.id)),
    }


def _record_out(record: DatasetRecord) -> dict:
    # The ground-truth person id is deliberately not part of the response.
    return {
        "id": record.id,
        "record_key": record.record_key,
        "source_file": record.source_file,
        "source_record_id": record.source_record_id,
        "split": record.split,
        "payload": record.payload,
        "raw_payload": service.visible_raw(record.raw_payload),
    }


def _dataset_or_404(db: Session, dataset_id: uuid.UUID) -> Dataset:
    dataset = service.get_dataset(db, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    return dataset


@router.get("", response_model=list[DatasetOut])
def list_all(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [DatasetOut(**_dataset_out(db, dataset)) for dataset in service.list_datasets(db)]


@router.get("/{dataset_id}", response_model=DatasetDetailOut)
def read(dataset_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dataset = _dataset_or_404(db, dataset_id)
    return DatasetDetailOut(
        **_dataset_out(db, dataset),
        by_file_and_split=[
            FileSplitCount(source_file=source_file, split=split, count=count)
            for source_file, split, count in service.file_split_counts(db, dataset.id)
        ],
        usage=DatasetUsage(**service.usage_stats(db, dataset.id, current_user.id)),
    )


@router.get("/{dataset_id}/records", response_model=DatasetRecordListOut)
def list_records(
    dataset_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=100),
    split: Literal["development", "test"] | None = Query(default=None),
    source_file: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dataset = _dataset_or_404(db, dataset_id)
    records, total = service.list_records(db, dataset.id, q, split, source_file, limit, offset)
    return DatasetRecordListOut(
        items=[DatasetRecordOut(**_record_out(record)) for record in records],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{dataset_id}/records/{record_key}", response_model=DatasetRecordDetailOut)
def read_record(
    dataset_id: uuid.UUID,
    record_key: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dataset = _dataset_or_404(db, dataset_id)
    record = service.get_record(db, dataset.id, record_key)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    usage = [RecordUsage(**item) for item in service.record_usage(db, record.id, current_user.id)]
    return DatasetRecordDetailOut(**_record_out(record), used_in=usage)


@router.get("/{dataset_id}/imports", response_model=list[ImportRunOut])
def list_imports(
    dataset_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dataset = _dataset_or_404(db, dataset_id)
    return [_import_out(run) for run in service.list_imports(db, dataset.id, limit)]


@router.get("/{dataset_id}/evaluations", response_model=EvaluationListOut)
def list_evaluations(
    dataset_id: uuid.UUID,
    split: Literal["development", "test"] | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dataset = _dataset_or_404(db, dataset_id)
    rows = service.list_evaluations(db, dataset.id, split)
    return EvaluationListOut(
        items=[EvaluationRowOut.model_validate(row, from_attributes=True) for row in rows],
        note=service.EVALUATION_NOTE,
    )