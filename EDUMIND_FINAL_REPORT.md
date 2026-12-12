# EduMind AI — Final Completion & Acceptance Report

Sandbox session date: 2026-12-11 · Branch: `main` · Head: `df1b13b`

This report covers the final completion and acceptance phase executed on the
existing repository (starting head `1f56336`). It consolidates every issue
discovered and fixed, the exact verification evidence, and the remaining
limitations. `EDUMIND_FINAL_REPORT.md` did not exist before this session (the
previous execution delivered its report in chat only); this document is the
first consolidated file report and is grounded exclusively in commands that
were actually executed in this session.

---

## 1. Final Git state

| Commit | Subject |
|---|---|
| `df1b13b` | fix(tests): isolate backend tests from legitimate runtime data [M12] |
| `50e2d15` | test(e2e): full Playwright acceptance suite + fixture self-arrangement [M11] |
| `3ad7c5d` | feat(frontend): complete missing role pages [M10] |
| `8bda1f1` | fix(security): harden auth surface + admin user management API [M9] |
| `1f56336` | (session baseline) chore: gitignore runtime storage dir |
| `fbd3beb` | (session baseline) feat(qgen): recover open-source question generation engine + exam builder [M4] |

All four new commits are rollback points; `git revert <sha>` restores the
previous state without touching data.

---

## 2. Issues discovered and fixed (Task 1 — security)

Each item: root cause → smallest safe correction → regression test.

| # | Issue | Root cause | Fix | Regression evidence |
|---|---|---|---|---|
| 1 | **Dead `dependencies.py`** | `Optional` used at module level without import → `NameError` on import; module was dead code, `AuditWriter` unusable | Added `from typing import Optional` | `tests/test_security.py::test_dependencies_module_imports_and_audits` writes a real audit row through the module |
| 2 | **CORS single hardcoded origin** | `main.py` hardcoded `["http://localhost:4200"]` | `CORS_ORIGINS` setting (comma-separated) parsed by `Settings.cors_origin_list`; middleware reads settings | 4 tests: multi-origin parsing/dedup, preflight allow, unknown-origin deny |
| 3 | **JWT exposed in WebSocket query string** | `alerts_websocket(token=Query(""))` put the 8-hour JWT in URLs/logs | New `POST /proctoring/video/ws-ticket` issues one-time 30 s tickets; WS accepts `Authorization: Bearer` header (non-browser) or `?ticket=` (browser, single use); the legacy `?token=` path is refused | 8 tests: auth required, single-use, expiry, replay, missing credentials, legacy-query rejection, header path, student 403; frontend `video.service.ts` now exchanges ticket before connecting |
| 4 | **Database port mismatch** | `.env.example` said `localhost:5432`, `database/docker-compose.yml` publishes host port `5433` (5433→5432) — a fresh setup following the example cannot connect | `.env.example` + docs (`ACCEPTANCE_TESTS.md`, `TEAM_REPRODUCTION_GUIDE.md`) now consistently document 5433 with a port note | `test_env_example_database_port_matches_compose_host_port` locks the two files together |
| 5 | **Default SECRET_KEY** | sandbox `.env` carried the shipped default; nothing refused it at startup | `validate_secret_key()` in config, called from the app lifespan: production + default → `RuntimeError`; development + default → warning. `.env` regenerated with a strong key | 3 tests: production refusal, custom-key acceptance, dev warning; `test_sandbox_secret_key_is_not_the_default` |

Additional security inspections performed (no defects requiring code
changes beyond the above; all verified by existing or new tests):

- **File upload security** — knowledge ingestion (`pdf/txt/md ≤ 20 MB`,
  `FILE_TYPE_NOT_ALLOWED`) and video ingestion (`VIDEO_TYPE_NOT_ALLOWED`,
  size limits) validate extension/content; internal filenames are generated
  by the services (no user-controlled paths); nothing in `storage/` is served
  statically (API-mediated access only).
- **Document access permissions** — knowledge endpoints are course-scoped and
  role-guarded (`require_teacher` for uploads, authenticated for reads);
  students get grounded answers without answer-key exposure.
- **Proctoring evidence access** — incident queue/report endpoints are
  teacher/admin-only and strip student identity (E2E asserts no `@edumind.demo`
  strings); student review attempts are 403.
