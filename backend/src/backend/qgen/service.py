"""EduMind integration service for the recovered question-generation engine.

Orchestrates the recovered flows (qgen/generator.py) with EduMind's RAG
knowledge base (retrieval evidence), question bank persistence, refinement
history, review workflow, exam builder and similar-exam generation.

Boundaries (recovered code stays in qgen/{prompts,schemas,generator,
validators,difficulty}.py; this module is the EduMind adapter):
- evidence comes from `knowledge.retrieval.hybrid_retrieve` (course-scoped)
- concepts for the difficulty heuristic come from learning_objectives +
  skill_scores, document frequency from knowledge_chunks
- every state change is audit-logged and human review stays mandatory
  (generated questions are drafts until a teacher approves them; generated
  exam variants are drafts until a teacher publishes them).
"""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.knowledge.retrieval import hybrid_retrieve
from backend.models import Course, Exam, PastExam, SkillScore, User
from backend.models_knowledge import (
    KnowledgeChunk,
    LearningObjective,
)
from backend.models_qgen import ExamQuestion, Question, QuestionRefinement
from backend.qgen import difficulty as difficulty_mod
from backend.qgen import validators
from backend.qgen.generator import question_generator
from backend.qgen.schemas import (
    BLOOM_LEVELS,
    DIFFICULTIES,
    QUESTION_TYPES,
    GeneratedQuestion,
)

MAX_GENERATE_QUESTIONS = 20
MAX_SIMILAR_QUESTIONS = 10


# ---------------------------------------------------------------------------
# Course concept inventory (difficulty heuristic C/F factors)
# ---------------------------------------------------------------------------

def _course_concept_inventory(db: Session, course_id: uuid.UUID) -> dict:
    """Concepts + document frequency for the difficulty heuristic."""
    concepts = [
        row[0]
        for row in db.query(LearningObjective.label)
        .filter(LearningObjective.course_id == course_id)
        .all()
    ]
    concepts += [
        row[0]
        for row in db.query(SkillScore.concept)
        .filter(SkillScore.course_id == course_id)
        .distinct()
        .all()
    ]
    concepts = [c for c in dict.fromkeys(concepts) if c]
    chunks = (
        db.query(KnowledgeChunk)
        .filter(KnowledgeChunk.course_id == course_id)
        .all()
    )
    n_chunks = len(chunks)
    concept_df: dict[str, int] = {}
    if concepts and n_chunks:
        for concept in concepts:
            needle = concept.lower()
            concept_df[concept] = sum(
                1 for c in chunks if needle in c.content.lower()
            )
    return {"concepts": concepts, "concept_df": concept_df, "n_chunks": n_chunks}


def _estimate_difficulty(
    question: GeneratedQuestion,
    chunk_lookup: dict[str, str],
    inventory: dict,
) -> dict:
    doc_ids = [chunk_lookup.get("doc:" + cid, "") for cid in question.cited_chunk_ids or []]
    estimate = difficulty_mod.estimate_question_difficulty(
        question_text=question.question_text,
        explanation=question.explanation,
        cited_chunk_ids=question.cited_chunk_ids or [],
        cited_document_ids=[d for d in doc_ids if d],
        course_concepts=inventory.get("concepts") or None,
        concept_df=inventory.get("concept_df") or {},
        n_chunks=inventory.get("n_chunks", 0),
    )
    return estimate.as_dict()


# ---------------------------------------------------------------------------
# Generation from course documents (recovered document flow)
# ---------------------------------------------------------------------------

