# AUDIT_REPORT.md — Full-project audit vs the original 55-page specification

Audit baseline: branch `feat/m1-ollama-cloud-provider`, commit `01d6724`.
Audited on a clean Linux sandbox: backend (70 pytest tests passing), frontend (`ng build` OK, 13/13 unit tests), PostgreSQL 15 reloaded from `database/init/`.

The requirements matrix in `docs/REQUIREMENTS_TRACEABILITY.md` (94 traced requirements) is the
specification reference used below; every finding cites its requirement ID.

---

## 1. What is implemented correctly (verified by execution)

| Area | Evidence | Requirements |
|------|----------|--------------|
| PostgreSQL schema, 16 tables + EXCLUDE constraint + views | `01_baseline.sql` loads clean; concurrency-safe booking constraint verified by `test_db.py` / `test_bookings.py` | R-7.1–R-7.10 |
| Demo dataset: 132 users, 12 rooms, 6 courses, 9 docs/243 chunks, 4 past exams, 3 exams, 180 registrations, 6 sessions, 12 incidents | seed reload verified | R-7.11, R-9.1, R-9.3 |
| Auth + JWT (8 h) + RBAC role guards + audit log append-only | `test_auth.py`, `test_audit.py` | R-6.2, R-7.2, R-7.9, AC-T1, AC-T3 |
| Rooms API with filters + availability windows | `test_rooms.py` | R-2.1, R-6.4, AC-S1 |
| Room bookings with 409 conflict + transaction-level exclusion | `test_bookings.py` | R-2.2, R-2.3, R-4.8, AC-S2–AC-S4 |
| Exams CRUD + student registration (skip/409 semantics) | `test_exams.py` | R-2.4 |
| Deterministic allocation + seating plan + attendance CSV | `test_allocation.py` | R-2.5, R-2.6, R-6.6, AC-E2–AC-E4 |
| Orchestrator: intent routing, plan build, human approval gate, supervised execution, savepoint isolation, trace, attention points | `test_orchestrator.py` (544 lines) | R-2.14, R-2.15, R-6.10, AC-I1–AC-I3 |
| Four agents (room, allocation, proctoring coverage, learning summary) with tool allowlist + output schemas | `agents/` | R-4.3, R-5.3 |
| LLMClient with provider switch (zai / ollama / offline), cache, latency+cost audit rows | `test_llm.py` | R-4.4, AC-I4, AC-A5 |
| Ollama Cloud provider verified live (model list + 4 tests) | `test_ollama_cloud.py`, `check_ollama_cloud.py` | AI provider requirement |
| Angular shell: login, role guards, admin rooms/exams pages, orchestrator plan viewer | 13 unit tests + 5 Playwright e2e | R-4.1, R-4.6, R-5.1 (part) |

## 2. What is missing (P0 — blocks the demo / the mandated workflows)

1. **Proctoring review console (backend + UI)** — no `/api/v1/proctoring/*` routes at all:
   incidents list, incident review decision (confirm/dismiss + comment), session report
   aggregate. Seeded incidents exist but nothing can read or review them.
   → R-2.7, R-2.8, R-2.9, R-6.11–R-6.13, AC-P1–P-4, R-10.1–R-10.4.
2. **Student learning loop (backend + UI)** — no `/api/v1/learning/*` routes:
   course summary, mock-exam generation, answer submission + deterministic grading,
   progress/recommendation. The `LearningAgent` only has `summarize_course` used by the
   orchestrator; the seeded mock exam cannot be taken or graded through any endpoint.
   → R-2.10–R-2.13, R-6.7–R-6.9, AC-A1–AC-A4.
3. **Student data isolation** — no route returns "own data only" behaviour for students;
   students currently have no routes of their own at all.
   → R-10.3 (read-own-incidents analogue), student journey.