- **API authorization** — every router was re-checked against `require_*`
  guards; students are 403 on exam internals and answer keys (asserted in
  `teacher-questions.spec.ts`).
- **Secret exposure** — `.env` is untracked (verified), keys absent from
  tracked files, `.env.example` contains placeholders only.
- **Audit logging** — append-only `audit_log` covers logins, plans,
  bookings, incident review, exam publication and (new) user management
  actions (`users.create/change_role/archive/restore`).
- **Database transaction safety** — sessions are per-request with
  `finally: db.close()`; writes use explicit `commit()`/`flush()` with
  audit rows committed atomically with the change.

### Modified files (Task 1)

- `backend/src/backend/config.py` — `cors_origins`, `cors_origin_list`,
  `validate_secret_key()`
- `backend/src/backend/main.py` — settings-driven CORS, secret-key guard in
  lifespan
- `backend/src/backend/dependencies.py` — missing import fixed
- `backend/src/backend/routers/video.py` — one-time WS tickets + header auth
- `backend/src/backend/routers/users.py` — admin user management API (new
  create/role/archive/restore endpoints, self-lockout guards, audit)
- `backend/src/backend/schemas.py` — `UserUpdateRole`, `UserRead.archived_at`
- `backend/.env.example`, `docs/ACCEPTANCE_TESTS.md`,
  `docs/TEAM_REPRODUCTION_GUIDE.md` — port consistency
- New tests: `backend/tests/test_security.py` (18),
  `backend/tests/test_users_admin.py` (11)

---

## 3. PostgreSQL 15 compatibility (Task 2)

Docker is unavailable in this sandbox (`docker: command not found`) and no
PostgreSQL 15 binary is installable (pip `postgresql-wheel` tops out at
14.1.2; the vendored alternative is 14.1). Exact-15 verification is therefore
**BLOCKED**, and the directive's sanctioned fallback was executed instead —
a safe isolated test database on the sandbox server (PostgreSQL 16.2):

- Fresh database `edumind_accept` built **only** from the complete
  `database/init/` chain (01_baseline → 02_seed → 03_knowledge_engine →
  03b_supervisor → 04_supervisor → 05_question_bank).
- Schema verification (script: `/home/z/my-project/scripts/pg_acceptance_db.py`):
  **29 tables, 54 foreign keys, 77 indexes, 0 unvalidated constraints**;
  extensions `uuid-ossp`, `citext`, `btree_gist`, `plpgsql`; all workflow
  entities present with expected columns (users, rooms, room_bookings,
  allocations, exams, exam_questions, questions, question_refinements,
  proctoring_sessions, mock_attempts, agent_plans); seed intact
  (133 users, 12 rooms, 3 exams).
- **The full backend suite (235 passed, 4 skipped) was re-run against the
  fresh database** — proving migrations+seed produce a fully functional
  system (auth, bookings, exams, question bank, variants, proctoring).
- Static audit of the init chain for PostgreSQL-16-only syntax
  (`MERGE … RETURNING`, `ANY VALUE`, `random_normal()`,
  `pg_input_is_valid()`, `array_sample/shuffle`, `REGROLE`): **none used**.

Sandbox vs intended deployment delta: the compose target is
`postgres:15-alpine` (host port 5433); the sandbox server is 16.2 via
`pgserver` (unix socket). No application SQL in the init chain or runtime
uses 16-only features, and the earlier project report (evaluation/RESULTS.md)
records a user-space PostgreSQL 15.19 run passing, so the delta risk is low —
but exact-15 verification in *this* sandbox remains BLOCKED as stated.
Existing data was not touched (`edumind` database untouched; `edumind_accept`
is disposable).

---

## 4. Completed frontend pages (Task 3)

Angular 18 + Tailwind, existing components/services/routing conventions,
French UI, loading/error/empty/success states, RBAC via existing guards.

