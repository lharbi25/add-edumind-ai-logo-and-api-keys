# DECISIONS.md

## Recorded technical decisions

### 1. Baseline repository initialization
- **Decision**: Initialize a minimal baseline repository in the workspace because no existing project code was found.
- **Reason**: The mission requires a working environment and shared baseline. Without code, environment validation (build, run, test) could not be performed.
- **Scope**: Skeleton only; no feature implementation beyond welcome and health endpoints.

### 2. PostgreSQL via Docker
- **Decision**: Run PostgreSQL 15 in a Docker container rather than installing a system service.
- **Reason**: Keeps the development environment isolated and reproducible across the three team machines without changing system configuration.
- **Trade-off**: Requires Docker Desktop to be running.

### 3. Tailwind CSS for styling
- **Decision**: Use Tailwind CSS as the single styling approach in Angular.
- **Reason**: Rapid, consistent UI composition without writing custom CSS; aligns with the hackathon plan.
- **Consequence**: Team must avoid custom CSS except in `styles.scss`.

### 4. Skills as workspace-scoped custom instructions
- **Decision**: Create all eight required Skills as custom `SKILL.md` files under `.zcode/skills/` instead of searching for external packages.
- **Reason**: None of the exact skill names existed in trusted sources, and the project needs precise, domain-specific instructions.

### 5. MCP servers as workspace-scoped stdio servers
- **Decision**: Configure all five MCP servers in `.zcode/config.json` using `cmd /c npx -y ...` for npm-based packages and `uvx` for the Git server.
- **Reason**: Windows requires `cmd /c` wrapper to resolve `npx`; workspace scope keeps the configuration versioned with the project.

### 6. AI providers kept separately configurable
- **Decision**: Add distinct `edumind-zai` and `edumind-ollama-cloud` OpenAI-compatible providers with empty API keys.
- **Reason**: The user must supply real keys and model IDs; the setup must not silently substitute one provider for the other.

### 7. No facial/biometric proctoring
- **Decision**: Proctoring will use only non-biometric indicators and require human review.
- **Reason**: Ethical guardrails required by the project brief and hackathon evaluation criteria.

### 8. Three independent implementations from one baseline
- **Decision**: All three members will independently build the complete EduMind AI stack from the same validated baseline (`8454a0d`). The original M1/M2/M3 labels become quality leads, not module owners.
- **Reason**: The hackathon rules explicitly forbid dividing modules. Each member must be able to run and demo the full project. Independent copies also reduce single points of failure and make merges safer.
- **Scope / consequence**: Every feature (schema, auth, API, UI, LLM adapter, agents, tests) is implemented in each member's branch. Contract and schema changes are synchronized at cross-member syncs; no member waits for another to finish a layer.
- **Date**: 2026-12-10.

### 9. Acceptance tests required for every feature
- **Decision**: No feature is considered delivered until it has a backend pytest, a frontend Angular test, and a DB assertion where applicable, all passing on every independent copy.
- **Reason**: The 48-hour phase is short and integration-heavy. Tests are the only reliable way to keep three independent implementations aligned and to prove demo readiness.
- **Scope / consequence**: `docs/ACCEPTANCE_TESTS.md` is the source of truth. Test failures block the next block. P3 polish can be dropped, but not tests for delivered features.
- **Date**: 2026-12-10.

### 10. 8-minute demo scenario runs offline only
- **Decision**: The single demo scenario is designed to run entirely with `LLM_MODE=offline`. No live Z.ai or Ollama Cloud API calls are required.
- **Reason**: Network failures and missing API keys are the highest demo risks. Offline deterministic fallback neutralizes them and keeps the demo reproducible in every independent copy.
- **Scope / consequence**: `docs/DEMO_SCENARIO.md` describes the script. Cloud-provider keys remain optional; the orchestrator, agents, summary, mock-exam generation, and grading all use local templates.
- **Date**: 2026-12-10.

### 11. Dependency-aware implementation sequence
- **Decision**: The team follows the order schema + seed → auth/RBAC → audit logging → LLMClient + offline fallback → Angular structure/login/role navigation → core deterministic workflows → agentic layer → demo hardening.
- **Reason**: Many features depend on schema, auth, and the offline fallback. Building them in the wrong order produces throwaway mock code and integration bugs.
- **Scope / consequence**: `docs/IMPLEMENTATION_ROADMAP_48H.md` is updated with this sequence. Block 0 is extended from H0–H2 to H0–H4 to accommodate the full foundation.
- **Date**: 2026-12-10.

### 12. Keep repository layout
- **Decision**: Keep the current `frontend/`, `backend/`, `database/`, `docs/`, `evaluation/` layout rather than renaming to `apps/web/`, `apps/api/`, `db/`.
- **Reason**: The baseline is already initialized and working. Renaming folders mid-hackathon creates churn and breaks configured tooling with no functional benefit.
- **Scope / consequence**: Documented in `docs/TEAM_REPRODUCTION_GUIDE.md`. The spec's preferred layout is noted as a future alignment, not a prototype requirement.
- **Date**: 2026-12-10.

