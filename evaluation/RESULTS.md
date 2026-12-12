# RESULTS.md

Use this file to compare the three independent implementations against the agreed criteria.

## How to use

Each member fills in their column in `SCORECARD.csv` and adds notes below.

## Member 1 — Interface (Angular + Tailwind)

- **Status:** Block 0 foundation complete on branch `feat/m1-block0-foundation`
- **Completed:**
  - Angular 18 structure with `core/`, `features/`, `shared/`
  - Login screen with demo credentials
  - Role-based navigation shell (admin/teacher/student)
  - JWT HTTP interceptor + auth/role route guards
  - Admin, teacher, and student dashboard skeletons
  - `ng build` passes; `ng test` passes (3/3)
  - Block 0 verification gaps closed: 16 base tables + 1 view confirmed; auth tests extended
- **Blocked on:** nothing
- **Notes:** Ready to start Block 1 core admin UI against real API.

## Member 2 — Socle applicatif (FastAPI + PostgreSQL)

- **Status:** baseline initialized
- **Completed:**
- **Blocked on:**
- **Notes:**

## Member 3 — IA et systèmes agentiques

- **Status:** baseline initialized
- **Completed:**
- **Blocked on:**
- **Notes:**

:
## Cross-cutting tests

| Test | Result | Evidence |
|------|--------|----------|
| Frontend builds | OK | `ng build` succeeded |
| Frontend unit tests | OK | `npx ng test --watch=false --browsers=ChromeHeadless` — 3 passed |
| Backend starts | OK | `/api/v1/health` returned ok |
| Backend tests | OK | `uv run pytest` — 31 passed |
| Database connects | OK | PostgreSQL 15 container accepting connections |
| Schema matches §7.2 | OK | 16 base tables + 1 view + EXCLUDE constraint verified by `tests/test_db.py` |
| Seed volumes | OK | 132 users (12 named + 120 generated), 12 rooms, 6 courses, 243 chunks, 3 exams, 180 registrations, 12 incidents |
| Auth/RBAC | OK | JWT login, role guards, audit logging, expired/invalid tokens, demo accounts tested |
| LLM offline fallback | OK | `LLMClient(mode="offline")` returns deterministic plan/summary/mock-exam/grade |
| Development startup scripts | OK | `start-dev.sh`/`start-dev.ps1` created; component health verified |
| MCP servers work | OK | All five tool-tested |
| Original spec read completely | OK | 55-page `EduMind_AI_Plan_Execution_48h.docx` extracted and read |
| Requirements traceability matrix | OK | 94 requirements traced in `docs/REQUIREMENTS_TRACEABILITY.md` |
| Gap analysis | OK | `docs/BASELINE_GAP_ANALYSIS.md` identifies 22 P0 demo-blocking gaps |
| Technical compatibility report | OK | `docs/TECHNICAL_COMPATIBILITY.md` covers stack, auth, proctoring, offline fallback |
| 48-hour roadmap | OK | `docs/IMPLEMENTATION_ROADMAP_48H.md` revised for independent implementation |
| Demo scenario | OK | `docs/DEMO_SCENARIO.md` — 8-minute offline scenario |
| Acceptance tests | OK | `docs/ACCEPTANCE_TESTS.md` — per-feature backend/frontend/DB tests |
| Team reproduction guide | OK | `docs/TEAM_REPRODUCTION_GUIDE.md` — 3 independent copies |
| Z.ai live request | Pending | Waiting for API key |
| Ollama Cloud live request | Pending | Waiting for API key + model ID |

## Baseline validation summary

- **Spec alignment:** the current baseline (commit `8454a0d`) is a working skeleton. Block 0 closes schema, seed, auth, audit log, LLM client, and Angular shell.
- **Demo readiness:** Block 0 is complete. The next block (H4–H12) must close rooms, bookings, exams, and allocation APIs so the admin flow can run end-to-end.
- **Major blockers resolved in Block 0:**
  1. Authentication and role system implemented and tested.
  2. Database schema aligned to §7.2 with 16 tables and EXCLUDE constraint.
  3. Offline LLM client with deterministic fallback implemented.
  4. Angular login + role navigation shell implemented.
