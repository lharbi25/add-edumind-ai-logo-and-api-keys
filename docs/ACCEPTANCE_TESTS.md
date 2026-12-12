# ACCEPTANCE_TESTS.md

## Test philosophy

Every feature delivered during the 48-hour phase must have at least one test in each applicable layer:

- **Backend (B):** `pytest` in `backend/tests/`. Tests HTTP contracts, business rules, and side effects.
- **Frontend (F):** Angular unit/integration tests with Karma/Jest. Tests component rendering, service calls, guards, and user interactions.
- **Database (D):** SQL assertions run via `pytest` against the seeded PostgreSQL container. Tests schema constraints, indexes, and seed volumes.

A feature is **not done** until its acceptance tests pass on all three independent copies.

---

## Test commands

```bash
# Backend
cd backend
uv run pytest -q

# Frontend
cd frontend
ng test --watch=false --browsers=ChromeHeadless

# Database schema + seed (run from repository root)
cd database
docker compose up -d
sleep 5
psql "postgresql://edumind:edumind@localhost:5433/edumind" -c "\dt"
```

---

## Feature: Schema and seed data

| ID | Req. | Layer | Test | Command / Query | Pass criteria | Status |
|----|------|-------|------|-----------------|---------------|--------|
| T-SCHEMA-01 | R-7.1–R-7.11 | D | The 16 §7.2 tables plus `agent_plans` exist; `pending_incidents` is a view. | `tests/test_db.py::test_all_spec_tables_exist` | 17 base tables + 1 view. | ✅ Block 0 (17 since Block 2) |
| T-SCHEMA-02 | R-7.4 | D | EXCLUDE constraint active. | `tests/test_db.py::test_room_booking_exclude_constraint_exists` | One row. | ✅ Block 0 |
| T-SEED-01 | R-7.11 | D | 12 named demo users + roles documented. | `tests/test_db.py::test_named_user_roles` `test_demo_accounts_exist_and_have_expected_roles` | admin=1, teacher=4, student=7. | ✅ Block 0 |
| T-SEED-02 | R-7.11 | D | Room volumes match spec. | `tests/test_db.py` / `SELECT COUNT(*) FROM rooms;` | 12. | ✅ Block 0 |
| T-SEED-03 | R-7.11 | D | Document chunk volumes match spec. | `SELECT COUNT(*) FROM document_chunks;` | ~240. | ✅ Block 0 |
| T-SEED-04 | R-7.11 | D | Registration volumes match spec. | `tests/test_db.py::test_total_registrations_is_180` | 180 registrations on the three seeded exams. | ✅ Block 0 |
| T-SEED-05 | R-7.11 | D | Total users breakdown documented. | `tests/test_db.py::test_total_users_and_generated_students` | 132 total = 12 named + 120 generated. | ✅ Block 0 |

---

## Feature: Authentication and RBAC

| ID | Req. | Layer | Test | Command / Query | Pass criteria | Status |
|----|------|-------|------|-----------------|---------------|--------|
| T-AUTH-01 | R-3.1, R-6.2 | B | Login returns signed JWT. | `pytest tests/test_auth.py::test_login_returns_token_and_role` | 200 + `access_token` + role claim. | ✅ Block 0 |
| T-AUTH-02 | R-6.2 | B | Token expires after 8 hours. | `pytest tests/test_auth.py::test_token_expiry_is_8_hours` | Decoded `exp - iat` ≈ 28800 s. | ✅ Block 0 |
| T-AUTH-03 | R-10.10 | B | Passwords are hashed, not stored plaintext. | `pytest tests/test_auth.py::test_password_is_hashed_not_plaintext` | `password_hash` starts with `$2b$` or argon prefix. | ✅ Block 0 |
| T-AUTH-04 | R-6.14 | B | Missing token returns `AUTH_REQUIRED`. | `pytest tests/test_auth.py::test_missing_token_returns_auth_required` | 401, code `AUTH_REQUIRED`. | ✅ Block 0 |
| T-AUTH-05 | R-6.14 | B | Cross-role access returns `FORBIDDEN`. | `pytest tests/test_auth.py::test_student_cannot_access_admin_users` | 403, code `FORBIDDEN`. | ✅ Block 0 |
| T-AUTH-06 | R-6.14 | B | Invalid token format returns `AUTH_REQUIRED`. | `pytest tests/test_auth.py::test_invalid_token_format_returns_auth_required` | 401, code `AUTH_REQUIRED`. | ✅ Block 0 |
| T-AUTH-07 | R-6.2 | B | Expired token is rejected. | `pytest tests/test_auth.py::test_expired_token_is_rejected` | 401, code `AUTH_REQUIRED`. | ✅ Block 0 |
| T-AUTH-08 | R-3.1 | B | All three demo accounts authenticate and have correct roles. | `pytest tests/test_auth.py::test_all_demo_accounts_authenticate` | All logins succeed; roles match. | ✅ Block 0 |
| T-AUTH-09 | R-6.14 | B | Teacher cannot access admin-only endpoints. | `pytest tests/test_auth.py::test_teacher_cannot_list_users` | 403, code `FORBIDDEN`. | ✅ Block 0 |
| T-AUTH-10 | F | F | Login form renders and submits. | `ng test --testNamePattern="LoginComponent"` | Component created, service called. | ✅ Block 0 |
| T-AUTH-11 | F | F | Role guard redirects anonymous users. | `ng test --testNamePattern="AuthGuard"` | Router navigates to `/login`. | ✅ Block 0 |
| T-AUTH-12 | F | E2E | Playwright login flow navigates to admin dashboard. | `npx playwright test` | URL ends at `/admin`. | ✅ Block 1 |

