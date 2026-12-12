"""Question Bank API (M4): document-based generation, similarity, refinement,
review workflow — powered by the recovered question-generation engine
(socratic_ai_backend flows + opentest validation gates).
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth import get_current_user, require_teacher
from backend.db import get_db
from backend.models import User
from backend.qgen import service as qgen_service

router = APIRouter(prefix="/questions", tags=["Questions"])


class QuestionGenerateRequest(BaseModel):
    course_id: uuid.UUID
    document_id: Optional[uuid.UUID] = None
    topic: Optional[str] = None
    num_questions: int = Field(default=5, ge=1, le=20)
    question_types: Optional[list[str]] = None  # subset of ["mcq","open_ended"]
    difficulty: str = "mixed"  # easy|medium|hard|mixed
    bloom_level: Optional[str] = None  # remember|understand|apply|analyze|evaluate|create


class QuestionUpdateRequest(BaseModel):
    question_text: Optional[str] = None
    question_type: Optional[str] = None
    difficulty: Optional[str] = None
    bloom_level: Optional[str] = None
    topic: Optional[str] = None
    explanation: Optional[str] = None
    options: Optional[list[dict]] = None
    correct_answer: Optional[str] = None


class QuestionReviewRequest(BaseModel):
    decision: str  # approved|rejected
    comment: Optional[str] = None


class QuestionRefineRequest(BaseModel):
    instruction: str = Field(min_length=5, max_length=1000)


class QuestionAnalyzeRequest(BaseModel):
    question_id: Optional[uuid.UUID] = None
    question_text: Optional[str] = None
    options: Optional[list[dict]] = None


class SimilarGenerateRequest(BaseModel):
    num_questions: int = Field(default=3, ge=1, le=10)


@router.post("/generate", status_code=status.HTTP_201_CREATED)
async def generate_questions(
    payload: QuestionGenerateRequest,
    request: Request,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Generate draft questions from course documents (recovered flow)."""
    result = await qgen_service.generate_questions(
        db,
        user,
        payload.course_id,
        document_id=payload.document_id,
        topic=payload.topic,
        num_questions=payload.num_questions,
        question_types=payload.question_types,
        difficulty=payload.difficulty,
        bloom_level=payload.bloom_level,
    )
    return result


@router.get("")
def list_questions(
    course_id: Optional[uuid.UUID] = None,
    question_type: Optional[str] = None,
    difficulty: Optional[str] = None,
    bloom_level: Optional[str] = None,
    status_filter: Optional[str] = None,
    source_type: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return qgen_service.list_questions(
        db,
        course_id=course_id,
        question_type=question_type,
        difficulty=difficulty,
        bloom_level=bloom_level,
        status=status_filter,
        source_type=source_type,
        limit=limit,
        offset=offset,
    )


@router.get("/{question_id}")
def get_question(
    question_id: uuid.UUID,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return qgen_service.get_question(db, question_id)


@router.patch("/{question_id}")
def update_question(
    question_id: uuid.UUID,
    payload: QuestionUpdateRequest,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return qgen_service.update_question(
        db, user, question_id, payload.model_dump(exclude_unset=True)
    )


@router.post("/{question_id}/archive")
def archive_question(
    question_id: uuid.UUID,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Soft-archive a question (append-only design: no DELETE routes)."""
    return qgen_service.archive_question(db, user, question_id)


@router.post("/{question_id}/review")
def review_question(
    question_id: uuid.UUID,
    payload: QuestionReviewRequest,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Teacher review decision — human approval stays mandatory."""
    return qgen_service.review_question(
        db, user, question_id, payload.decision, payload.comment
    )


@router.post("/{question_id}/refine")
async def refine_question(
    question_id: uuid.UUID,
    payload: QuestionRefineRequest,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Natural-language refinement (recovered Canvas flow) with history."""
    return await qgen_service.refine_question(
        db, user, question_id, payload.instruction
    )


@router.get("/{question_id}/refinements")
def list_refinements(
    question_id: uuid.UUID,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return qgen_service.list_refinements(db, question_id)


@router.post("/{question_id}/similar", status_code=status.HTTP_201_CREATED)
async def generate_similar(
    question_id: uuid.UUID,
    payload: SimilarGenerateRequest,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Two-step similarity pipeline (analyze → generate similar)."""
    return await qgen_service.generate_similar_questions(
        db, user, question_id, payload.num_questions
    )


@router.post("/analyze")
async def analyze_question(
    payload: QuestionAnalyzeRequest,
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Analyze a question's structure, difficulty and key concepts."""
    return await qgen_service.analyze_question(
        db,
        payload.question_id,
        question_text=payload.question_text,
        options=payload.options,
    )