| Page / element | Route | Backend reused | Status |
|---|---|---|---|
| Admin user management | `/admin/users` | `GET/POST /users`, `PATCH /users/{id}/role`, `archive/restore` (new endpoints, audit-logged) | COMPLETED AND VERIFIED (5 unit tests + E2E) |
| Agent plan & execution history | `/orchestrator` (new panel) | existing `GET /agents/plans`, `GET /agents/plans/{id}` | COMPLETED AND VERIFIED (unit + E2E) |
| Student attempt history | `/student` (new section) | existing `GET /learning/attempts` | COMPLETED AND VERIFIED (unit + E2E) |
| Proctoring session picker | `/proctoring` (picker replaces hardcoded `sessions()[0]`) | existing `GET /proctoring/sessions` | COMPLETED AND VERIFIED (manual + suite) |
| Navigation | new "Administration" group (admin only) | — | COMPLETED AND VERIFIED |

Also connected in this task: the browser WebSocket client now exchanges the
JWT for a one-time ticket (`requestAlertTicket()` → `alertStreamUrl(ticket)`)
so no token travels in the URL.

---

## 5. Playwright E2E results (Task 4)

Environment note: the suite runs against the **production build** served
statically (a dev-server JIT run caused CPU contention on this 2-core
sandbox). Playwright browser build 1255 was installed
(`npx playwright install chromium`). A `globalSetup`
(`frontend/e2e/global-setup.ts` → `backend/scripts/e2e_fixtures.py`)
arranges pending proctoring incidents before the suite — the seeded ones are
consumed run after run (26/26 were already reviewed, which had emptied the
queue and broken two tests).

**Final executed result: `npx playwright test` → 31/31 passed (1.3 min),
exit 0.** Repeated full runs: 31/31, 30/31 (one contention flake re-passed
in isolation), 31/31 — with a 60 s per-test timeout (tests complete in
2–6 s; headroom for 2-core/4 GB sandbox contention).

Exact inventory (8 spec files, 31 tests):

| File | Tests | Covers |
|---|---|---|
| admin-flow.spec.ts | 5 | rooms render, exams render, **rooms filter by building** (formcontrolname regression check), **admin exam creation** (new), **admin users page: list/filter/archive** (new) |
| analytics.spec.ts | 5 | supervisor aggregates, indicators, support list, course comparison, teacher blocked from supervisor |
| knowledge.spec.ts | 3 | PDF upload chunked+indexed, grounded answer with citations, refusal without sources (now data-driven) |
| learning-proctoring.spec.ts | 7 | course list, full learning loop, **attempt history** (new), incident queue without identity, human review with comment, session report, audit table |
| orchestrator.spec.ts | 3 | build+approve+execute plan, refusal blocks writes, **plan history reopen** (new) |
| teacher-questions.spec.ts | 3 | **question generation (new)**, **similar-question variants (new)**, **exam builder: attach → similar exam → publish → student 403s (new)** |
| tutor.spec.ts | 4 | Socratic conversation, FSRS review plan, personalized exercise, course assistant config |
| video-intelligence.spec.ts | 1 | video panel + ethical notice |

Real defects found by the new/updated specs and fixed:

1. **M4 bug**: the teacher-questions course `<select>` never rendered any
   option (`*ngFor` without `CommonModule` import) — the dropdown looked
   empty in the real UI; no earlier test covered the page. Fixed with `@for`
   control flow.
2. **Data-depletion brittleness**: knowledge "no documents" test hardcoded
   dropdown index 5 (WEB101 had since accumulated documents) — now resolves
   an empty course via the API.
3. **Spec bugs in my own first drafts** (course without corpus evidence →
   honest `NO_COURSE_EVIDENCE` refusal; Playwright FormData/multipart
   quirks; assertion masked by a stale 6 s toast) — all replaced with
   self-arranged fixtures (each test uploads its own uniquely-marked PDF),
   which also makes generation deterministically approvable offline.

---

## 6. Backend and frontend test results (Task 7)

Executed in the final regression (exact commands and outcomes):

| Command | Result |
|---|---|
| `cd backend && uv run pytest tests/ -q` | **235 passed, 4 skipped** (skips = opt-in live Ollama Cloud tests, no key) |
| `uv run pytest tests/ -q` against fresh `edumind_accept` DB (`DATABASE_URL=…@/edumind_accept?host=…`) | **235 passed, 4 skipped** (migration/seed verification) |
| `cd frontend && CHROME_BIN=… npx ng test --watch=false --browsers=ChromeHeadless` | **48/48 SUCCESS** (43 prior + 5 new admin-users specs; orchestrator/student specs adapted to history loads) |
| `npx ng build` | **Application bundle generation complete** (≈5 s) |
| `npx playwright test` | **31/31 passed** (see §5) |

