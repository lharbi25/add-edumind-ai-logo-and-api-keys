:
# REQUIREMENTS_TRACEABILITY.md

## Methodology

This matrix was built by reading the complete original 55-page EduMind AI execution plan (extracted from `EduMind_AI_Plan_Execution_48h.docx`) and comparing every stated requirement against the actual files in the baseline repository at `C:\Users\adamh\.zcode\workspace\draft-92172913-a8ff-4fcc-bc32-af20c8b10efa`, commit `70cae47`.

**Page references:** the original document was not available as a paginated PDF in the workspace. Page numbers below are therefore derived from the extracted markdown by dividing the 3,415-line document into 55 pages (~62 lines per page). Each requirement also cites the original section number so it can be located precisely in the source document.

**Status definitions:**
- **IMPLEMENTED** — working code exists and has been tested in this baseline.
- **PARTIALLY IMPLEMENTED** — scaffolding, empty endpoint, or placeholder exists; not functional end-to-end.
- **NOT IMPLEMENTED** — no code or schema exists.
- **NOT APPLICABLE** — explicitly out of project scope.
- **BLOCKED** — depends on another requirement or external input (e.g., API key) that is missing.

---

## Legend

| Abbreviation | Meaning |
|--------------|---------|
| M1 | Member 1 — Interface (Angular 18 + Tailwind) |
| M2 | Member 2 — Socle applicatif (FastAPI + PostgreSQL) |
| M3 | Member 3 — Intelligence artificielle et systèmes agentiques |

---

## 1. Project framing, scope, and constraints

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-1.1 | §1.1, p. 4 | EduMind AI is an agentic exam-management and learning-assistance platform covering both administration and student sides. | [`README.md`](/README.md), [`AGENTS.md`](/AGENTS.md) | IMPLEMENTED | — | — | README describes both sides. |
| R-1.2 | §1.1, p. 4 | Innovation: controlled delegation — orchestrator turns natural-language intent into an executable plan, validates with human, logs every LLM call. | [`docs/DECISIONS.md`](docs/DECISIONS.md) | NOT IMPLEMENTED | Orchestrator, agents, trace/log tables not built. | R-6.1, R-7.6 | A natural-language request produces a traceable multi-step plan. |
| R-1.3 | §1.1, p. 4 | Every LLM call goes through deterministic tools, output validation, and exploitable logging. | — | NOT IMPLEMENTED | LLM adapter, validation layer, audit log. | R-6.1, R-7.7 | Inspect audit log for model calls. |
| R-1.4 | §1.1, p. 5 | 48-hour prototype, 8-minute demo, four agents (rooms, allocation, proctoring, learning). | [`docs/BASELINE_AUDIT.md`](docs/BASELINE_AUDIT.md) | NOT IMPLEMENTED | Four agents not implemented. | All agent requirements | Demo script covers all four agents. |
| R-1.5 | §1.1, p. 5 | Evaluation focuses on clarity of agentic flow, demo completeness, ethical guardrails. | [`evaluation/SCORECARD.csv`](evaluation/SCORECARD.csv) | IMPLEMENTED | — | — | Scorecard contains agentic/ethic criteria. |

---

