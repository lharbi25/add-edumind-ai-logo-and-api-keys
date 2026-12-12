"""Deterministic learning services: summaries, mock exams, grading, progress.

The learning loop is deliberately deterministic in this layer:
  * summaries are grounded in the course's seeded documents (sources);
  * mock exams are assembled from the course's past-exam question bank, with
    generated MCQs derived from the seeded document chunks when the bank is
    too small;
  * grading is exact (MCQ by answer key, open answers by keyword coverage);
  * progress and recommendations are computed from `skill_scores`.

The `LearningAgent` (LLM narrative) wraps these facts: models may reformulate
narrative fields but never invent facts (spec §2.3 — models propose, code decides).
"""
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from backend.models import (
    Course,
    Document,
    MockAttempt,
    MockExam,
    PastExam,
    SkillScore,
    User,
)


class LearningError(Exception):
    """Base class for learning domain errors."""

    code = "LEARNING_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class CourseNotFound(LearningError):
    code = "COURSE_NOT_FOUND"
    status_code = 404


class MockExamNotFound(LearningError):
    code = "MOCK_EXAM_NOT_FOUND"
    status_code = 404


class MockExamNotForCourse(LearningError):
    code = "MOCK_EXAM_COURSE_MISMATCH"
    status_code = 400


class AttemptNotFound(LearningError):
    code = "ATTEMPT_NOT_FOUND"
    status_code = 404


class EmptyAnswers(LearningError):
    code = "EMPTY_ANSWERS"
    status_code = 400


# ---------------------------------------------------------------------------
# 1. Course summary (grounded, deterministic)
# ---------------------------------------------------------------------------

