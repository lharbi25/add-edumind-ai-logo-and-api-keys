-- EduMind AI PostgreSQL 15 schema — §7.2 aligned
-- This is the canonical schema for the 48-hour prototype.
-- It supports: users, rooms, bookings, courses, documents, exams,
-- allocations, mock exams, proctoring, and an append-only audit log.

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "citext";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- Auto-update updated_at trigger
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- -----------------------------------------------------------------------------
-- 1. Users (unified identity for admin, teacher, student)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email CITEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'teacher', 'student')),
    password_hash TEXT NOT NULL,
    group_label TEXT,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_users_updated_at
BEFORE UPDATE ON users
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- -----------------------------------------------------------------------------
-- 2. Rooms
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rooms (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code TEXT UNIQUE NOT NULL,
    building TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    features TEXT[] NOT NULL DEFAULT '{}',
    camera BOOLEAN NOT NULL DEFAULT FALSE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_rooms_updated_at
BEFORE UPDATE ON rooms
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- -----------------------------------------------------------------------------
-- 3. Room bookings with exclusion constraint for overlapping confirmed slots
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS room_bookings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    room_id UUID NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    booked_by UUID REFERENCES users(id) ON DELETE SET NULL,
    booking_date DATE NOT NULL,
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL CHECK (end_time > start_time),
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE room_bookings
ADD CONSTRAINT no_overlapping_booking
EXCLUDE USING gist (
    room_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status = 'confirmed');

CREATE TRIGGER trg_room_bookings_updated_at
BEFORE UPDATE ON room_bookings
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_room_bookings_room_date ON room_bookings(room_id, booking_date);

-- -----------------------------------------------------------------------------
-- 4. Learning content: courses, documents, chunks, past exams
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS courses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    teacher_id UUID REFERENCES users(id) ON DELETE SET NULL,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_courses_updated_at
BEFORE UPDATE ON courses
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_courses_teacher ON courses(teacher_id);

CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    file_path TEXT,
    content TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_documents_updated_at
BEFORE UPDATE ON documents
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_documents_course ON documents(course_id);

CREATE TABLE IF NOT EXISTS document_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_index)
);

CREATE TRIGGER trg_document_chunks_updated_at
BEFORE UPDATE ON document_chunks
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_document_chunks_document ON document_chunks(document_id);

CREATE TABLE IF NOT EXISTS past_exams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    year INTEGER,
    content TEXT,
    questions_json JSONB NOT NULL DEFAULT '[]',
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_past_exams_updated_at
BEFORE UPDATE ON past_exams
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_past_exams_course ON past_exams(course_id);

-- -----------------------------------------------------------------------------
-- 5. Exams and registrations
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS exams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id UUID REFERENCES courses(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    duration_min INTEGER NOT NULL CHECK (duration_min > 0),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'closed')),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_exams_updated_at
BEFORE UPDATE ON exams
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_exams_course ON exams(course_id);
CREATE INDEX idx_exams_starts_at ON exams(starts_at);

CREATE TABLE IF NOT EXISTS exam_registrations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    group_label TEXT,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (exam_id, user_id)
);

CREATE INDEX idx_exam_registrations_exam ON exam_registrations(exam_id);
CREATE INDEX idx_exam_registrations_user ON exam_registrations(user_id);

-- -----------------------------------------------------------------------------
-- 6. Allocations (unique seat per exam)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS allocations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    room_id UUID NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    seat_label TEXT NOT NULL,
    group_label TEXT,
    allocated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (exam_id, user_id),
    UNIQUE (exam_id, room_id, seat_label)
);

CREATE INDEX idx_allocations_exam ON allocations(exam_id);
CREATE INDEX idx_allocations_user ON allocations(user_id);
CREATE INDEX idx_allocations_room ON allocations(room_id);

-- -----------------------------------------------------------------------------
-- 7. Learning assessment: mock exams, attempts, skill scores
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS mock_exams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    blueprint JSONB NOT NULL DEFAULT '{}',
    questions_json JSONB NOT NULL DEFAULT '[]',
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_mock_exams_updated_at
BEFORE UPDATE ON mock_exams
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_mock_exams_course ON mock_exams(course_id);

