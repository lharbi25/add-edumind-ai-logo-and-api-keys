:
# BASELINE_GAP_ANALYSIS.md

## Executive summary

The current baseline (commit `70cae47`) is a **working skeleton**, not a functionally ready prototype. It contains:

- A runnable Angular 18 + Tailwind frontend that builds and serves.
- A runnable FastAPI backend with two meta endpoints (`/api/v1/health`, `/api/v1/info`).
- A PostgreSQL 15 container with five minimal tables.
- Eight custom Skills and five MCP servers installed and configured.
- Documentation, evaluation templates, and a clean Git history.

However, **no business requirement from the original EduMind AI specification is end-to-end implemented**. Every user-facing feature, every agent, every deterministic business rule, every API contract endpoint, and most database tables remain to be built.

This document groups the gaps by severity and module, identifies blockers, and recommends the order in which to close them during the 48-hour implementation phase.

---

## Gap severity scale

| Severity | Meaning | Count of affected requirements |
|----------|---------|--------------------------------|
| **P0 — Demo-blocking** | Without this, the 8-minute demo cannot be shown. | 22 |
| **P1 — Critical** | Required for a coherent, secure, and reproducible prototype. | 28 |
| **P2 — Important** | Required for completeness, quality, or maintainability. | 22 |
| **P3 — Polish / future** | Improves demo quality but can be cut if time runs out. | 22 |

---

## P0 — Demo-blocking gaps

These gaps must be closed first; they are the minimum viable demo.

### 1. Authentication and roles (R-3.1, R-6.2, R-7.2)

**Gap:** no users table, no login endpoint, no JWT, no role guards.

**Impact:** every other feature requires knowing who is logged in and what they can access. The demo cannot start without logging in.

**Blockers:** none (pure backend + schema work).

**What to build:**
- `users` table matching §7.2 (email citext, password_hash, role, group_label).
- `POST /api/v1/auth/login` returning signed JWT.
- Angular login screen with role selection.
- Route guards for `/admin`, `/teacher`, `/student`.

**Owner:** M2 backend + M1 frontend login screen.

---

### 2. Room inventory and availability (R-2.1, R-6.4, AC-S1)

**Gap:** `rooms` table exists but has wrong columns; no API filter endpoint; no UI.

**Impact:** the first demo step after login is the admin viewing and filtering rooms.

**What to build:**
- Align `rooms` schema to spec: `code`, `building`, `capacity`, `features text[]`, `camera`, `active`.
- `GET /api/v1/rooms?date=&start=&end=&min_capacity=&camera=`.
- Angular room-list component with filters.

**Owner:** M2 schema/API + M1 UI.

---

### 3. Room booking with conflict detection (R-2.2, R-2.3, R-6.5, AC-S2, AC-S3, AC-S4)

**Gap:** no booking endpoint; exclusion constraint is commented out; no conflict logic.

**Impact:** the motivated-refusal fallback path and the exam-planning step both depend on booking.

**What to build:**
- `room_bookings` table matching spec with `booked_by`, `booking_date`, `start_time`, `end_time`, `status`.
- Enable `btree_gist` and the `no_overlapping_booking` EXCLUDE constraint.
- `POST /api/v1/room-bookings` with 409 conflict response.
- Booking form in admin UI.

**Owner:** M2.

---

### 4. Exam creation and student registration (R-2.4, R-6.x, AC-E1)

**Gap:** no exam creation or registration endpoints; `exams` table is missing spec fields.

**Impact:** the orchestrator’s plan needs an exam to reserve rooms for and students to allocate.

**What to build:**
- Align `exams` table: `course_id`, `starts_at`, `duration_min`, `status`, `created_by`.
- `POST /api/v1/exams` and registration endpoints.
- Exam list/create UI.

**Owner:** M2 + M1.

---

### 5. Student allocation and seating plan (R-2.5, R-2.6, R-6.6, AC-E2, AC-E3, AC-E4)

**Gap:** no `allocations` table, no allocation service, no seating plan, no export.

**Impact:** central demo moment: “120 students have a seat and a label.”

**What to build:**
- `allocations` table with unique constraints.
- Deterministic allocation algorithm (balanced load, optional group separation, accessibility reserve).
- `POST /api/v1/exams/{id}/allocate`.
- Seating plan UI and attendance-list export (CSV).

**Owner:** M2 (algorithm) + M1 (UI/export).

---

### 6. Orchestrator and visible plan trace (R-2.14, R-2.15, R-6.10, AC-I1, AC-I2)

**Gap:** no orchestrator, no agent plan endpoint, no plan UI component.

