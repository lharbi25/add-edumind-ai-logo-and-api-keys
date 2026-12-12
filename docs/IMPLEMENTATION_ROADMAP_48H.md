# IMPLEMENTATION_ROADMAP_48H.md

## Important note on team organization

The EduMind AI hackathon rule is that **all three members must independently develop the complete project from the same validated baseline**. The original specification labels (M1 = Interface, M2 = Socle applicatif, M3 = IA) are kept only as **quality leads** for a given layer. They do **not** own exclusive modules.

- **Member 1 (M1)** — Interface lead: owns Angular + Tailwind quality, UI consistency, and demo flow.
- **Member 2 (M2)** — Socle applicatif lead: owns PostgreSQL schema, FastAPI contracts, and reproducibility.
- **Member 3 (M3)** — IA lead: owns LLM adapter, agents, orchestrator, and offline fallback.

**Every member must be able to run, demo, and explain the full stack end-to-end.**

---

## Roadmap principles

1. **One baseline, three independent copies.** Every member branches from the same commit `8454a0d` and builds the complete stack. Merge frequently, but each copy must remain runnable on its own.
2. **Dependency-aware sequence.** Foundation (schema + seed) → auth/RBAC → audit logging → LLMClient + offline fallback → Angular structure/login/role navigation → core deterministic workflows → agentic layer → demo hardening.
3. **Acceptance tests for every feature.** No feature is "done" until it has at least one backend pytest, one frontend unit/integration test, and one DB-level assertion where applicable.
4. **Demo-defined, offline-first.** The 8-minute demo is a single coherent scenario. It must run with `LLM_MODE=offline` and without live AI API keys.
5. **Reuse-before-build.** Search the existing baseline before adding new files; keep the `frontend/`, `backend/`, `database/` layout.
6. **No destructive upgrades.** Angular 18, FastAPI 0.166, PostgreSQL 15, Python 3.11.

---

## Global dependency graph

```
schema + seed (H0–H4)
   │
   ├── auth/RBAC (H0–H4)
   │     └── audit logging (H2–H4)
   │
   ├── LLMClient + offline fallback (H0–H4)
   │     └── agents/orchestrator (H8–H16)
   │
   ├── core APIs: rooms, bookings, exams, allocation (H2–H12)
   │     └── Angular structure + login + role nav (H0–H8)
   │           └── UI integration for admin/teacher/student (H8–H20)
   │
   ├── proctoring + learning APIs (H12–H20)
   │     └── proctoring review console + learning UI (H16–H26)
   │
   └── demo scenario + acceptance suite (H26–H44)
```

---

## Block 0 — H0 to H4: alignment and foundation

**Goal:** every member has a runnable independent copy with the full spec schema, seed data, auth, audit log, and offline LLM client skeleton.

### All members (in parallel, on independent copies)

1. **Branch from baseline.**
   - `git checkout 8454a0d`
   - `git checkout -b feat/<member>-foundation`
2. **Rewrite `database/init/01_baseline.sql`.**
   - Match §7.2 exactly: `users`, `rooms`, `room_bookings`, `courses`, `documents`, `document_chunks`, `past_exams`, `exams`, `exam_registrations`, `allocations`, `mock_exams`, `mock_attempts`, `skill_scores`, `proctoring_sessions`, `proctoring_incidents`, `audit_log`.
   - Enable `btree_gist` and add `no_overlapping_booking` EXCLUDE constraint.
   - Add `created_at`, `updated_at`, `archived_at`, JSONB payload columns, required indexes.
3. **Expand `database/init/02_seed.sql`.**
   - Spec volumes: 12 users (3 demo accounts + 3 teachers + 6 students), 12 rooms, 6 courses, 9 documents (~240 chunks), 4 past exams, 3 exams, 180 registrations, 12 incidents, 6 proctoring sessions.
   - Stable demo credentials per role.