### 13. Room booking columns for immutable EXCLUDE constraint
- **Decision**: `room_bookings` stores `booking_date DATE`, `start_time TIMESTAMPTZ`, and `end_time TIMESTAMPTZ`. The PostgreSQL EXCLUDE constraint uses `tstzrange(start_time, end_time)` to enforce immutable overlap detection.
- **Reason**: PostgreSQL requires immutable expressions in EXCLUDE constraints. Combining a `DATE` and a `TIME` into a `timestamptz` inside the constraint is not immutable because of timezone. Storing the full timestamp keeps the constraint valid while still exposing the spec's `booking_date` column.
- **Scope / consequence**: API consumers must provide `start_time` and `end_time` as full ISO-8601 timestamps; `booking_date` is stored explicitly and should match `start_time::date`. Documented here and in the schema.
- **Date**: 2026-12-10.

### 14. psycopg binary extra for cross-platform reproducibility
- **Decision**: Use `psycopg[binary]` instead of plain `psycopg`.
- **Reason**: The plain package requires a system `libpq` installation, which was missing in the Windows development environment and would likely be missing on other team machines. The binary extra bundles libpq and makes Docker + local pytest reproducible without extra system setup.
- **Scope / consequence**: Dependency recorded in `backend/pyproject.toml` and `docs/REUSE_REGISTER.md`.
- **Date**: 2026-12-10.

### 15. `agent_plans` table added to the §7.2 schema
- **Decision**: Add one table, `agent_plans`, next to the 16 tables of §7.2. The plan, its ordered steps and its execution trace are stored as JSONB columns; `audit_log` remains the append-only journal of every state transition.
- **Reason**: §7.2 describes a "minimal schema" and does not include plan storage, yet the orchestrator is specified with a plan that must be read, approved and executed later — including by a different operator. Storing the plan in `audit_log` alone would require replaying events to rebuild the current state and would make the plan viewer fragile.
- **Scope / consequence**: The schema now holds 17 base tables and 1 view. `tests/test_db.py::test_all_spec_tables_exist` and `docs/ACCEPTANCE_TESTS.md` (T-SCHEMA-01) are updated accordingly. `database/reset.sh` applies the new table on a fresh volume.
- **Date**: 2026-12-10.

### 16. Deterministic intent router is authoritative for routing
- **Decision**: The keyword router in `backend/src/backend/agents/orchestrator.py` decides which agents run. A language model may classify and justify the intent in online mode, but its label never overrides the router; a label outside the intent catalogue is rejected with `LLM_OUTPUT_INVALID`.
- **Reason**: The specification requires that "the models propose, the code decides and records". Agent selection is a control decision, and a wrong agent sequence would execute the wrong tools.
- **Scope / consequence**: Documented in `docs/REUSE_REGISTER.md` (Block 2). The model output is still validated and shown in the trace, so the evaluator sees the model's contribution.
- **Date**: 2026-12-10.

### 17. Business rules extracted into `backend/src/backend/services/`
- **Decision**: Move the booking rules (`services/booking.py`) and the allocation rules (`services/allocation.py`) out of the Block 1 routers into reusable services that raise domain errors; the routers translate those errors into HTTP responses.
- **Reason**: The orchestrator must produce exactly the same seating plan and the same conflict detection as the REST API. Duplicating the rules in the agents would have created two implementations that drift.
- **Scope / consequence**: Behaviour is unchanged — the 48 Block 0/1 tests still pass without modification. The domain errors are mapped to the same HTTP status codes and error codes as before.
- **Date**: 2026-12-10.

### 18. Step isolation with SAVEPOINT
- **Decision**: Each plan step runs inside a SQLAlchemy savepoint (`db.begin_nested()`). A failed step rolls back only its own writes; the plan row, its trace and the audit journal survive.
- **Reason**: AC-I3 requires that an invalid agent output produces no side effect, while AC-I4 requires the model call to be logged even when the step fails. A full `rollback()` would discard both the plan and the audit row.
- **Scope / consequence**: The `LLM_CALL` audit row is written by the orchestrator *after* the step, so it survives the savepoint rollback.
- **Date**: 2026-12-10.

