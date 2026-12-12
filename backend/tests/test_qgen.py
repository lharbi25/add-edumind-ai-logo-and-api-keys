"""Question bank & exam builder API tests (M4).

Covers the recovered engine flows end-to-end in offline mode: document
upload → question generation → validation reports → review → refine → similar
question → exam builder → similar-exam generation → answer key → publish,
plus RBAC isolation.
"""
import io
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.db import SessionLocal
from backend.models import Course, Exam
from backend.models_knowledge import AcademicDocument, KnowledgeChunk, ProcessingJob
from backend.models_qgen import ExamQuestion, Question, QuestionRefinement

client = TestClient(app)


def _db():
    return SessionLocal()


def _login(email, password):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def teacher_headers():
    return _login("teacher@edumind.demo", "demo-teacher-48")


@pytest.fixture
def student_headers():
    return _login("student@edumind.demo", "demo-student-48")


@pytest.fixture
def db201_id():
    db = _db()
    try:
        return db.query(Course).filter(Course.code == "DB201").first().id
    finally:
        db.close()


def _build_pdf() -> bytes:
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    lines = [
        "Transactions ACID et integrite",
        "",
        "Une transaction garantie l atomicite et la coherence des donnees.",
        "L isolation protege contre les lectures sales.",
        "La durabilite assure la survie apres redemarrage du serveur.",
        "La cle primaire identifie chaque ligne de maniere unique.",
    ]
    y = 800
    for line in lines:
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
        db.query(QuestionRefinement).delete(synchronize_session=False)
        db.query(ExamQuestion).delete(synchronize_session=False)
        # remove exams created by similar-generation tests
        (db.query(Exam).filter(Exam.variant_of_exam_id.isnot(None))
         .delete(synchronize_session=False))
        db.query(Exam).filter(Exam.generation_meta.isnot(None)).update(
            {"generation_meta": None}, synchronize_session=False
        )
        db.query(Question).delete(synchronize_session=False)
        db.query(KnowledgeChunk).delete(synchronize_session=False)
        db.query(ProcessingJob).delete(synchronize_session=False)
        db.query(AcademicDocument).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _ingest_document(headers, course_id) -> dict:
    r = client.post(
        f"/api/v1/knowledge/courses/{course_id}/documents",
        headers=headers,
        files={"file": ("cours.pdf", _build_pdf(), "application/pdf")},
    )
    assert r.status_code == 201, r.text
    doc = r.json()
    r = client.post("/api/v1/knowledge/worker/run", headers=headers)
    assert r.status_code == 200, r.text
    return doc


