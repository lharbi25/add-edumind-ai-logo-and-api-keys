-- M4: question bank, refinement history and exam-builder tables.
-- Recovered question-generation engine persistence (socratic_ai_backend
-- question/session/refinement data model, adapted onto EduMind courses).

CREATE TABLE IF NOT EXISTS questions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_id UUID NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    question_text TEXT NOT NULL,
    question_type VARCHAR(20) NOT NULL CHECK (question_type IN ('mcq', 'open_ended')),
    difficulty VARCHAR(10) NOT NULL DEFAULT 'medium'
        CHECK (difficulty IN ('easy', 'medium', 'hard')),
    bloom_level VARCHAR(20)
        CHECK (bloom_level IN ('remember', 'understand', 'apply', 'analyze', 'evaluate', 'create')),
    topic TEXT,
    explanation TEXT NOT NULL,
    options JSONB,                    -- [{label, text, is_correct}] for MCQ, NULL for open
    correct_answer TEXT NOT NULL,
    source_type VARCHAR(20) NOT NULL DEFAULT 'document'
        CHECK (source_type IN ('document', 'similarity', 'manual')),
    source_document_id UUID REFERENCES academic_documents(id) ON DELETE SET NULL,
    source_question_id UUID REFERENCES questions(id) ON DELETE SET NULL,
    source_context TEXT,              -- verbatim grounding quote
    cited_chunk_ids UUID[],
    confidence_score DOUBLE PRECISION,
    validation_report JSONB NOT NULL DEFAULT '[]'::jsonb,
    difficulty_estimate JSONB,
    generation_meta JSONB,            -- provider, fallback flag, generation summary
    status VARCHAR(20) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'approved', 'rejected', 'archived')),
    review_comment TEXT,
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_questions_course ON questions(course_id);
CREATE INDEX IF NOT EXISTS idx_questions_status ON questions(status);
CREATE INDEX IF NOT EXISTS idx_questions_source_question ON questions(source_question_id);

-- Refinement history (socratic_ai_backend refinemententry, preserved shape).
CREATE TABLE IF NOT EXISTS question_refinements (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    instruction TEXT NOT NULL,
    changes_made TEXT NOT NULL,
    previous_state JSONB NOT NULL,
    new_state JSONB,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_refinements_question ON question_refinements(question_id);

-- Exam builder: attach bank questions to an exam with order and points.
CREATE TABLE IF NOT EXISTS exam_questions (
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 0,
    points INTEGER NOT NULL DEFAULT 1 CHECK (points > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (exam_id, question_id)
);

-- Similar-exam generation: link a generated variant back to its source exam.
ALTER TABLE exams
    ADD COLUMN IF NOT EXISTS variant_of_exam_id UUID REFERENCES exams(id) ON DELETE SET NULL;
ALTER TABLE exams
    ADD COLUMN IF NOT EXISTS generation_meta JSONB;

CREATE INDEX IF NOT EXISTS idx_exams_variant_of ON exams(variant_of_exam_id);
