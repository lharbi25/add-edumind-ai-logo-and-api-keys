"""Acceptance tests for PostgreSQL schema and seed data (Block 0)."""
import sqlalchemy as sa
from backend.db import engine


def test_all_spec_tables_exist():
    """The 16 §7.2 base tables plus `agent_plans` (Block 2) and the
    integration tables (M1-M4: knowledge engine, tutor, video).

    `pending_incidents` is a view, not a table.
    """
    expected = {
        "users",
        "rooms",
        "room_bookings",
        "courses",
        "documents",
        "document_chunks",
        "past_exams",
        "exams",
        "exam_registrations",
        "allocations",
        "mock_exams",
        "mock_attempts",
        "skill_scores",
        "proctoring_sessions",
        "proctoring_incidents",
        # integration tables (03_knowledge_engine.sql)
        "academic_documents",
        "knowledge_chunks",
        "processing_jobs",
        "tutor_conversations",
        "tutor_messages",
        "teacher_assistants",
        "learning_objectives",
        "video_assets",
        "video_evidence",
        # question bank tables (05_question_bank.sql, M4)
        "questions",
        "question_refinements",
        "exam_questions",
        "audit_log",
        "agent_plans",
    }
    with engine.connect() as conn:
        rows = conn.execute(
            sa.text(
                "SELECT table_name, table_type FROM information_schema.tables WHERE table_schema = 'public'"
            )
        ).all()
        base_tables = {row[0] for row in rows if row[1] == "BASE TABLE"}
        views = {row[0] for row in rows if row[1] == "VIEW"}
    assert expected == base_tables
    assert "pending_incidents" in views


def test_room_booking_exclude_constraint_exists():
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(
                "SELECT conname FROM pg_constraint WHERE conname = 'no_overlapping_booking'"
            )
        )
        rows = result.all()
    assert len(rows) == 1


def test_named_user_roles():
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(
                r"""
                SELECT role, COUNT(*) FROM users
                WHERE email LIKE '%@edumind.demo'
                  AND email !~ '^s[0-9]{3}@edumind\.demo$'
                GROUP BY role
                """
            )
        )
        counts = {row[0]: row[1] for row in result}
    assert counts.get("admin") == 1
    assert counts.get("teacher") == 4  # 1 demo + 3 teachers
    assert counts.get("student") == 7  # 1 demo + 6 named students


def test_total_users_and_generated_students():
    """132 base users (12 named + 120 generated) + the supervisor account
    added by migration 03b/04 (institution oversight role)."""
    with engine.connect() as conn:
        total = conn.execute(sa.text("SELECT COUNT(*) FROM users")).scalar()
        generated = conn.execute(
            sa.text(r"SELECT COUNT(*) FROM users WHERE email ~ '^s[0-9]{3}@edumind\.demo$'")
        ).scalar()
        named = conn.execute(
            sa.text(r"SELECT COUNT(*) FROM users WHERE email !~ '^s[0-9]{3}@edumind\.demo$'")
        ).scalar()
    # Seed baseline: 132 seed + supervisor@edumind.demo. Accounts created at
    # runtime (admin UI, E2E runs) legitimately add rows, so assert floors.
    assert total >= 133
    assert generated == 120
    assert named >= 13


def test_demo_accounts_exist_and_have_expected_roles():
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(
                "SELECT email, role FROM users WHERE email IN "
                "('admin@edumind.demo', 'teacher@edumind.demo', 'student@edumind.demo')"
            )
        )
        rows = {row[0]: row[1] for row in result}
    assert rows["admin@edumind.demo"] == "admin"
    assert rows["teacher@edumind.demo"] == "teacher"
    assert rows["student@edumind.demo"] == "student"


def test_demo_exam_has_120_registrations():
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(
                """
                SELECT COUNT(*) FROM exam_registrations
                WHERE exam_id = (SELECT id FROM exams WHERE title = 'Examen Programmation Web')
                """
            )
        )
        count = result.scalar()
    assert count == 120


def test_total_registrations_is_180():
    """The seed registers 180 students across the three seeded exams.

    Only the seeded exams are counted: the orchestrator and the end-to-end
    tests create their own exams and registrations on top of the seed.
    """
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(
                """
                SELECT COUNT(*) FROM exam_registrations r
                JOIN exams e ON e.id = r.exam_id
                WHERE e.title IN (
                    'Examen Programmation Web',
                    'Examen Bases de données',
                    'Examen Algorithmes'
                )
                """
            )
        )
        count = result.scalar()
    assert count == 180


def test_proctoring_incidents_have_allowed_statuses_and_types():
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(
                "SELECT type, status FROM proctoring_incidents"
            )
        )
        rows = result.all()

    allowed_types = {"second_presence", "silhouette_absent", "prolonged_inactivity", "place_occlusion"}
    allowed_statuses = {"pending", "confirmed", "dismissed"}

    assert len(rows) >= 12  # 12 seeded; later tests may add incidents
    for t, s in rows:
        assert t in allowed_types
        assert s in allowed_statuses