- **Remaining blockers for demo:**
  1. Rooms/booking/exams/allocation APIs and UI.
  2. Orchestrator + plan viewer.
  3. Proctoring review console.
  4. Student learning loop UI.
  5. Single-command startup script and 8-minute rehearsal.
- **Compatibility issues:**
  - Node.js 24 is unsupported by Angular 18; recommend Node 20 LTS.
  - 68 npm audit warnings inherited from Angular 18 ecosystem; avoid forced upgrades.
  - Plain `psycopg` requires system libpq; switched to `psycopg[binary]` for cross-platform reproducibility.
- **Privacy/security:** guardrails are documented and enforced in schema (no biometric/sanction fields). No facial recognition/biometric code exists. Secrets live in `.env` only.
## Block 1 — Core deterministic APIs and admin UI

- **Status:** complete on branch `feat/m1-block1-core-apis`
- **Completed:**
  - Reuse assessment extended for rooms, bookings, exams, allocation, admin UI (`docs/REUSE_REGISTER.md`).
  - FastAPI routers: rooms, bookings, exams, allocations — all wired into `main.py`.
  - PostgreSQL EXCLUDE constraint used for conflict-safe booking creation with row-level locking.
  - Deterministic student allocation, seating plan, and CSV attendance export.
  - API contract frozen in `docs/api-contract.md` v0.
  - Angular admin rooms/exams pages backed by real API; login navigation fixed to wait for `/auth/me`.
  - Playwright E2E spec verifies login, room list, building filter, and exam list.
- **Cross-cutting tests:**

| Test | Result | Evidence |
|------|--------|----------|
| Backend tests | OK | `uv run pytest` — 48 passed |
| Frontend unit tests | OK | `npx ng test --watch=false --browsers=ChromeHeadless` — 7 passed |
| Frontend build | OK | `npx ng build` succeeded |
| Playwright E2E | OK | `npx playwright test` — 3 passed |
| API contract | OK | `docs/api-contract.md` v0 matches actual endpoints |
| Database conflict safety | OK | `tests/test_bookings.py::test_concurrent_bookings_one_wins` |
| CSV export | OK | `tests/test_allocation.py::test_attendance_csv` |
| Reuse register | OK | Block 1 entries recorded |

- **Remaining blockers for demo:**
  1. Orchestrator + plan viewer. → delivered in Block 2.
  2. Proctoring review console.
  3. Student learning loop UI.
  4. Single-command startup script and 8-minute rehearsal.
- **Next action:** begin Block 2 (H13–H20): agentic orchestrator and plan viewer.

---

## Block 1 handoff verification (start of Block 2)

Performed before any Block 2 change, on commit `080ab5e` (branch `feat/m1-block1-core-apis`).

| Check | Result | Evidence |
|-------|--------|----------|
| Git branch / commit / working tree | OK | `feat/m1-block1-core-apis` @ `080ab5e`, clean working tree |
| Migration / schema consistency | OK | 16 §7.2 tables + 1 view; ORM models match `information_schema` |
| Booking conflict under concurrency | OK | `tests/test_bookings.py::test_concurrent_bookings_one_wins` — exactly one 201, one 409; `no_overlapping_booking` EXCLUDE constraint present |
| Allocation — capacity | OK | `alloc_over_capacity` = 0 |
| Allocation — duplicate assignments | OK | `dup_seats` = 0 (unique on `exam_id, room_id, seat_label`) |
| Allocation — registration eligibility | OK | `orphan_allocations` = 0 (every allocation matches a registration of the same exam) |
| Allocation — role eligibility | OK | `alloc_for_nonstudent` = 0 |
| Seating plan consistency | OK | `tests/test_allocation.py::test_seating_plan` — seats sum = allocated students |
| RBAC on sensitive routes | OK | admin/teacher/student probe: `/users` 200/403/403, `/exams` 200 (teacher) / 403 (student), `POST /room-bookings` 403 (student), anonymous 401 |
| Audit coverage of sensitive writes | OK | `audit_log` contains `BOOKING_CREATED`, `EXAM_CREATED`, `STUDENTS_REGISTERED`, `ALLOCATION_CREATED`; no router exposes an update/delete on `audit_log` |
| Playwright count vs reported scenarios | Explained | 3 test cases, 4 reported scenarios |

