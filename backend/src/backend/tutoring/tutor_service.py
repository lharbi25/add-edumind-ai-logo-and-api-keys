"""Personal AI Tutor service (M2).

Combines the ported modules into the EduMind student journey:
  * `SocraticEngine` (OpenTutor MIT) drives the teaching strategy per turn;
  * `compute_mastery` (DeepTutor Apache-2.0) scores concept mastery from
    actual mock-attempt feedback;
  * FSRS (OpenTutor MIT) schedules spaced review of weak concepts;
  * the kotaemon hybrid retrieval (M1) grounds every tutor reply in the
    course knowledge base, with citations.

The tutor therefore sees the student's real records: selected course,
indexed documents, previous exam attempts, mistakes and progress — reusing
existing EduMind learning data instead of a separate history.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.audit import log_audit
from backend.knowledge.retrieval import hybrid_retrieve
from backend.llm.client import llm_client
from backend.llm.config import llm_config
from backend.llm.prompts import TUTOR_SYSTEM_PROMPT
from backend.models import Course, MockAttempt, MockExam, SkillScore, User
from backend.models_knowledge import (
    TeacherAssistant,
    TutorConversation,
    TutorMessage,
)
from backend.tutoring.assistants import AssistantNotFound
from backend.services.learning import build_progress
from backend.tutoring.fsrs import (
    FSRSCard,
    estimate_session_urgency,
    review_card,
)
from backend.tutoring.mastery import compute_mastery
from backend.tutoring.socratic_engine import (
    SocraticEngine,
    SocraticState,
    classify_response_quality,
)


class TutorError(Exception):
    code = "TUTOR_ERROR"
    status_code = 400

    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ConversationNotFound(TutorError):
    code = "CONVERSATION_NOT_FOUND"
    status_code = 404


class NotYourConversation(TutorError):
    code = "FORBIDDEN"
    status_code = 403


class AssistantNotFound(TutorError):
    code = "ASSISTANT_NOT_FOUND"
    status_code = 404


# ---------------------------------------------------------------------------
# Context building: the tutor understands the student's real records
# ---------------------------------------------------------------------------
def _attempt_correctness(db: Session, user_id: uuid.UUID, course_id) -> List[float]:
    """Per-question correctness of the student's mock attempts in the course."""
    rows = (
        db.query(MockAttempt, MockExam)
        .join(MockExam, MockExam.id == MockAttempt.mock_exam_id)
        .filter(MockAttempt.user_id == user_id, MockExam.course_id == course_id)
        .order_by(MockAttempt.created_at)
        .all()
    )
    correctness: List[float] = []
    for attempt, _ in rows:
        for item in attempt.feedback_json or []:
            correctness.append(1.0 if item.get("correct") else 0.0)
    return correctness


def build_learning_context(db: Session, user: User, course: Course) -> Dict[str, Any]:
    """Snapshot of the student's learning state used by the tutor."""
    correctness = _attempt_correctness(db, user.id, course.id)
    progress = build_progress(db, user, course.code)
    scores = (
        db.query(SkillScore)
        .filter(SkillScore.user_id == user.id, SkillScore.course_id == course.id)
        .all()
    )
    concepts = [
        {
            "concept": s.concept,
            "score": float(s.score or 0.0),
            "mastery": round(compute_mastery([float(s.score or 0.0) / 100.0]), 3),
        }
        for s in scores
    ]
    overall_mastery = compute_mastery(
        [float(s.score or 0.0) / 100.0 for s in scores]
    ) if scores else 0.0

    return {
        "course_code": course.code,
        "course_title": course.title,
        "attempts": len(correctness) and int(len(correctness) / 10) or 0,
        "overall_mastery": round(overall_mastery, 3),
        "weaknesses": progress.get("weaknesses", []),
        "recommendation": progress.get("recommendation", ""),
        "concepts": concepts,
        "answered_questions": len(correctness),
    }


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------
async def start_conversation(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    assistant_id: Optional[uuid.UUID] = None,
) -> TutorConversation:
    """Create a conversation, seeded with the Socratic initial state."""
    course = db.get(Course, course_id)
    if course is None or course.archived_at is not None:
        raise TutorError("Course not found", {"code": "COURSE_NOT_FOUND"})

    assistant = None
    if assistant_id is not None:
        assistant = db.get(TeacherAssistant, assistant_id)
        if assistant is None or assistant.archived_at is not None or not assistant.active:
            raise AssistantNotFound("Assistant not found")
        if assistant.course_id != course_id:
            raise TutorError(
                "Assistant does not belong to this course",
                {"code": "ASSISTANT_COURSE_MISMATCH"},
            )

    context = build_learning_context(db, user, course)
    engine = SocraticEngine(mastery=context["overall_mastery"])
    conversation = TutorConversation(
        student_id=user.id,
        course_id=course_id,
        assistant_id=assistant_id,
        title=f"Tutorat — {course.code}",
        socratic_state=engine.state.value,
    )
    db.add(conversation)
    db.flush()

    opening = await _compose_tutor_turn(
        db, conversation, course, user, engine, context
    )
    db.add(
        TutorMessage(
            conversation_id=conversation.id,
            role="tutor",
            content=opening["content"],
            citations=opening["citations"],
            state_after=engine.state.value,
        )
    )
    conversation.socratic_state = engine.state.value
    db.commit()
    db.refresh(conversation)
    return conversation


