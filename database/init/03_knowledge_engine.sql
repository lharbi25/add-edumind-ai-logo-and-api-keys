-- EduMind AI — integration migration 01_knowledge_engine.sql
-- Academic Knowledge Engine tables (M1) + tutor/analytics/video (M2-M4).
-- Extends the existing §7.2-aligned schema without duplicating existing
-- entities: courses and documents already exist; these tables reference them.

-- 1. Uploaded academic documents (teacher-side ingestion source) -------------
CREATE TABLE IF NOT EXISTS academic_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    uploaded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    file_path TEXT NOT NULL,               -- storage-relative path
    file_type TEXT NOT NULL,               -- pdf | txt | md
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','processing','ready','failed')),
    error_message TEXT,
    checksum_sha256 TEXT,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_academic_documents_course ON academic_documents(course_id);
CREATE INDEX IF NOT EXISTS idx_academic_documents_status ON academic_documents(status);

-- 2. Knowledge chunks with page metadata + embedding vectors ----------------
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES academic_documents(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    page INTEGER,                            -- PDF page provenance for citations
    token_count INTEGER NOT NULL DEFAULT 0,
    embedding DOUBLE PRECISION[],            -- provider-agnostic float vector
    embedding_model TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_course ON knowledge_chunks(course_id);
-- pgvector is unavailable in this environment; similarity is computed in
-- Python over a course-scoped candidate set (documented limitation).

-- 3. Generic asynchronous processing jobs (documents M1, videos M4) ---------
CREATE TABLE IF NOT EXISTS processing_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_type TEXT NOT NULL CHECK (job_type IN ('document_ingestion','video_analysis')),
    ref_id UUID NOT NULL,                   -- academic_documents.id or video_assets.id
    requested_by UUID REFERENCES users(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed','cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    error_message TEXT,
    progress REAL NOT NULL DEFAULT 0.0,     -- 0..1
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_type_status ON processing_jobs(job_type, status);

-- 4. Tutor conversations & messages (M2) -------------------------------------
CREATE TABLE IF NOT EXISTS tutor_conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    assistant_id UUID,                      -- FK added after teacher_assistants
    title TEXT NOT NULL DEFAULT 'Séance de tutorat',
    socratic_state TEXT NOT NULL DEFAULT 'probe'
        CHECK (socratic_state IN ('probe','clarify','confront','scaffold','confirm')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tutor_conversations_student ON tutor_conversations(student_id, course_id);

CREATE TABLE IF NOT EXISTS tutor_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES tutor_conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('student','tutor','system')),
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]',  -- [{chunk_id, document_title, page, snippet}]
    state_after TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tutor_messages_conversation ON tutor_messages(conversation_id, created_at);

-- 5. Teacher-managed course assistants (M2, LAMB pattern) --------------------
CREATE TABLE IF NOT EXISTS teacher_assistants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    created_by UUID NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    description TEXT,
    difficulty_level TEXT NOT NULL DEFAULT 'intermediate'
        CHECK (difficulty_level IN ('beginner','intermediate','advanced')),
    teaching_instructions TEXT,
    allowed_capabilities TEXT[] NOT NULL DEFAULT ARRAY['explain','quiz','socratic']::text[],
    socratic_mode BOOLEAN NOT NULL DEFAULT TRUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (course_id, name)
);

ALTER TABLE tutor_conversations
    ADD CONSTRAINT fk_conversation_assistant
    FOREIGN KEY (assistant_id) REFERENCES teacher_assistants(id) ON DELETE SET NULL;

-- 6. Learning objectives (M3 analytics input) ----------------------------------
CREATE TABLE IF NOT EXISTS learning_objectives (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_learning_objectives_course ON learning_objectives(course_id);

-- 7. Recorded video assets & evidence (M4) --------------------------------------
CREATE TABLE IF NOT EXISTS video_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    exam_id UUID REFERENCES exams(id) ON DELETE CASCADE,
    room_id UUID REFERENCES rooms(id) ON DELETE SET NULL,
    session_id UUID REFERENCES proctoring_sessions(id) ON DELETE CASCADE,
    uploaded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    file_path TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    duration_seconds REAL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','processing','ready','failed')),
    error_message TEXT,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_video_assets_session ON video_assets(session_id);

CREATE TABLE IF NOT EXISTS video_evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id UUID NOT NULL REFERENCES video_assets(id) ON DELETE CASCADE,
    incident_id UUID REFERENCES proctoring_incidents(id) ON DELETE SET NULL,
    timestamp_seconds REAL NOT NULL,
    timestamp_label TEXT NOT NULL,           -- mm:ss evidence clock label
    image_path TEXT NOT NULL,               -- extracted frame (evidence snapshot)
    detector TEXT NOT NULL,                 -- optical_flow_shift | object_presence ...
    confidence REAL NOT NULL DEFAULT 0.0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_video_evidence_video ON video_evidence(video_id, timestamp_seconds);

-- updated_at triggers for the new tables
CREATE OR REPLACE FUNCTION update_updated_at_column() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
