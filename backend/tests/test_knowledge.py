"""Acceptance tests for the Academic Knowledge Engine (M1).

Proves the reused code actually executes: RAGFlow mergeGeneralUnits port
(chunking), kotaemon hybrid retrieval port (vector+text+RRF), ingestion
pipeline (upload→parse→chunk→embed→index), citations, refusal without
sources, and course-level isolation.
"""
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.db import SessionLocal
from backend.knowledge.rag_chunker import ChunkDoc, merge_general_units, chunk_document
from backend.knowledge.retrieval import bm25_scores, cosine_similarity, embed_text
from backend.main import app
from backend.models import Course
from backend.models_knowledge import (
    AcademicDocument,
    KnowledgeChunk,
    ProcessingJob,
)

client = TestClient(app)


def _db() -> Session:
    return SessionLocal()


def _login(email: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def teacher_headers():
    return _login("teacher@edumind.demo", "demo-teacher-48")


@pytest.fixture
def student_headers():
    return _login("student@edumind.demo", "demo-student-48")


@pytest.fixture
def db201_id() -> uuid.UUID:
    db = _db()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


PDF_BYTES = None  # built lazily


def _build_pdf() -> bytes:
    """Small two-page PDF with database course content (reportlab)."""
    from reportlab.pdfgen import canvas
    import io

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    page1 = [
        "Cles et integrales relationnelles",
        "",
        "Une cle etrangere reference la cle primaire d une autre table.",
        "L integrite referentielle interdit les orphelins.",
        "La contrainte FOREIGN KEY verifie chaque insertion.",
    ]
    page2 = [
        "Transactions ACID",
        "",
        "Une transaction garantie l atomicite et la coherence.",
        "L isolation protege contre les lectures sales.",
        "La durabilite survit au redemarrage du serveur.",
    ]
    for page in (page1, page2):
        y = 800
        for line in page:
            c.drawString(72, y, line)
            y -= 20
        c.showPage()
    c.save()
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def cleanup():
    yield
    db = _db()
    try:
        db.query(KnowledgeChunk).delete(synchronize_session=False)
        db.query(ProcessingJob).delete(synchronize_session=False)
        db.query(AcademicDocument).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Reused algorithm unit tests (RAGFlow port + kotaemon port)
# ---------------------------------------------------------------------------
class TestRagflowChunkerPort:
    def test_merge_general_units_respects_threshold(self):
        """Port of RAGFlow mergeGeneralUnits: small units coalesce until the
        threshold, oversized units pass through, empty units are skipped."""
        # token count is word-based: "giant w0 w1 ..." = many tokens
        giant_text = "giant " + " ".join(f"w{i}" for i in range(90))
        units = [ChunkDoc(text=f"unit {i} a b c d", page=1) for i in range(6)]
        units.append(ChunkDoc(text=giant_text, page=2))
        units.insert(3, ChunkDoc(text="   ", page=1))
        merged = merge_general_units(units, target=20, overlap_pct=20)
        giant = [c for c in merged if "giant" in c.text]
        assert giant and giant[0].tk_nums > 20  # oversized passes through alone
        assert all(c.text.strip() for c in merged)  # empty skipped
        others = [c for c in merged if "giant" not in c.text]
        assert others  # normal chunks produced
        assert all(c.tk_nums <= 20 for c in others)  # threshold respected

    def test_merge_clamps_overlap_and_keeps_page_provenance(self):
        units = [ChunkDoc(text=f"para {i} words here", page=i) for i in range(1, 5)]
        # overlap 90: threshold = 100*(100-90)/100 = 10 tokens; units of 4
        # tokens coalesce until the running count exceeds 10 (→ 2 chunks).
        merged = merge_general_units(units, target=100, overlap_pct=90)
        assert 1 <= len(merged) <= 4
        assert merged[0].page == 1  # first page provenance for citations
        # overlap 100 (clamped): threshold = 0 → never merge, one chunk per unit
        split = merge_general_units(units, target=100, overlap_pct=500)
        assert len(split) == 4

    def test_chunk_document_extracts_pdf_pages(self):
        path = "/tmp/knowledge_test.pdf"
        with open(path, "wb") as handle:
            handle.write(_build_pdf())
        chunks = chunk_document(path, target_tokens=12)
        assert chunks
        pages = {c.page for c in chunks}
        assert pages <= {1, 2}
        assert any("cle etrangere" in c.text.lower() or "transactions" in c.text.lower() for c in chunks)


class TestKotaemonRetrievalPort:
    def test_cosine_similarity_orders_related_texts(self):
        a = embed_text("clé étrangère intégrité référentielle")
        b = embed_text("clé étrangère et intégrité référentielle en SQL")
        c = embed_text("graphes de plus courts chemins")
        assert cosine_similarity(a, b) > cosine_similarity(a, c)

    def test_bm25_ranks_matching_document_first(self):
        scores = bm25_scores(
            "clé étrangère", ["clé étrangère intégrité", "réseaux TCP", "clé étrangère et index"]
        )
        assert scores[0] > scores[1]

    def test_hybrid_retrieve_course_isolation(self, db201_id):
        """Retrieval never crosses course borders (access control)."""
        from backend.knowledge.retrieval import hybrid_retrieve

        db = _db()
        try:
            # insert a chunk into DB201
            doc = AcademicDocument(
                course_id=db201_id, title="iso.pdf", file_path="/tmp/x.pdf",
                file_type="pdf", status="ready",
            )
            db.add(doc)
            db.flush()
            db.add(
                KnowledgeChunk(
                    document_id=doc.id, course_id=db201_id, chunk_index=0,
                    content="clé étrangère intégrité référentielle",
                    token_count=5, embedding=embed_text("clé étrangère intégrité"),
                )
            )
            db.commit()

            found = hybrid_retrieve(db, db201_id, "clé étrangère", top_k=5)
            assert found and found[0].channel in ("vector", "text")
            # Another course retrieves nothing from DB201's chunks.
            other = db.query(Course).filter(Course.code == "ALG301").first()
            empty = hybrid_retrieve(db, other.id, "clé étrangère", top_k=5)
            assert empty == []
        finally:
            db.rollback()
            db.close()


# ---------------------------------------------------------------------------
# API tests: upload → ingestion → search → ask → isolation
# ---------------------------------------------------------------------------
class TestIngestionApi:
    def test_upload_pdf_ingests_and_indexes(self, teacher_headers, db201_id):
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/documents",
            headers=teacher_headers,
            files={"file": ("course.pdf", _build_pdf(), "application/pdf")},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "ready"
        assert body["chunk_count"] >= 1
        assert body["job"]["status"] == "completed"
        assert body["checksum_sha256"]

    def test_wrong_file_type_rejected(self, teacher_headers, db201_id):
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/documents",
            headers=teacher_headers,
            files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "FILE_TYPE_NOT_ALLOWED"

    def test_empty_file_rejected(self, teacher_headers, db201_id):
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/documents",
            headers=teacher_headers,
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "EMPTY_FILE"

    def test_student_cannot_upload(self, student_headers, db201_id):
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/documents",
            headers=student_headers,
            files={"file": ("course.pdf", _build_pdf(), "application/pdf")},
        )
        assert response.status_code == 403

    def test_unknown_course_rejected(self, teacher_headers):
        response = client.post(
            "/api/v1/knowledge/courses/00000000-0000-0000-0000-000000000000/documents",
            headers=teacher_headers,
            files={"file": ("course.pdf", _build_pdf(), "application/pdf")},
        )
        assert response.status_code == 404