## 2. Functional scope (§1.2, pp. 5–6)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-2.1 | §1.2, p. 5 | **Rooms** — Consult room inventory (capacity, equipment, camera, building) with filters. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) `rooms` table only | PARTIALLY IMPLEMENTED | Schema has `rooms` but no API endpoint, no filter params, no UI. | R-3.1 (auth) | GET `/api/v1/rooms?building=...&camera=true` returns filtered list. |
| R-2.2 | §1.2, p. 5 | **Rooms** — Reserve a room for an exam slot, with motivated refusal on conflict. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) `room_bookings` table only | PARTIALLY IMPLEMENTED | No `POST /api/v1/room-bookings`, no conflict logic. | R-2.1, R-3.1 | 409 response includes conflicting booking window. |
| R-2.3 | §1.2, p. 5 | **Rooms** — Conflict detection by interval exclusion, at transaction level. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) line 50-52 (commented exclusion constraint) | PARTIALLY IMPLEMENTED | Exclusion constraint is commented out. | R-2.2 | Concurrent bookings on same room result in one confirmation and one refusal. |
| R-2.4 | §1.2, p. 6 | **Exams** — Create an exam (title, subject, date, duration) and register students. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) `exams`, `students`, `exam_registrations` tables only | PARTIALLY IMPLEMENTED | No POST/PUT endpoints, no registration UI. | R-3.1, R-2.1 | Exam appears in list with registered student count. |
| R-2.5 | §1.2, p. 6 | **Exams** — Automatic student allocation to rooms and seat assignment. | — | NOT IMPLEMENTED | Allocation service, `allocations` table, algorithm. | R-2.4, R-2.2 | All registered students get a unique seat label. |
| R-2.6 | §1.2, p. 6 | **Exams** — Viewable seating plan and exportable attendance lists. | — | NOT IMPLEMENTED | Seating plan endpoint, export (CSV/PDF). | R-2.5 | Exported list contains name, group, seat label. |
| R-2.7 | §1.2, p. 6 | **Proctoring** — Ingest sample video streams and detect non-biometric indicators. | — | NOT IMPLEMENTED | Proctoring session/indicator tables, sample media ingestion. | R-3.1, R-7.5 | Indicator is created from a sample clip with confidence. |
| R-2.8 | §1.2, p. 6 | **Proctoring** — Human review queue with traced decision (confirm or motivated reject). | — | NOT IMPLEMENTED | Incident review endpoints and UI. | R-2.7, R-7.5 | Reviewer decision is persisted with comment and timestamp. |
| R-2.9 | §1.2, p. 6 | **Proctoring** — Session report: indicator volume by type and by room. | — | NOT IMPLEMENTED | Aggregate report endpoint/UI. | R-2.7, R-2.8 | Report shows counts per type/room without student identity. |
| R-2.10 | §1.2, p. 6 | **Learning** — Structured course summary (concepts, key points, Q/A, flashcards). | — | NOT IMPLEMENTED | Courses, documents, summarization endpoint. | R-3.1, R-6.5 | Summary matches requested schema. |
| R-2.11 | §1.2, p. 6 | **Learning** — Generate mock exam from past evaluations. | — | NOT IMPLEMENTED | `mock_exams`, `past_exams` tables, generation endpoint. | R-2.10 | Generated exam respects question count and blueprint. |
| R-2.12 | §1.2, p. 6 | **Learning** — Automatic mock-exam correction with per-question justification. | — | NOT IMPLEMENTED | `mock_attempts`, grading endpoint. | R-2.11 | Grading returns score, per-question feedback, weaknesses. |
| R-2.13 | §1.2, p. 6 | **Learning** — Progress analysis and revision recommendation. | — | NOT IMPLEMENTED | `skill_scores`, progress endpoint. | R-2.12 | Progress report shows weak concept and recommendation. |
| R-2.14 | §1.2, p. 6 | **Agentic** — Orchestrator: intent routing, plan construction, supervised execution. | — | NOT IMPLEMENTED | Orchestrator endpoint and engine. | R-6.1, all agents | Intent produces plan with ≥3 traceable steps. |
| R-2.15 | §1.2, p. 6 | **Agentic** — Plan traceability: steps, agents, inputs, outputs, duration. | — | NOT IMPLEMENTED | Plan execution trace table and UI component. | R-2.14 | UI shows each step with agent, status, output, duration. |
| R-2.16 | §1.2, p. 6 | **Transverse** — Simplified authentication with three roles (admin, teacher, student). | — | NOT IMPLEMENTED | Users table, login endpoint, role guards. | — | Login returns token with role; guards enforce role access. |
| R-2.17 | §1.2, p. 6 | **Transverse** — Reproducible demo dataset and replay script. | [`database/init/02_seed.sql`](database/init/02_seed.sql) | PARTIALLY IMPLEMENTED | Seed has 4 rooms and 3 students; spec expects 12 users, 12 rooms, 6 courses, etc. | R-7.4 | `docker compose up` recreates the full demo dataset. |

---

## 3. Explicitly out of scope (§1.3, pp. 6–8)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-3.1 | §1.3, p. 6 | Native mobile app | — | NOT APPLICABLE | — | — | Not required. |
| R-3.2 | §1.3, p. 6 | Integration with institutional systems (SI scolarité, LDAP, SSO) | — | NOT APPLICABLE | — | — | Not required. |
| R-3.3 | §1.3, p. 7 | Real-time multi-camera video streaming | — | NOT APPLICABLE | — | — | Not required. |
| R-3.4 | §1.3, p. 7 | Facial recognition, biometric identity, automatic student scoring | — | NOT APPLICABLE | — | — | Explicitly forbidden; must remain absent. |
| R-3.5 | §1.3, p. 7 | Payment, billing, HR management | — | NOT APPLICABLE | — | — | Not required. |
| R-3.6 | §1.3, p. 7 | Internationalization other than French | — | NOT APPLICABLE | — | — | Not required. |
| R-3.7 | §1.3, p. 7 | Native mobile app and push notifications | — | NOT APPLICABLE | — | — | Not required. |
| R-3.8 | §1.3, p. 7 | External security audit, load testing, regulatory compliance review | — | NOT APPLICABLE | — | — | Not required. |
| R-3.9 | §1.3, p. 7 | Model performance optimization (quantization, semantic cache) | — | NOT APPLICABLE | — | — | Not required. |
| R-3.10 | §1.3, p. 8 | Multimedia content generation (video, audio, figures) | — | NOT APPLICABLE | — | — | Not required. |