Backend test isolation hardening (commit `df1b13b`): user-count assertions
moved to seed baselines and student queries now exclude archived accounts —
legitimate runtime data (accounts created through the new admin UI, E2E
artifacts) no longer breaks the suite.

Startup/shutdown executed live in this session (sandbox mode):
`pgserver` cluster → `uv run uvicorn backend.main:app --port 8000` →
production SPA server on 4200 → health checks `{"status":"ok"}` and
HTTP 200; clean shutdown verified between restarts.

---

## 7. Live AI provider status (Task 5)

| Provider | Status | Evidence |
|---|---|---|
| Deterministic offline fallback | **COMPLETED AND VERIFIED** | `test_llm.py` 4/4 (determinism, cache, unknown-mode fallback), `test_ollama_local.py` 7/7 (error fallback, honest error reporting, status/body propagation); UI badges assert "Fallback déterministe (hors ligne)" / "généré hors ligne" in E2E |
| Ollama Cloud (live) | **BLOCKED** — no API key in the environment | 4 opt-in tests (`EDUMIND_RUN_LIVE_PROVIDER_TESTS=1`) skip; endpoint reachable (HTTP 200 on `GET /v1/models`); a key verified live in an earlier session per evaluation/RESULTS.md |
| Z.ai (live) | **BLOCKED** — no API key | Endpoint reachable (HTTP 401 with an invalid probe key — correct auth rejection); provider client tested at unit level |
| Ollama local (live) | **BLOCKED** — no `ollama serve` in sandbox | Provider fully unit-tested against a mocked native endpoint |

No credentials were requested or printed; only key *presence* was checked.

---

## 8. Capability verification matrix (Task 6)

Statuses: COMPLETED AND VERIFIED (C&V), IMPLEMENTED BUT NOT VERIFIED (IBNV),
PARTIALLY COMPLETED (PC), BLOCKED (B), NOT IMPLEMENTED (NI).

| Capability | Status | Evidence |
|---|---|---|
| Authentication (JWT, bcrypt) + RBAC (4 roles, guards) | C&V | `test_auth.py`, `test_security.py`, RBAC E2E, role navigation |
| Rooms / bookings / exams / allocation | C&V | admin-flow E2E (5), backend rooms/bookings/exams/allocation tests, exam creation E2E |
| Document upload, RAG retrieval, source attribution | C&V | knowledge E2E (3), `test_knowledge.py` |
| Question generation (open-source engine + offline fallback) | C&V | teacher-questions E2E, `test_qgen.py` (14) |
| Similar-question & similar-exam generation | C&V | E2E (variants + similar exam), backend qgen tests |
| Teacher review/approval gates (mandatory comments, 409 on blocked drafts) | C&V | E2E + backend review tests |
| Exam publication gate + student answer protection | C&V | E2E publish flow + student 403 assertions |
| AI tutoring (Socratic + FSRS scheduling) | C&V | tutor E2E (4), `test_tutor*.py` |
| Learning loop (summary, mock exams, grading, progress, attempt history) | C&V | learning-proctoring E2E, `test_learning.py`, unit specs |
| Learning analytics (supervisor, privacy thresholds) | C&V | analytics E2E (5), `test_analytics.py` |
| Agentic orchestration (plan, human approval, execution trace, history) | C&V | orchestrator E2E (3), `test_orchestrator.py` |
| Proctoring (sessions, consent, non-biometric signals, human review, retention) | C&V | proctoring E2E (5), `test_proctoring.py`, `test_video_monitoring.py` |
| Recorded-video analysis (OpenCV pipeline, evidence, promotion to incidents) | C&V backend; UI upload flow IBNV (panel render E2E only — full browser upload not in E2E) | `test_video.py`, `test_video_monitoring.py`; video-intelligence E2E (1) |
| Live camera monitoring + realtime WS alerts | Backend C&V (one-time ticket flow); UI flow IBNV (needs camera hardware) | `test_security.py` WS tickets (8), `test_video_monitoring.py` |
| Admin user management | C&V | `test_users_admin.py` (11), admin-users unit specs (5), E2E (1) |
| Audit trail (append-only, read APIs, viewer) | C&V | audit E2E, `test_audit*.py` |
| Z.ai / Ollama Cloud live generation | B | §7 |
| Recorded video with real seeded media files | NI (pre-existing scope note: seeded clips are referenced paths only) | evaluation/RESULTS.md limitation |
| Idempotency-key middleware, model-call rate limiting | NI (documented pre-existing scope exclusions) | evaluation/RESULTS.md limitations |

