import hashlib
import io
import re
import uuid
import zipfile
from pathlib import Path
from typing import NamedTuple

from docx import Document
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.services.audit_service import record_event

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 50_000
MIN_TEXT_CHARS = 10
MAX_PDF_PAGES = 100
MAX_DOCX_UNPACKED_BYTES = 50 * 1024 * 1024
ALLOWED_EXTENSIONS = {".txt", ".pdf", ".docx"}

# backend/uploads (ignored by Git). Production will use a persistent disk or object storage.
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads"


class UploadRejected(Exception):
    """The upload is not acceptable. The message is safe to show to the user."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ExtractedUpload(NamedTuple):
    filename: str
    extension: str
    text: str
    sha256: str
    size: int


def clean_filename(name: str | None) -> str:
    """A display-only name. It is never used as a path on disk."""
    base = Path((name or "").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    return base[:255] or "upload"


def _extract_txt(data: bytes) -> str:
    if b"\x00" in data:
        raise UploadRejected("This does not look like a plain-text file.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadRejected("Text files must be saved as UTF-8.") from None


def _extract_pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise UploadRejected("The file is not a valid PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UploadRejected("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise UploadRejected(f"PDFs are limited to {MAX_PDF_PAGES} pages.")
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except UploadRejected:
        raise
    except Exception:
        raise UploadRejected("The PDF could not be read.") from None


def _extract_docx(data: bytes) -> str:
    if not data.startswith(b"PK\x03\x04"):
        raise UploadRejected("The file is not a valid Word document.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_DOCX_UNPACKED_BYTES:
                raise UploadRejected("The document is too large when unpacked.")
        document = Document(io.BytesIO(data))
        lines = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                lines.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(lines)
    except UploadRejected:
        raise
    except Exception:
        raise UploadRejected("The Word document could not be read.") from None


def _normalize(text: str) -> str:
    """Only invisible clean-up: NUL characters (PostgreSQL cannot store them) and line endings."""
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def read_and_extract(filename: str | None, data: bytes) -> ExtractedUpload:
    name = clean_filename(filename)
    extension = Path(name).suffix.lower()

    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(f"The file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.", 413)
    if extension not in ALLOWED_EXTENSIONS:
        raise UploadRejected("Only .txt, .pdf and .docx files are supported.", 415)
    if not data:
        raise UploadRejected("The file is empty.")

    extractors = {".txt": _extract_txt, ".pdf": _extract_pdf, ".docx": _extract_docx}
    text = _normalize(extractors[extension](data))

    if len(text) < MIN_TEXT_CHARS:
        raise UploadRejected(
            "No readable text was found. Scanned documents are not supported (no OCR)."
        )
    if len(text) > MAX_TEXT_CHARS:
        raise UploadRejected(
            f"The text is longer than {MAX_TEXT_CHARS:,} characters. Please split the document."
        )
    return ExtractedUpload(name, extension, text, hashlib.sha256(data).hexdigest(), len(data))


def _stored_path(case_id: uuid.UUID, stored_filename: str) -> Path:
    path = (UPLOAD_ROOT / str(case_id) / stored_filename).resolve()
    if UPLOAD_ROOT.resolve() not in path.parents:
        raise ValueError("Path escapes the upload folder")
    return path


def delete_stored_file(case_id: uuid.UUID, stored_filename: str) -> None:
    _stored_path(case_id, stored_filename).unlink(missing_ok=True)


def create_uploaded_evidence(
    db: Session,
    user_id: uuid.UUID,
    case_id: uuid.UUID,
    evidence_type: str,
    title: str,
    upload: ExtractedUpload,
    data: bytes,
) -> Evidence:
    """Save the original file under a random name, then create the evidence row."""
    stored_filename = f"{uuid.uuid4().hex}{upload.extension}"
    path = _stored_path(case_id, stored_filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    try:
        evidence = Evidence(
            case_id=case_id,
            evidence_type=evidence_type,
            title=title,
            raw_text=upload.text,
            time_certainty="unknown",
            meta={"file_type": upload.extension, "file_size": upload.size, "sha256": upload.sha256},
            source="upload",
            original_filename=upload.filename,
            stored_filename=stored_filename,
            status="queued",
            created_by=user_id,
        )
        db.add(evidence)
        db.flush()
        record_event(
            db,
            "evidence.upload",
            user_id=user_id,
            target_type="evidence",
            target_id=evidence.id,
            detail={
                "case_id": str(case_id),
                "evidence_type": evidence_type,
                "file_type": upload.extension,
                "sha256": upload.sha256,
            },
            commit=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)  # do not leave an orphan file behind
        raise
    db.refresh(evidence)
    return evidence