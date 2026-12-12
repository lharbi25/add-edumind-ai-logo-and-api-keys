# OPEN_SOURCE_ATTRIBUTIONS.md

EduMind AI integrates code and behavioural patterns from the following approved
open-source projects. Full provenance (clone commits, file paths, adaptations)
is recorded in `docs/SOURCE_REUSE_MAP.md`.

## Direct code extraction (permissive licenses)

### RAGFlow — Apache License 2.0
- Source: github.com/infiniflow/ragflow @ a319f41ec0d3927278466111e7844fac78810f6f
- Extracted: `internal/ingestion/component/chunker/general.go` —
  `mergeGeneralUnitsWithSources` / `mergeGeneralChunk` (Go) →
  `backend/src/backend/knowledge/rag_chunker.py` (Python port).
- Modifications: Pydantic-style dataclass, page-provenance tracking added,
  tokenizeStr approximated by a regex token counter. Algorithm semantics
  (threshold = target·(100−overlap)/100, oversized pass-through, join+count
  merge) preserved.
- License: © InfiniFlow Authors. Apache-2.0. Full text: apache.org/licenses/LICENSE-2.0

### kotaemon — Apache License 2.0
- Source: github.com/Cinnamon/kotaemon @ 9ad3e4e49aa35b8acddd235918a5d9753c1cfdf9
- Extracted: `libs/kotaemon/kotaemon/indices/vectorindex.py` —
  `VectorRetrieval.run("hybrid")` (parallel vector+text channels, merged
  result) → `backend/src/backend/knowledge/retrieval.py`.
- Modifications: vector store replaced by PG15 `DOUBLE PRECISION[]` columns
  with Python cosine similarity; doc-store full-text replaced by BM25 over the
  same candidates; RRF fusion added for stable hybrid ordering; both channels
  are course-scoped for access control.
- License: © Cinnamon. Apache-2.0.

### OpenTutor — MIT License
- Source: github.com/zijinz456/OpenTutor @ 27ddd7de89595fee0cc4a242dac2a1ae4f3fd94f
- Extracted 1: `apps/api/services/agent/socratic_engine.py` →
  `backend/src/backend/tutoring/socratic_engine.py`. FSM states, transition
  table, directives, scaffold escape hatch and initial-state heuristics kept
  (directives translated to French); persistence moved from agent_kv to the
  `tutor_conversations.socratic_state` column; quality classifier replaced by
  a deterministic keyword scorer (offline-first).
- Extracted 2: `apps/api/services/spaced_repetition/fsrs.py` (FSRS-5/6) →
  `backend/src/backend/tutoring/fsrs.py`. Formulas, parameters, card lifecycle,
  forgetting cost and session urgency kept; `libs.datetime_utils` replaced by a
  local helper.
- License: © 2026 Zijin Zhang. MIT.
  FSRS itself derives from open-spaced-repetition (FSRS-4.5/5/6).

### DeepTutor — Apache License 2.0
- Source: github.com/HKUDS/DeepTutor @ 9fb92e0e84b9c5bebf684438964a3750c2a4ec5d
- Extracted: `deeptutor/learning/mastery.py` →
  `backend/src/backend/tutoring/mastery.py`. Recency weights, confidence cap
  and `compute_mastery` semantics preserved verbatim.
- License: © DeepTutor Authors (HKUDS). Apache-2.0.

## Behavioural re-implementation (no source lines copied)

### AI-Proctor — no license declared
- Source: github.com/Nirant07/AI-Proctor @ e4520bc1353976a71f54758d3b635c2ec4cc7428
- Its README states the repository does not declare a project-level open-source
  license. Therefore **no source code was copied**. The published behaviour of
  `CameraMovementDetector.update` (optical-flow global shift) and
  `EventTracker.start` (timestamped evidence snapshot) was re-implemented with
  original code in `backend/src/backend/video/detectors.py`, and adapted to
  recorded files (never live streams). The project is credited here for the
  behavioural reference.

### LAMB — GPL-3.0
- Source: github.com/Lamb-Project/lamb @ 84abe48a0e0032a7bbe8547c9a712a5b1eb078e1
- Studied: `backend/lamb/aac/learning_scenarios.py` (ScenarioStore: owner-scoped
  scenarios with validation, revision, default, archived flag). To keep EduMind
  free of GPL obligations **no GPL code was copied**; the assistant-management
  semantics (teacher-owned configuration, field validation, active/archived,
  course-scoped uniqueness) were re-implemented against PostgreSQL in
  `backend/src/backend/tutoring/assistants.py`.

### Moodle local_learning_analytics — GPL-3.0+
- Source: github.com/rwthanalytics/moodle-local_learning_analytics @
  82b7d4489e1c56ab81b7ee140229936f4ee061c2