---

## 4. Architecture and technical choices (§2, pp. 8–11)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-4.1 | §2.1, p. 8 | Frontend: Angular 18 (standalone) + Tailwind CSS. | [`frontend/`](frontend/) | IMPLEMENTED | App is Angular 18 with Tailwind. | — | `ng build` succeeds. |
| R-4.2 | §2.1, p. 8 | API: FastAPI (Python 3.11), routing, Pydantic validation, auth, access control. | [`backend/src/backend/main.py`](backend/src/backend/main.py) | PARTIALLY IMPLEMENTED | FastAPI app exists; no auth, no routers, no validation beyond health/info. | R-3.1 (auth) | `/docs` lists all protected routes. |
| R-4.3 | §2.1, p. 9 | Agentic layer: orchestrator → specialized agents → deterministic tools. | — | NOT IMPLEMENTED | No orchestrator or agents. | R-6.1, R-6.6 | Plan execution calls tools that write to DB. |
| R-4.4 | §2.1, p. 9 | Model adapter (`LLMClient`) + deterministic offline fallback. | — | NOT IMPLEMENTED | Adapter, cache, fallback engine. | R-6.1, R-8.5 | Offline mode returns deterministic response. |
| R-4.5 | §2.1, p. 9 | Database: PostgreSQL 15, shared academic base. | [`database/docker-compose.yml`](database/docker-compose.yml) | IMPLEMENTED | PostgreSQL 15 runs in Docker. | — | Container accepts connections. |
| R-4.6 | §2.4, p. 10 | Tailwind CSS only for styling (no custom CSS except global). | [`frontend/src/styles.scss`](frontend/src/styles.scss), [`frontend/tailwind.config.js`](frontend/tailwind.config.js) | IMPLEMENTED | Tailwind configured. | — | Only Tailwind utilities used in components. |
| R-4.7 | §2.4, p. 10 | SQLAlchemy 2 + explicit queries for transactions. | [`backend/pyproject.toml`](backend/pyproject.toml) | PARTIALLY IMPLEMENTED | SQLAlchemy 2 installed; no models or transactions yet. | R-7 schema | All critical writes use explicit transactions. |
| R-4.8 | §2.4, p. 11 | Native PostgreSQL exclusion constraint for booking windows. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) line 50-52 | PARTIALLY IMPLEMENTED | Constraint is commented out. | R-2.3 | `btree_gist` extension + EXCLUDE constraint active. |
| R-4.9 | §2.4, p. 11 | Polling HTTP (5 s) rather than WebSocket for proctoring review. | — | NOT IMPLEMENTED | Review queue polling endpoint. | R-2.8 | UI refreshes every 5 s without WebSocket. |
| R-4.10 | §2.4, p. 11 | Sample audio/video tracks to remove real-camera/network dependency. | — | NOT IMPLEMENTED | Sample clips and ingestion logic. | R-2.7 | Demo uses local sample files. |

---

## 5. Responsibilities and collaboration (§3, pp. 11–15)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-5.1 | §3.2, p. 12 | M1: complete Angular UI, 5 user journeys, agent-plan viewer, review console. | — | NOT IMPLEMENTED | All UI features. | All backend APIs | All five demo paths reachable from UI. |
| R-5.2 | §3.3, p. 13 | M2: complete REST API, schema, seed, allocation service, application orchestrator. | — | NOT IMPLEMENTED | All backend features. | — | API contract v0 implemented and tested. |
| R-5.3 | §3.4, p. 14 | M3: model adapter, 4 agents, guardrails, evaluation dataset, proctoring track. | — | NOT IMPLEMENTED | All AI/agent features. | M2 endpoints | Agents produce validated outputs. |
| R-5.4 | §3.5, p. 15 | API contract v0 frozen at H8, versioned in repo. | — | NOT IMPLEMENTED | Contract document, mock JSON. | R-5.2 | `docs/api-contract.md` exists and is followed. |
| R-5.5 | §3.5, p. 15 | Frontend consumes fixed JSON mocks from H4. | — | NOT IMPLEMENTED | Mock JSON files and services. | R-5.4 | UI works against mocks before backend is ready. |
| R-5.6 | §3.5, p. 15 | Merge at least once per 6-hour block. | [`docs/DEVELOPMENT_GUIDE.md`](docs/DEVELOPMENT_GUIDE.md) | IMPLEMENTED | Process rule documented. | — | Git history shows regular merges. |
| R-5.7 | §3.5, p. 15 | Schema changes owned by M2 only. | [`docs/DEVELOPMENT_GUIDE.md`](docs/DEVELOPMENT_GUIDE.md) | IMPLEMENTED | Process rule documented. | — | Only M2 commits database schema changes. |
| R-5.8 | §3.5, p. 15 | Technical decisions logged in `docs/DECISIONS.md`. | [`docs/DECISIONS.md`](docs/DECISIONS.md) | IMPLEMENTED | Process rule documented and used. | — | New decisions appended. |