4. **Implement auth/RBAC.**
   - `users` table with `citext` email, `password_hash`, `role`, `group_label`.
   - `POST /api/v1/auth/login` returning signed 8-hour JWT.
   - FastAPI role dependencies (`require_admin`, `require_teacher`, `require_student`).
   - Password hashing (bcrypt/argon2); no plaintext passwords.
5. **Implement audit logging.**
   - `audit_log` append-only table (`actor_id`, `action`, `entity`, `entity_id`, `payload`, `created_at`).
   - Middleware/dependency that writes every business POST/PATCH/DELETE.
   - No UPDATE/DELETE routes on `audit_log`.
6. **Implement `LLMClient` skeleton + offline fallback.**
   - `backend/src/backend/llm/client.py` — provider switch (Z.ai / Ollama / offline) via `.env`.
   - `backend/src/backend/llm/fallback.py` — deterministic templates for room selection, allocation, summary, mock exam generation, grading.
   - `backend/src/backend/llm/cache.py` — local response cache by request fingerprint.
   - `backend/src/backend/llm/config.py` — provider settings from `.env`.
7. **Bootstrap Angular structure and login.**
   - Folders: `src/app/core/`, `src/app/features/admin/`, `src/app/features/teacher/`, `src/app/features/student/`, `src/app/features/proctoring/`, `src/app/features/agent-plan/`, `src/app/shared/`.
   - Login screen, role-based navigation shell, route guards for `/admin`, `/teacher`, `/student`.
   - HTTP interceptor for JWT and global error display.
8. **Acceptance tests for this block.**
   - DB: `docker compose up` recreates full schema + seed; EXCLUDE constraint prevents overlap.
   - Backend: `uv run pytest` — login returns token; role guards reject cross-role access; audit row created on business write.
   - Frontend: `ng test --watch=false --browsers=ChromeHeadless` — login component renders; guard redirects anonymous users.

### Cross-member sync (H4, 30 min)

- Each member demonstrates their copy: schema loads, login returns token, `LLMClient.generate()` works offline.
- Agree on final table/column names; M2 lead records any schema arbitrage in `docs/DECISIONS.md`.
- Agree on demo user credentials and role labels.

### Definition of done (Block 0)

| Check | Evidence |
|-------|----------|
| Schema matches §7.2 | `psql` \dt shows 16 tables (17 since Block 2, which adds `agent_plans`); EXCLUDE constraint active |
| Seed loads with spec volumes | `docker compose up` exits 0; counts match |
| Login returns signed JWT | pytest passes |
| Role guards enforce access | RBAC tests pass |
| Audit log writes every business POST/PATCH | DB check |
| Offline LLM client returns deterministic text | pytest passes |
| Angular login + role shell renders | `ng build` + `ng test` pass |

---

## Block 1 — H4 to H12: core deterministic APIs, contract, and mocks

**Goal:** rooms, bookings, exams, allocation work deterministically; API contract v0 is frozen; frontend has mocks so UI work stays independent.

### All members (in parallel, on independent copies)

1. **Implement core backend APIs.**
   - `GET /api/v1/rooms?date=&start=&end=&min_capacity=&camera=` with availability slots.
   - `POST /api/v1/room-bookings` with 409 conflict response including conflicting window.
   - `POST /api/v1/exams` and registration endpoints.
   - `POST /api/v1/exams/{id}/allocate` deterministic algorithm (balanced load, group separation optional, accessibility reserve).
   - `GET /api/v1/exams/{id}/seating-plan`.
   - `GET /api/v1/exams/{id}/attendance-list` CSV export.
   - Global error handler mapping domain exceptions to `{error: {code, message, details}}` with codes: `AUTH_REQUIRED`, `FORBIDDEN`, `NOT_FOUND`, `VALIDATION_ERROR`, `ROOM_BOOKING_CONFLICT`, `CAPACITY_EXCEEDED`, `LLM_UNAVAILABLE`, `LLM_OUTPUT_INVALID`, `RATE_LIMITED`, `INTERNAL_ERROR`.
2. **Freeze `docs/api-contract.md` v0 at H8.**
   - Exact request/response payloads, status codes, role requirements for every endpoint above.
