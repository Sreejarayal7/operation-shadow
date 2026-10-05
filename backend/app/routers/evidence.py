import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.evidence import Evidence
from app.models.user import User
from app.schemas.evidence import (
    EvidenceCreate,
    EvidenceListOut,
    EvidenceOut,
    EvidenceType,
    EvidenceUpdate,
)
from app.services.access_service import require_case_role
from app.services.case_service import get_case
from app.services.evidence_service import (
    InvalidEvidenceChange,
    create_evidence,
    delete_evidence,
    get_evidence,
    list_evidence,
    update_evidence,
)
from app.services.upload_service import (
    MAX_UPLOAD_BYTES,
    UploadRejected,
    create_uploaded_evidence,
    delete_stored_file,
    read_and_extract,
)

router = APIRouter(prefix="/cases/{case_id}/evidence", tags=["evidence"])


def _out(evidence: Evidence) -> EvidenceOut:
    return EvidenceOut.model_validate(evidence, from_attributes=True)


def _ensure_case_writable(db: Session, case_id: uuid.UUID) -> None:
    case = get_case(db, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    if case.status == "archived":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived cases are read-only. Restore the case first.",
        )


def _get_or_404(db: Session, case_id: uuid.UUID, evidence_id: uuid.UUID) -> Evidence:
    evidence = get_evidence(db, case_id, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    return evidence


@router.post("", response_model=EvidenceOut, status_code=status.HTTP_201_CREATED)
def create(
    case_id: uuid.UUID,
    body: EvidenceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "analyst")
    _ensure_case_writable(db, case_id)
    return _out(create_evidence(db, current_user.id, case_id, body))


@router.post("/upload", response_model=EvidenceOut, status_code=status.HTTP_201_CREATED)
def upload(
    case_id: uuid.UUID,
    evidence_type: Literal["incident_report", "witness_statement"] = Form(...),
    title: str | None = Form(default=None, max_length=300),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "analyst")
    _ensure_case_writable(db, case_id)

    # Read at most one byte over the limit, so a huge file is never loaded into memory.
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        extracted = read_and_extract(file.filename, data)
    except UploadRejected as error:
        raise HTTPException(status_code=error.status_code, detail=error.message)

    final_title = (title or "").strip() or Path(extracted.filename).stem
    if len(final_title) < 3:
        raise HTTPException(status_code=422, detail="Title must be at least 3 characters.")

    evidence = create_uploaded_evidence(
        db, current_user.id, case_id, evidence_type, final_title[:300], extracted, data
    )
    return _out(evidence)


@router.get("", response_model=EvidenceListOut)
def list_all(
    case_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=100),
    evidence_type: EvidenceType | None = Query(default=None),
    status_filter: Literal["queued", "processing", "processed", "failed"] | None = Query(
        default=None, alias="status"
    ),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    items, total = list_evidence(db, case_id, q, evidence_type, status_filter, limit, offset)
    return EvidenceListOut(
        items=[_out(item) for item in items], total=total, limit=limit, offset=offset
    )


@router.get("/{evidence_id}", response_model=EvidenceOut)
def read(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    return _out(_get_or_404(db, case_id, evidence_id))


@router.patch("/{evidence_id}", response_model=EvidenceOut)
def update(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    body: EvidenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "analyst")
    _ensure_case_writable(db, case_id)
    evidence = _get_or_404(db, case_id, evidence_id)
    try:
        evidence = update_evidence(db, current_user.id, evidence, body.model_dump(exclude_unset=True))
    except InvalidEvidenceChange as error:
        raise HTTPException(status_code=422, detail=error.message)
    return _out(evidence)


@router.delete("/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "owner")
    _ensure_case_writable(db, case_id)
    evidence = _get_or_404(db, case_id, evidence_id)
    stored_filename = evidence.stored_filename
    delete_evidence(db, current_user.id, evidence)
    if stored_filename:
        delete_stored_file(case_id, stored_filename)
    return Response(status_code=status.HTTP_204_NO_CONTENT)