---

## Feature: Rooms and booking

| ID | Req. | Layer | Test | Command / Query | Pass criteria |
|----|------|-------|------|-----------------|---------------|
| T-ROOM-01 | R-6.4, AC-S1 | B | Room list filters by building and camera. | `pytest tests/test_rooms.py::test_list_rooms_filtered` | Returns only matching rooms. | ✅ Block 1 |
| T-ROOM-02 | R-6.4 | B | Availability slots returned for free rooms. | `pytest tests/test_rooms.py::test_room_availability` | Free room has `available=true`. | ✅ Block 1 |
| T-ROOM-03 | R-6.5, AC-S2 | B | Free booking returns 201. | `pytest tests/test_bookings.py::test_create_booking` | 201, row in `room_bookings`. | ✅ Block 1 |
| T-ROOM-04 | R-6.5, AC-S3 | B | Overlapping booking returns 409 with conflict details. | `pytest tests/test_bookings.py::test_booking_conflict` | 409, code `ROOM_BOOKING_CONFLICT`, details contain conflicting window. | ✅ Block 1 |
| T-ROOM-05 | R-4.8, AC-S4 | D | Concurrent bookings result in one confirmation. | `pytest tests/test_bookings.py::test_concurrent_bookings_one_wins` | Exactly one commit succeeds. | ✅ Block 1 |
| T-ROOM-06 | F | F | Room list renders live API data and filters. | `ng test --testNamePattern="AdminRoomsComponent"`; Playwright `admin-flow.spec.ts` | Table rows match API count; building filter works. | ✅ Block 1 |
| T-ROOM-07 | F | F | Booking conflict handled at database level. | Backend tests + API contract | API returns 409 with conflict details. | ✅ Block 1 |

---

## Feature: Exams, registration, allocation

| ID | Req. | Layer | Test | Command / Query | Pass criteria |
|----|------|-------|------|-----------------|---------------|
| T-EXAM-01 | R-2.4, AC-E1 | B | Create exam and list includes it. | `pytest tests/test_exams.py::test_create_and_list_exam` | Exam row with date/duration. | ✅ Block 1 |
| T-EXAM-02 | R-2.4 | B | Register students to exam. | `pytest tests/test_exams.py::test_register_students` | Count matches registered list. | ✅ Block 1 |
| T-ALLOC-01 | R-2.5, AC-E2 | B | Allocation covers all registered students. | `pytest tests/test_allocation.py::test_allocation_coverage` | `allocations` count = registrations count. | ✅ Block 1 |
| T-ALLOC-02 | R-2.5, AC-E3 | D | No duplicate seat labels per exam. | `SELECT exam_id, seat_label FROM allocations GROUP BY exam_id, seat_label HAVING COUNT(*) > 1;` | Empty result. | ✅ Block 1 |
| T-ALLOC-03 | R-2.5 | B | Allocation rejects capacity overflow. | `pytest tests/test_allocation.py::test_capacity_exceeded` | 400/409, code `CAPACITY_EXCEEDED`. | ✅ Block 1 |
| T-ALLOC-04 | R-2.6, AC-E4 | B | Attendance CSV export content. | `pytest tests/test_allocation.py::test_attendance_csv` | CSV contains name, group, seat_label. | ✅ Block 1 |
| T-ALLOC-05 | F | F | Admin exam page triggers allocation and seating plan. | `ng test --testNamePattern="AdminExamsComponent"`; Playwright `admin-flow.spec.ts` | Service `allocate` called; seating plan rendered. | ✅ Block 1 |
| T-ALLOC-06 | F | F | Seating plan renders seats. | `ng test --testNamePattern="AdminExamsComponent"` | Number of seat elements ≥ 1. | ✅ Block 1 |

---

## Feature: Orchestrator and agent plan