def list_conversations(db: Session, user: User, course_id: Optional[uuid.UUID] = None):
    query = db.query(TutorConversation).filter(
        TutorConversation.student_id == user.id
    )
    if course_id:
        query = query.filter(TutorConversation.course_id == course_id)
    conversations = query.order_by(TutorConversation.updated_at.desc()).all()
    items = []
    for c in conversations:
        items.append(
            {
                "id": str(c.id),
                "course_id": str(c.course_id),
                "assistant_id": str(c.assistant_id) if c.assistant_id else None,
                "title": c.title,
                "socratic_state": c.socratic_state,
                "updated_at": c.updated_at.isoformat(),
                "created_at": c.created_at.isoformat(),
            }
        )
    return {"total": len(items), "items": items}


def get_messages(db: Session, user: User, conversation_id: uuid.UUID) -> List[dict]:
    conversation = _own_conversation(db, user, conversation_id)
    messages = (
        db.query(TutorMessage)
        .filter(TutorMessage.conversation_id == conversation.id)
        .order_by(TutorMessage.created_at)
        .all()
    )
    return [
        {
            "id": str(m.id),
            "role": m.role,
            "content": m.content,
            "citations": m.citations or [],
            "state_after": m.state_after,
            "created_at": m.created_at.isoformat(),
        }
        for m in messages
    ]


def _own_conversation(db: Session, user: User, conversation_id: uuid.UUID):
    conversation = db.get(TutorConversation, conversation_id)
    if conversation is None:
        raise ConversationNotFound("Conversation not found")
    if conversation.student_id != user.id and user.role not in ("teacher", "admin"):
        raise NotYourConversation("Students may only access their own conversations")
    return conversation


async def send_student_message(
    db: Session,
    user: User,
    conversation_id: uuid.UUID,
    text: str,
) -> dict:
    """One tutoring turn: classify → advance FSM → grounded reply with citations."""
    conversation = _own_conversation(db, user, conversation_id)
    text = (text or "").strip()
    if not text:
        raise TutorError("Message cannot be empty", {"code": "EMPTY_MESSAGE"})

    course = db.get(Course, conversation.course_id)
    last_tutor = (
        db.query(TutorMessage)
        .filter(
            TutorMessage.conversation_id == conversation.id,
            TutorMessage.role == "tutor",
        )
        .order_by(TutorMessage.created_at.desc())
        .first()
    )

    # 1. classify the student's answer quality (deterministic classifier)
    quality = classify_response_quality(
        last_tutor.content if last_tutor else "", text
    )

    # 2. advance the Socratic FSM with the student's real learning context
    context = build_learning_context(db, user, course)
    engine = SocraticEngine(mastery=context["overall_mastery"])
    engine.state = SocraticState(conversation.socratic_state or "probe")
    engine.transition(quality)

    # prior turns (before this new message) become the model conversation history
    history = _history_messages(db, conversation.id)

    db.add(
        TutorMessage(
            conversation_id=conversation.id,
            role="student",
            content=text,
            citations=[],
            state_after=engine.state.value,
        )
    )

    # 3. grounded tutor reply with citations from the knowledge base
    turn = await _compose_tutor_turn(
        db,
        conversation,
        course,
        user,
        engine,
        context,
        student_message=text,
        history=history,
    )
    db.add(
        TutorMessage(
            conversation_id=conversation.id,
            role="tutor",
            content=turn["content"],
            citations=turn["citations"],
            state_after=engine.state.value,
        )
    )
    conversation.socratic_state = engine.state.value
    conversation.updated_at = datetime.now(timezone.utc)

    log_audit(
        db,
        user,
        "TUTOR_TURN",
        "tutor_conversation",
        conversation.id,
        {
            "quality": quality,
            "state": engine.state.value,
            "citations": len(turn["citations"]),
        },
    )
    db.commit()
    return {
        "quality": quality,
        "socratic_state": engine.state.value,
        "reply": turn["content"],
        "citations": turn["citations"],
        "provider": turn.get("provider"),
        "model": turn.get("model"),
        "fallback": turn.get("fallback", False),
    }