**Explanation of the Playwright discrepancy.** The Block 1 handoff reported "3 passed" while listing four scenarios (login, room list, exam list, building filter). The login is a `beforeEach` fixture, not a test case: it is executed before each of the three cases and asserts that the session reaches `/admin`. `npx playwright test --list` confirms `Total: 3 tests in 1 file`. The four scenarios are therefore covered by three test cases, with the login exercised three times. No defect.

**Conclusion:** no critical regression in the Block 1 baseline. Block 2 started from a sound base.

---

## Block 2 — Agentic orchestrator and plan viewer

- **Status:** complete on branch `feat/m1-block2-orchestrator`
- **Completed:**
  - Orchestrator: deterministic intent router, agent selection, ordered plan, supervised execution, dependency resolution, savepoint isolation, full execution trace.
  - Four specialized agents with explicit responsibilities and validated outputs: `room_agent`, `allocation_agent`, `proctoring_agent`, `learning_agent`.
  - Human approval gate: the plan stops at `awaiting_approval`; write steps are materialised only after an explicit human decision, and a refusal materialises the denied steps as `rejected`.
  - Tool allowlist: 12 deterministic tools, each declaring the agents allowed to call it.
  - Guardrails: schema validation of every agent output (`LLM_OUTPUT_INVALID`), plan/database consistency check (`PLAN_INCONSISTENT`), motivated refusal of a conflicting booking, explicit refusal of any disciplinary conclusion by the proctoring agent.
  - Latency and cost of every model call measured and written to `audit_log` (`LLM_CALL`).
  - Angular plan viewer at `/orchestrator`: request form, ordered steps with agent/status/duration/output, attention points, approval and execution actions, execution trace.
  - `agent_plans` table added to the schema (17 tables + 1 view); `database/reset.sh` recreates a reproducible demo database.
  - Block 1 booking and allocation rules extracted into `backend/src/backend/services/` so the REST API and the agents share one implementation (behaviour unchanged — the 48 Block 0/1 tests still pass).
- **Cross-cutting tests:**

| Test | Result | Evidence |
|------|--------|----------|
| Backend tests | OK | `uv run pytest` — 70 passed (48 Block 0/1 + 22 Block 2) |
| Frontend unit tests | OK | `npx ng test --watch=false --browsers=ChromeHeadless` — 13 passed |
| Frontend build | OK | `npx ng build` succeeded |
| Playwright E2E | OK | `npx playwright test` — 5 passed (3 Block 1 + 2 Block 2) |
| Browser verification | OK | `frontend/gui-test-screenshots/orchestrator-{1..4}-*.png` (request, plan, approved, completed) |
| API contract | OK | `docs/api-contract.md` v1 matches the actual endpoints |
| Reuse register | OK | Block 2 entries recorded, no new dependency |
| Offline operation | OK | `test_orchestrator_works_offline_without_api_keys` — `LLMClient._call_provider` is patched to fail; the plan is still built |

- **Known limitations:**
  1. The learning agent implements `summarize_course` only; the mock exam, grading and progression actions belong to the student learning loop (Block 3).
  2. The plan viewer does not poll: the trace is refreshed by reloading the plan.
  3. The cost figure is an estimate (4 characters per token) and not a billing statement.
  4. The `agent_plans` table is an addition to the §7.2 schema; it is documented in `docs/DECISIONS.md`.
- **Remaining blockers for demo:**
  1. Proctoring review console.
  2. Student learning loop UI.
  3. Single-command startup script and 8-minute rehearsal.