| ID | Req. | Layer | Test | Command / Query | Pass criteria | Status |
|----|------|-------|------|-----------------|---------------|--------|
| T-ORCH-01 | R-2.14, AC-I1 | B | Natural-language intent returns ≥3 steps. | `pytest tests/test_orchestrator.py::test_intent_produces_plan` | `len(plan.steps) >= 3`. | ✅ Block 2 |
| T-ORCH-02 | R-2.15, AC-I2 | B | Plan trace includes agent, status, duration, output. | `pytest tests/test_orchestrator.py::test_plan_trace_fields` | All fields present. | ✅ Block 2 |
| T-ORCH-03 | R-2.15, AC-I2 | B | Execution without approval is rejected. | `pytest tests/test_orchestrator.py::test_execution_without_approval_is_rejected` | 409 `PLAN_APPROVAL_REQUIRED`, no DB writes. | ✅ Block 2 |
| T-ORCH-04 | AC-I3 | B | Invalid agent output is rejected with no side effect. | `pytest tests/test_orchestrator.py::test_invalid_agent_output_is_rejected_without_side_effect` | Code `LLM_OUTPUT_INVALID`, DB unchanged. | ✅ Block 2 |
| T-ORCH-05 | AC-I4 | D | LLM call latency/cost logged. | `pytest tests/test_orchestrator.py::test_llm_call_latency_and_cost_are_logged` | ≥1 `LLM_CALL` row with `latency_ms` and `estimated_cost_usd`. | ✅ Block 2 |
| T-ORCH-06 | F | F | Plan viewer renders steps and approve button. | `ng test --testNamePattern="OrchestratorComponent"` | Steps rendered; approve button present. | ✅ Block 2 |
| T-ORCH-07 | R-2.16 | B | Correct agent selection per intent. | `pytest tests/test_orchestrator.py::test_agent_selection_for_each_intent` | Room, allocation and proctoring agents selected. | ✅ Block 2 |
| T-ORCH-08 | R-2.16 | B | Execution respects step dependencies. | `pytest tests/test_orchestrator.py::test_execution_order_follows_dependencies` | A step never succeeds before its dependency. | ✅ Block 2 |
| T-ORCH-09 | R-4.8 | B | A failed write step skips its dependents. | `pytest tests/test_orchestrator.py::test_failed_write_step_skips_its_dependents` | `failed` + `skipped` with `DEPENDENCY_NOT_SATISFIED`. | ✅ Block 2 |
| T-ORCH-10 | R-10.3 | B | Approval decision is audited. | `pytest tests/test_orchestrator.py::test_approval_decision_is_audited` | `PLAN_APPROVED` / `PLAN_REJECTED` row with the comment. | ✅ Block 2 |
| T-ORCH-11 | R-2.14 | B | Tool allowlist is enforced. | `pytest tests/test_orchestrator.py::test_tool_allowlist_rejects_unknown_tool` | `TOOL_NOT_ALLOWED` for an unknown tool or a foreign agent. | ✅ Block 2 |
| T-ORCH-12 | AC-A5 | B | The orchestrator works offline, without API key or network. | `pytest tests/test_orchestrator.py::test_orchestrator_works_offline_without_api_keys` | Plan built with `llm_mode=offline`, no provider call. | ✅ Block 2 |
| T-ORCH-13 | AC-T1 | B | A student cannot open a plan. | `pytest tests/test_orchestrator.py::test_student_cannot_create_a_plan` | 403 `FORBIDDEN`. | ✅ Block 2 |
| T-ORCH-14 | AC-I2 | E2E | Plan built, approved and executed in the browser. | `npx playwright test e2e/orchestrator.spec.ts` | Status goes `awaiting_approval` → `approved` → `completed`. | ✅ Block 2 |
| T-ORCH-15 | AC-I2 | E2E | Refusing a plan blocks every write step. | `npx playwright test e2e/orchestrator.spec.ts` | Status `rejected`, steps `rejected`, no execute button. | ✅ Block 2 |


---

## Feature: Proctoring

| ID | Req. | Layer | Test | Command / Query | Pass criteria |
|----|------|-------|------|-----------------|---------------|
| T-PROC-01 | R-6.11 | B | Start proctoring session with consent. | `pytest tests/test_proctoring.py::test_start_session` | Session row created. |
| T-PROC-02 | R-6.12, AC-P1 | B | Incident queue lists pending incidents. | `pytest tests/test_proctoring.py::test_list_incidents` | Returns seeded incidents. |
| T-PROC-03 | R-6.13, AC-P2 | B | Review decision is immutable and traced. | `pytest tests/test_proctoring.py::test_review_decision` | Status updated; audit row created; second PATCH fails or is rejected. |
| T-PROC-04 | R-10.2, R-10.4 | D | Incident table has no biometric/person-id/sanction fields. | `\d proctoring_incidents` in psql | No `face_id`, `biometric_*`, `sanction`, `score` columns. |
| T-PROC-05 | R-10.3 | B | Student cannot review incidents of others. | `pytest tests/test_proctoring.py::test_student_cannot_review_others` | 403. |
| T-PROC-06 | R-2.9, AC-P4 | B | Session report aggregates without PII. | `pytest tests/test_proctoring.py::test_session_report` | Counts by type/room; no `full_name` field. |
| T-PROC-07 | R-10.9 | D | Expired fragments are purged. | `pytest tests/test_proctoring.py::test_purge_expired_fragments` | Rows with `retention_until < now()` removed. |
| T-PROC-08 | F | F | Review console polls and renders queue. | `ng test --testNamePattern="ReviewConsoleComponent"` | Incident rows rendered; decision form present. |

