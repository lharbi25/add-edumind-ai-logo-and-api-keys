"""E2E fixture: guarantee fresh pending proctoring incidents for the UI tests.

The Playwright review-console tests consume pending incidents run after run
(each run confirms one), and the seeded ones run out on a long-lived
database. This mirrors the self-arrangement already used by
backend/tests/test_proctoring.py (_pending_incident): if the pending queue
is drained, create fresh pending incidents through the same ORM models.

Run once before the Playwright suite (see frontend/e2e/global-setup.ts).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backend.db import SessionLocal  # noqa: E402
from backend.models import (  # noqa: E402
    Exam,
    ProctoringIncident,
    ProctoringSession,
    Room,
)

TARGET_PENDING = 3
ROOM_CODE = "AMPHI-A"  # asserted by e2e/learning-proctoring.spec.ts


def ensure_pending_incidents() -> int:
    db = SessionLocal()
    try:
        pending = (
            db.query(ProctoringIncident)
            .filter(
                ProctoringIncident.status == "pending",
                ProctoringIncident.archived_at.is_(None),
            )
            .count()
        )
        if pending >= TARGET_PENDING:
            return pending

        # Reuse an existing proctoring session in the expected room, or open
        # one on the first active exam.
        session = (
            db.query(ProctoringSession)
            .join(Room, Room.id == ProctoringSession.room_id)
            .filter(Room.code == ROOM_CODE)
            .first()
        )
        if session is None:
            exam = db.query(Exam).filter(Exam.archived_at.is_(None)).first()
            room = db.query(Room).filter(Room.code == ROOM_CODE).first()
            if exam is None or room is None:
                raise SystemExit("fixture requires an exam and an AMPHI-A room")
            session = ProctoringSession(
                exam_id=exam.id,
                room_id=room.id,
                source="recorded",
                retention_days=30,
            )
            db.add(session)
            db.flush()

        created = 0
        for i in range(TARGET_PENDING - pending):
            db.add(
                ProctoringIncident(
                    session_id=session.id,
                    type="second_presence",
                    severity="medium",
                    confidence=0.6,
                    clip_ref="clip-e2e-fixture.mp4",
                    seat_label=f"{ROOM_CODE}-{90 + i}",
                    status="pending",
                )
            )
            created += 1
        db.commit()
        print(
            f"e2e fixture: {pending} pending incident(s) existed; "
            f"created {created} more in room {ROOM_CODE}"
        )
        return TARGET_PENDING
    finally:
        db.close()


if __name__ == "__main__":
    ensure_pending_incidents()