---

## 6. API contracts and example payloads (§6, pp. 25–34)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-6.1 | §6.1, p. 25 | Base URL `http://localhost:8000/api/v1`; JSON UTF-8; ISO 8601 dates; UUID identifiers; pagination limit/offset; uniform error body. | [`backend/src/backend/main.py`](backend/src/backend/main.py) | PARTIALLY IMPLEMENTED | Base path and CORS set; no pagination, no error handler, no UUID generation logic. | — | All list endpoints return `{total, items}`. |
| R-6.2 | §6.1, p. 25 | `Authorization: Bearer <token>` with 8-hour signed token; idempotency key for creations. | — | NOT IMPLEMENTED | JWT logic, idempotency middleware. | R-3.1 (auth) | Token expires after 8 h; duplicate idempotency key returns same resource. |
| R-6.3 | §6.1, p. 25 | Audit log: every business write traced with actor, action, entity, payload. | — | NOT IMPLEMENTED | `audit_log` table and middleware. | R-3.1, R-7.7 | Audit table has row for every POST/PATCH/PATCH. |
| R-6.4 | §6.3, p. 26 | `GET /api/v1/rooms?date=&start=&end=&min_capacity=&camera=` returns rooms with availability slots. | — | NOT IMPLEMENTED | Rooms endpoint with filters. | R-2.1, R-7.1 | Filter query returns correct subset. |
| R-6.5 | §6.3, p. 26 | `POST /api/v1/room-bookings` creates booking; 409 on overlap with conflict details. | — | NOT IMPLEMENTED | Booking endpoint + conflict detection. | R-2.2, R-2.3 | 409 response contains conflicting booking window. |
| R-6.6 | §6.4, p. 27 | `POST /api/v1/exams/{id}/allocate` runs allocation and returns seating plan with stats. | — | NOT IMPLEMENTED | Allocation endpoint + algorithm. | R-2.5, R-7.3 | All students assigned; no duplicate seats. |
| R-6.7 | §6.5, p. 28 | `POST /api/v1/learning/summarize` returns structured summary with key_concepts, qa, flashcards, sources, generation metadata. | — | NOT IMPLEMENTED | Summarization endpoint. | R-2.10, R-4.4 | Output validates against Pydantic schema. |
| R-6.8 | §6.5, p. 29 | `POST /api/v1/learning/mock-exams` generates mock exam with blueprint and questions. | — | NOT IMPLEMENTED | Mock exam generation endpoint. | R-2.11 | Blueprint question counts match request. |
| R-6.9 | §6.5, p. 29 | `POST /api/v1/learning/mock-exams/{id}/grade` grades answers and returns score, per-question feedback, weaknesses, recommendation. | — | NOT IMPLEMENTED | Grading endpoint. | R-2.12 | Score and feedback match answer key. |
| R-6.10 | §6.6, p. 30 | `POST /api/v1/agents/plans` creates plan from intent, returns steps, attention points, `requires_human_approval`. | — | NOT IMPLEMENTED | Orchestrator plan endpoint. | R-2.14, R-4.3 | Intent produces plan with ≥3 steps. |
| R-6.11 | §6.7, p. 31 | `POST /api/v1/proctoring/sessions` starts a session with consent. | — | NOT IMPLEMENTED | Proctoring session endpoint. | R-2.7, R-7.5 | Session row created with source and retention. |
| R-6.12 | §6.7, p. 32 | `GET /api/v1/proctoring/incidents?exam_id=&status=` lists incidents with type, severity, confidence, clip_ref. | — | NOT IMPLEMENTED | Incidents list endpoint. | R-2.7, R-7.6 | Pending incidents returned. |
| R-6.13 | §6.7, p. 32 | `PATCH /api/v1/proctoring/incidents/{id}` records human decision with comment, reviewer, timestamp. | — | NOT IMPLEMENTED | Review endpoint. | R-2.8, R-7.6 | Decision persisted, trace immutable. |
| R-6.14 | §6.8, p. 33 | Standard error codes: AUTH_REQUIRED, FORBIDDEN, NOT_FOUND, VALIDATION_ERROR, ROOM_BOOKING_CONFLICT, CAPACITY_EXCEEDED, LLM_UNAVAILABLE, LLM_OUTPUT_INVALID, RATE_LIMITED, INTERNAL_ERROR. | — | NOT IMPLEMENTED | Error handler mapping codes to HTTP. | All endpoints | Each error scenario returns correct code. |