**Impact:** the product’s core differentiator (“agentic but transparent”) cannot be demonstrated.

**What to build:**
- `POST /api/v1/agents/plans` that classifies intent and builds a step list.
- Plan execution trace table or in-memory structure.
- Human approval gate before DB writes.
- Angular plan viewer component (steps, agents, durations, outputs, attention points).

**Owner:** M3 (orchestrator + agents) + M1 (plan viewer).

---

### 7. Proctoring incidents and review queue (R-2.7, R-2.8, R-6.11–R-6.13, AC-P1, AC-P2, AC-P3)

**Gap:** no proctoring tables, no ingestion, no review UI.

**Impact:** the surveillance demo segment cannot happen.

**What to build:**
- `proctoring_sessions` and `proctoring_incidents` tables.
- Ingestion endpoint and non-biometric detector logic on sample clips.
- Review queue UI with decision form.
- Authorization: only admin/teacher can review; students see only own incidents.

**Owner:** M3 (detector + API) + M1 (review console).

---

### 8. Course summary, mock exam, and correction (R-2.10–R-2.13, R-6.7–R-6.9, AC-A1–AC-A4)

**Gap:** no learning tables, no summarization, no mock exam generation, no grading.

**Impact:** the student-side demo segment cannot happen.

**What to build:**
- `courses`, `documents`, `document_chunks`, `past_exams`, `mock_exams`, `mock_attempts`, `skill_scores` tables.
- `/api/v1/learning/*` endpoints.
- LLM prompts for summary, generation, grading.
- Student UI: course summary, mock exam, results, progress.

**Owner:** M3 (LLM + prompts) + M2 (schema/endpoints) + M1 (UI).

---

### 9. Offline deterministic fallback (R-1.2, R-4.4, R-9.4, AC-A5)

**Gap:** no `LLMClient`, no cache, no offline substitute.

**Impact:** demo is at risk if network or API keys fail.

**What to build:**
- `LLMClient` adapter with provider switch (Z.ai / Ollama / offline).
- Deterministic fallback templates for room selection, allocation, summary, and mock exam generation.
- Environment variable to force offline mode.

**Owner:** M3.

---

## P1 — Critical gaps

### 10. Complete PostgreSQL schema alignment (R-7.1–R-7.11)

**Gap:** baseline schema has 5 minimal tables instead of the 14 tables in §7.2.

**Impact:** data model does not support users, courses, allocations, mock exams, proctoring, or audit.

**What to build:** rewrite `database/init/01_baseline.sql` to match §7.2 exactly, then migrate seed data in `02_seed.sql`.

**Owner:** M2.

---

### 11. Audit log (R-6.3, R-7.9, AC-T3, R-10.5)

**Gap:** no `audit_log` table, no middleware.

**Impact:** the final demo segment (audit trail) cannot be shown; also a security gap.

**What to build:**
- `audit_log` table append-only.
- FastAPI dependency or middleware that writes every business POST/PATCH/PATCH.
- Audit log viewer UI.

**Owner:** M2 (API) + M1 (viewer).

---

### 12. Error-code catalogue (R-6.14)

**Gap:** no centralized error handler.

**Impact:** inconsistent error responses; frontend cannot display proper messages or fallback UI.

**What to build:** FastAPI exception handler mapping domain exceptions to `{error: {code, message, details}}`.

**Owner:** M2.

---

### 13. Demo dataset volume (R-7.11, R-9.1)

**Gap:** seed has 4 rooms and 3 students; spec expects 12 users, 12 rooms, 6 courses, 180 registrations, etc.

**Impact:** demo data is too small to show allocation and filtering convincingly.

**What to build:** expand `database/init/02_seed.sql` to spec volumes; include demo accounts per role.

**Owner:** M2.

---

### 14. Security guardrails (R-10.1–R-10.11)

**Gap:** security and privacy rules are documented but not enforced.

**Impact:** risk of accidentally implementing biometric or sanction features; secrets not yet loaded.

**What to build:**
- Enforce no biometric/sanction fields in code review.
- Hash passwords (bcrypt/argon2).
- Validate authorization server-side.
- Use parameterized SQL only.
- Keep secrets in `.env`.

**Owner:** all members; M2 owns auth hash and SQL.

---

### 15. Single-command startup (AC-T2)

**Gap:** no unified startup script or docker-compose for the full stack.

**Impact:** demo setup is manual; team reproduction is slower.

**What to build:** root `docker-compose.yml` or `start-demo.sh` that brings up PostgreSQL, backend, and frontend, runs migrations, and seeds data.