async def generate_questions(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    *,
    document_id: Optional[uuid.UUID] = None,
    topic: Optional[str] = None,
    num_questions: int = 5,
    question_types: Optional[list[str]] = None,
    difficulty: str = "mixed",
    bloom_level: Optional[str] = None,
) -> dict:
    if num_questions < 1 or num_questions > MAX_GENERATE_QUESTIONS:
        raise HTTPException(400, "INVALID_QUESTION_COUNT")
    if difficulty not in DIFFICULTIES:
        raise HTTPException(400, "INVALID_DIFFICULTY")
    if question_types is None:
        question_types = ["mcq", "open_ended"]
    for qt in question_types:
        if qt not in QUESTION_TYPES:
            raise HTTPException(400, "INVALID_QUESTION_TYPE")
    if bloom_level and bloom_level not in BLOOM_LEVELS:
        raise HTTPException(400, "INVALID_BLOOM_LEVEL")

    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(404, "COURSE_NOT_FOUND")

    # --- evidence: document-scoped chunks or course-wide hybrid retrieval ---
    query = topic or course.title
    if document_id:
        chunk_rows = (
            db.query(KnowledgeChunk)
            .filter(
                KnowledgeChunk.course_id == course_id,
                KnowledgeChunk.document_id == document_id,
            )
            .order_by(KnowledgeChunk.chunk_index)
            .limit(10)
            .all()
        )
        if not chunk_rows:
            raise HTTPException(404, "DOCUMENT_HAS_NO_CHUNKS")
        evidence = [
            {
                "chunk_id": str(c.id),
                "document_title": c.document.title if c.document else "",
                "page": c.page,
                "content": c.content,
            }
            for c in chunk_rows
        ]
    else:
        retrieved = hybrid_retrieve(db, course_id, query=query, top_k=8)
        if not retrieved:
            raise HTTPException(404, "NO_COURSE_EVIDENCE")
        evidence = [
            {
                "chunk_id": r.chunk_id,
                "document_title": r.document_title,
                "page": r.page,
                "content": r.content,
            }
            for r in retrieved
        ]

    chunk_text_lookup = {e["chunk_id"]: e["content"] for e in evidence}
    retrieved_chunk_ids = set(chunk_text_lookup)
    doc_of_chunk = {e["chunk_id"]: e["document_title"] for e in evidence}

    generated, meta = await question_generator.generate_from_evidence(
        evidence=evidence,
        num_questions=num_questions,
        question_types=question_types,
        difficulty=difficulty,
        topic_focus=topic,
        bloom_level=bloom_level,
    )
    if not generated.questions:
        raise HTTPException(503, "GENERATION_EMPTY")

    # --- validation gates (recovered opentest validators) ---
    prior_accepted = [
        row[0]
        for row in db.query(Question.question_text)
        .filter(
            Question.course_id == course_id,
            Question.status.in_(("draft", "approved")),
        )
        .limit(500)
        .all()
    ]
    session_texts = [q.question_text for q in generated.questions]
    inventory = _course_concept_inventory(db, course_id)

    questions_out = []
    for idx, gq in enumerate(generated.questions):
        report = validators.validate_question(
            gq,
            idx,
            chunk_text_lookup=chunk_text_lookup,
            retrieved_chunk_ids=retrieved_chunk_ids,
            session_stem_texts=session_texts,
            prior_accepted_texts=prior_accepted,
            requested_bloom_level=bloom_level,
        )
        # normalized cited ids (drop ids the model hallucinated)
        cited = [
            cid for cid in (gq.cited_chunk_ids or []) if cid in retrieved_chunk_ids
        ]
        difficulty_estimate = _estimate_difficulty(
            gq, {"doc:" + cid: doc_of_chunk.get(cid, "") for cid in cited}, inventory
        )
        # deterministic difficulty label overrides the model's self-report
        row = Question(
            course_id=course_id,
            question_text=gq.question_text,
            question_type=gq.question_type,
            difficulty=difficulty_estimate.get("label", gq.difficulty),
            bloom_level=gq.bloom_level,
            topic=gq.topic,
            explanation=gq.explanation,
            options=[o.model_dump() for o in gq.options] if gq.options else None,
            correct_answer=gq.correct_answer,
            source_type="document",
            source_document_id=document_id,
            source_context=gq.source_quote,
            cited_chunk_ids=cited or None,
            confidence_score=gq.confidence_score,
            validation_report=report.as_dict()["issues"],
            difficulty_estimate=difficulty_estimate,
            generation_meta={
                **meta,
                "generation_summary": generated.generation_summary,
                "requested_difficulty": difficulty,
                "model_difficulty": gq.difficulty,
            },
            status="draft",
            created_by=user.id,
        )
        db.add(row)
        db.flush()
        questions_out.append(_question_public(row))

    log_audit(
        db,
        user,
        "QUESTION_GENERATED",
        "questions",
        questions_out[0]["id"],
        {
            "course_id": str(course_id),
            "count": len(questions_out),
            "document_id": str(document_id) if document_id else None,
            "topic": topic,
            "difficulty": difficulty,
            "bloom_level": bloom_level,
            "provider": meta.get("provider"),
            "fallback": bool(meta.get("fallback")),
        },
    )
    db.commit()
    return {
        "course_id": str(course_id),
        "count": len(questions_out),
        "questions": questions_out,
        "provider": meta.get("provider"),
        "fallback": bool(meta.get("fallback")),
        "generation_summary": generated.generation_summary,
    }