---

## 9. Open-source provenance

Unchanged from the existing integration (this session deliberately did **not**
replace any open-source integration, per the acceptance-phase rules):

- **Question generation engine** (`backend/src/backend/qgen/`): prompts and
  two-step generation/similarity/refinement flows ported from
  `SocraticQuestionAi/socratic_ai_backend` (MIT); validation gates and
  difficulty heuristics from the audited opentest project (MIT). Provenance
  in `docs/OPEN_SOURCE_ATTRIBUTIONS.md` and `docs/SOURCE_REUSE_MAP.md`;
  research copies under `/home/z/my-project/research/`.
- Knowledge engine, proctoring, tutoring, analytics, orchestrator: project
  code with reuse recorded in `docs/REUSE_REGISTER.md`.

Note on the earlier "vendor the original Socratic tree" directive: that
integration was already recovered and shipped as the qgen engine (commit
`fbd3beb`); the final acceptance directive explicitly forbids replacing
existing integrations, so the engine was verified (not replaced) in this
session, including the full teacher workflow through the original
prompts/pipeline.

---

## 10. Remaining limitations

1. **Live provider verification BLOCKED** — no Z.ai / Ollama Cloud keys in
   this environment (offline fallback fully verified instead).
2. **Exact PostgreSQL 15 run BLOCKED** — no Docker and no PG 15 binary in
   the sandbox; verified on 16.2 + static audit + fresh-DB suite (§3).
3. **Rare E2E contention flakes** — on this 2-core/4 GB sandbox a full
   Playwright run can lose 1 test to resource contention (tests pass in
   isolation and in most full runs; 60 s timeout reduces the window). The
   final recorded run is 31/31.
4. **Offline generation is deterministically near-duplicate-prone** — the
   quality gate correctly blocks approval of near-duplicate drafts; tests
   must supply fresh documents for approval flows (self-arranged fixtures
   do this).
5. **qgen error envelope** — domain errors (e.g. `NO_COURSE_EVIDENCE`) are
   surfaced as `INTERNAL_ERROR` codes (pre-existing; UI shows the message).
6. Pre-existing scope exclusions (unchanged): idempotency-key middleware,
   model-call rate limiting, no real seeded media files.

---

## 11. Startup and demonstration instructions

Sandbox (this environment, no Docker):

```bash
# 1. PostgreSQL (user-space cluster, data persisted under pgdata)
/home/z/my-project/pgenv/bin/python -c "import pgserver; pgserver.get_server('/home/z/my-project/pgdata', cleanup_mode=None)"

# 2. Backend (reads backend/.env: DATABASE_URL socket URI, LLM_MODE=offline)
cd /home/z/my-project/edumind/backend && uv run uvicorn backend.main:app --port 8000

# 3. Frontend — production build served statically
cd /home/z/my-project/edumind/frontend && npx ng build
node /home/z/my-project/scripts/spa-server.cjs &   # serves dist on :4200

# 4. Tests
cd ../backend  && uv run pytest tests/ -q           # 235 passed, 4 skipped
cd ../frontend && npx playwright test               # 31 passed
```

Docker/intended deployment (documented in README, `start-dev.sh`,
`database/docker-compose.yml`): `docker compose up` starts `postgres:15-alpine`
(host port 5433, init chain mounted), then backend and frontend as usual;
`database/reset.sh` re-applies the SQL chain. Demo accounts:
`admin@edumind.demo` / `demo-admin-48` (same pattern for teacher/student/
supervisor).