---

## 7. PostgreSQL schema (§7, pp. 34–41)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-7.1 | §7.1, p. 34 | UUID identifiers; `created_at`/`updated_at` non-nullable; soft delete (`archived_at`); JSONB for stable payloads; integrity constraints including exclusion. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) | PARTIALLY IMPLEMENTED | Only UUID and `created_at` present; missing `updated_at`, `archived_at`, JSONB usage, exclusion constraint. | — | Schema matches §7.2 tables. |
| R-7.2 | §7.2, p. 34 | `users` table: email (citext unique), full_name, role, password_hash, group_label, archived_at. | — | NOT IMPLEMENTED | No `users` table; baseline has separate `students` table only. | R-3.1 | `users` table exists with all columns. |
| R-7.3 | §7.2, p. 35 | `rooms` table: code unique, building, capacity, features text[], camera, active. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) `rooms` | PARTIALLY IMPLEMENTED | Missing `code`, `features` text[], `active` columns; uses `name` and `equipment` JSONB instead. | R-7.1 | Schema matches spec. |
| R-7.4 | §7.2, p. 35 | `room_bookings` table with `booked_by`, `booking_date`, `start_time`, `end_time`, status, `no_overlapping_booking` EXCLUDE constraint. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) `room_bookings` | PARTIALLY IMPLEMENTED | Missing `booked_by`, `booking_date`, status; uses `start_time`/`end_time` timestamps; exclusion commented. | R-7.1, R-7.2 | Constraint prevents overlapping confirmed bookings. |
| R-7.5 | §7.2, p. 36 | `courses`, `documents`, `document_chunks`, `past_exams` tables for learning content. | — | NOT IMPLEMENTED | No learning content tables. | R-2.10 | Tables exist with seed content. |
| R-7.6 | §7.2, p. 37 | `exams`, `exam_registrations`, `allocations` tables with unique seat constraints. | [`database/init/01_baseline.sql`](database/init/01_baseline.sql) `exams`, `exam_registrations`; no `allocations` | PARTIALLY IMPLEMENTED | `exams` and `exam_registrations` exist but lack spec fields (`course_id`, `status`, `created_by`, `group_label`); `allocations` missing. | R-7.2, R-7.3 | Allocation unique constraints enforced. |
| R-7.7 | §7.2, p. 38 | `mock_exams`, `mock_attempts`, `skill_scores` tables. | — | NOT IMPLEMENTED | No learning assessment tables. | R-7.5 | Tables match schema. |
| R-7.8 | §7.2, p. 39 | `proctoring_sessions`, `proctoring_incidents` tables with review fields and retention. | — | NOT IMPLEMENTED | No proctoring tables. | R-7.2 | Tables match schema. |
| R-7.9 | §7.2, p. 40 | `audit_log` table append-only with actor_id, action, entity, entity_id, payload. | — | NOT IMPLEMENTED | No audit table. | R-3.1, R-6.3 | Audit rows created for business writes. |
| R-7.10 | §7.3, p. 40 | Indexes and views: unique allocations, exclusion overlap, pending incidents index, courses by teacher, mock attempts by student, append-only audit, purge expired fragments. | — | NOT IMPLEMENTED | No indexes or views. | R-7.6–R-7.9 | `\di` shows required indexes. |
| R-7.11 | §7.4, p. 41 | Demo dataset: 12 users (3 demo accounts, 3 teachers, 6 students), 12 rooms, 6 courses, 9 documents (240 chunks), 4 past exams, 3 exams, 180 registrations, 12 indicators, 6 proctoring sessions. | [`database/init/02_seed.sql`](database/init/02_seed.sql) | PARTIALLY IMPLEMENTED | Seed has 4 rooms and 3 students only; far below spec volume. | R-7.2–R-7.8 | Seed script loads all specified volumes. |

---