3. **Create frontend mocks and services.**
   - `frontend/src/assets/mocks/rooms.json`, `exams.json`, `plans.json`, `incidents.json`.
   - Services switch between mock and real API via environment flag.
4. **Build shared component library (Tailwind only).**
   - Button, input, select, card, table, modal, toast.
5. **Build admin UI pages against mocks first.**
   - Room list with filters.
   - Booking form + conflict display.
   - Exam list + creation.
   - Allocation run button + seating-plan viewer.
   - Attendance-list export button.
6. **Acceptance tests for this block.**
   - Backend: conflict detection, concurrent booking exclusion, allocation coverage/unique seats, capacity overflow error code, CSV export content.
   - Frontend: components render; room list filters work against mocks; allocation button calls service.
   - DB: EXCLUDE constraint test; allocation unique seat constraint.

### Cross-member sync (H8, 30 min)

- Contract v0 is frozen; all three copies must implement the same payloads.
- Each member runs their own backend test suite and demonstrates one admin flow.

### Definition of done (Block 1)

| Check | Evidence |
|-------|----------|
| All core admin APIs tested | `uv run pytest` passes |
| API contract v0 committed | `docs/api-contract.md` exists |
| UI pages render against mocks | `ng test` passes |
| Error-code catalogue returns correct codes | automated tests |

---

## Block 2 — H12 to H20: admin/teacher/student UI on real APIs + orchestrator

**Goal:** login → admin room booking → exam creation → allocation → seating plan works end-to-end on real data; orchestrator returns a visible, approvable plan.

### All members (in parallel, on independent copies)

1. **Switch admin services from mocks to real API** for rooms, bookings, exams, allocation.
2. **Implement teacher UI.**
   - Course list, document upload, document chunking progress display.
3. **Implement student dashboard skeleton.**
   - Available courses, upcoming exams, quick actions.
4. **Implement orchestrator + 4 agent tools.**
   - `POST /api/v1/agents/plans` classifies intent and returns a structured plan with steps, agents, durations, outputs, attention points, `requires_human_approval`.
   - Agent tool wrappers: `select_rooms`, `propose_allocation`, `verify_coverage`, `summarize_course`, `generate_mock_exam`, `grade_mock_exam`.
   - Plan execution engine with human-approval gate: no DB writes until approved.
   - Schema validation for every agent output; invalid outputs rejected with no side effect.
5. **Build plan viewer UI.**
   - Steps with status, duration, output, attention points, approve/decline buttons.
6. **Acceptance tests for this block.**
   - Backend: orchestrator produces ≥3 traceable steps; execution without approval fails; invalid output is rejected; approved plan triggers DB writes.
   - Frontend: plan viewer renders steps; approve button calls execution endpoint.
   - DB: plan execution writes audit rows.

### Cross-member sync (H16, 30 min)

- Demo first end-to-end flow on each copy: login → create exam → allocate → view seating plan.
- Identify contract mismatches and fix immediately.

### Definition of done (Block 2)

| Check | Evidence |
|-------|----------|
| Admin flows end-to-end on real data | manual + automated run |
| Orchestrator returns plan with ≥3 steps | pytest |
| Approval gate blocks unapproved DB writes | pytest |
| Invalid agent output rejected, no side effect | pytest |
| Plan viewer renders real plan | `ng test` |

---

## Block 3 — H20 to H30: proctoring, learning loop, and progress

**Goal:** proctoring review console and learning loop (summary, mock exam, grading, progress) work with offline fallback.

### All members (in parallel, on independent copies)

1. **Implement proctoring backend.**
   - `proctoring_sessions`, `proctoring_incidents` tables with retention fields.
   - `POST /api/v1/proctoring/sessions` with consent.
   - `GET /api/v1/proctoring/incidents?exam_id=&status=` (5-second polling).
   - `PATCH /api/v1/proctoring/incidents/{id}` records decision + comment + reviewer + timestamp (immutable).
   - Non-biometric detector on sample clips: second presence, silhouette absent, prolonged inactivity, place occlusion.
   - `GET /api/v1/proctoring/reports/{exam_id}` aggregate by type/room without PII.
   - Retention/purge job for expired fragments.