class TestSearchAndAskApi:
    def _ingest(self, teacher_headers, db201_id) -> None:
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/documents",
            headers=teacher_headers,
            files={"file": ("course.pdf", _build_pdf(), "application/pdf")},
        )
        assert response.status_code == 201

    def test_hybrid_search_returns_scored_chunks(self, student_headers, teacher_headers, db201_id):
        self._ingest(teacher_headers, db201_id)
        response = client.get(
            f"/api/v1/knowledge/courses/{db201_id}/search",
            params={"q": "clé étrangère", "top_k": 3},
            headers=student_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["mode"] == "hybrid"
        assert body["total"] >= 1
        item = body["items"][0]
        assert item["channel"] in ("vector", "text")
        assert item["document_title"] == "course.pdf"
        assert item["page"] in (1, 2)
        assert item["content"]

    def test_ask_returns_citations_and_grounded_answer(self, student_headers, teacher_headers, db201_id):
        self._ingest(teacher_headers, db201_id)
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/ask",
            json={"question": "Quel est le rôle de la clé étrangère ?"},
            headers=student_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["grounding"]["refusal_without_sources"] is True
        assert len(body["citations"]) >= 1
        citation = body["citations"][0]
        assert citation["chunk_id"]
        assert citation["document_title"] == "course.pdf"
        assert citation["page"] in (1, 2)
        assert citation["snippet"]
        assert "course.pdf" in body["answer"]  # answer cites its sources

    def test_ask_refuses_without_sources(self, student_headers):
        response = client.post(
            "/api/v1/knowledge/courses/"
            + _course_id("WEB101")
            + "/ask",
            json={"question": "clé étrangère"},
            headers=student_headers,
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NO_GROUNDED_SOURCES"

    def test_course_isolation_in_search(self, student_headers, teacher_headers, db201_id):
        """WEB101 never returns DB201's chunks."""
        self._ingest(teacher_headers, db201_id)
        web = _course_id("WEB101")
        response = client.get(
            f"/api/v1/knowledge/courses/{web}/search",
            params={"q": "clé étrangère", "top_k": 5},
            headers=student_headers,
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

    def test_ask_requires_question(self, student_headers, db201_id):
        response = client.post(
            f"/api/v1/knowledge/courses/{db201_id}/ask",
            json={},
            headers=student_headers,
        )
        assert response.status_code == 400


def _course_id(code: str) -> str:
    db = _db()
    try:
        return str(db.query(Course).filter(Course.code == code).first().id)
    finally:
        db.close()


class TestJobsApi:
    def test_jobs_listing_after_ingestion(self, teacher_headers, db201_id):
        client.post(
            f"/api/v1/knowledge/courses/{db201_id}/documents",
            headers=teacher_headers,
            files={"file": ("jobs.pdf", _build_pdf(), "application/pdf")},
        )
        response = client.get(
            "/api/v1/knowledge/jobs", params={"job_type": "document_ingestion"},
            headers=teacher_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total"] >= 1
        job = body["items"][0]
        assert job["status"] == "completed"
        assert job["attempts"] >= 1
        assert job["progress"] == 1.0

    def test_jobs_are_teacher_only(self, student_headers):
        response = client.get("/api/v1/knowledge/jobs", headers=student_headers)
        assert response.status_code == 403