def build_course_summary(db: Session, course_code: str) -> Dict[str, Any]:
    """Build a structured summary from the course's real documents and chunks.

    The output follows the spec §6.5 summary payload:
    key_concepts, qa, flashcards, sources, plus generation metadata.
    """
    course = db.query(Course).filter(Course.code == course_code).first()
    if course is None or course.archived_at is not None:
        raise CourseNotFound(
            f"Course '{course_code}' not found", {"course_code": course_code}
        )

    documents = (
        db.query(Document)
        .filter(
            Document.course_id == course.id,
            Document.status == "active",
            Document.archived_at.is_(None),
        )
        .order_by(Document.created_at)
        .all()
    )

    # Ground the key concepts in actual document titles + first chunk content.
    key_concepts: List[str] = []
    for doc in documents:
        excerpt = (doc.content or "").strip()
        if not excerpt:
            excerpt = doc.title
        key_concepts.append(f"{doc.title} — {excerpt}")

    if not key_concepts:
        key_concepts = [f"{course.title} — {course.description or 'Cours sans document indexé'}"]

    qa = [
        {
            "question": f"Quel est l'objet du cours {course.code} ?",
            "answer": course.description or course.title,
        },
        {
            "question": "Quels supports de cours sont mobilisés ?",
            "answer": ", ".join(d.title for d in documents) if documents else "Aucun document indexé.",
        },
    ]
    flashcards = [
        {"front": d.title, "back": (d.content or d.title).strip()} for d in documents
    ]
    if not flashcards:
        flashcards = [{"front": course.title, "back": course.description or course.title}]

    return {
        "course_id": str(course.id),
        "course_code": course.code,
        "course_title": course.title,
        "key_concepts": key_concepts[:6],
        "qa": qa,
        "flashcards": flashcards[:8],
        "sources": [d.title for d in documents],
        "generation": {
            "provider": "deterministic",
            "grounded_in_documents": len(documents),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def list_courses_for_student(db: Session, user: User) -> List[Dict[str, Any]]:
    """List courses with document counts for the student course picker."""
    courses = (
        db.query(Course)
        .filter(Course.archived_at.is_(None))
        .order_by(Course.code)
        .all()
    )
    result = []
    for course in courses:
        doc_count = (
            db.query(Document)
            .filter(
                Document.course_id == course.id,
                Document.status == "active",
                Document.archived_at.is_(None),
            )
            .count()
        )
        result.append(
            {
                "id": str(course.id),
                "code": course.code,
                "title": course.title,
                "description": course.description,
                "documents": doc_count,
            }
        )
    return result


# ---------------------------------------------------------------------------
# 2. Mock exam generation (blueprint-driven, grounded in past exams)
# ---------------------------------------------------------------------------

MCQ_POOL = [
    {
        "question": "Quelle clause SQL filtre les lignes avant agrégation ?",
        "options": ["WHERE", "HAVING", "GROUP BY", "ORDER BY"],
        "answer": 0,
        "concept": "SQL",
    },
    {
        "question": "Quelle jointure conserve toutes les lignes de la table de gauche ?",
        "options": ["INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "CROSS JOIN"],
        "answer": 1,
        "concept": "SQL",
    },
    {
        "question": "Quelle forme normale élimine les dépendances transitives ?",
        "options": ["1NF", "2NF", "3NF", "BCNF"],
        "answer": 2,
        "concept": "Normalisation",
    },
    {
        "question": "Quel niveau d'isolation évite les lectures fantômes ?",
        "options": [
            "READ UNCOMMITTED",
            "READ COMMITTED",
            "REPEATABLE READ",
            "SERIALIZABLE",
        ],
        "answer": 3,
        "concept": "Transactions",
    },
    {
        "question": "Quel index accélère les recherches par égalité sur une colonne ?",
        "options": ["B-tree", "Hash", "GiST", "GIN"],
        "answer": 0,
        "concept": "Index",
    },
    {
        "question": "Que garantit une clé étrangère ?",
        "options": [
            "L'unicité des lignes",
            "L'intégrité référentielle",
            "La confidentialité",
            "La disponibilité",
        ],
        "answer": 1,
        "concept": "Modélisation",
    },
]

OPEN_POOL = [
    {
        "question": "Définissez une clé étrangère et son rôle.",
        "keywords": ["référence", "intégrité", "relation"],
        "concept": "Modélisation",
    },
    {
        "question": "Expliquez la différence entre DELETE et TRUNCATE.",
        "keywords": ["log", "rollback", "where"],
        "concept": "SQL",
    },
    {
        "question": "Citez deux avantages de la normalisation.",
        "keywords": ["redondance", "anomalies", "cohérence"],
        "concept": "Normalisation",
    },
    {
        "question": "Expliquez ce qu'est un index et quand le créer.",
        "keywords": ["recherche", "performance", "égalité"],
        "concept": "Index",
    },
    {
        "question": "Décrivez le rôle d'une transaction ACID.",
        "keywords": ["atomique", "cohérence", "isolation", "durabilité"],
        "concept": "Transactions",
    },
]


def generate_mock_exam(
    db: Session,
    course_code: str,
    question_count: int = 10,
    created_by: Optional[uuid.UUID] = None,
) -> MockExam:
    """Generate a mock exam for a course following the blueprint rules.

    Grounding: questions are taken first from the course's past-exam bank
    (`past_exams.questions_json`); the remainder is drawn from the deterministic
    MCQ/open pools. MCQ/open split: 60/40 rounded, matching the seeded demo
    blueprint (5 MCQ + 3 open out of 8).
    """
    course = db.query(Course).filter(Course.code == course_code).first()
    if course is None or course.archived_at is not None:
        raise CourseNotFound(
            f"Course '{course_code}' not found", {"course_code": course_code}
        )

    question_count = max(1, min(int(question_count), 20))
    mcq_target = max(1, round(question_count * 0.6))

    bank = (
        db.query(PastExam)
        .filter(PastExam.course_id == course.id, PastExam.archived_at.is_(None))
        .all()
    )
    bank_questions: List[Dict[str, Any]] = []
    for past in bank:
        for q in past.questions_json or []:
            if isinstance(q, dict) and q.get("question"):
                normalized = dict(q)
                normalized.setdefault("type", "qcm")
                if normalized.get("options"):
                    normalized["type"] = "mcq"
                bank_questions.append(normalized)

    questions: List[Dict[str, Any]] = []
    used = 0

    # 1) MCQ from the past-exam bank
    for q in bank_questions:
        if len(questions) >= mcq_target:
            break
        if q["type"] != "mcq" or not q.get("options"):
            continue
        answer_index = None
        raw_answer = q.get("answer")
        if isinstance(raw_answer, int) and 0 <= raw_answer < len(q["options"]):
            answer_index = raw_answer
        elif isinstance(raw_answer, str) and raw_answer in q["options"]:
            answer_index = q["options"].index(raw_answer)
        if answer_index is None:
            continue
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "type": "mcq",
                "text": q["question"],
                "options": q["options"],
                "correct": answer_index,
                "weight": 1,
                "source": "past_exam",
                "concept": q.get("concept", course.code),
            }
        )
        used += 1

    # 2) MCQ from the deterministic pool
    pool_index = 0
    while len(questions) < mcq_target:
        q = MCQ_POOL[pool_index % len(MCQ_POOL)]
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "type": "mcq",
                "text": q["question"],
                "options": q["options"],
                "correct": q["answer"],
                "weight": 1,
                "source": "deterministic_pool",
                "concept": q["concept"],
            }
        )
        pool_index += 1

    # 3) Open questions from the bank, then the pool
    open_used = 0
    for q in bank_questions:
        if len(questions) >= question_count:
            break
        if q["type"] != "open":
            continue
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "type": "open",
                "text": q["question"],
                "keywords": q.get("keywords", []),
                "weight": 2,
                "source": "past_exam",
                "concept": q.get("concept", course.code),
            }
        )
        open_used += 1

    open_pool_index = 0
    while len(questions) < question_count:
        q = OPEN_POOL[open_pool_index % len(OPEN_POOL)]
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "type": "open",
                "text": q["question"],
                "keywords": q["keywords"],
                "weight": 2,
                "source": "deterministic_pool",
                "concept": q["concept"],
            }
        )
        open_pool_index += 1

    blueprint = {
        "mcq": sum(1 for q in questions if q["type"] == "mcq"),
        "open": sum(1 for q in questions if q["type"] == "open"),
        "total": len(questions),
        "from_past_exams": sum(1 for q in questions if q.get("source") == "past_exam"),
    }

    mock = MockExam(
        course_id=course.id,
        title=f"Épreuve blanche — {course.title}",
        blueprint=blueprint,
        questions_json=questions,
        created_by=created_by,
    )
    db.add(mock)
    db.flush()
    return mock