### 19. Ollama Cloud as the online provider, with a configurable model identifier
- **Decision**: `LLM_MODE` selects the provider (`offline` by default, `ollama`, `zai`). The Ollama Cloud endpoint is the official OpenAI-compatible `https://ollama.com/v1` and the model identifier is configured with `OLLAMA_CLOUD_MODEL`, defaulting to `glm-5.3-flash` after being verified against `GET /v1/models`. The API key is read from `OLLAMA_CLOUD_API_KEY` in `backend/.env`, which is git-ignored.
- **Reason**: The provider abstraction existed but the model was hardcoded to `"default"`, the `ollama` mode referenced a non-existent attribute (`ollama_cloud_base_url`) and the schema was never sent to the model, so the online mode could not work. The model identifier was verified against the account instead of being assumed.
- **Scope / consequence**: `LLM_MODE=offline` remains the default, so the test suite and the eight-minute demonstration need neither a key nor a network. `backend/scripts/check_ollama_cloud.py` and the opt-in `tests/test_ollama_cloud.py` verify the provider without ever printing the key.
- **Date**: 2026-12-10.

### 20. In online mode the model fills the narrative, the code keeps the facts
- **Decision**: Each agent declares the narrative fields the model may fill (`rationale`, `notes`). The factual fields of an agent output — selected rooms, assignment counts, camera coverage, seat identifiers — always come from the allowlisted deterministic tools.
- **Reason**: The specification states that "the models propose, the code decides and records". Letting a hosted model decide which rooms are booked or how many students are seated would make the demo non-reproducible and could conflict with the database constraints.
- **Scope / consequence**: The plan produced online and the plan produced offline carry the same facts and differ only in their justification text. A model answer that contradicts the real state of the database is still rejected with `PLAN_INCONSISTENT`.
- **Date**: 2026-12-10.

## How to add a decision

When a new technical choice is made, append an entry with:

- Decision
- Reason
- Scope / consequence
- Date and author (optional)

### 16. Learning loop made deterministic before being agentic
- **Decision**: the learning services (summary, mock-exam generation, grading, progress) are deterministic Python code grounded in the seeded `documents`, `past_exams` and `skill_scores` tables; the `LearningAgent` wraps them for narrative reformulation only.
- **Reason**: spec §2.3 — "models propose, code decides". Grading must be exact and reproducible offline (AC-A5), and mock exams must respect the blueprint counts deterministically (AC-A2).
- **Scope / consequence**: `services/learning.py` is the single implementation used by both the REST router and the agent; question generation draws first from the past-exam bank, then from a fixed deterministic pool.
- **Date**: 2026-12-10.

### 17. Proctoring review is the only decision surface
- **Decision**: the proctoring API exposes exactly one decision route — `PATCH /proctoring/incidents/{id}` accepting only `confirmed`/`dismissed` with a mandatory comment. No route can sanction, score or disqualify a student, and the audit journal has GET-only routes.
- **Reason**: spec §10.1/AC-P3 — the system observes and signals; it never condemns. Enforced in tests (`test_proctoring.py::TestNoSanctionRoute`, `test_audit_read.py::TestAppendOnly`).
- **Date**: 2026-12-10.

### 18. Non-Docker demo path via user-space PostgreSQL
- **Decision**: `scripts/start-demo.sh` and `database/reset.sh` use Docker when present, and otherwise fall back to a user-space PostgreSQL 15 (pip `pgserver` or `postgresql-binaries`), applying the same schema + seed idempotently. A `uuid_generate_v4()` SQL shim over `gen_random_uuid()` avoids the `libossp-uuid` system dependency.
- **Reason**: AC-T2 requires a single-command startup that does not depend on Docker Desktop being installed or running on the jury machine.
- **Date**: 2026-12-10.

### 19. Reuse-before-build through direct porting (M0–M4)
- **Decision**: integrate RAGFlow's mergeGeneralUnits (Apache-2.0), kotaemon's hybrid VectorRetrieval (Apache-2.0), OpenTutor's Socratic FSM + FSRS (MIT) and DeepTutor's compute_mastery (Apache-2.0) by direct code extraction with attribution; GPL projects (LAMB, Moodle LA) and the unlicensed AI-Proctor were re-implemented behaviourally to avoid license contamination.
- **Reason**: the mission mandates reusing real source code; permissive licenses allow verbatim adaptation, copyleft projects do not.
- **Date**: 2026-12-10.

### 20. Knowledge engine on PG15 arrays, not pgvector
- **Decision**: embeddings stored as DOUBLE PRECISION[] with Python cosine similarity over course-scoped candidates.
- **Reason**: pgvector is unavailable in the target environment; course-level isolation bounds the candidate set to a size where in-Python scoring is adequate. Documented limitation.
- **Date**: 2026-12-10.

### 21. Video indicators are non-biometric by construction
- **Decision**: recorded-video analysis uses optical-flow global-shift detection and MOG2 background-subtraction presence detection only; no face, landmark or biometric API appears (asserted in tests); every detection becomes a pending human-review incident with a VID-clock label, never an identity or verdict.
- **Reason**: spec §10 ethical guardrails; origin project declares no license, so its behaviour was re-implemented.
- **Date**: 2026-12-10.