- **Next action:** Block 3 — proctoring review console and student learning loop.

---

## Ollama Cloud provider (online mode)

- **Status:** configured and verified against the live endpoint.
- **Configuration:** `LLM_MODE=ollama`, `OLLAMA_CLOUD_BASE_URL=https://ollama.com/v1`,
  `OLLAMA_CLOUD_MODEL=glm-5.3-flash`, key read from `OLLAMA_CLOUD_API_KEY` in
  `backend/.env` (git-ignored, never committed).
- **Model identifier verified** with `GET https://ollama.com/v1/models` — the
  account exposes 27 models; `glm-5.3-flash` answers in ~1 s and returns strict
  JSON.
- **Defects found and fixed in the existing adapter** (the `ollama` mode had
  never worked):
  1. `LLMClient` hardcoded the model to `"default"` → now `LLMConfig.model_for()`.
  2. `LLMConfig` had no `ollama_cloud_base_url` attribute → the call raised
     `AttributeError` and silently fell back to the offline substitute.
  3. The JSON schema was only a cache key and never reached the model → it is
     now appended to the prompt, so the answers validate.
  4. `LLMClient` captured the mode at import time → the mode is now resolved
     per call, so switching `LLM_MODE` takes effect without a rebuild.
- **Guardrail kept:** in online mode the model fills the declared narrative
  fields only; the facts (rooms, seats, coverage) still come from the
  deterministic tools.
- **Tests:**

| Test | Result | Evidence |
|------|--------|----------|
| Connectivity script | OK | `uv run python scripts/check_ollama_cloud.py` — 27 models, model present, completion 1 000 ms, 32/51 tokens, strict JSON |
| Live provider tests | OK | `EDUMIND_RUN_LIVE_PROVIDER_TESTS=1 uv run pytest tests/test_ollama_cloud.py` — 4 passed |
| Offline suite unchanged | OK | `uv run pytest -q` — 70 passed, 4 skipped (the live tests are opt-in) |
| Online plan, approval and execution | OK | plan `awaiting_approval` → `approved` → `completed`, 10/10 steps succeeded against the live provider |
| Frontend unit / build / E2E | OK | 13 passed · build OK · 5 Playwright passed |
| Secret hygiene | OK | `git grep` finds the key in no tracked file; `backend/.env` is ignored |

---

## Member 1 — final completion run (2026-12-10, sandbox verification)

Environment: Linux sandbox, user-space PostgreSQL 15.19 (no Docker), Python 3.11 (uv), Node 24, Chromium 159.

| Check | Result | Evidence |
|-------|--------|----------|
| Backend tests | **113 passed, 4 skipped** (`uv run pytest`) | skipped = Ollama live tests (no API key — offline by design) |
| Frontend build | OK | `ng build` completes |
| Frontend unit tests | **25/25 SUCCESS** | `ng test --browsers=ChromeHeadless` |
| Playwright E2E | **11/11 passed** | admin-flow (3), orchestrator (2+), learning/proctoring/audit (6) |
| DB integrity | OK | 16 tables + EXCLUDE constraint verified by `test_db.py` |
| Offline orchestrator workflow | OK | plan(6 steps)→approve→execute: create_exam/book_rooms/apply_allocation/open_sessions all succeeded, LLM_MODE=offline |
| Learning loop | OK | summary grounded, blueprint 10Q, grading 6/14 with justifications, weaknesses, recommendation, progress |
| Proctoring privacy | OK | no identity in queue, comment required, no sanction route, report aggregated |
| Audit trail | OK | LOGIN/PLAN_*/BOOKING_CREATED/INCIDENT_REVIEWED/LLM_CALL rows present, read-only surface |

### Remaining known limitations
- Idempotency-key middleware (§6.1) not implemented; retry-safe creation is out of prototype scope.
- Model-call rate limiting (§10.5) not implemented.
- /rooms and /exams lists return plain arrays (no {total, items} envelope) — documented in traceability.
- The seeded demo video clips are referenced paths only (no real media files); incidents are seeded rows.