def _history_messages(db: Session, conversation_id: uuid.UUID) -> List[dict]:
    """Recent conversation turns in chat-completion format (tutor → assistant)."""
    rows = (
        db.query(TutorMessage)
        .filter(TutorMessage.conversation_id == conversation_id)
        .order_by(TutorMessage.created_at)
        .all()
    )
    history: List[dict] = []
    for m in rows[-12:]:
        if not (m.content or "").strip():
            continue
        role = "assistant" if m.role == "tutor" else "user"
        history.append({"role": role, "content": m.content})
    return history


def _usable_model_text(result: dict) -> Optional[str]:
    """Return model text only when a real provider answered successfully."""
    if result.get("provider_error") or result.get("fallback"):
        return None
    content = result.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    return None


def _build_tutor_prompt(
    course: Course,
    context: Dict[str, Any],
    directive: str,
    retrieval: list,
    student_message: Optional[str],
) -> str:
    """User prompt combining the strategy, real learning context and grounding."""
    weaknesses = ", ".join(context["weaknesses"][:5]) or "aucune faiblesse détectée"
    lines = [
        f"Cours : {course.code} — {course.title}",
        f"Maîtrise globale estimée : {context['overall_mastery']}",
        f"Questions déjà travaillées : {context['answered_questions']}",
        f"Points faibles issus des épreuves blanches : {weaknesses}",
        "",
        directive.strip(),
        "",
    ]
    if retrieval:
        lines.append("Extraits du cours (source de vérité, ne rien inventer) :")
        for i, r in enumerate(retrieval, start=1):
            page = f" (p. {r.page})" if getattr(r, "page", None) else ""
            lines.append(f"[{i}] {r.document_title}{page} : {r.content[:500]}")
        lines.append("")
    if student_message:
        lines.append(f"Message de l'étudiant : {student_message}")
        lines.append("Rédige la prochaine réplique du tuteur.")
    else:
        lines.append(
            "C'est le premier tour : accueille brièvement l'étudiant puis pose ta "
            "première question socratique."
        )
    return "\n".join(lines)


async def _compose_tutor_turn(
    db: Session,
    conversation: TutorConversation,
    course: Course,
    user: User,
    engine: SocraticEngine,
    context: Dict[str, Any],
    student_message: Optional[str] = None,
    history: Optional[List[dict]] = None,
) -> Dict[str, Any]:
    """Compose the tutor's turn: Socratic directive + grounded, model-written reply.

    The strategy directive comes from the ported SocraticEngine. When a live
    provider is configured the reply is written by the model from the retrieved
    chunks and the student's real learning context. In offline mode (or if the
    provider fails) the deterministic grounded reply is used instead — never a
    fabricated claim that the model succeeded.
    """
    topic_hint = ", ".join(context["weaknesses"][:3]) or course.title
    retrieval = hybrid_retrieve(db, course.id, topic_hint, top_k=2)
    citations = [
        {
            "chunk_id": r.chunk_id,
            "document_title": r.document_title,
            "page": r.page,
            "snippet": r.content[:200],
        }
        for r in retrieval
    ]

    directive = engine.get_prompt_directive()

    # Deterministic, always-available grounded body (offline + fallback path).
    if retrieval:
        grounding = "\n\n".join(
            f"[{i + 1}] {r.document_title}"
            + (f" (p. {r.page})" if r.page else "")
            + f" : {r.content[:300]}"
            for i, r in enumerate(retrieval)
        )
        fallback_content = (
            f"{directive.strip()}\n\n"
            f"Appuie-toi sur les passages suivants du cours {course.code} :\n"
            f"{grounding}"
        )
    else:
        fallback_content = (
            f"{directive.strip()}\n\n"
            f"Points de révision issus de tes épreuves blanches : "
            f"{', '.join(context['weaknesses'][:3]) or 'aucun signal de faiblesse pour l’instant'}."
        )

    if llm_config.is_offline():
        return {
            "content": fallback_content,
            "citations": citations,
            "provider": "offline",
            "model": None,
            "fallback": True,
        }

    prompt = _build_tutor_prompt(
        course, context, directive, retrieval, student_message
    )
    result = await llm_client.generate_async(
        prompt=prompt,
        system_prompt=TUTOR_SYSTEM_PROMPT,
        history=history or [],
    )
    model_text = _usable_model_text(result)
    if model_text:
        return {
            "content": model_text.strip(),
            "citations": citations,
            "provider": result.get("provider") or llm_config.mode,
            "model": result.get("model"),
            "fallback": False,
        }

    return {
        "content": fallback_content,
        "citations": citations,
        "provider": result.get("provider") or llm_config.mode,
        "model": result.get("model"),
        "fallback": True,
    }