CREATE TABLE IF NOT EXISTS mock_attempts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    mock_exam_id UUID NOT NULL REFERENCES mock_exams(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    answers_json JSONB NOT NULL DEFAULT '{}',
    score INTEGER,
    max_score INTEGER,
    feedback_json JSONB NOT NULL DEFAULT '[]',
    weaknesses TEXT[] NOT NULL DEFAULT '{}',
    recommendation TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_mock_attempts_updated_at
BEFORE UPDATE ON mock_attempts
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_mock_attempts_user ON mock_attempts(user_id);
CREATE INDEX idx_mock_attempts_exam ON mock_attempts(mock_exam_id);

CREATE TABLE IF NOT EXISTS skill_scores (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    concept TEXT NOT NULL,
    score NUMERIC CHECK (score BETWEEN 0 AND 100),
    recommendation TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, course_id, concept)
);

CREATE INDEX idx_skill_scores_user ON skill_scores(user_id);

-- -----------------------------------------------------------------------------
-- 8. Proctoring (non-biometric, human-reviewed)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS proctoring_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    room_id UUID REFERENCES rooms(id) ON DELETE SET NULL,
    source TEXT NOT NULL,
    retention_until TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_proctoring_sessions_updated_at
BEFORE UPDATE ON proctoring_sessions
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_proctoring_sessions_exam ON proctoring_sessions(exam_id);

CREATE TABLE IF NOT EXISTS proctoring_incidents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES proctoring_sessions(id) ON DELETE CASCADE,
    type TEXT NOT NULL CHECK (type IN ('second_presence', 'silhouette_absent', 'prolonged_inactivity', 'place_occlusion')),
    severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high')),
    confidence NUMERIC NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    clip_ref TEXT,
    seat_label TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'dismissed')),
    reviewer_id UUID REFERENCES users(id) ON DELETE SET NULL,
    decision_comment TEXT,
    reviewed_at TIMESTAMPTZ,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_proctoring_incidents_updated_at
BEFORE UPDATE ON proctoring_incidents
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_proctoring_incidents_status_created ON proctoring_incidents(status, created_at);
CREATE INDEX idx_proctoring_incidents_session ON proctoring_incidents(session_id);

-- -----------------------------------------------------------------------------
-- 9. Audit log (append-only)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    actor_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id UUID,
    payload JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_actor_created ON audit_log(actor_id, created_at);
CREATE INDEX idx_audit_entity ON audit_log(entity, entity_id);

-- -----------------------------------------------------------------------------
-- 10. View: pending incidents for review queue
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW pending_incidents AS
SELECT i.*, s.exam_id, s.room_id
FROM proctoring_incidents i
JOIN proctoring_sessions s ON i.session_id = s.id
WHERE i.status = 'pending' AND i.archived_at IS NULL;

-- -----------------------------------------------------------------------------
-- 11. Purge function for expired video fragments (metadata retained)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION purge_expired_fragments()
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    -- In this prototype, fragments are represented by clip_ref paths.
    -- This function clears clip_ref for incidents whose session retention has passed.
    UPDATE proctoring_incidents
    SET clip_ref = NULL
    WHERE clip_ref IS NOT NULL
      AND session_id IN (
          SELECT id FROM proctoring_sessions WHERE retention_until < NOW()
      );
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- -----------------------------------------------------------------------------
-- 12. Agent plans (orchestrator traces)
-- ---------------------------------------------------------------------------
-- One row per orchestration plan. The plan, its ordered steps, and the full
-- execution trace are stored as JSONB because their shape is stable and they
-- are read as a whole by the plan viewer.
-- The audit_log remains the append-only journal of every state transition.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agent_plans (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_text TEXT NOT NULL,
    intent TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'awaiting_approval'
        CHECK (status IN ('draft', 'awaiting_approval', 'approved', 'rejected',
                          'executing', 'completed', 'failed', 'cancelled')),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    steps JSONB NOT NULL DEFAULT '[]'::jsonb,
    trace JSONB NOT NULL DEFAULT '[]'::jsonb,
    attention_points JSONB NOT NULL DEFAULT '[]'::jsonb,
    requires_human_approval BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
    approval_comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_agent_plans_updated_at
BEFORE UPDATE ON agent_plans
FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX idx_agent_plans_status_created ON agent_plans(status, created_at);
CREATE INDEX idx_agent_plans_created_by ON agent_plans(created_by);