---

## Feature: Learning (summary, mock exam, grading, progress)

| ID | Req. | Layer | Test | Command / Query | Pass criteria |
|----|------|-------|------|-----------------|---------------|
| T-LEARN-01 | R-6.7, AC-A1 | B | Course summary matches output schema. | `pytest tests/test_learning.py::test_summarize_schema` | Pydantic validation passes. |
| T-LEARN-02 | R-6.8, AC-A2 | B | Mock exam generation respects blueprint. | `pytest tests/test_learning.py::test_mock_exam_blueprint` | Question counts match blueprint. |
| T-LEARN-03 | R-6.9, AC-A3 | B | Grading returns score + per-question feedback. | `pytest tests/test_learning.py::test_grade_mock_exam` | Score between 0 and max; feedback for each question. |
| T-LEARN-04 | R-2.13, AC-A4 | B | Progress analysis returns weakness + recommendation. | `pytest tests/test_learning.py::test_progress_analysis` | `weaknesses` non-empty; `recommendation` non-empty. |
| T-LEARN-05 | R-4.4, AC-A5 | B | Offline fallback produces deterministic output. | `pytest tests/test_llm.py::test_offline_fallback_deterministic` | Same input → same output; no external call. |
| T-LEARN-06 | F | F | Course summary page renders sections. | `ng test --testNamePattern="CourseSummaryComponent"` | Key concepts and flashcards visible. |
| T-LEARN-07 | F | F | Mock exam timer submits and results page shows feedback. | `ng test --testNamePattern="MockExamComponent"` | Results component receives graded output. |

---

## Feature: Audit log and security

| ID | Req. | Layer | Test | Command / Query | Pass criteria |
|----|------|-------|------|-----------------|---------------|
| T-AUDIT-01 | R-6.3, AC-T3 | B | Every business POST/PATCH creates audit row. | `pytest tests/test_audit.py::test_audit_traces_writes` | Audit row count increases for each write. |
| T-AUDIT-02 | R-10.5 | B | Audit log has no UPDATE/DELETE routes. | `grep -R "audit_log" backend/src/backend/routers` | Only GET/POST references. |
| T-SEC-01 | R-10.10 | B | Parameterized SQL only (no string formatting). | `grep -R "f\".*SELECT\|f'.*SELECT" backend/src/backend` | No raw f-string SQL. |
| T-SEC-02 | R-10.10 | B | Secrets loaded from `.env`, not committed. | `git grep -n "sk-\|password\|api_key" backend/src` | Only placeholder/example references. |
| T-SEC-03 | R-10.6 | B | No facial recognition / biometric code. | `grep -R -i "face\|biometric\|facial" backend frontend` | Only documentation references; no functional code. |

---

## Feature: Demo scenario and reproducibility

| ID | Req. | Layer | Test | Command / Query | Pass criteria |
|----|------|-------|------|-----------------|---------------|
| T-DEMO-01 | R-9.4, R-9.5 | B | Offline mode flag active. | `curl -s http://localhost:8000/api/v1/info` | Response contains `llm_mode: offline`. |
| T-DEMO-02 | AC-T2 | D | Development startup scripts exist and components verified. | `pytest tests/test_startup.py`; run `start-dev.sh`/`start-dev.ps1` manually | Scripts exist; backend health/info return OK. Full integrated demo startup will be hardened in Block 4. |
| T-DEMO-03 | AC-T4 | E2E | Full demo scenario under 8 minutes. | Manual timed run or Playwright script | ≤8 minutes. |
| T-DEMO-04 | R-9.1 | B | Demo accounts authenticate. | `pytest tests/test_auth.py::test_demo_accounts` | All three roles log in successfully. |

---

## Test result tracking

Record results in `evaluation/RESULTS.md` and `evaluation/SCORECARD.csv` per member. A feature passes when all its listed tests pass on that member's copy.

| Member | Backend pass | Frontend pass | DB pass | E2E pass |
|--------|--------------|---------------|---------|----------|
| M1 | — | — | — | — |
| M2 | — | — | — | — |
| M3 | — | — | — | — |
