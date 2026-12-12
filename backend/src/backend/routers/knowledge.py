"""Academic Knowledge API (M1): documents, search, grounded Q&A with citations.

Access control: teachers/admins manage documents for their course; every
student query is scoped to the course in the URL, and only `ready` documents
with indexed chunks are retrievable. Answers are grounded: if no chunk is
retrieved the API refuses to answer instead of inventing one.
"""
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.auth import get_current_user, require_teacher
from backend.db import get_db
from backend.knowledge.ingestion import (
    INLINE_INGESTION_BATCH,
    IngestionError,
    create_document,
    process_pending_documents,
)
from backend.knowledge.retrieval import hybrid_retrieve
from backend.models import Course, User
from backend.models_knowledge import AcademicDocument, KnowledgeChunk, ProcessingJob

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


def _get_course(db: Session, course_id: uuid.UUID) -> Course:
    course = db.get(Course, course_id)
    if course is None or course.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "COURSE_NOT_FOUND", "message": "Course not found"},
        )
    return course


# ---------------------------------------------------------------------------
# Teacher-side document management
# ---------------------------------------------------------------------------
@router.post(
    "/courses/{course_id}/documents",
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    course_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Upload a course document (pdf/txt/md ≤ 20 MB) and queue its ingestion."""
    course = _get_course(db, course_id)
    content = await file.read()
    filename = file.filename or "document"
    try:
        document = create_document(db, course, current_user, filename, content)
    except IngestionError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "details": exc.details},
        ) from exc
    # Synchronous inline ingestion: documents are small; keeps the demo
    # reproducible without a worker process (job records still created).
    # A small batch (not 1) so a retried failing job cannot starve
    # independent queued documents (head-of-line blocking).
    process_pending_documents(db, limit=INLINE_INGESTION_BATCH)
    db.refresh(document)
    return _document_read(db, document)


@router.post("/courses/{course_id}/documents/{document_id}/reingest")
async def reingest_document(
    course_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Retry a failed ingestion (job retry semantics)."""
    _get_course(db, course_id)
    document = db.get(AcademicDocument, document_id)
    if document is None or document.course_id != course_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document not found"},
        )
    job = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.job_type == "document_ingestion",
            ProcessingJob.ref_id == document_id,
        )
        .first()
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "No ingestion job for document"},
        )
    if job.status not in ("failed", "completed", "queued"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "JOB_RUNNING", "message": "Ingestion already in progress"},
        )
    job.status = "queued"
    job.error_message = None
    db.commit()
    process_pending_documents(db, limit=INLINE_INGESTION_BATCH)
    db.refresh(job)
    db.refresh(document)
    log_audit(
        db, current_user, "DOCUMENT_REINGESTED", "academic_document", document.id, {}
    )
    db.commit()
    return _document_read(db, document)