- Studied: `reports/quiz_assign/classes/query_helper.php` (average/first-try
  grade aggregation), privacy-threshold pattern, participation semantics.
  Re-implemented in SQLAlchemy in `backend/src/backend/analytics/service.py`
  (no PHP copied), keeping EduMind GPL-free.

## New runtime dependencies added
- `numpy` (vector math), `pypdf` (PDF extraction), `reportlab` (test PDF
  fixtures), `opencv-python-headless` (recorded-video analysis),
  `python-multipart` (file uploads). All permissively licensed
  (BSD/MIT/Apache).

---

## Question Generation engine (M4) — added by the M11 compliance review

### SocraticQuestionAi/socratic_ai_backend — no valid license, text replaced
- Repository: github.com/SocraticQuestionAi/socratic_ai_backend (cloned
  commit `cc0b914`, author Cihat Karaboğa).
- **License status: NOT MIT.** The README states "This project is licensed
  under the MIT License. See the LICENSE file for details", but the
  repository ships **no LICENSE file** and contains no copyright notice. A
  README reference to a missing LICENSE file does not satisfy the MIT
  distribution condition, so redistribution rights for its text could not be
  established and were assumed absent.
- What was originally taken (M4): the four system prompts
  (DOCUMENT_GENERATION / SIMILARITY_ANALYSIS / SIMILARITY_GENERATION /
  REFINEMENT), the user-prompt builders, and the field descriptions of the
  question schemas, all verbatim from `app/services/question_generator.py`
  and `app/schemas/questions.py`.
- **M11 replacement:** every prompt string, builder text, docstring and
  field description was re-authored from scratch for EduMind
  (`backend/src/backend/qgen/prompts.py`, `schemas.py`). Machine-verified: 0
  of 44 upstream sentences (>25 chars) and 0 of 30 upstream schema
  description strings survive in the current code.
- What is retained (uncopyrightable, credited as behavioural reference):
  the workflow design (document → analysis → similar-variant → refinement,
  with the same temperatures 0.7/0.3/0.8/0.5) and the functional JSON
  contract (class/field names the validators and persisted rows depend on).
  The upstream project is **not** claimed to be MIT anywhere in EduMind.
- Attribution requirement: none (no upstream text retained); credited here
  and in `qgen/__init__.py` as the behavioural reference.

### felipepov/opentest — MIT (LICENSE verified)
- Source: github.com/felipepov/opentest, LICENSE "Copyright (c) 2026 Felipe
  Poviña Migliavacca" — MIT, permit confirmed present in the cloned tree.
- Extracted (ported to Python in `backend/src/backend/qgen/`):
  - `src/opentest/generation/validators.py` + `review.py` → `validators.py`:
    normalized edit distance + minor/moderate/major classification,
    near-duplicate detection (SequenceMatcher ≥ 0.80), source-quote
    groundedness check (whitespace-normalized verbatim match), MCQ
    schema-integrity rules (4 options, exactly one correct, no duplicates),
    Bloom alignment keyword gate.
  - `src/opentest/generation/difficulty.py` → `difficulty.py`: corpus-signal
    difficulty estimation with factors H, N, B, L, C, F and calibrated
    thresholds (no LLM self-assessment), plus the Bloom action-verb lexicons
    EN/ES derived from Newton, Da Silva & Peters (2020), "A Pragmatic
    Master List of Action Verbs for Bloom's Taxonomy" (open master list).
  - `generation/prompt.py` → the Bloom target section, citation rules and
    untrusted-content directive in `prompts.py` (kept verbatim, MIT).
- EduMind adapters: gates wired to the qgen question shape and persisted
  question rows; deterministic offline constructors (EduMind original)
  produce fallback questions with verbatim source quotes when no hosted
  provider is configured.
- Attribution requirement: MIT notice preservation — kept in this file;
  upstream copyright line quoted above.

## Runtime dependency licenses (M11 verification)

| Package | License | Note |
|---|---|---|
| fastapi, pydantic, sqlalchemy, python-jose | MIT | |
| uvicorn, websockets, numpy, pypdf, passlib, httpx | BSD-3-Clause | numpy bundles BSD/MIT/Zlib/CC0 components |
| opencv-python-headless, python-multipart | Apache-2.0 | |
| psycopg | LGPL-3.0-only | used unmodified as a library — no GPL obligation on EduMind's code |
| reportlab | BSD (with components) | test fixtures only |

All direct code reuse (RAGFlow, kotaemon, OpenTutor, DeepTutor, opentest)
is Apache-2.0 or MIT with LICENSE files verified in the cloned trees; GPL
projects (LAMB, Moodle LA) are behavioural references only; the unlicensed
AI-Proctor is behavioural reference only; socratic_ai_backend text was
removed (see above).