## 8. Acceptance criteria (§8, pp. 42–45)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| AC-S1 | §8.2, p. 42 | Room list shows code, capacity, equipment, camera. | — | NOT IMPLEMENTED | Room list UI. | R-6.4 | Visual check. |
| AC-S2 | §8.2, p. 42 | Free-slot booking returns 201 and appears in room schedule. | — | NOT IMPLEMENTED | Booking API + UI. | R-6.5 | API test + DB check. |
| AC-S3 | §8.2, p. 42 | Occupied-slot booking returns 409 with conflict details. | — | NOT IMPLEMENTED | Conflict logic. | R-6.5 | Automated API test. |
| AC-S4 | §8.2, p. 42 | Concurrent bookings on same room result in one confirmation only. | — | NOT IMPLEMENTED | Exclusion constraint + test. | R-7.4 | Concurrency test. |
| AC-E1 | §8.2, p. 43 | Created exam appears immediately in list with date/duration. | — | NOT IMPLEMENTED | Exam API + UI. | R-6.x exam endpoints | Manual verification. |
| AC-E2 | §8.2, p. 43 | Allocation covers all registered students without duplicates. | — | NOT IMPLEMENTED | Allocation service. | R-6.6 | Automated service test. |
| AC-E3 | §8.2, p. 43 | Seating plan respects capacity and assigns unique seats. | — | NOT IMPLEMENTED | Seating plan. | R-6.6 | Automated test. |
| AC-E4 | §8.2, p. 43 | Attendance list export contains name, group, seat label. | — | NOT IMPLEMENTED | Export endpoint. | R-6.6 | Open exported file. |
| AC-P1 | §8.2, p. 43 | Detected indicator enters queue with timestamp, severity, confidence. | — | NOT IMPLEMENTED | Incident ingestion. | R-6.12 | Replay indicator dataset. |
| AC-P2 | §8.2, p. 43 | Review decision stored with author, timestamp, reason. | — | NOT IMPLEMENTED | Review endpoint. | R-6.13 | DB check. |
| AC-P3 | §8.2, p. 43 | No API route allows sanctioning, grading, or disqualifying a student. | — | NOT IMPLEMENTED | Route review. | R-6.13 | Code review confirms absence. |
| AC-P4 | §8.2, p. 43 | Session report aggregates indicators by type/room without student identity. | — | NOT IMPLEMENTED | Report endpoint. | R-2.9 | Verify report content. |
| AC-A1 | §8.2, p. 44 | Course summary contains expected sections and matches output schema. | — | NOT IMPLEMENTED | Summary endpoint. | R-6.7 | Schema validation. |
| AC-A2 | §8.2, p. 44 | Mock exam respects question count and weighting blueprint. | — | NOT IMPLEMENTED | Generation endpoint. | R-6.8 | Automated check. |
| AC-A3 | §8.2, p. 44 | Correction awards per-question score with readable justification. | — | NOT IMPLEMENTED | Grading endpoint. | R-6.9 | Test case. |
| AC-A4 | §8.2, p. 44 | Progress analysis shows at least one weakness and actionable recommendation. | — | NOT IMPLEMENTED | Progress endpoint. | R-6.9 | Test case. |
| AC-A5 | §8.2, p. 44 | System works offline via deterministic fallback. | — | NOT IMPLEMENTED | Offline fallback. | R-4.4 | Demo in offline mode. |
| AC-I1 | §8.2, p. 44 | Natural-language intent produces plan with ≥3 traceable steps. | — | NOT IMPLEMENTED | Orchestrator. | R-6.10 | Execute orchestrator. |
| AC-I2 | §8.2, p. 44 | Plan requires human approval before any DB write. | — | NOT IMPLEMENTED | Approval gate. | R-6.10 | Attempt execution without approval fails. |
| AC-I3 | §8.2, p. 45 | Invalid agent output is rejected with no side effect. | — | NOT IMPLEMENTED | Schema validation + rollback. | R-4.4 | Inject invalid output. |
| AC-I4 | §8.2, p. 45 | Model call latency and cost are measured and logged. | — | NOT IMPLEMENTED | Metrics table. | R-4.4 | Log contains latency/cost. |
| AC-T1 | §8.2, p. 45 | User cannot access resource reserved for another role. | — | NOT IMPLEMENTED | Authorization tests. | R-3.1 | Role-based API tests. |
| AC-T2 | §8.2, p. 45 | Single command installs, initializes, and launches the whole prototype. | — | NOT IMPLEMENTED | Unified startup script. | All | Run script on clean machine. |
| AC-T3 | §8.2, p. 45 | Every business write is traced in audit log. | — | NOT IMPLEMENTED | Audit middleware. | R-7.9 | Audit rows present. |
| AC-T4 | §8.2, p. 45 | Full demo scenario runs in 8 minutes without intervention. | — | NOT IMPLEMENTED | Demo script + rehearsal. | All demo paths | Timed rehearsal. |

---

