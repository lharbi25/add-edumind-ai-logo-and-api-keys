"""Document ingestion service: validate → extract → chunk → embed → index.

The chunker is the RAGFlow `mergeGeneralUnits` port (Apache-2.0) and the
retrieval layer is the kotaemon hybrid port (Apache-2.0); this service glues
them to the existing schema with course-level access control and audit.
"""
import hashlib
import os
import uuid
from pathlib import Path
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.config import settings
from backend.knowledge.rag_chunker import chunk_document, tokenize_str
from backend.knowledge.retrieval import embed_text
from backend.models import Course, User
from backend.models_knowledge import AcademicDocument, KnowledgeChunk, ProcessingJob

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_TYPES = {"pdf", "txt", "md"}
STORAGE_ROOT = os.path.join(os.path.dirname(settings.database_url and "" or "") or ".", "storage", "documents")


class IngestionError(Exception):
    code = "INGESTION_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class FileTypeNotAllowed(IngestionError):
    code = "FILE_TYPE_NOT_ALLOWED"
    status_code = 400


class FileTooLarge(IngestionError):
    code = "FILE_TOO_LARGE"
    status_code = 413


class EmptyFile(IngestionError):
    code = "EMPTY_FILE"
    status_code = 400


def storage_dir() -> Path:
    """Document storage root (created on demand, outside the repo tree)."""
    default_root = "/tmp/edumind/storage" if os.environ.get("VERCEL") else "/home/z/my-project/edumind/storage"
    root = Path(os.environ.get("EDUMIND_STORAGE_ROOT", default_root))
    (root / "documents").mkdir(parents=True, exist_ok=True)
    return root / "documents"


def save_upload(course_id: uuid.UUID, filename: str, content: bytes) -> Path:
    """Validate type/size and persist the upload under the storage root."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_TYPES:
        raise FileTypeNotAllowed(
            f"File type '{ext}' is not allowed (pdf, txt, md)",
            {"allowed": sorted(ALLOWED_TYPES), "received": ext},
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise FileTooLarge(
            "File exceeds the 20 MB limit",
            {"limit_bytes": MAX_UPLOAD_BYTES, "received_bytes": len(content)},
        )
    if not content:
        raise EmptyFile("The uploaded file is empty", {})

    safe_name = filename.replace("/", "_").replace("\\", "_")[:120]
    target = storage_dir() / f"{course_id}_{uuid.uuid4().hex[:8]}_{safe_name}"
    target.write_bytes(content)
    return target


def create_document(
    db: Session,
    course: Course,
    uploaded_by: Optional[User],
    filename: str,
    content: bytes,
) -> AcademicDocument:
    """Persist the upload, then enqueue the ingestion job."""
    path = save_upload(course.id, filename, content)
    document = AcademicDocument(
        course_id=course.id,
        uploaded_by=uploaded_by.id if uploaded_by else None,
        title=filename,
        file_path=str(path),
        file_type=path.suffix.lstrip(".").lower(),
        file_size_bytes=len(content),
        status="pending",
        checksum_sha256=hashlib.sha256(content).hexdigest(),
    )
    db.add(document)
    db.flush()

    job = ProcessingJob(
        job_type="document_ingestion",
        ref_id=document.id,
        requested_by=uploaded_by.id if uploaded_by else None,
        status="queued",
    )
    db.add(job)
    db.flush()
    log_audit(
        db,
        uploaded_by,
        "ACADEMIC_DOCUMENT_UPLOADED",
        "academic_document",
        document.id,
        {"course_id": str(course.id), "filename": filename, "bytes": len(content)},
    )
    db.commit()
    return document


def run_ingestion_job(db: Session, job: ProcessingJob) -> None:
    """Execute (or retry) one ingestion job: extract → chunk → embed → store.

    Deterministic and CPU-only: the RAGFlow chunker + the offline embedding
    path, so ingestion works without any API key.
    """
    document = db.get(AcademicDocument, job.ref_id)
    if document is None or document.archived_at is not None:
        job.status = "failed"
        job.error_message = "Document not found"
        db.commit()
        return

    job.status = "running"
    job.attempts += 1
    job.started_at = job.started_at or None
    db.commit()

    try:
        # 1-2. extraction + chunking (RAGFlow merge port, page metadata kept)
        chunk_docs = chunk_document(document.file_path)
        if not chunk_docs:
            raise IngestionError(
                "No extractable text found in the document",
                {"file_path": document.file_path},
            )
        job.progress = 0.4
        db.commit()

        # 3. delete previous chunks (retry-safe)
        db.query(KnowledgeChunk).filter(
            KnowledgeChunk.document_id == document.id
        ).delete(synchronize_session=False)
        db.flush()

        # 4. embeddings + persistence
        for index, chunk in enumerate(chunk_docs):
            db.add(
                KnowledgeChunk(
                    document_id=document.id,
                    course_id=document.course_id,
                    chunk_index=index,
                    content=chunk.text,
                    page=chunk.page,
                    token_count=tokenize_str(chunk.text),
                    embedding=embed_text(chunk.text),
                    embedding_model="deterministic-hash-128",
                )
            )
        document.chunk_count = len(chunk_docs)
        document.status = "ready"
        document.error_message = None
        job.status = "completed"
        job.progress = 1.0
        from datetime import datetime, timezone
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:  # noqa: BLE001 — job boundary
        db.rollback()
        job.status = "failed" if job.attempts >= job.max_attempts else "queued"
        job.error_message = str(exc)[:500]
        document.status = "failed"
        document.error_message = str(exc)[:500]
        db.commit()


# Inline ingestion batch size used by the upload routes: large enough that a
# retried failing job at the head of the FIFO cannot consume the whole pass
# (head-of-line blocking), small enough to keep upload latency bounded.
INLINE_INGESTION_BATCH = 5


def process_pending_documents(db: Session, limit: int = 20) -> List[str]:
    """Worker entry point: run every queued document job (called by the API
    worker route and by start-demo.sh).

    One pass fetches up to ``limit`` queued jobs in creation order and runs
    each — a job that fails (and re-queues for retry) does not stop the pass,
    so independent jobs behind it still progress. Retries keep their place
    in the FIFO and the same error semantics (attempts up to max_attempts).
    """
    completed: List[str] = []
    jobs = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.job_type == "document_ingestion",
            ProcessingJob.status == "queued",
        )
        .order_by(ProcessingJob.created_at)
        .limit(limit)
        .all()
    )
    for job in jobs:
        run_ingestion_job(db, job)
        completed.append(str(job.ref_id))
    return completed