# ---------------------------------------------------------------------------
# 3. Deterministic grading with per-question justification
# ---------------------------------------------------------------------------

def grade_answers(
    db: Session,
    mock_exam_id: uuid.UUID,
    user: User,
    answers: Dict[str, Any],
) -> MockAttempt:
    """Grade submitted answers deterministically and persist the attempt.

    MCQ: exact match on the answer key. Open: keyword-coverage score on the
    seeded keyword list, with a readable justification.
    The score is a weighted sum; max is the total of weights.
    """
    mock = db.get(MockExam, mock_exam_id)
    if mock is None or mock.archived_at is not None:
        raise MockExamNotFound(
            f"Mock exam '{mock_exam_id}' not found",
            {"mock_exam_id": str(mock_exam_id)},
        )
    if not answers or not isinstance(answers, dict):
        raise EmptyAnswers(
            "Answers must be a non-empty mapping of question ids to answers",
            {"received": answers},
        )

    questions = mock.questions_json or []
    feedback: List[Dict[str, Any]] = []
    score = 0.0
    max_score = 0.0
    concept_totals: Dict[str, float] = {0.0: 0.0}  # concept -> (earned, max)
    concept_earned: Dict[str, float] = {}
    concept_max: Dict[str, float] = {}

    for q in questions:
        qid = str(q.get("id"))
        weight = float(q.get("weight") or 1)
        max_score += weight
        concept = str(q.get("concept") or mock.course_id)
        concept_max[concept] = concept_max.get(concept, 0.0) + weight
        submitted = answers.get(qid)
        correct: bool
        earned: float
        justification: str

        if submitted is None:
            correct = False
            earned = 0.0
            justification = "Aucune réponse fournie pour cette question."
        elif q.get("type") == "mcq":
            correct = submitted == q.get("correct")
            earned = weight if correct else 0.0
            justification = (
                "Réponse exacte — correspond à la clé de correction."
                if correct
                else (
                    f"Réponse inexacte : la clé de correction attend "
                    f"« {q['options'][q['correct']]} »."
                    if isinstance(submitted, int) and 0 <= submitted < len(q["options"])
                    else "Réponse non exploitable pour un QCM."
                )
            )
        else:  # open question: keyword coverage
            text_answer = str(submitted or "").strip()
            lowered = text_answer.lower()
            keywords = q.get("keywords") or []
            hits = [k for k in keywords if k.lower() in lowered]
            coverage = (len(hits) / len(keywords)) if keywords else 0.0
            earned = round(weight * coverage, 2)
            correct = coverage >= 0.6
            justification = (
                f"Réponse couvrant {len(hits)}/{len(keywords)} notions attendues"
                f" ({', '.join(hits) if hits else 'aucune'})."
                if keywords
                else "Question ouverte évaluée par la présence d'un contenu."
            )

        score += earned
        concept_earned[concept] = concept_earned.get(concept, 0.0) + earned
        feedback.append(
            {
                "question_id": qid,
                "type": q.get("type"),
                "text": q.get("text"),
                "submitted": submitted,
                "correct": correct,
                "earned": earned,
                "max": weight,
                "justification": justification,
            }
        )

    score = round(score, 2)
    max_score = round(max_score, 2)

    # Weak concepts: below 60% mastery, sorted by deficit.
    weaknesses = [
        concept
        for concept in concept_max
        if concept_earned.get(concept, 0.0) / concept_max[concept] < 0.6
    ]
    weaknesses.sort(key=lambda c: concept_earned.get(c, 0.0) - concept_max[c])

    recommendation = _recommendation(weaknesses, score, max_score, mock)

    attempt = MockAttempt(
        mock_exam_id=mock.id,
        user_id=user.id,
        answers_json=answers,
        score=int(round(score)) if score == int(score) else score,
        max_score=int(max_score),
        feedback_json=feedback,
        weaknesses=weaknesses,
        recommendation=recommendation,
    )
    db.add(attempt)
    db.flush()

    # Update skill scores for the student (progress analysis input).
    for concept in concept_max:
        mastery = round(
            concept_earned.get(concept, 0.0) / concept_max[concept] * 100, 1
        )
        existing = (
            db.query(SkillScore)
            .filter(
                SkillScore.user_id == user.id,
                SkillScore.course_id == mock.course_id,
                SkillScore.concept == concept,
            )
            .first()
        )
        if existing is not None:
            # Running average, most recent attempt weighted like the previous ones.
            existing.score = round(
                (float(existing.score or 0.0) + mastery) / 2.0, 1
            )
            existing.updated_at = datetime.now(timezone.utc)
        else:
            db.add(
                SkillScore(
                    user_id=user.id,
                    course_id=mock.course_id,
                    concept=concept,
                    score=mastery,
                    recommendation=None,
                )
            )
    db.flush()

    return attempt