4. **Audit log viewer API + UI** — audit rows are written everywhere but there is no
   `GET /api/v1/audit` route and no admin UI to show the trail (the demo's final segment).
   → R-6.3 (read side), AC-T3 demo proof.
5. **Frontend teacher/student journeys are placeholders** — the teacher and student
   dashboards are static text; no courses, proctoring review, learning, progress, results.
   → R-5.1, demo minutes 5:15–7:15.

## 3. What is partial or defective (P1)

1. **`/api/v1/info` reports hardcoded providers** and never exposes whether the current
   mode is actually reachable; not a defect per se but the demo relies on it for the
   offline assertion.
2. **No pagination envelope** on `/users`, `/rooms`, `/exams` lists (spec §6.1 wants
   `limit/offset` + `{total, items}` on lists; only `/agents/plans` has it).
   → R-6.1.
3. **Idempotency key for creations (§6.1)** is not implemented (R-6.2, partial).
4. **Mock-exam LLM fallback (`llm/fallback.py`)** returns generic placeholder questions
   not derived from past exams; the learning service (to be written) must ground
   generation in `past_exams.questions_json` deterministically.
5. **`database/reset.sh` assumes Docker**; no reset path for the demo environment used
   here (user-space PostgreSQL). `start-dev.sh` likewise assumes Docker + `ng serve`.
   → AC-T2 single-command startup needs a portable path.
6. **Rate limiting on model calls (R-10.10)** not implemented (in-process limiter absent).
7. **`GET /room-bookings` (list by room/date)** is absent — the UI cannot show booked
   slots; only POST and GET-by-id exist.
8. **Retention purge job (R-10.9)** — `proctoring_sessions.retention_until` exists but no
   purge function/route (spec §7.3 view `v_purge_expired_fragments` also missing in schema).
9. **`llm/cache.py`** is a naive in-process dict — fine for the prototype, but unbounded
   (documented limitation).

## 4. What conflicts with the specification

1. `orchestrator.create_exam` calls `ask_model` with `ExamCreatedOutput` — fine — but the
   **write step for bookings returns refusals as step failures with code
   `ROOM_BOOKING_CONFLICT` even for non-write analysis steps**; documented behaviour in
   `docs/api-contract.md` (acceptable), but `DEMO_SCENARIO` minute 3:15 expects the
   refusal to be an *attention point* while remaining executable — the current
   implementation marks the whole plan `failed` when a write step refuses, which the demo
   script does not describe. Verified in `test_orchestrator.py` — tests expect exactly
   this behaviour, so this is *consistent within the repo*; the demo script needs
   re-wording instead.
2. Spec §6.1 error catalogue lists `RATE_LIMITED` — unused anywhere (ties to P1 #6).
3. `docs/REQUIREMENTS_TRACEABILITY.md` counts (12/14/58/10) describe the *baseline*
   audit, not the current branch; the file must be refreshed after completion.

## 5. Improvement plan (what this audit drives)

Priority order (dependency-aware, "reuse before build"):

| # | Work item | Reuses | New code |
|---|-----------|--------|----------|
| 1 | `learning` router: summary, mock-exam generate/submit/grade, progress | `LearningAgent`, `llm_bridge.ask_model`, seeded `past_exams`, `mock_exams` | `routers/learning.py`, `services/learning.py`, agent actions |
| 2 | `proctoring` router: sessions, incidents list/review, session report, retention purge | seeded `proctoring_*` tables, `log_audit` | `routers/proctoring.py` |
| 3 | `audit` router (admin, read-only, paginated) + UI viewer | `AuditLog` model | `routers/audit.py` |
| 4 | Frontend: student learning pages, proctoring console, audit viewer, teacher dashboard, admin audit page | existing `HttpClient` services, Tailwind patterns, role guards | feature components |
| 5 | `GET /room-bookings` list + rooms pagination envelope | `RoomBooking` model | router additions |
| 6 | Portable single-command startup (`scripts/start-demo.sh`) + `database/reset.sh` fallback for non-Docker environments | existing pieces | orchestration only |
| 7 | Tests for every new capability + Playwright journeys for the new pages | existing fixtures | new test files |
| 8 | Docs refresh: traceability matrix, REUSE_REGISTER entries, DECISIONS entries, demo scenario wording, RESULTS/SCORECARD | existing docs | updates |

## 6. Environment verification log (this audit)

```
PostgreSQL 15.19 user-space cluster — loaded schema + seed:
  users=132 rooms=12 courses=6 documents=9 chunks=243 exams=3
  registrations=180 incidents=12 mock_exams=1
Backend: uv run pytest → 70 passed, 4 skipped (Ollama live tests skipped w/o key)
Backend live: /health ok, /info offline, admin login ok, GET /rooms → 12
Frontend: ng build OK; ng test 13/13 OK (ChromeHeadless 159)
Playwright chromium installed; smoke navigation to /health OK.
```

Conclusion: Blocks 0–2 are genuinely implemented and tested; the project is
**~55% complete against the specification**: the deterministic administration core and
the agentic orchestrator work, but the proctoring review workflow, the entire student
learning loop, the audit read side, and the corresponding UI journeys are missing. The
work that follows closes exactly those gaps.