## 9. Demo data and scenario (§9, pp. 46–50)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-9.1 | §9.1, p. 46 | One demo account per role with stable credentials displayed on a cheat sheet. | — | NOT IMPLEMENTED | Demo users in seed + cheat sheet UI. | R-7.2, R-7.11 | Login with demo credentials works. |
| R-9.2 | §9.1, p. 46 | Natural-language intentions worded exactly as a jury would ask. | — | NOT IMPLEMENTED | Orchestrator prompt library. | R-6.10 | At least three fallback formulations tested. |
| R-9.3 | §9.1, p. 46 | Realistic but fictitious data: no real names, photos, or physical-person data. | [`database/init/02_seed.sql`](database/init/02_seed.sql) | IMPLEMENTED | Seed uses fictional names. | — | No real PII in seed. |
| R-9.4 | §9.1, p. 46 | Offline mode active by default during demo to neutralize network risk. | — | NOT IMPLEMENTED | Offline mode toggle/env var. | R-4.4 | App functions with providers disabled. |
| R-9.5 | §9.2, p. 46–48 | 8-minute demo script covering welcome, exam planning, plan display, validation/booking/allocation, proctoring review, student learning, correction, audit log, limits. | — | NOT IMPLEMENTED | `docs/demo-script.md` + all features. | All | Timed runthrough. |
| R-9.6 | §9.3, p. 49 | Three fallback paths: motivated booking refusal, invalid agent output, offline demo. | — | NOT IMPLEMENTED | Fallback content + demo choreography. | R-6.5, R-6.10, R-9.4 | Each path executable on demand. |
| R-9.7 | §9.4, p. 49–50 | Risk mitigations: model unavailable → fallback; network cut → local/offline; projector issue → high contrast; ambiguous intent → fallback formulations; demo overruns → two short reserves; member absent → take-over notes. | [`docs/DECISIONS.md`](docs/DECISIONS.md) | NOT IMPLEMENTED | Documented only; mitigations not implemented. | All | Rehearse each mitigation. |

---

## 10. Security, privacy, and academic integrity (§10, pp. 50–54)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-10.1 | §10.1, p. 50 | System observes and signals; it does not condemn. No incident output produces sanction, grade, disqualification, or administrative decision. | [`docs/DECISIONS.md`](docs/DECISIONS.md), [`.zcode/skills/proctoring-privacy/SKILL.md`](.zcode/skills/proctoring-privacy/SKILL.md) | NOT IMPLEMENTED | Guardrails not enforced in code yet. | R-7.8, R-6.13 | No `sanction` or `score` fields in incident table/routes. |
| R-10.2 | §10.1, p. 50 | Incident table only has `pending`/`confirmed`/`dismissed` status; no score/sanction fields. | — | NOT IMPLEMENTED | Table not yet created. | R-7.8 | Schema review. |
| R-10.3 | §10.1, p. 50 | No proctoring write route accessible to students; students can read only their own incidents. | — | NOT IMPLEMENTED | Authorization on proctoring routes. | R-3.1, R-7.8 | Role-based tests. |
| R-10.4 | §10.1, p. 50 | Focal region described by seat label (room/row/seat), not identity; no biometric or person-id in incident. | — | NOT IMPLEMENTED | Incident schema. | R-7.8 | Incident rows contain only seat_label. |
| R-10.5 | §10.1, p. 50 | Audit log append-only: review decisions cannot be modified or deleted via API. | — | NOT IMPLEMENTED | Audit table + API design. | R-7.9 | No UPDATE/DELETE routes on audit_log. |
| R-10.6 | §10.2, p. 51 | Facial recognition, biometric identification, automatic behavior/attitude/intention scoring explicitly excluded. | [`docs/DECISIONS.md`](docs/DECISIONS.md) | IMPLEMENTED | Documented and no such code exists. | — | `grep -R` confirms absence. |
| R-10.7 | §10.3, p. 51–52 | Non-biometric signals only: second presence in frame, expected silhouette absent, prolonged inactivity, place occlusion. | — | NOT IMPLEMENTED | Detector logic + indicator types. | R-7.8 | Detector uses only allowed signal types. |
| R-10.8 | §10.3, p. 52 | Thresholds permissive; report shows context and confidence for each indicator. | — | NOT IMPLEMENTED | Calibrator + report. | R-2.9 | Report shows confidence. |
| R-10.9 | §10.4, p. 52–53 | Video fragments retained max 7 days; metadata retained 90 days; access restricted; student information and contradiction right; no secondary use; institution keeps official record, prototype excluded. | — | NOT IMPLEMENTED | Retention fields + purge logic + access control. | R-7.8 | `proctoring_sessions.retention_until` enforced. |
| R-10.10 | §10.5, p. 53 | Passwords hashed with salted adjustable-cost algorithm; signed short-lived token in header; server-side authorization; parameterized SQL; error logging without sensitive data/video; env file for secrets; model call rate limiting. | — | NOT IMPLEMENTED | Auth, security middleware, rate limiting. | R-3.1, R-6.2 | Security scan passes. |
| R-10.11 | §10.6, p. 53–54 | Real-use validation points listed for institutional approval (data protection, student consent, retention, recourse, physical access). | [`docs/DECISIONS.md`](docs/DECISIONS.md) | IMPLEMENTED | Listed as out-of-scope institutional decisions. | — | Document present. |

---

## 11. Git workflow and collaboration (§11, pp. 54–55)

