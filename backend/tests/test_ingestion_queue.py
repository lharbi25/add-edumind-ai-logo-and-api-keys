"""M11-T5 — ingestion queue resilience.

A failing job at the head of the FIFO must not prevent independent queued
documents from being processed. Retry and error semantics are preserved:
a failed attempt re-queues the job until max_attempts, then it fails
permanently. Ordering stays FIFO (created_at).
"""
import uuid

import pytest
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.knowledge.ingestion import (
    INLINE_INGESTION_BATCH,
    create_document,
    process_pending_documents,
)
from backend.models import Course, User
from backend.models_knowledge import AcademicDocument, ProcessingJob


def _db() -> Session:
    return SessionLocal()


def _minimal_pdf(title: str) -> bytes:
    """A valid single-page PDF (with a proper xref table) pypdf can read."""
    stream = f"BT /F1 12 Tf 72 770 Td ({title}) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
    ]
    pdf = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects):
        offsets.append(len(pdf))
        pdf += f"{i + 1} 0 obj\n{obj}\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    for off in offsets:
        pdf += f"{str(off).rjust(10, '0')} 00000 n \n"
    pdf += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    return pdf.encode("latin-1")


@pytest.fixture
def queue_with_poison_head():
    """Stage: [poison, good1, good2] queued for DB201, in that order."""
    db = _db()
    try:
        course = db.query(Course).filter(Course.code == "DB201").first()
        teacher = db.query(User).filter(User.role == "teacher").first()
        tag = uuid.uuid4().hex[:8]

        poison = create_document(db, course, teacher, f"m11t5-poison-{tag}.pdf", b"not a real pdf")
        good1 = create_document(db, course, teacher, f"m11t5-good1-{tag}.pdf", _minimal_pdf(f"Queue test one {tag}"))
        good2 = create_document(db, course, teacher, f"m11t5-good2-{tag}.pdf", _minimal_pdf(f"Queue test two {tag}"))
        db.commit()
        yield {"poison": poison.id, "good1": good1.id, "good2": good2.id, "tag": tag}
    finally:
        # Leave the queue clean for other suites.
        for doc_id in (None,):
            pass
        ids = db.query(AcademicDocument.id).filter(
            AcademicDocument.title.like(f"m11t5-%-%.pdf")
        ).all()
        for (doc_id,) in ids:
            db.query(ProcessingJob).filter(ProcessingJob.ref_id == doc_id).delete()
            db.query(AcademicDocument).filter(AcademicDocument.id == doc_id).delete()
        db.commit()
        db.close()


class TestIngestionQueueResilience:
    def test_poison_head_does_not_block_independent_jobs(self, queue_with_poison_head):
        """One worker pass must process the good jobs behind the poison head."""
        db = _db()
        try:
            processed = process_pending_documents(db, limit=INLINE_INGESTION_BATCH)
        finally:
            db.close()

        assert str(queue_with_poison_head["good1"]) in processed
        assert str(queue_with_poison_head["good2"]) in processed
        assert str(queue_with_poison_head["poison"]) in processed  # attempted

        db = _db()
        try:
            good1 = db.get(AcademicDocument, queue_with_poison_head["good1"])
            good2 = db.get(AcademicDocument, queue_with_poison_head["good2"])
            poison = db.get(AcademicDocument, queue_with_poison_head["poison"])
            poison_job = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.ref_id == poison.id)
                .first()
            )
            assert good1.status == "ready" and good1.chunk_count >= 1
            assert good2.status == "ready" and good2.chunk_count >= 1
            # The poison job was attempted but is re-queued for retry
            # (attempts < max) — error semantics preserved, no starvation.
            assert poison.status == "failed"
            assert poison_job.status == "queued"
            assert poison_job.attempts == 1
            assert poison_job.error_message
        finally:
            db.close()

    def test_retry_exhaustion_then_subsequent_jobs_still_run(self, queue_with_poison_head):
        """The poison job fails permanently after max_attempts; a later
        upload completes in the same pass (no head-of-line blocking)."""
        db = _db()
        try:
            process_pending_documents(db, limit=INLINE_INGESTION_BATCH)  # attempt 1
            process_pending_documents(db, limit=INLINE_INGESTION_BATCH)  # attempt 2
            process_pending_documents(db, limit=INLINE_INGESTION_BATCH)  # attempt 3
            poison_job = (
                db.query(ProcessingJob)
                .join(AcademicDocument, AcademicDocument.id == ProcessingJob.ref_id)
                .filter(AcademicDocument.id == queue_with_poison_head["poison"])
                .first()
            )
            assert poison_job.status == "failed"
            assert poison_job.attempts == 3

            # A NEW document uploaded after exhaustion completes immediately.
            course = db.query(Course).filter(Course.code == "DB201").first()
            teacher = db.query(User).filter(User.role == "teacher").first()
            later = create_document(
                db, course, teacher,
                f"m11t5-good1-{queue_with_poison_head['tag']}.pdf",
                _minimal_pdf(f"Queue later {queue_with_poison_head['tag']}"),
            )
            db.commit()
            processed = process_pending_documents(db, limit=INLINE_INGESTION_BATCH)
            assert str(later.id) in processed
            db.refresh(later)
            assert later.status == "ready"
        finally:
            db.close()

    def test_fifo_order_preserved(self, queue_with_poison_head):
        """Jobs run in creation order within a pass."""
        db = _db()
        try:
            jobs = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.status == "queued")
                .order_by(ProcessingJob.created_at)
                .all()
            )
            ids = [str(j.ref_id) for j in jobs]
            processed = process_pending_documents(db, limit=INLINE_INGESTION_BATCH)
            head = [p for p in processed if p in ids]
            assert head == ids[: len(head)]  # relative order kept
        finally:
            db.close()