class TestGeneration:
    def test_generate_from_document_offline_fallback(
        self, teacher_headers, db201_id
    ):
        doc = _ingest_document(teacher_headers, db201_id)
        r = client.post(
            "/api/v1/questions/generate",
            headers=teacher_headers,
            json={
                "course_id": str(db201_id),
                "document_id": doc.get("document_id") or doc["id"],
                "num_questions": 3,
                "difficulty": "easy",
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["count"] >= 1
        assert body["fallback"] is True  # offline mode is honest
        assert body["provider"] == "offline"
        for q in body["questions"]:
            assert q["status"] == "draft"
            assert q["source_type"] == "document"
            assert q["cited_chunk_ids"], "questions must cite evidence chunks"
            assert q["validation_report"] is not None
            assert q["difficulty"] in ("easy", "medium", "hard")

    def test_generate_requires_teacher(self, student_headers, db201_id):
        r = client.post(
            "/api/v1/questions/generate",
            headers=student_headers,
            json={"course_id": str(db201_id), "num_questions": 2},
        )
        assert r.status_code == 403

    def test_generate_validates_params(self, teacher_headers, db201_id):
        r = client.post(
            "/api/v1/questions/generate",
            headers=teacher_headers,
            json={"course_id": str(db201_id), "num_questions": 0},
        )
        assert r.status_code == 422  # pydantic ge=1 guard

    def test_generate_without_evidence_fails(self, teacher_headers):
        db = _db()
        try:
            course = db.query(Course).filter(Course.code == "SEC301").first()
            course_id = course.id
        finally:
            db.close()
        r = client.post(
            "/api/v1/questions/generate",
            headers=teacher_headers,
            json={"course_id": str(course_id), "num_questions": 2},
        )
        assert r.status_code == 404
        assert "NO_COURSE_EVIDENCE" in r.text


class TestBankWorkflow:
    def _generate(self, headers, course_id) -> list:
        _ingest_document(headers, course_id)
        r = client.post(
            "/api/v1/questions/generate",
            headers=headers,
            json={"course_id": str(course_id), "num_questions": 4},
        )
        assert r.status_code == 201, r.text
        return r.json()["questions"]

    def test_review_reject_requires_comment(self, teacher_headers, db201_id):
        questions = self._generate(teacher_headers, db201_id)
        r = client.post(
            f"/api/v1/questions/{questions[0]['id']}/review",
            headers=teacher_headers,
            json={"decision": "rejected"},
        )
        assert r.status_code == 400

    def test_review_approve_and_filter(self, teacher_headers, db201_id):
        questions = self._generate(teacher_headers, db201_id)
        target = questions[0]
        if any(i["severity"] == "error" for i in target["validation_report"]):
            pytest.skip("question blocked by validation gate")
        r = client.post(
            f"/api/v1/questions/{target['id']}/review",
            headers=teacher_headers,
            json={"decision": "approved"},
        )
        assert r.status_code == 200
        r = client.get(
            f"/api/v1/questions?course_id={db201_id}&status_filter=approved",
            headers=teacher_headers,
        )
        assert r.json()["total"] >= 1
        assert all(q["status"] == "approved" for q in r.json()["items"])

    def test_refine_and_history(self, teacher_headers, db201_id):
        questions = self._generate(teacher_headers, db201_id)
        qid = questions[0]["id"]
        r = client.post(
            f"/api/v1/questions/{qid}/refine",
            headers=teacher_headers,
            json={"instruction": "Rendre la question plus difficile"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["fallback"] is True  # offline: honest flag
        assert "changes_made" in body
        r = client.get(f"/api/v1/questions/{qid}/refinements", headers=teacher_headers)
        assert r.json()["total"] == 1

    def test_similar_generation_and_duplication_guard(
        self, teacher_headers, db201_id
    ):
        questions = self._generate(teacher_headers, db201_id)
        qid = questions[0]["id"]
        r = client.post(
            f"/api/v1/questions/{qid}/similar",
            headers=teacher_headers,
            json={"num_questions": 2},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["source_question_id"] == qid
        assert len(body["questions"]) == 2
        for q in body["questions"]:
            assert q["source_type"] == "similarity"
            assert q["source_question_id"] == qid
            assert q["status"] == "draft"
            # offline variants are recontextualized, not copies
            assert q["question_text"] != questions[0]["question_text"]

    def test_analyze_endpoint(self, teacher_headers, db201_id):
        r = client.post(
            "/api/v1/questions/analyze",
            headers=teacher_headers,
            json={"question_text": "Expliquez le rôle de l'index B-tree en base de données ?"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["analysis"]["difficulty"] in ("easy", "medium", "hard")
        assert body["analysis"]["key_concepts"]


class TestExamBuilderAndSimilarExam:
    def test_full_exam_workflow(self, teacher_headers, db201_id):
        # 1. generate questions
        questions = self._approved_questions(teacher_headers, db201_id)
        # 2. create a draft exam
        r = client.post(
            "/api/v1/exams",
            headers=teacher_headers,
            json={
                "course_id": str(db201_id),
                "title": "Examen DB201 — Structures de données",
                "starts_at": "2027-05-10T08:00:00Z",
                "duration_min": 90,
            },
        )
        assert r.status_code == 201, r.text
        exam = r.json()

        # 3. attach the first approved question
        r = client.post(
            f"/api/v1/exams/{exam['id']}/questions",
            headers=teacher_headers,
            json={"question_id": questions[0]["id"], "points": 2},
        )
        assert r.status_code == 200, r.text
        assert r.json()["total_points"] == 2

        # attaching the same question twice is rejected
        r = client.post(
            f"/api/v1/exams/{exam['id']}/questions",
            headers=teacher_headers,
            json={"question_id": questions[0]["id"]},
        )
        assert r.status_code == 409

        # 4. answer key present
        r = client.get(f"/api/v1/exams/{exam['id']}/answer-key", headers=teacher_headers)
        assert r.status_code == 200
        assert r.json()["total_points"] == 2
        assert r.json()["keys"][0]["correct_answer"]

        # 5. publish
        r = client.post(f"/api/v1/exams/{exam['id']}/publish", headers=teacher_headers)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "published"

        # 6. published exams are frozen
        r = client.post(
            f"/api/v1/exams/{exam['id']}/questions",
            headers=teacher_headers,
            json={"question_id": questions[0]["id"]},
        )
        assert r.status_code == 409

    def _approved_questions(self, headers, course_id):
        _ingest_document(headers, course_id)
        r = client.post(
            "/api/v1/questions/generate",
            headers=headers,
            json={"course_id": str(course_id), "num_questions": 4},
        )
        assert r.status_code == 201, r.text
        approved = []
        for q in r.json()["questions"]:
            if any(i["severity"] == "error" for i in q["validation_report"]):
                continue
            rr = client.post(
                f"/api/v1/questions/{q['id']}/review",
                headers=headers,
                json={"decision": "approved"},
            )
            if rr.status_code == 200:
                approved.append(rr.json())
        assert approved, "expected at least one approvable question"
        return approved

    def test_similar_exam_generation(self, teacher_headers, db201_id):
        questions = self._approved_questions(teacher_headers, db201_id)
        r = client.post(
            "/api/v1/exams",
            headers=teacher_headers,
            json={
                "course_id": str(db201_id),
                "title": "Examen source",
                "starts_at": "2027-06-01T08:00:00Z",
                "duration_min": 60,
            },
        )
        exam = r.json()
        r = client.post(
            f"/api/v1/exams/{exam['id']}/questions",
            headers=teacher_headers,
            json={"question_id": questions[0]["id"], "points": 3},
        )
        assert r.status_code == 200

        # generate the similar exam
        r = client.post(
            f"/api/v1/exams/{exam['id']}/similar",
            headers=teacher_headers,
            json={"variants_per_question": 1},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["structure_profile"]["question_count"] == 1
        assert body["structure_profile"]["type_distribution"]
        assert body["review_required"] is True
        assert len(body["variant_questions"]) == 1
        for mapping in body["mappings"]:
            assert mapping["similarity"] < 0.80, "variant must not duplicate original"
        # variant exam is a draft until teacher publishes
        db = _db()
        try:
            variant = db.get(Exam, uuid.UUID(body["variant_exam_id"]))
            assert variant.status == "draft"
            assert str(variant.variant_of_exam_id) == exam["id"]
        finally:
            db.close()
        # answer key of the variant carries correct answers + explanations
        assert body["answer_key"]["keys"][0]["explanation"]

    def test_similar_exam_from_past_exam_archive(self, teacher_headers, db201_id):
        # exam without attached questions falls back to course past exams
        r = client.post(
            "/api/v1/exams",
            headers=teacher_headers,
            json={
                "course_id": str(db201_id),
                "title": "Examen vide",
                "starts_at": "2027-07-01T08:00:00Z",
                "duration_min": 60,
            },
        )
        exam = r.json()
        r = client.post(
            f"/api/v1/exams/{exam['id']}/similar",
            headers=teacher_headers,
            json={},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["structure_profile"]["source_origin"] == "past_exam"
        assert len(body["variant_questions"]) >= 1

    def test_publish_requires_questions(self, teacher_headers, db201_id):
        r = client.post(
            "/api/v1/exams",
            headers=teacher_headers,
            json={
                "course_id": str(db201_id),
                "title": "Examen vide 2",
                "starts_at": "2027-07-02T08:00:00Z",
                "duration_min": 60,
            },
        )
        exam = r.json()
        r = client.post(f"/api/v1/exams/{exam['id']}/publish", headers=teacher_headers)
        assert r.status_code == 409

    def test_students_cannot_access_bank(self, student_headers, db201_id):
        r = client.get("/api/v1/questions", headers=student_headers)
        assert r.status_code == 403