# ---------------------------------------------------------------------------
# FSRS-based review plan (spaced repetition over weak concepts)
# ---------------------------------------------------------------------------
def review_plan(db: Session, user: User, course_id: uuid.UUID) -> dict:
    """FSRS scheduling over the course's concepts (skill_scores)."""
    course = db.get(Course, course_id)
    if course is None:
        raise TutorError("Course not found", {"code": "COURSE_NOT_FOUND"})

    scores = (
        db.query(SkillScore)
        .filter(SkillScore.user_id == user.id, SkillScore.course_id == course_id)
        .all()
    )
    now = datetime.now(timezone.utc)
    cards: List[FSRSCard] = []
    per_concept = []
    for s in scores:
        # rating from mastery: 1 (weak) … 4 (strong), same scale as FSRS
        mastery = float(s.score or 0.0) / 100.0
        rating = 1 if mastery < 0.3 else 2 if mastery < 0.5 else 3 if mastery < 0.7 else 4
        card = FSRSCard(difficulty=max(1.0, 10.0 - mastery * 9.0))
        card, log = review_card(card, rating, now=now)
        cards.append(card)
        per_concept.append(
            {
                "concept": s.concept,
                "score": float(s.score or 0.0),
                "fsrs_rating": rating,
                "stability_days": round(card.stability, 1),
                "due": card.due.isoformat(),
            }
        )

    urgency = estimate_session_urgency(cards, now)
    return {
        "course_id": str(course_id),
        "concepts": per_concept,
        "urgency": urgency,
    }


# ---------------------------------------------------------------------------
# Exercise generation grounded in the knowledge base + student weaknesses
# ---------------------------------------------------------------------------
async def generate_exercise(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    focus_concept: Optional[str] = None,
) -> dict:
    """One personalized exercise targeting a weak concept, grounded in chunks.

    The exercise is written by the configured model when a live provider is
    available; otherwise a deterministic template is used. Either way it stays
    grounded in the course's retrieved passages.
    """
    course = db.get(Course, course_id)
    if course is None:
        raise TutorError("Course not found", {"code": "COURSE_NOT_FOUND"})

    context = build_learning_context(db, user, course)
    target = focus_concept or (
        context["weaknesses"][0] if context["weaknesses"] else course.title
    )
    retrieval = hybrid_retrieve(db, course_id, target, top_k=2)

    citation = None
    if retrieval:
        source = retrieval[0]
        template = (
            f"Explique avec tes mots : « {source.content[:200]}… » — et donne un exemple "
            f"de ta propre initiative."
        )
        citation = {
            "document_title": source.document_title,
            "page": source.page,
            "snippet": source.content[:200],
        }
    else:
        template = (
            f"Définis « {target} » avec tes mots et donne un exemple d'application."
        )

    exercise = template
    provider = "offline"
    if not llm_config.is_offline():
        grounding = "\n".join(
            f"[{i}] {r.document_title}"
            + (f" (p. {r.page})" if r.page else "")
            + f" : {r.content[:500]}"
            for i, r in enumerate(retrieval, start=1)
        )
        prompt = (
            f"Cours : {course.code} — {course.title}\n"
            f"Concept ciblé : {target}\n"
            f"Maîtrise estimée de l'étudiant : {context['overall_mastery']}\n"
            f"Extraits du cours :\n{grounding or '(aucun extrait indexé)'}\n\n"
            "Rédige UN seul exercice personnalisé (2-3 phrases maximum) qui fait "
            "travailler ce concept à l'étudiant. Ne donne pas la solution."
        )
        result = await llm_client.generate_async(
            prompt=prompt, system_prompt=TUTOR_SYSTEM_PROMPT
        )
        model_text = _usable_model_text(result)
        if model_text:
            exercise = model_text
            provider = result.get("provider") or llm_config.mode

    log_audit(
        db,
        user,
        "TUTOR_EXERCISE_GENERATED",
        "course",
        course_id,
        {"target_concept": target, "grounded": bool(retrieval), "provider": provider},
    )
    db.commit()
    return {
        "exercise": exercise,
        "target_concept": target,
        "grounded": bool(retrieval),
        "citation": citation,
        "student_mastery": context["overall_mastery"],
        "provider": provider,
        "fallback": provider == "offline",
    }