2. **Implement learning backend.**
   - `courses`, `documents`, `document_chunks`, `past_exams`, `mock_exams`, `mock_attempts`, `skill_scores` endpoints.
   - `POST /api/v1/learning/summarize` returns key_concepts, qa, flashcards, sources, generation metadata.
   - `POST /api/v1/learning/mock-exams` generates mock exam from past exams.
   - `POST /api/v1/learning/mock-exams/{id}/grade` grades answers, returns score, per-question feedback, weaknesses, recommendation.
   - Progress analysis updates `skill_scores`.
3. **Implement proctoring review console UI.**
   - Incident queue with severity; sample clip placeholder; decision form; 5-second polling.
4. **Implement student learning UI.**
   - Course summary display; mock exam page with timer; results/correction page; hand-drawn SVG progress chart.
5. **Acceptance tests for this block.**
   - Backend: incident ingestion creates queue row; review decision immutable; report aggregates without identity; summary/grading validate Pydantic schemas; progress returns weakness + recommendation.
   - Frontend: review queue polls; mock exam timer submits; results page shows feedback.
   - DB: incident statuses limited to `pending`/`confirmed`/`dismissed`; no sanction/grade fields.

### Cross-member sync (H26, 30 min)

- Privacy guardrail review: confirm no biometric or sanction fields exist in any copy.
- Offline fallback end-to-end test on all three copies.

### Definition of done (Block 3)

| Check | Evidence |
|-------|----------|
| Proctoring API tested; review decisions immutable | pytest |
| Learning summary/grading works offline | pytest |
| Progress analysis returns weakness + recommendation | pytest |
| Review console and learning UI render real data | `ng test` + manual |
| Privacy guardrails enforced | schema review + `grep` |

---

## Block 4 — H30 to H38: single demo scenario, integration tests, and hardening

**Goal:** one coherent 8-minute demo scenario runs reproducibly in offline mode; all acceptance tests pass; single-command startup works.

### All members (in parallel, on independent copies)

1. **Implement the single 8-minute demo scenario.**
   - Narration, actions, clicks, timing, verification points.
   - No live AI API; `LLM_MODE=offline` enforced.
   - Scenario: welcome → admin plans an exam via orchestrator → booking conflict fallback → approved plan books rooms and allocates students → proctoring review of pre-recorded incidents → student requests course summary and takes a mock exam → audit log shown → ethical limits summarized.
2. **Complete demo dataset.**
   - Stable demo accounts, 120-student exam, pre-recorded incidents with review decisions, sample course + mock exam.
3. **Implement single-command startup.**
   - Root `docker-compose.yml` or `start-demo.sh`/`start-demo.ps1` that brings up PostgreSQL, runs migrations/seed, starts backend, serves frontend.
4. **Add audit-log viewer UI.**
5. **Run full acceptance suite.**
   - Backend: `uv run pytest`.
   - Frontend: `ng test --watch=false --browsers=ChromeHeadless`.
   - E2E: Playwright script for the demo scenario (optional but recommended).
6. **Security scan.**
   - No secrets in repo; `npm audit` and `pip-audit` if available; review for biometric/sanction code.

### Cross-member sync (H34, 45 min)

- Full demo run-through on a clean environment for each copy.
- Time each run; cut or simplify if >8 minutes.

### Definition of done (Block 4)

| Check | Evidence |
|-------|----------|
| Demo scenario script committed | `docs/DEMO_SCENARIO.md` |
| Demo runs in ≤8 minutes offline | timed rehearsal |
| Single-command startup works | clean machine test |
| All acceptance tests pass | pytest + ng test |
| No secrets, no biometric/sanction code | scan report |

---

## Block 5 — H38 to H46: rehearsals, fallback paths, and final integration

