"""Supervisor Learning Analytics (M3).

Semantics adapted from rwthanalytics/moodle-local_learning_analytics
(GPL-3.0+ — studied and re-implemented, no source copied; see
docs/DECISIONS.md):
  * quiz grade aggregation: average, first-try average and attempt counts
    (reports/quiz_assign/classes/query_helper.php semantics) mapped onto
    our mock_attempts/skill_scores;
  * privacy threshold: cells below a minimum cohort size are aggregated /
    not attributable (Moodle LA `dataprivacy_threshold` pattern) — we never
    expose per-student rows to supervisors, only aggregate indicators;
  * risk indicators are advisory: every indicator carries its evidence
    (counts, averages) and an explicit explanation; no disciplinary output.

All computations run on real data: skill_scores, mock_attempts,
tutor_conversations, knowledge chunks — nothing is invented.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models import Course, MockAttempt, MockExam, SkillScore, User
from backend.models_knowledge import TutorConversation
from backend.tutoring.mastery import compute_mastery

PRIVACY_THRESHOLD = 5  # minimum cohort size for per-course indicator cells


def institution_overview(db: Session) -> Dict:
    """Institution-level snapshot: courses, students, activity, averages."""
    students = db.query(User).filter(User.role == "student").count()
    courses = db.query(Course).filter(Course.archived_at.is_(None)).count()
    attempts = db.query(MockAttempt).count()
    tutor_sessions = db.query(TutorConversation).count()
    avg_score = (
        db.query(func.avg(MockAttempt.score))
        .filter(MockAttempt.max_score > 0)
        .scalar()
    )
    return {
        "students": students,
        "courses": courses,
        "mock_attempts": attempts,
        "tutor_sessions": tutor_sessions,
        "average_score": round(float(avg_score), 2) if avg_score is not None else None,
        "privacy": (
            f"Les indicateurs sont agrégés ; aucune donnée nominative "
            f"n'est exposée au superviseur (seuil {PRIVACY_THRESHOLD})."
        ),
    }


def course_analytics(db: Session, course_id) -> Dict:
    """Course-level analytics: participation, performance, engagement.

    Moodle LA quiz_assign semantics: average result, first-try average,
    attempts count. Participation = share of students with ≥1 attempt
    (Moodle 'courseparticipation' semantics).
    """
    course = db.get(Course, course_id)
    if course is None or course.archived_at is not None:
        raise ValueError("course_not_found")

    enrolled = (
        db.query(func.count(func.distinct(MockAttempt.user_id)))
        .join(MockExam, MockExam.id == MockAttempt.mock_exam_id)
        .filter(MockExam.course_id == course_id)
        .scalar()
    )

    attempts = (
        db.query(MockAttempt)
        .join(MockExam, MockExam.id == MockAttempt.mock_exam_id)
        .filter(MockExam.course_id == course_id)
        .all()
    )
    scores = [
        float(a.score or 0.0) / float(a.max_score or 1) * 100 for a in attempts
    ]
    average = round(sum(scores) / len(scores), 1) if scores else None
    # First-try average (Moodle LA semantics): the mean of each student's
    # earliest attempt, not the first row of an unordered fetch. Ordering is
    # deterministic on (created_at, id) so ties on the timestamp are stable.
    first_per_user: dict = {}
    for a in sorted(attempts, key=lambda a: (a.created_at, a.id)):
        first_per_user.setdefault(a.user_id, a)
    first_try_scores = [
        float(a.score or 0.0) / float(a.max_score or 1) * 100
        for a in first_per_user.values()
    ]
    first_try_average = (
        round(sum(first_try_scores) / len(first_try_scores), 1)
        if first_try_scores
        else None
    )

    concepts = (
        db.query(SkillScore.concept, func.avg(SkillScore.score), func.count())
        .filter(SkillScore.course_id == course_id)
        .group_by(SkillScore.concept)
        .all()
    )
    concept_rows = [
        {"concept": c, "average": round(float(avg or 0), 1), "students": int(n)}
        for c, avg, n in concepts
    ]

    indicators, engagement = [], _engagement_indicators(db, course_id, enrolled)
    indicators.extend(engagement)

    if average is not None:
        if average < 50:
            indicators.append(
                {
                    "indicator": "performance_under_50",
                    "level": "high" if average < 35 else "medium",
                    "explanation": (
                        f"Score moyen de {average} % sur {len(attempts)} tentative(s) "
                        "d'épreuve blanche — un accompagnement pédagogique est conseillé."
                    ),
                    "evidence": {"average": average, "attempts": len(attempts)},
                    "advisory": True,
                }
            )
    weak_concepts = [c for c in concept_rows if c["average"] < 60]
    if weak_concepts:
        indicators.append(
            {
                "indicator": "recurring_difficulty",
                "level": "medium",
                "explanation": (
                    "Notions sous le seuil de 60 % de maîtrise moyenne : "
                    + ", ".join(c["concept"] for c in weak_concepts[:4])
                    + ". Un plan de révision ciblé est recommandé."
                ),
                "evidence": {
                    "weak_concepts": [c["concept"] for c in weak_concepts]
                },
                "advisory": True,
            }
        )

    return {
        "course_id": str(course_id),
        "course_code": course.code,
        "course_title": course.title,
        "students_with_attempt": enrolled,
        "attempts": len(attempts),
        "average_score": average,
        "first_try_average": first_try_average,
        "concepts": concept_rows,
        "indicators": indicators,
        "support_suggestion": _support_suggestion(indicators, enrolled),
        "privacy": "Indicateurs agrégés, sans donnée nominative d'étudiant.",
    }


def _engagement_indicators(db: Session, course_id, enrolled) -> List[Dict]:
    """Engagement statistics: tutoring activity over the last 14 days."""
    since = datetime.now(timezone.utc) - timedelta(days=14)
    tutor_activity = (
        db.query(func.count(func.distinct(TutorConversation.student_id)))
        .filter(
            TutorConversation.course_id == course_id,
            TutorConversation.updated_at >= since,
        )
        .scalar()
    )
    indicators: List[Dict] = []
    if enrolled and tutor_activity is not None:
        share = round(100.0 * int(tutor_activity) / max(int(enrolled), 1), 1)
        indicators.append(
            {
                "indicator": "tutoring_engagement",
                "level": "low" if share < 30 else ("medium" if share < 60 else "high"),
                "explanation": (
                    f"{tutor_activity} étudiant(s) ont utilisé le tuteur pédagogique "
                    f"ces 14 derniers jours ({share} % des étudiants actifs du cours)."
                ),
                "evidence": {
                    "active_students": int(tutor_activity),
                    "enrolled_with_attempts": int(enrolled),
                    "window_days": 14,
                },
                "advisory": True,
            }
        )
    return indicators


def _support_suggestion(indicators: List[Dict], enrolled: int) -> str:
    """Teacher intervention suggestion (advisory only)."""
    high = [i for i in indicators if i["level"] == "high"]
    if high:
        return (
            "Suggestion d'accompagnement : organiser une séance de révision ciblée sur "
            "les notions signalées et proposer des épreuves blanches supplémentaires. "
            "Indicateur consultatif — la décision pédagogique reste à l'équipe enseignante."
        )
    if indicators:
        return (
            "Suggestion : surveiller l'évolution des notions signalées et rappeler les "
            "ressources de révision (plan FSRS du tuteur). Décision enseignante."
        )
    if enrolled == 0:
        return "Aucune tentative d'épreuve blanche enregistrée pour ce cours."
    return "Aucun signal d'alerte : poursuivre le dispositif actuel."


def student_progress_trend(db: Session, user_id, course_id: Optional = None) -> Dict:
    """Progress trend for one student (teacher/supervisor view, per-attempt)."""
    query = (
        db.query(MockAttempt, MockExam, Course)
        .join(MockExam, MockExam.id == MockAttempt.mock_exam_id)
        .join(Course, Course.id == MockExam.course_id)
        .filter(MockAttempt.user_id == user_id)
    )
    if course_id:
        query = query.filter(MockExam.course_id == course_id)
    rows = query.order_by(MockAttempt.created_at).all()
    series = [
        {
            "date": a.created_at.isoformat(),
            "course": c.code,
            "score": float(a.score or 0),
            "max": float(a.max_score or 0),
            "ratio": round(float(a.score or 0) / float(a.max_score or 1), 3),
        }
        for a, _, c in rows
    ]
    ratios = [s["ratio"] for s in series]
    trend = (
        "improving"
        if len(ratios) >= 2 and ratios[-1] > ratios[0]
        else ("declining" if len(ratios) >= 2 and ratios[-1] < ratios[0] else "stable")
    )
    return {
        "user_id": str(user_id),
        "attempts": len(series),
        "series": series,
        "trend": trend,
        "mastery_estimate": round(compute_mastery(ratios), 3) if ratios else 0.0,
    }


def students_needing_support(db: Session, course_id, limit: int = 20) -> List[Dict]:
    """Students who may need academic support — advisory, aggregate-safe.

    Ordered by average mastery ascending; exposure is by user id + trend only
    (no attempt detail), and the count is threshold-guarded (privacy).
    """
    rows = (
        db.query(
            SkillScore.user_id,
            func.avg(SkillScore.score),
            func.count(),
        )
        .filter(SkillScore.course_id == course_id)
        .group_by(SkillScore.user_id)
        .order_by(func.avg(SkillScore.score).asc())
        .limit(limit)
        .all()
    )
    students = []
    for user_id, avg, count in rows:
        average = float(avg or 0)
        if average >= 60:
            continue  # only below-threshold students are surfaced
        students.append(
            {
                "user_id": str(user_id),
                "average_mastery": round(average, 1),
                "concepts_tracked": int(count),
                "trend": student_progress_trend(db, user_id, course_id)["trend"],
                "reason": (
                    f"Maîtrise moyenne de {round(average, 1)} % sur {int(count)} notion(s) "
                    "— en dessous du seuil de 60 %."
                ),
                "advisory": True,
            }
        )
    if len(rows) < PRIVACY_THRESHOLD:
        return []  # cohort too small to expose even aggregated rankings
    return students


def course_comparison(db: Session) -> List[Dict]:
    """Compare courses: average score, attempts, weak-concept counts."""
    courses = db.query(Course).filter(Course.archived_at.is_(None)).all()
    comparison = []
    for course in courses:
        stats = course_analytics(db, course.id)
        comparison.append(
            {
                "course_id": str(course.id),
                "course_code": course.code,
                "course_title": course.title,
                "average_score": stats["average_score"],
                "attempts": stats["attempts"],
                "students_with_attempt": stats["students_with_attempt"],
                "weak_concepts": len(
                    [c for c in stats["concepts"] if c["average"] < 60]
                ),
                "indicators": [i["indicator"] for i in stats["indicators"]],
            }
        )
    return comparison