# ---------------------------------------------------------------------------
# Question bank
# ---------------------------------------------------------------------------

def _question_public(q: Question) -> dict:
    return {
        "id": str(q.id),
        "course_id": str(q.course_id),
        "question_text": q.question_text,
        "question_type": q.question_type,
        "difficulty": q.difficulty,
        "bloom_level": q.bloom_level,
        "topic": q.topic,
        "explanation": q.explanation,
        "options": q.options,
        "correct_answer": q.correct_answer,
        "source_type": q.source_type,
        "source_document_id": str(q.source_document_id) if q.source_document_id else None,
        "source_question_id": str(q.source_question_id) if q.source_question_id else None,
        "source_context": q.source_context,
        "cited_chunk_ids": [str(c) for c in (q.cited_chunk_ids or [])],
        "confidence_score": q.confidence_score,
        "validation_report": q.validation_report or [],
        "difficulty_estimate": q.difficulty_estimate,
        "generation_meta": q.generation_meta,
        "status": q.status,
        "review_comment": q.review_comment,
        "reviewed_at": q.reviewed_at.isoformat() if q.reviewed_at else None,
        "created_at": q.created_at.isoformat() if q.created_at else None,
    }


def list_questions(
    db: Session,
    *,
    course_id: Optional[uuid.UUID] = None,
    question_type: Optional[str] = None,
    difficulty: Optional[str] = None,
    bloom_level: Optional[str] = None,
    status: Optional[str] = None,
    source_type: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    query = db.query(Question)
    if course_id:
        query = query.filter(Question.course_id == course_id)
    if question_type:
        query = query.filter(Question.question_type == question_type)
    if difficulty:
        query = query.filter(Question.difficulty == difficulty)
    if bloom_level:
        query = query.filter(Question.bloom_level == bloom_level)
    if status:
        query = query.filter(Question.status == status)
    if source_type:
        query = query.filter(Question.source_type == source_type)
    total = query.count()
    rows = (
        query.order_by(Question.created_at.desc())
        .limit(min(limit, 200))
        .offset(offset)
        .all()
    )
    return {"total": total, "items": [_question_public(r) for r in rows]}


def _get_question(db: Session, question_id: uuid.UUID) -> Question:
    row = db.query(Question).filter(Question.id == question_id).first()
    if not row:
        raise HTTPException(404, "QUESTION_NOT_FOUND")
    return row


def get_question(db: Session, question_id: uuid.UUID) -> dict:
    return _question_public(_get_question(db, question_id))


def update_question(
    db: Session, user: User, question_id: uuid.UUID, patch: dict
) -> dict:
    row = _get_question(db, question_id)
    allowed = {
        "question_text", "question_type", "difficulty", "bloom_level", "topic",
        "explanation", "options", "correct_answer",
    }
    for key, value in patch.items():
        if key not in allowed or value is None:
            continue
        setattr(row, key, value)
    # manual edits mark provenance and re-run the MCQ integrity gate
    row.source_type = "manual" if row.source_type == "document" else row.source_type
    if row.question_type == "mcq":
        report = _manual_mcq_report(row)
        row.validation_report = report
    row.updated_at = datetime.utcnow()
    db.flush()
    log_audit(
        db, user, "QUESTION_UPDATED", "questions", row.id,
        {"fields": sorted(patch.keys())},
    )
    db.commit()
    return _question_public(row)


def _manual_mcq_report(row: Question) -> list:
    """Re-run the MCQ integrity gate on a manually edited question."""
    from backend.qgen.schemas import GeneratedQuestion, MCQOptionSchema

    try:
        gq = GeneratedQuestion(
            question_text=row.question_text,
            question_type="mcq",
            difficulty=row.difficulty,
            topic=row.topic or "",
            explanation=row.explanation,
            options=[MCQOptionSchema(**o) for o in (row.options or [])],
            correct_answer=row.correct_answer,
            confidence_score=0.5,
        )
        issues = validators.validate_mcq_integrity(gq)
    except Exception:  # noqa: BLE001 — malformed manual edit
        return [
            {"severity": "error", "validator": "mcq_integrity",
             "message": "Options invalides après édition manuelle."}
        ]
    return [
        {"severity": i.severity, "validator": i.validator, "message": i.message}
        for i in issues
    ]


def archive_question(db: Session, user: User, question_id: uuid.UUID) -> dict:
    """Soft-archive a question — the platform is append-only (no DELETE)."""
    row = _get_question(db, question_id)
    attached = (
        db.query(ExamQuestion)
        .filter(ExamQuestion.question_id == question_id)
        .count()
    )
    if attached:
        raise HTTPException(409, "QUESTION_ATTACHED_TO_EXAM")
    row.status = "archived"
    row.updated_at = datetime.utcnow()
    db.flush()
    log_audit(db, user, "QUESTION_ARCHIVED", "questions", question_id,
              {"course_id": str(row.course_id)})
    db.commit()
    return {"archived": True, "id": str(question_id)}


def review_question(
    db: Session, user: User, question_id: uuid.UUID, decision: str, comment: Optional[str]
) -> dict:
    if decision not in ("approved", "rejected"):
        raise HTTPException(400, "INVALID_DECISION")
    if decision == "rejected" and not (comment or "").strip():
        raise HTTPException(400, "REJECTION_COMMENT_REQUIRED")
    row = _get_question(db, question_id)
    if any(
        i.get("severity") == "error" for i in (row.validation_report or [])
    ) and decision == "approved":
        raise HTTPException(409, "QUESTION_BLOCKED_BY_VALIDATION")
    row.status = decision
    row.review_comment = comment
    row.reviewed_by = user.id
    row.reviewed_at = datetime.utcnow()
    db.flush()
    log_audit(
        db, user, "QUESTION_REVIEWED", "questions", row.id,
        {"decision": decision, "comment": comment},
    )
    db.commit()
    return _question_public(row)


# ---------------------------------------------------------------------------
# Refinement (recovered Canvas flow)
# ---------------------------------------------------------------------------

async def refine_question(
    db: Session, user: User, question_id: uuid.UUID, instruction: str
) -> dict:
    row = _get_question(db, question_id)
    previous_state = _question_public(row)
    question_state = {
        "question_text": row.question_text,
        "question_type": row.question_type,
        "difficulty": row.difficulty,
        "options": row.options,
        "correct_answer": row.correct_answer,
        "explanation": row.explanation,
    }
    history = [
        {"role": "user", "content": f"Instruction précédente : {r.instruction}"}
        for r in row.refinements[-3:]
    ]
    refined, meta = await question_generator.refine_question(
        question_state, instruction, conversation_history=history
    )

    # persist refined state + history entry (upstream refinemententry shape)
    row.question_text = refined.question_text
    row.question_type = refined.question_type
    row.difficulty = refined.difficulty
    row.topic = refined.topic or row.topic
    row.explanation = refined.explanation
    row.options = (
        [o.model_dump() for o in refined.options] if refined.options else None
    )
    row.correct_answer = refined.correct_answer
    row.status = "draft"  # a refined question needs review again
    row.updated_at = datetime.utcnow()
    db.flush()

    entry = QuestionRefinement(
        question_id=row.id,
        instruction=instruction,
        changes_made=refined.changes_made,
        previous_state=previous_state,
        new_state=_question_public(row),
        created_by=user.id,
    )
    db.add(entry)
    log_audit(
        db, user, "QUESTION_REFINED", "questions", row.id,
        {"instruction": instruction, "provider": meta.get("provider"),
         "fallback": bool(meta.get("fallback"))},
    )
    db.commit()
    return {
        "question": _question_public(row),
        "changes_made": refined.changes_made,
        "confidence_score": refined.confidence_score,
        "provider": meta.get("provider"),
        "fallback": bool(meta.get("fallback")),
    }


def list_refinements(db: Session, question_id: uuid.UUID) -> dict:
    row = _get_question(db, question_id)
    return {
        "total": len(row.refinements),
        "items": [
            {
                "id": str(r.id),
                "instruction": r.instruction,
                "changes_made": r.changes_made,
                "created_at": r.created_at.isoformat(),
            }
            for r in row.refinements
        ],
    }


# ---------------------------------------------------------------------------
# Similarity (recovered two-step pipeline)
# ---------------------------------------------------------------------------

async def analyze_question(
    db: Session,
    question_id: Optional[uuid.UUID] = None,
    *,
    question_text: Optional[str] = None,
    options: Optional[list[dict]] = None,
) -> dict:
    if question_id:
        row = _get_question(db, question_id)
        question_text = row.question_text
        options = row.options
    if not question_text or len(question_text) < 10:
        raise HTTPException(400, "QUESTION_TEXT_TOO_SHORT")
    analysis, meta = await question_generator.analyze_question(
        question_text, options
    )
    return {
        "analysis": analysis.model_dump(),
        "provider": meta.get("provider"),
        "fallback": bool(meta.get("fallback")),
    }


async def generate_similar_questions(
    db: Session, user: User, question_id: uuid.UUID, num_questions: int = 3
) -> dict:
    if num_questions < 1 or num_questions > MAX_SIMILAR_QUESTIONS:
        raise HTTPException(400, "INVALID_SIMILAR_COUNT")
    row = _get_question(db, question_id)
    analysis, analysis_meta = await question_generator.analyze_question(
        row.question_text, row.options
    )
    generated, gen_meta = await question_generator.generate_similar(
        original_question=row.question_text,
        analysis=analysis,
        num_questions=num_questions,
        options=row.options,
    )

    inventory = _course_concept_inventory(db, row.course_id)
    out = []
    for idx, gq in enumerate(generated.questions):
        report = validators.validate_question(
            gq,
            idx,
            chunk_text_lookup={},
            retrieved_chunk_ids=set(),
            session_stem_texts=[q.question_text for q in generated.questions],
            prior_accepted_texts=[row.question_text],
        )
        # similar questions must not be near-duplicates of the ORIGINAL
        similarity = validators.compute_edit_distance(
            gq.question_text.strip().lower(), row.question_text.strip().lower()
        )
        if similarity >= validators.DUPLICATE_THRESHOLD:
            report.issues.append(
                validators.ValidationIssue(
                    severity="error",
                    validator="duplicate_detection",
                    message=(
                        "Variant is too close to the original question "
                        f"(similarity {similarity:.2f})."
                    ),
                )
            )
        estimate = difficulty_mod.estimate_question_difficulty(
            question_text=gq.question_text,
            explanation=gq.explanation,
            cited_chunk_ids=None,
            course_concepts=inventory.get("concepts") or None,
            concept_df=inventory.get("concept_df") or {},
            n_chunks=inventory.get("n_chunks", 0),
        ).as_dict()
        new_row = Question(
            course_id=row.course_id,
            question_text=gq.question_text,
            question_type=gq.question_type,
            difficulty=estimate.get("label", gq.difficulty),
            bloom_level=gq.bloom_level or row.bloom_level,
            topic=gq.topic or row.topic,
            explanation=gq.explanation,
            options=[o.model_dump() for o in gq.options] if gq.options else None,
            correct_answer=gq.correct_answer,
            source_type="similarity",
            source_question_id=row.id,
            source_context=row.source_context,
            confidence_score=gq.confidence_score,
            validation_report=report.as_dict()["issues"],
            difficulty_estimate=estimate,
            generation_meta={
                **gen_meta,
                "analysis": analysis.model_dump(),
                "similarity_to_original": round(similarity, 4),
            },
            status="draft",
            created_by=user.id,
        )
        db.add(new_row)
        db.flush()
        out.append(_question_public(new_row))

    log_audit(
        db, user, "QUESTION_SIMILAR_GENERATED", "questions", row.id,
        {
            "course_id": str(row.course_id),
            "count": len(out),
            "provider": gen_meta.get("provider"),
            "fallback": bool(gen_meta.get("fallback")),
        },
    )
    db.commit()
    return {
        "source_question_id": str(row.id),
        "analysis": analysis.model_dump(),
        "questions": out,
        "provider": gen_meta.get("provider"),
        "fallback": bool(gen_meta.get("fallback")),
        "analysis_fallback": bool(analysis_meta.get("fallback")),
    }


# ---------------------------------------------------------------------------
# Exam builder
# ---------------------------------------------------------------------------

def _get_exam(db: Session, exam_id: uuid.UUID) -> Exam:
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(404, "EXAM_NOT_FOUND")
    return exam


def _exam_questions(db: Session, exam_id: uuid.UUID):
    return (
        db.query(ExamQuestion)
        .filter(ExamQuestion.exam_id == exam_id)
        .order_by(ExamQuestion.position, ExamQuestion.created_at)
        .all()
    )


def list_exam_questions(db: Session, exam_id: uuid.UUID) -> dict:
    exam = _get_exam(db, exam_id)
    links = _exam_questions(db, exam_id)
    return {
        "exam_id": str(exam_id),
        "exam_title": exam.title,
        "exam_status": exam.status,
        "total_points": sum(l.points for l in links),
        "items": [
            {
                "position": l.position,
                "points": l.points,
                "question": _question_public(l.question),
            }
            for l in links
        ],
    }


def attach_exam_question(
    db: Session,
    user: User,
    exam_id: uuid.UUID,
    question_id: uuid.UUID,
    position: Optional[int] = None,
    points: int = 1,
) -> dict:
    exam = _get_exam(db, exam_id)
    if exam.status != "draft":
        raise HTTPException(409, "EXAM_NOT_DRAFT")
    if points < 1 or points > 100:
        raise HTTPException(400, "INVALID_POINTS")
    question = _get_question(db, question_id)
    if question.course_id != exam.course_id:
        raise HTTPException(409, "QUESTION_COURSE_MISMATCH")
    if question.status != "approved":
        raise HTTPException(409, "QUESTION_NOT_APPROVED")
    exists = (
        db.query(ExamQuestion)
        .filter(
            ExamQuestion.exam_id == exam_id,
            ExamQuestion.question_id == question_id,
        )
        .first()
    )
    if exists:
        raise HTTPException(409, "QUESTION_ALREADY_ATTACHED")
    if position is None:
        position = (
            db.query(ExamQuestion)
            .filter(ExamQuestion.exam_id == exam_id)
            .count()
        )
    link = ExamQuestion(
        exam_id=exam_id, question_id=question_id, position=position, points=points
    )
    db.add(link)
    db.flush()
    log_audit(
        db, user, "EXAM_QUESTION_ATTACHED", "exams", exam_id,
        {"question_id": str(question_id), "position": position, "points": points},
    )
    db.commit()
    return list_exam_questions(db, exam_id)


def detach_exam_question(
    db: Session, user: User, exam_id: uuid.UUID, question_id: uuid.UUID
) -> dict:
    exam = _get_exam(db, exam_id)
    if exam.status != "draft":
        raise HTTPException(409, "EXAM_NOT_DRAFT")
    link = (
        db.query(ExamQuestion)
        .filter(
            ExamQuestion.exam_id == exam_id,
            ExamQuestion.question_id == question_id,
        )
        .first()
    )
    if not link:
        raise HTTPException(404, "QUESTION_NOT_ATTACHED")
    db.delete(link)
    log_audit(
        db, user, "EXAM_QUESTION_DETACHED", "exams", exam_id,
        {"question_id": str(question_id)},
    )
    db.commit()
    return list_exam_questions(db, exam_id)


def exam_answer_key(db: Session, exam_id: uuid.UUID) -> dict:
    exam = _get_exam(db, exam_id)
    links = _exam_questions(db, exam_id)
    return {
        "exam_id": str(exam_id),
        "exam_title": exam.title,
        "total_points": sum(l.points for l in links),
        "keys": [
            {
                "position": l.position,
                "points": l.points,
                "question_text": l.question.question_text,
                "question_type": l.question.question_type,
                "correct_answer": l.question.correct_answer,
                "explanation": l.question.explanation,
            }
            for l in links
        ],
    }


def publish_exam(db: Session, user: User, exam_id: uuid.UUID) -> dict:
    exam = _get_exam(db, exam_id)
    if exam.status != "draft":
        raise HTTPException(409, "EXAM_NOT_DRAFT")
    count = (
        db.query(ExamQuestion).filter(ExamQuestion.exam_id == exam_id).count()
    )
    if count == 0:
        raise HTTPException(409, "EXAM_HAS_NO_QUESTIONS")
    exam.status = "published"
    db.flush()
    log_audit(db, user, "EXAM_PUBLISHED", "exams", exam_id, {"questions": count})
    db.commit()
    return {"exam_id": str(exam_id), "status": "published", "questions": count}


# ---------------------------------------------------------------------------
# Similar-examination generation
# ---------------------------------------------------------------------------

def _past_exam_questions(db: Session, course_id: uuid.UUID) -> list[dict]:
    """Course past-exam questions mapped onto the bank question shape."""
    past = (
        db.query(PastExam)
        .filter(PastExam.course_id == course_id)
        .order_by(PastExam.year.desc())
        .first()
    )
    if not past or not past.questions_json:
        return []
    raw = past.questions_json
    if isinstance(raw, str):
        import json

        raw = json.loads(raw)
    out = []
    for q in raw:
        qtype = "mcq" if q.get("type") == "qcm" else "open_ended"
        options = None
        correct = str(q.get("answer", ""))
        if qtype == "mcq" and isinstance(q.get("options"), list):
            labels = ["A", "B", "C", "D", "E", "F"][: len(q["options"])]
            options = []
            for label, text in zip(labels, q["options"]):
                options.append(
                    {
                        "label": label,
                        "text": str(text),
                        "is_correct": str(text).strip().lower()
                        == str(q.get("answer", "")).strip().lower(),
                    }
                )
            correct = next(
                (o["label"] for o in options if o["is_correct"]), "A"
            )
        out.append(
            {
                "question_text": str(q.get("question", "")),
                "question_type": qtype,
                "difficulty": "medium",
                "bloom_level": None,
                "topic": past.title,
                "explanation": (
                    f"Question d'archive « {past.title} » ({past.year}) — "
                    "réponse de référence conservée."
                ),
                "options": options,
                "correct_answer": correct,
            }
        )
    return out


async def generate_similar_exam(
    db: Session, user: User, exam_id: uuid.UUID, *, variants_per_question: int = 1
) -> dict:
    """Analyze an exam and generate a variant exam with new questions.

    Uses the recovered two-step similarity pipeline per question (analyze →
    generate-similar), validates that variants are not near-duplicates of the
    originals (similarity < 0.80), and stores the new exam as a draft with
    `variant_of_exam_id` pointing at the source exam.
    """
    if variants_per_question < 1 or variants_per_question > 3:
        raise HTTPException(400, "INVALID_VARIANTS_PER_QUESTION")
    exam = _get_exam(db, exam_id)

    # --- source questions: attached bank questions, else course past exam ---
    links = _exam_questions(db, exam_id)
    source_rows = [l.question for l in links]
    source_origin = "exam_questions"
    if not source_rows:
        source_rows = []
        for data in _past_exam_questions(db, exam.course_id):
            source_rows.append(data)  # plain dict from past-exam archive
        source_origin = "past_exam"
    if not source_rows:
        raise HTTPException(409, "EXAM_HAS_NO_SOURCE_QUESTIONS")

    # --- analyze the source structure (mission: subjects, topics, types,
    #     structure and difficulty of the existing examination) ---
    type_dist = Counter()
    difficulty_dist = Counter()
    topics: list[str] = []
    analyses = []
    for row in source_rows:
        q_text = row["question_text"] if isinstance(row, dict) else row.question_text
        q_opts = row.get("options") if isinstance(row, dict) else row.options
        q_diff = row.get("difficulty") if isinstance(row, dict) else row.difficulty
        q_type = row.get("question_type") if isinstance(row, dict) else row.question_type
        q_topic = row.get("topic") if isinstance(row, dict) else row.topic
        type_dist[q_type] += 1
        difficulty_dist[q_diff] += 1
        if q_topic and q_topic not in topics:
            topics.append(q_topic)
        analysis, analysis_meta = await question_generator.analyze_question(
            q_text, q_opts
        )
        analyses.append((analysis, analysis_meta))

    structure_profile = {
        "source_origin": source_origin,
        "question_count": len(source_rows),
        "type_distribution": dict(type_dist),
        "difficulty_distribution": dict(difficulty_dist),
        "topics": topics,
        "total_points": sum(l.points for l in links) if links else len(source_rows),
    }

    # --- generate one variant per source question ---
    inventory = _course_concept_inventory(db, exam.course_id)
    new_questions = []
    mappings = []
    providers = []
    for i, (row, (analysis, analysis_meta)) in enumerate(zip(source_rows, analyses)):
        if isinstance(row, dict):
            q_text, q_opts = row["question_text"], row.get("options")
            source_question_id = None
            original_pos, original_points = i, 1
        else:
            q_text, q_opts = row.question_text, row.options
            source_question_id = row.id
            link = next(
                (l for l in links if l.question_id == row.id), None
            )
            original_pos = link.position if link else i
            original_points = link.points if link else 1

        generated, gen_meta = await question_generator.generate_similar(
            original_question=q_text,
            analysis=analysis,
            num_questions=variants_per_question,
            options=q_opts,
        )
        providers.append(gen_meta.get("provider"))
        for gq in generated.questions:
            report = validators.validate_question(
                gq,
                0,
                chunk_text_lookup={},
                retrieved_chunk_ids=set(),
                session_stem_texts=[q["question_text"] for q in new_questions],
                prior_accepted_texts=[q_text],
            )
            similarity = validators.compute_edit_distance(
                gq.question_text.strip().lower(), q_text.strip().lower()
            )
            if similarity >= validators.DUPLICATE_THRESHOLD:
                report.issues.append(
                    validators.ValidationIssue(
                        severity="error",
                        validator="duplicate_detection",
                        message=(
                            "Variant too close to the original "
                            f"(similarity {similarity:.2f})."
                        ),
                    )
                )
            estimate = difficulty_mod.estimate_question_difficulty(
                question_text=gq.question_text,
                explanation=gq.explanation,
                cited_chunk_ids=None,
                course_concepts=inventory.get("concepts") or None,
                concept_df=inventory.get("concept_df") or {},
                n_chunks=inventory.get("n_chunks", 0),
            ).as_dict()
            new_row = Question(
                course_id=exam.course_id,
                question_text=gq.question_text,
                question_type=gq.question_type,
                difficulty=estimate.get("label", gq.difficulty),
                bloom_level=gq.bloom_level,
                topic=gq.topic or analysis.topic,
                explanation=gq.explanation,
                options=[o.model_dump() for o in gq.options] if gq.options else None,
                correct_answer=gq.correct_answer,
                source_type="similarity",
                source_question_id=source_question_id,
                confidence_score=gq.confidence_score,
                validation_report=report.as_dict()["issues"],
                difficulty_estimate=estimate,
                generation_meta={
                    **gen_meta,
                    "similarity_to_original": round(similarity, 4),
                    "source_origin": source_origin,
                },
                status="draft",
                created_by=user.id,
            )
            db.add(new_row)
            db.flush()
            new_questions.append(
                {
                    "row": new_row,
                    "position": original_pos,
                    "points": original_points,
                    "similarity": similarity,
                }
            )
            mappings.append(
                {
                    "source_question_text": q_text,
                    "variant_question_id": str(new_row.id),
                    "variant_question_text": gq.question_text,
                    "similarity": round(similarity, 4),
                    "analysis": analysis.model_dump(),
                    "validation": report.as_dict(),
                }
            )

    # --- create the variant exam as a DRAFT for teacher review ---
    variant = Exam(
        course_id=exam.course_id,
        title=f"{exam.title} — Variante générée",
        starts_at=exam.starts_at + timedelta(days=7),
        duration_min=exam.duration_min,
        status="draft",
        created_by=user.id,
        variant_of_exam_id=exam.id,
        generation_meta={
            **structure_profile,
            "variant_of_exam_id": str(exam.id),
            "providers": list(dict.fromkeys(p for p in providers if p)),
        },
    )
    # honest fallback flag: True only when every generation step fell back
    variant.generation_meta["fallback"] = bool(providers) and all(
        p == "offline" for p in providers
    )
    db.add(variant)
    db.flush()
    for item in new_questions:
        db.add(
            ExamQuestion(
                exam_id=variant.id,
                question_id=item["row"].id,
                position=item["position"],
                points=item["points"],
            )
        )
    db.flush()
    log_audit(
        db, user, "EXAM_VARIANT_CREATED", "exams", variant.id,
        {
            "variant_of_exam_id": str(exam.id),
            "question_count": len(new_questions),
            "source_origin": source_origin,
            "providers": list(dict.fromkeys(p for p in providers if p)),
        },
    )
    db.commit()
    return {
        "original_exam_id": str(exam.id),
        "variant_exam_id": str(variant.id),
        "structure_profile": structure_profile,
        "mappings": mappings,
        "variant_questions": [_question_public(item["row"]) for item in new_questions],
        "answer_key": exam_answer_key(db, variant.id),
        "review_required": True,
    }