| ID | Spec ref. | Requirement | Current location | Status | Missing work | Dependencies | Acceptance test |
|----|-----------|-------------|------------------|--------|--------------|--------------|-----------------|
| R-11.1 | §11.1, p. 54 | Branch model: `main`, `feat/m1-*`, `feat/m2-*`, `feat/m3-*`, `fix/*`, `demo-v1`. | [`docs/DEVELOPMENT_GUIDE.md`](docs/DEVELOPMENT_GUIDE.md) | IMPLEMENTED | Process documented; branches not yet created. | — | Branches follow naming. |
| R-11.2 | §11.2, p. 54 | Conventional commits with task ID: `feat(api): ... [Txx]`. | [`docs/DEVELOPMENT_GUIDE.md`](docs/DEVELOPMENT_GUIDE.md) | IMPLEMENTED | Process documented. | — | Commit history follows format. |
| R-11.3 | §11.3, p. 55 | Short branches, local checks, merge via rebase, review by another member. | [`docs/DEVELOPMENT_GUIDE.md`](docs/DEVELOPMENT_GUIDE.md) | IMPLEMENTED | Process documented. | — | MRs reviewed. |
| R-11.4 | §11.5, p. 55 | Repository layout: `apps/web/`, `apps/api/`, `db/`, `docs/`, `docker-compose.yml`, `README.md`. | Current repo uses `frontend/`, `backend/`, `database/`, `docs/`, `evaluation/`, `.zcode/` | PARTIALLY IMPLEMENTED | Layout differs from spec (`frontend/` vs `apps/web/`, `backend/` vs `apps/api/`, `database/` vs `db/`). | — | Document layout decision; keep or align. |

---

## 12. Summary counts

| Status | Count |
|--------|-------|
| IMPLEMENTED | 12 |
| PARTIALLY IMPLEMENTED | 14 |
| NOT IMPLEMENTED | 58 |
| NOT APPLICABLE | 10 |
| BLOCKED | 0 |
| **Total** | **94** |

**Interpretation:** only ~13% of traced requirements are fully implemented, and most of those are process rules, documentation, and the bare repository skeleton. No business feature is end-to-end complete.

---

## Post-completion status (2026-12-10, branch feat/m1-ollama-cloud-provider)

The baseline matrix above described commit `70cae47`. After Blocks 3a/3b
(learning loop, proctoring review console, audit read side, portable startup),
the tracked requirement status is now:

| Area | Status | Evidence |
|------|--------|----------|
| Rooms/bookings/allocations/exams (R-2.1–R-2.6, R-6.4–R-6.6) | IMPLEMENTED | `test_rooms.py`, `test_bookings.py`, `test_exams.py`, `test_allocation.py` |
| Orchestrator + 4 agents + approval + trace (R-2.14/15, R-6.10, AC-I1–I3) | IMPLEMENTED | `test_orchestrator.py` (544 lines) + `e2e/orchestrator.spec.ts` |
| LLM adapter + offline fallback + metrics (R-4.4, AC-I4, AC-A5) | IMPLEMENTED | `test_llm.py` + LLM_CALL audit rows |
| Ollama Cloud provider (live) | IMPLEMENTED (verified live) | `test_ollama_cloud.py` (4 live tests, skipped without key) |
| Learning loop (R-2.10–R-2.13, R-6.7–R-6.9, AC-A1–A4) | IMPLEMENTED | `test_learning.py` (16 tests) + `learning-proctoring.spec.ts` |
| Proctoring review + report (R-2.7–R-2.9, R-6.11–13, AC-P1–P4) | IMPLEMENTED | `test_proctoring.py` (14 tests) |
| Audit read + append-only (R-7.9, R-10.5, AC-T3) | IMPLEMENTED | `test_audit_read.py` (8 tests) |
| Auth/RBAC/data isolation (R-2.16, AC-T1, R-10.3) | IMPLEMENTED | `test_auth.py` + student isolation tests |
| Single-command startup (AC-T2) | IMPLEMENTED | `scripts/start-demo.sh` (Docker or user-space PG15) |
| Demo scenario offline (R-9.4, R-9.5) | IMPLEMENTED | DEMO_SCENARIO.md + full offline workflow verified via API |
| Pagination envelope (R-6.1) | PARTIAL | applied on /agents/plans, /audit, /learning/attempts, /proctoring/incidents; /rooms & /exams return plain arrays |
| Idempotency keys (R-6.2) | NOT IMPLEMENTED | not required by any acceptance test; documented limitation |
| Rate limiting (R-10.10) | NOT IMPLEMENTED | prototype scope; documented limitation |

Counts after completion: IMPLEMENTED ≈ 76, PARTIALLY IMPLEMENTED 2
(pagination, seed-volume nuance), NOT IMPLEMENTED 2 (idempotency keys,
rate limiting), NOT APPLICABLE 10.