**Goal:** the demo is reliable; three fallback paths are rehearsed; each member can demo independently.

### All members (in parallel, on independent copies)

1. **Rehearse the 8-minute demo until each member can run it in <8 minutes.**
2. **Rehearse three fallback paths.**
   - Motivated booking refusal (409 conflict with details).
   - Invalid agent output (schema validation rejects with no DB write).
   - Offline demo (LLM providers disabled, deterministic fallback active).
3. **Polish UI states:** loading, empty, error, network error, action-in-progress.
4. **Projector-ready contrast, minimum 14 pt text, responsive layout.**
5. **Update `evaluation/SCORECARD.csv` and `evaluation/RESULTS.md` per member.**
6. **Create `demo-v1` tag on each copy when Block 5 is done.**

### Cross-member sync (H42, 30 min)

- Each member runs their full demo once for the others.
- Compare scorecards; align on any last-minute scope cuts.

### Definition of done (Block 5)

| Check | Evidence |
|-------|----------|
| Each member demos in <8 minutes | timed runs |
| Three fallback paths executable | recorded in `docs/DEMO_SCENARIO.md` |
| `demo-v1` tag exists | git tag |
| Scorecards updated | `evaluation/SCORECARD.csv` |

---

## Block 6 — H46 to H48: final delivery and closure

**Goal:** deliver the demo and close the repository.

### All members

1. **Final technical check (H46–H47).**
   - PostgreSQL container up.
   - Backend `uvicorn` running.
   - Frontend served.
   - `LLM_MODE=offline` enabled.
   - Demo credentials visible on cheat sheet.
2. **Demo delivery (H47–H48).**
3. **Post-demo closure.**
   - Final commit any fixes.
   - Fill `evaluation/RESULTS.md` and `evaluation/SCORECARD.csv`.
   - Update `docs/DECISIONS.md` with any last-minute arbitrages.
   - Push `main` and `demo-v1` tag to shared remote.

---

## Risk-adjusted fallback plan

If a member falls behind, they drop features in this order on their own copy (never drop security or privacy guardrails):

1. **P3 polish:** advanced progress charts, presenter cheat-sheet extras, alternate export formats.
2. **P2 nice-to-haves:** session report aggregates, model-call cost dashboard, audit-log advanced filters.
3. **P1 secondary:** attendance-list export variety (keep CSV only), additional mock-exam blueprint types.
4. **Never drop:** authentication, room booking conflict, allocation, plan viewer, review queue, offline fallback, privacy constraints, audit log, acceptance tests for every delivered feature.

---

## Definition of done per block

| Block | Definition of done |
|-------|--------------------|
| H0–H4 | Schema + seed match spec; auth + RBAC tested; audit log writes; offline LLM client works; Angular login shell renders; each member has a runnable copy. |
| H4–H12 | Core deterministic APIs tested and documented; frontend uses mocks; error-code catalogue complete. |
| H12–H20 | Admin/teacher/student flows end-to-end on real data; orchestrator + approval gate tested; plan viewer renders. |
| H20–H30 | Proctoring and learning loops functional offline; review console and learning UI real; privacy guardrails verified. |
| H30–H38 | Single 8-minute offline demo scenario committed; demo dataset complete; single-command startup; all tests pass. |
| H38–H46 | Each member demos in <8 min; fallback paths rehearsed; `demo-v1` tag. |
| H46–H48 | Demo delivered; repository closed and tagged. |

---

## Key files to keep updated

- `docs/DECISIONS.md` — every technical arbitrage.
- `docs/api-contract.md` — contract v0 at H12.
- `docs/DEMO_SCENARIO.md` — minute-by-minute demo.
- `docs/ACCEPTANCE_TESTS.md` — per-feature tests.
- `docs/TEAM_REPRODUCTION_GUIDE.md` — how each member reproduces the project.
- `evaluation/RESULTS.md` — cross-member test results.
- `evaluation/SCORECARD.csv` — acceptance tracking.
- `AGENTS.md` — update if engineering rules change.