Demonstration walkthrough (all steps verified in this session): teacher
login → `/teacher/knowledge` upload PDF → `/teacher/questions` generate
drafts (honest offline attribution) → reject with comment / approve
approvable drafts (blocked ones refused 409) → similar-question variants →
exam builder: attach approved question → generate similar exam → publish →
student login cannot reach exam internals or the answer key (403).

---

## 12. M11 — Final polish and open-source compliance (2026-12-11)

Base for this pass: product audit `53c7d08` (all seven capabilities verified
through real workflows; six gaps documented). Rollback point: tag
`rollback-pre-m11`. All six gaps are closed by targeted fixes; no engine was
rebuilt, no architecture touched.

| # | Gap (from the product audit) | Fix | Commit | Verification |
|---|---|---|---|---|
| 1 | socratic_ai_backend license risk (P0) | Full license investigation; all verbatim prompt text and schema descriptions replaced with independently authored material (0 of 44 upstream sentences and 0 of 30 upstream description strings survive, machine-checked); headers state upstream is NOT claimed MIT; behaviour (prompts only used on the live-LLM path), JSON contract and quality gates unchanged | `b70fad1` | `test_qgen.py` 14 passed, `test_exams.py` 4 passed |
| 2 | `first_try` metric unordered/wrong semantics | Per-student earliest attempt (Moodle LA semantics), deterministic `(created_at, id)` ordering, exposed as `first_try_average` and displayed on the supervisor dashboard | `6ccbd51` | `test_analytics_first_try.py` (incl. API == direct SQL); 15 passed |
| 3 | Tutor conversation resume not surfaced | Course-scoped "Séances précédentes" section: list, resume into the existing conversation view, continue the same conversation via existing API; loading/empty/error states | `c356fdf` | 10/10 unit (5 new); real-browser flow verified |
| 4 | `variant_of_exam_id` persisted but not exposed | Optional field on `ExamRead` (backward compatible, null on originals) + variant badge + "Générée à partir de l'examen" line in the teacher builder, only when the relationship exists | `edeb269` | `test_exam_variant_metadata.py`; live API + real UI verified |
| 5 | Ingestion head-of-line blocking | Inline worker pass runs a batch (`INLINE_INGESTION_BATCH=5`) instead of one job; retry/error semantics (3 attempts, re-queue, permanent failure) and FIFO order unchanged | `8738e1b` | `test_ingestion_queue.py` (poison head, exhaustion, FIFO); live reproduction of the audit scenario passes |
| 6 | qgen provenance missing from attribution docs | M4 provenance added to `docs/OPEN_SOURCE_ATTRIBUTIONS.md` + `docs/SOURCE_REUSE_MAP.md`: repositories, commits, original files → EduMind files, license status, the full license investigation report, Bloom lexicon origin (Newton, Da Silva & Peters 2020 via opentest MIT), dependency license table | with this commit | — |

**M11 regression suite (all green):** backend 243 passed / 4 skipped; frontend
unit 53/53; production build OK; Playwright 31/31 (one full run lost 2 tests
to the known sandbox contention flake — both passed individually and on the
recorded full rerun); critical academic workflows re-verified live against
the running stack (grounded RAG answer with 4 citations, tutor exercise
`provider=offline / fallback=true / grounded=true`, question generation
`provider=offline / fallback=true` with honest deterministic summary).

**License state after M11** (details in `docs/OPEN_SOURCE_ATTRIBUTIONS.md`):
all direct code reuse is from Apache-2.0/MIT projects with LICENSE files
verified in the cloned trees (RAGFlow, kotaemon, OpenTutor, DeepTutor,
opentest); GPL projects (LAMB, Moodle LA) are behavioural references only;
the unlicensed AI-Proctor is a behavioural reference only; socratic_ai_backend
text has been fully removed (workflow design credited, no text retained, not
claimed MIT). Runtime dependencies: MIT/BSD/Apache except psycopg
(LGPL-3.0-only, unmodified library use).

**Remaining limitations (unchanged from §10, plus):** live LLM generation and
exact PostgreSQL 15 remain blocked by the environment; the qgen `count`
request field is advisory only in the offline path (the deterministic
constructor may produce the default batch size).