@router.get("/courses/{course_id}/documents")
async def list_documents(
    course_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List documents of a course with their ingestion status."""
    _get_course(db, course_id)
    documents = (
        db.query(AcademicDocument)
        .filter(
            AcademicDocument.course_id == course_id,
            AcademicDocument.archived_at.is_(None),
        )
        .order_by(AcademicDocument.created_at.desc())
        .all()
    )
    return {"total": len(documents), "items": [_document_read(db, d) for d in documents]}


def _document_read(db: Session, document: AcademicDocument) -> dict:
    job = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.job_type == "document_ingestion",
            ProcessingJob.ref_id == document.id,
        )
        .order_by(ProcessingJob.created_at.desc())
        .first()
    )
    return {
        "id": str(document.id),
        "course_id": str(document.course_id),
        "title": document.title,
        "file_type": document.file_type,
        "file_size_bytes": document.file_size_bytes,
        "status": document.status,
        "chunk_count": document.chunk_count,
        "checksum_sha256": document.checksum_sha256,
        "created_at": document.created_at.isoformat(),
        "job": (
            {
                "status": job.status,
                "attempts": job.attempts,
                "progress": job.progress,
                "error_message": job.error_message,
            }
            if job
            else None
        ),
    }


# ---------------------------------------------------------------------------
# Student-side retrieval: search + grounded Q&A
# ---------------------------------------------------------------------------
@router.get("/courses/{course_id}/search")
async def search_course_content(
    course_id: uuid.UUID,
    q: str = Query(..., min_length=2),
    top_k: int = Query(5, ge=1, le=20),
    mode: str = Query("hybrid", pattern="^(vector|text|hybrid)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Hybrid search over the course's indexed chunks (kotaemon retrieval)."""
    _get_course(db, course_id)
    results = hybrid_retrieve(db, course_id, q, top_k=top_k, mode=mode)
    return {
        "course_id": str(course_id),
        "query": q,
        "mode": mode,
        "total": len(results),
        "items": [
            {
                "chunk_id": r.chunk_id,
                "document_id": r.document_id,
                "document_title": r.document_title,
                "page": r.page,
                "content": r.content,
                "score": r.score,
                "channel": r.channel,
            }
            for r in results
        ],
    }


@router.post("/courses/{course_id}/ask")
async def ask_course(
    course_id: uuid.UUID,
    request: Request,
    payload: dict,
    top_k: int = Query(4, ge=1, le=10),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Grounded Q&A: answer only from retrieved chunks, with citations.

    The answer is assembled deterministically from the retrieved passages
    (extractive); an LLM narrative layer would reformulate it through the
    existing LLMClient when a hosted provider is configured. Without sources
    the API refuses — no invented answers.
    """
    course = _get_course(db, course_id)
    question = (payload or {}).get("question", "").strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "question is required"},
        )

    results = hybrid_retrieve(db, course_id, question, top_k=top_k)
    if not results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "NO_GROUNDED_SOURCES",
                "message": (
                    "Aucun passage indexé ne correspond à la question pour ce cours ; "
                    "la plateforme refuse de répondre sans source."
                ),
                "details": {"course_id": str(course_id)},
            },
        )

    citations = [
        {
            "chunk_id": r.chunk_id,
            "document_title": r.document_title,
            "page": r.page,
            "snippet": r.content[:240],
            "score": r.score,
        }
        for r in results
    ]
    context = "\n\n".join(
        f"[{i + 1}] {r.document_title}"
        + (f" (p. {r.page})" if r.page else "")
        + f" : {r.content}"
        for i, r in enumerate(results)
    )
    answer = (
        f"D'après les supports de cours « {course.title} », les passages les plus "
        f"pertinents pour « {question} » sont les suivants :\n\n{context}"
    )

    log_audit(
        db,
        current_user,
        "GROUNDED_QA_ANSWERED",
        "course",
        course_id,
        {"question": question[:200], "citations": len(citations), "top_k": top_k},
    )
    db.commit()
    return {
        "course_id": str(course_id),
        "question": question,
        "answer": answer,
        "citations": citations,
        "grounding": {
            "retrieved_chunks": len(results),
            "refusal_without_sources": True,
            "extractive": True,
        },
    }


# ---------------------------------------------------------------------------
# Worker + monitoring
# ---------------------------------------------------------------------------
@router.post("/worker/run")
async def run_worker(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Run queued document ingestion jobs (worker entry point)."""
    processed = process_pending_documents(db, limit=limit)
    log_audit(
        db, current_user, "INGESTION_WORKER_RUN", "processing_jobs", None,
        {"processed": len(processed)},
    )
    db.commit()
    return {"processed": processed}


@router.get("/jobs")
async def list_jobs(
    job_type: Optional[str] = Query(None, pattern="^(document_ingestion|video_analysis)$"),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Job monitoring (admin console: processing status, failures, retries)."""
    query = db.query(ProcessingJob)
    if job_type:
        query = query.filter(ProcessingJob.job_type == job_type)
    if status_filter:
        query = query.filter(ProcessingJob.status == status_filter)
    jobs = query.order_by(ProcessingJob.created_at.desc()).limit(limit).all()
    return {
        "total": len(jobs),
        "items": [
            {
                "id": str(j.id),
                "job_type": j.job_type,
                "ref_id": str(j.ref_id),
                "status": j.status,
                "attempts": j.attempts,
                "max_attempts": j.max_attempts,
                "progress": j.progress,
                "error_message": j.error_message,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
                "created_at": j.created_at.isoformat(),
            }
            for j in jobs
        ],
    }