**Owner:** M2.

---

## P2 — Important gaps

### 16. API contract v0 document (R-5.4)

**Gap:** no `docs/api-contract.md`.

**Impact:** team integration depends on a shared contract; mocks cannot be built without it.

**What to build:** freeze `docs/api-contract.md` at H8 with exact payloads.

**Owner:** M2 + M3 (agent payloads).

---

### 17. Frontend mocks for early integration (R-5.5)

**Gap:** no mock JSON files or services consuming them.

**Impact:** M1 cannot work independently before backend is ready.

**What to build:** `frontend/src/assets/mocks/` with JSON for rooms, exams, plans, incidents; services switch between mock and real API via environment flag.

**Owner:** M1.

---

### 18. Progress analysis and recommendations (R-2.13, R-6.9, AC-A4)

**Gap:** no `skill_scores` table or progress endpoint.

**Impact:** learning loop incomplete; demo ending is weaker.

**What to build:** update `skill_scores` after grading; return weak concept + recommendation.

**Owner:** M3.

---

### 19. Session report (R-2.9, AC-P4)

**Gap:** no proctoring session aggregate report.

**Impact:** surveillance demo lacks summary view.

**What to build:** `GET /api/v1/proctoring/reports/{exam_id}` aggregating incidents by type/room without PII.

**Owner:** M2 + M1.

---

### 20. Model call metrics (AC-I4)

**Gap:** no latency/cost logging.

**Impact:** cannot demonstrate cost/latency awareness.

**What to build:** log every `LLMClient.generate()` call with model, duration, token usage, cost.

**Owner:** M3.

---

## P3 — Polish / future gaps

### 21. Repository layout alignment (R-11.4)

**Gap:** spec uses `apps/web/`, `apps/api/`, `db/`; baseline uses `frontend/`, `backend/`, `database/`.

**Impact:** cosmetic; does not affect functionality.

**Recommendation:** document the layout decision and keep the current structure to avoid churn. Do not rename folders mid-hackathon.

**Owner:** team lead.

---

### 22. Demo script and presenter cheat sheet (R-9.5, R-9.6, R-9.7)

**Gap:** no `docs/demo-script.md` or fallback choreography.

**Impact:** demo will be improvised; risk of overrun.

**What to build:** minute-by-minute script with narration, actions, and fallback paths.

**Owner:** all members, coordinated by M1.

---

### 23. Internationalization (R-3.6)

**Gap:** French only.

**Impact:** acceptable per scope; no work required.

---

## Cross-cutting dependencies

Several features share the same prerequisites. The order below minimizes rework:

1. **Schema alignment** (R-7.1–R-7.11) must happen before most endpoints.
2. **Authentication** (R-3.1) must happen before authorization tests.
3. **Rooms API** must happen before booking and allocation.
4. **Orchestrator contract** must happen before plan UI and execution.
5. **LLM adapter + offline fallback** should be built before agent features so demos are resilient.
6. **Audit log** should be added as soon as the first business write exists.

---

## Recommended closure order for the 48 hours

### H0–H2: fix the foundation
- Align PostgreSQL schema to §7.2.
- Expand seed data to spec volumes.
- Implement auth (users, JWT, role guards).
- Add global error handler and audit-log middleware.

### H2–H8: build core deterministic APIs
- Rooms CRUD + filters.
- Room booking with exclusion constraint and 409 conflict.
- Exams CRUD + student registration.
- Allocation service + seating plan + export.
- Freeze API contract v0 and provide frontend mocks.

### H8–H16: admin and student UI
- Login and role-specific navigation.
- Room list, booking form, exam list, allocation view.
- Course summary UI skeleton.

### H16–H26: agentic layer
- LLM adapter with offline fallback.
- Orchestrator + 4 agents (rooms, allocation, proctoring, learning).
- Plan viewer UI.

### H26–H36: proctoring and learning
- Sample clip ingestion and non-biometric detector.
- Review queue UI.
- Mock exam generation, grading, progress.

### H36–H44: integration, demo data, hardening
- End-to-end integration tests.
- Expanded demo dataset and replay script.
- Security scan and dependency audit.
- Single-command startup script.

### H44–H48: rehearsal and closure
- Timed demo rehearsals.
- Fallback-path rehearsals.
- Final commits and demo tag.

---

## Conclusion

The baseline is **ready as a starting point** but **not ready for the demo**. It provides the correct tool versions, a working stack, installed Skills/MCPs, and documentation conventions. The team must treat the first 8 hours as foundation work (schema, auth, core APIs) before any agentic or UI feature can be credible.