def _recommendation(
    weaknesses: Sequence[str], score: float, max_score: float, mock: MockExam
) -> str:
    ratio = score / max_score if max_score else 0.0
    if not weaknesses:
        return (
            "Aucune faiblesse détectée sur cette épreuve : maintenez le rythme de "
            "révision et entraînez-vous sur les examens passés suivants."
        )
    concepts = ", ".join(weaknesses[:3])
    if ratio < 0.5:
        return (
            f"Priorité de révision : {concepts}. Reprenez les documents de cours "
            "correspondants, puis refaites une épreuve blanche ciblée (5 questions) "
            "pour valider la progression."
        )
    return (
        f"Consolidez {concepts} : relisez les sections concernées et listez les "
        "erreurs types rencontrées avant la prochaine épreuve."
    )


# ---------------------------------------------------------------------------
# 4. Progress analysis and recommendations
# ---------------------------------------------------------------------------

def build_progress(db: Session, user: User, course_code: Optional[str] = None) -> Dict[str, Any]:
    """Analyse the student's progress from skill_scores + attempts.

    Returns overall mastery, per-concept scores, weaknesses, and an
    actionable recommendation (spec §6.5 progress payload).
    """
    query = db.query(SkillScore).filter(SkillScore.user_id == user.id)
    if course_code:
        course = db.query(Course).filter(Course.code == course_code).first()
        if course is None:
            raise CourseNotFound(
                f"Course '{course_code}' not found", {"course_code": course_code}
            )
        query = query.filter(SkillScore.course_id == course.id)

    scores = query.all()
    attempts = (
        db.query(MockAttempt)
        .filter(MockAttempt.user_id == user.id)
        .order_by(MockAttempt.created_at.desc())
        .limit(10)
        .all()
    )

    concept_rows = []
    for s in scores:
        course = db.get(Course, s.course_id)
        concept_rows.append(
            {
                "course_code": course.code if course else None,
                "concept": s.concept,
                "score": float(s.score or 0.0),
                "updated_at": s.updated_at.isoformat(),
            }
        )

    overall = (
        round(sum(float(s.score or 0.0) for s in scores) / len(scores), 1)
        if scores
        else 0.0
    )
    weaknesses = [
        r["concept"] for r in sorted(concept_rows, key=lambda r: r["score"])[:5]
        if r["score"] < 60.0
    ]

    if not concept_rows:
        recommendation = (
            "Aucune donnée de progression : commencez par un résumé de cours, puis "
            "passez une première épreuve blanche pour construire votre profil."
        )
    elif not weaknesses:
        recommendation = (
            "Profil solide : aucune notion en dessous de 60 % de maîtrise. "
            "Enchaînez sur les examens passés du cours pour vous préparer à l'épreuve."
        )
    else:
        recommendation = (
            f"Révisez en priorité : {', '.join(weaknesses[:3])}. Reprenez les documents "
            "de cours correspondants, puis validez avec une épreuve blanche ciblée."
        )

    attempt_rows = [
        {
            "attempt_id": str(a.id),
            "score": a.score,
            "max_score": a.max_score,
            "weaknesses": list(a.weaknesses or []),
            "created_at": a.created_at.isoformat(),
        }
        for a in attempts
    ]

    return {
        "user_id": str(user.id),
        "overall_mastery": overall,
        "concepts": concept_rows,
        "weaknesses": weaknesses,
        "recommendation": recommendation,
        "attempts": attempt_rows,
    }
