# REUSE_REGISTER.md

## Purpose

This register records the **reuse-before-build** assessment for every EduMind AI feature. Before creating new code, components, services, APIs, or agents, the team searches existing repository assets, installed dependencies, official documentation, Skills, MCP tools, and open-source solutions. The outcome is documented here.

---

## Assessment format

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|

**Decision codes:**

- **REUSE** — use existing implementation as-is.
- **EXTEND** — improve or wrap an existing implementation.
- **INTEGRATE** — adopt an external library or service.
- **BUILD** — create custom code because no suitable solution exists.

---

## Block 0 — Foundation

### Backend framework and configuration

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| FastAPI app | EXTEND | `backend/src/backend/main.py` | Already creates app with CORS and `/api/v1/health`. Will add routers, lifespan DB check, and global exception handler. | None |
| Settings / `.env` loading | REUSE | `pydantic-settings` in `pyproject.toml` | Standard FastAPI config pattern; already installed. | None |
| PostgreSQL driver | EXTEND | `psycopg[binary]` (v3) | Base `psycopg` requires a system libpq, which is missing on Windows. Binary extra bundles libpq for reproducible cross-platform startup. | `psycopg[binary]` |
| ORM / models | REUSE | `sqlalchemy>=2.1.10` | Use SQLAlchemy 2.0 declarative mapping for all tables. No Alembic needed because schema is managed by Docker init scripts for the prototype. | None |
| Database session | REUSE | SQLAlchemy `sessionmaker` + FastAPI dependency | Standard pattern; already available. | None |

### Authentication and RBAC

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Password hashing | INTEGRATE | `passlib[bcrypt]` | Established, maintained, and FastAPI official docs recommend bcrypt via passlib. No custom crypto. | `passlib[bcrypt]` |
| JWT encoding/decoding | INTEGRATE | `python-jose[cryptography]` | FastAPI official tutorial uses python-jose for JWT. Cryptography backend is secure and maintained. | `python-jose[cryptography]` |
| Role-based access | BUILD | FastAPI dependency functions | Roles are simple (`admin`, `teacher`, `student`) and project-specific. A small custom dependency is clearer than a generic RBAC library. | None |
| Auth router | BUILD | FastAPI APIRouter | Project-specific endpoints (`/auth/login`, `/auth/me`) and token logic. | None |

**Reuse rationale:** No existing auth code exists in the baseline. `passlib` and `python-jose` are the de-facto standard pair for FastAPI auth; they are small, well-maintained, and avoid building custom security primitives.

### Audit logging

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Audit middleware/dependency | BUILD | FastAPI dependency + SQLAlchemy model | Audit rules are project-specific (append-only, actor, entity, payload). A custom dependency is simpler than a generic audit framework. | None |
| Append-only enforcement | BUILD | Schema + router design | Only POST into `audit_log`; no UPDATE/DELETE routes. | None |

### LLM client and offline fallback

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| HTTP client for providers | REUSE | `httpx` in `pyproject.toml` | Already installed. OpenAI-compatible endpoints are simple JSON POST calls; httpx + Pydantic validation is sufficient and keeps dependencies minimal. | None |
| OpenAI SDK | NOT USED | `openai` package | Avoided because `httpx` already covers the required calls and adding another dependency is unnecessary for the prototype. Documented here as an explicit decision. | None (avoided) |
| LLMClient abstraction | BUILD | Custom class | Needs project-specific provider switch (Z.ai / Ollama Cloud / offline), caching, schema validation, and latency/cost logging. | None |
| Offline fallback templates | BUILD | Python string templates + deterministic functions | Required by the demo to work without API keys. Domain-specific templates for room selection, allocation, summary, mock exam, grading. | None |
| Local response cache | EXTEND | `functools.lru_cache` or simple dict keyed by fingerprint | Simple, dependency-free cache for deterministic offline responses. | None |

### Frontend structure, login, and role navigation

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Component framework | REUSE | Angular 18 standalone components | Already installed and configured. | None |
| Styling | REUSE | Tailwind CSS | Already installed and configured in `frontend/tailwind.config.js` and `styles.scss`. | None |
| Routing | REUSE | Angular Router | Already installed; no additional routing library needed. | None |
| HTTP client | REUSE | Angular `HttpClient` | Already part of `@angular/common/http`. | None |
| Forms | REUSE | Angular Reactive Forms | Already part of `@angular/forms`. | None |
| Authentication state | BUILD | Angular signal-based service | Small custom `AuthService` using signals and `HttpClient`. No need for a third-party auth library for a simple JWT + role flow. | None |
| Route guards | BUILD | Angular `CanActivateFn` guards | Project-specific role checks. | None |
| HTTP interceptor | BUILD | Angular `HttpInterceptorFn` | Adds Bearer token to outgoing requests. | None |
| Login page | BUILD | Standalone component | Project-specific UI. | None |
| Role navigation shell | BUILD | Standalone component | Project-specific layout. | None |

### Testing

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Backend tests | REUSE | `pytest` in `pyproject.toml` | Already installed. Add integration tests against PostgreSQL container. | None |
| Frontend tests | REUSE | Karma + Jasmine (via Angular CLI) | Already configured by `ng new`. | None |
| Browser E2E | REUSE | `@playwright/test` in `frontend/package.json` | Already installed for MCP/browser validation. Use for demo scenario if time permits. | None |

---

## Block 1 — Core deterministic APIs

### Rooms, availability, and booking

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Room list + filters | EXTEND | Existing `Room` model + `RoomRead` schema + FastAPI app | `Room` and `RoomRead` already exist; add query-parameter filters and an availability flag. | None |
| Availability window | BUILD | SQLAlchemy query over `room_bookings` | Domain-specific business rule (is room free between start/end?). No generic scheduler library needed. | None |
| Booking creation | BUILD | FastAPI router + SQLAlchemy transaction | Needs project-specific EXCLUDE-constraint error handling, audit logging, and conflict response format. | None |
| Conflict detection | INTEGRATE | PostgreSQL EXCLUDE constraint already in schema | Database-level enforcement via `no_overlapping_booking`; application layer maps `IntegrityError` to 409 response. | None |
| Concurrent booking safety | INTEGRATE | PostgreSQL row-level locking + EXCLUDE constraint | Use `SELECT FOR UPDATE` on room and rely on EXCLUDE to guarantee only one overlapping confirmed booking persists. | None |

### Exams, registration, and allocation

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Exam CRUD | BUILD | FastAPI router + existing `Exam`/`ExamRead` schemas | Project-specific fields (`starts_at`, `duration_min`, `status`) and RBAC. | None |
| Student registration | BUILD | SQLAlchemy bulk insert into `exam_registrations` | Simple domain-specific logic; generic registration libraries are overkill. | None |
| Deterministic allocation | BUILD | Python deterministic algorithm + `allocations` table | Required for reproducible seating plans; no external allocation framework needed for a prototype. | None |
| Seating plan | BUILD | JSON response derived from `allocations` | Simple aggregation by room/seat. | None |
| CSV export | BUILD | Python `csv` standard library | No third-party CSV library required. | None |

### Frontend admin pages

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Admin exam/room UI | BUILD | Extend existing `admin-dashboard.component.ts` + `AuthService` | Need real API-backed room/exam/allocation pages. Existing shell only shows cards. | None |
| HTTP services for rooms/exams | BUILD | Extend `HttpClient` + existing `AuthService` pattern | Project-specific endpoints; small services follow existing signal-based pattern. | None |

**Reuse rationale:** Block 1 reuses all Block 0 infrastructure (models, schemas, auth, audit, main.py) and only adds thin routers/services. No new dependencies are required. The EXCLUDE constraint in PostgreSQL is the canonical conflict-detection mechanism, so we integrate it rather than building a custom overlapping-window check in Python.

---

## Block 2 — Agentic orchestrator and plan viewer

### Orchestration core

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Model adapter | REUSE | `backend/llm/client.py` (`LLMClient`) | Already handles the Z.ai / Ollama / offline switch, caching and latency measurement. The agentic layer calls it through a thin bridge instead of re-implementing a provider client. | None |
| Deterministic offline substitute | EXTEND | `backend/llm/fallback.py` | The generic fallback answers free prompts. The orchestrator needs a *validated, domain-shaped* substitute per agent action, so each agent supplies its own deterministic output that is validated by the same schema. | None |
| Intent routing | BUILD | Keyword router in `agents/orchestrator.py` | The spec (§5.11) names a deterministic keyword router as the fallback for the orchestrator. Routing decides which agents run, so it must stay in code, not in model output. | None |
| Plan model and steps | BUILD | Pydantic schemas in `agents/schemas.py` | The plan, its steps and its trace need an explicit, stable shape that is validated on both sides of the API. | None |
| Plan persistence | BUILD | New `agent_plans` table (JSONB) | §7.2 lists 16 tables and does not include plan storage; a plan is a first-class object of the orchestrator, so one extra table was added. The step trace stays in `audit_log`. | None |
| Step execution and state machine | BUILD | `Orchestrator._run_step` | Ordering, dependency resolution, savepoint isolation and status transitions are control logic: they must not depend on a model. | None |
| Human approval gate | BUILD | `Orchestrator.approve_plan` | The gate is the core ethical requirement of the specification. It is a state transition on the plan, audited in `audit_log`. | None |
| Tool allowlist | BUILD | `agents/tools.py` registry | Each tool declares its allowed agents; the orchestrator refuses any other name. This is the guardrail against a model reaching arbitrary code. | None |

### Specialized agents

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Agent Salles | EXTEND | `services/booking.py`, `rooms` router | The deterministic room and booking rules already existed in Block 1. The agent reuses them through tools and adds the selection strategy, the per-room justification and the motivated refusal. | None |
| Agent Affectation | EXTEND | `services/allocation.py`, `allocation` router | The deterministic distribution was extracted from the router into a service so the agent and the API share one implementation: a plan executed by the orchestrator produces the same seating plan as a direct API call. | None |
| Agent Surveillance | BUILD | `agents/proctoring_agent.py` | Verifies camera coverage and lists the non-biometric signals. It never produces a disciplinary conclusion; the refusal is explicit in its output schema. | None |
| Agent Apprentissage | BUILD | `agents/learning_agent.py` | Structured course summary. The mock exam, grading and progression actions belong to the student learning loop (Block 3) and are deliberately not implemented here. | None |
| Shared allocation service | BUILD | `backend/src/backend/services/allocation.py` | Extracts `compute_distribution` / `allocate_students` / `build_seating_plan` / `export_attendance_csv` from the Block 1 router. Behaviour is unchanged (Block 1 tests still pass). | None |
| Shared booking service | BUILD | `backend/src/backend/services/booking.py` | Extracts the conflict detection and the EXCLUDE-constraint handling into a service with domain errors instead of HTTP exceptions. | None |

### Reliability and guardrails

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Schema validation of agent outputs | REUSE | Pydantic v2 | Each action declares an output model; an answer that does not validate fails the step with `LLM_OUTPUT_INVALID` and produces no side effect. | None |
| Plan/database consistency check | BUILD | `RoomAgent._check_consistency` | The spec (§T41) asks for the detection of a plan that does not match the real state of the database. The room agent refuses a proposal that mentions a room the tool did not return (`PLAN_INCONSISTENT`). | None |
| Latency and cost measurement | REUSE | `settings` + `audit.log_audit` | Cost is estimated from a 4-characters-per-token heuristic and a per-provider price setting; every call is written to `audit_log` with the action `LLM_CALL`. | None |
| Step isolation | BUILD | SQLAlchemy SAVEPOINT (`db.begin_nested`) | A failing step rolls back only its own writes; the plan, its trace and the audit log survive. | None |

### Frontend plan viewer

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Plan viewer page | BUILD | Angular standalone component, Tailwind, signals | Project-specific screen: steps, agents, statuses, durations, outputs, attention points, approval and trace. | None |
| API service | BUILD | `AgentsService` following the `RoomsService` / `ExamsService` pattern | Small, project-specific service over the new `/agents/plans` endpoints. | None |
| Status rendering | REUSE | Tailwind classes already used by the admin pages | Same visual language as the Block 1 pages. | None |

**Reuse rationale:** Block 2 reuses the entire Block 0/1 stack (models, schemas, auth, audit, LLM client, room and allocation rules). No new dependency was added. The only structural change to Block 1 code is the extraction of the booking and allocation rules into `backend/src/backend/services/`, so that the REST API and the agents share one implementation instead of duplicating the business rules.

### Provider configuration (Ollama Cloud)

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Online provider switch | EXTEND | `LLMClient` + `llm/config.py` | The provider abstraction already existed; only the model identifier was missing (it was hardcoded to `"default"`), so `LLMConfig.model_for()` and the `*_MODEL` settings were added. No new client, no new dependency. | None |
| OpenAI-compatible call | REUSE | `httpx` (already a dependency) | Ollama Cloud exposes `POST {base}/chat/completions`; `httpx` is enough, no SDK. | None |
| Model identifier | INTEGRATE | Provider's own `GET {base}/models` | The identifier is read from the provider instead of being guessed; `glm-5.3-flash` was verified against the account. | None |
| Connectivity check | BUILD | `backend/scripts/check_ollama_cloud.py` + `tests/test_ollama_cloud.py` | The project had no way to tell whether the hosted provider was usable. The script reports the endpoint, the model, the latency and the token usage, and never prints the key. The pytest version is opt-in so the default suite stays offline. | None |
| Schema in the prompt | EXTEND | `agents/llm_bridge.py` | The schema was only used as a cache key, so the model never saw the field names and answered with its own. The schema is now appended to the prompt; this is what makes the online mode usable at all. | None |
| Model output vs. facts | BUILD | `BaseAgent.ask_model(narrative_fields=...)` | The model fills the declared narrative fields only; the factual fields always come from the deterministic tools, so an online plan cannot differ from the offline one on substance. | None |

**Reuse rationale:** No new dependency, no new HTTP client and no new provider
abstraction. The existing `LLMClient` was repaired and completed rather than
replaced, and the whole online mode is a configuration change.

---

## Dependencies added in Block 0

| Dependency | Version | License | Purpose | Compatibility |
|------------|---------|---------|---------|---------------|
| `passlib[bcrypt]` | latest compatible | BSD | Password hashing | Python 3.11, FastAPI |
| `python-jose[cryptography]` | latest compatible | MIT | JWT signing/validation | Python 3.11, FastAPI |
| `psycopg[binary]` | 3.3.10 | LGPL | PostgreSQL driver with bundled libpq | Python 3.11, SQLAlchemy 2 |
| `email-validator` | 2.2.0 | MIT | Email validation for Pydantic `EmailStr` | Python 3.11, Pydantic v2 |

---

## Open-source alternatives considered

### Auth

- **Authlib / OAuth**: too heavy; we only need simple JWT login, not OAuth.
- **FastAPI-Users**: excellent but opinionated and adds an abstraction layer we do not need for three roles.
- **Starlette's built-in auth**: insufficient for JWT + role guards.

### LLM

- **OpenAI Python SDK**: standard but adds a dependency. Rejected because `httpx` already installed and OpenAI-compatible endpoints are trivial to call directly.
- **LangChain / LlamaIndex**: too heavy for deterministic offline templates and simple provider calls.

### Frontend auth

- **@auth0/auth0-angular**, **angular-oauth2-oidc**: overkill for local JWT + role guards.

---

## How to update this register

When implementing a new feature:

1. Search existing code, dependencies, Skills, MCPs, and docs.
2. Choose REUSE / EXTEND / INTEGRATE / BUILD.
3. Add a row to the relevant block table.
4. If a dependency is added, record name, version, license, purpose, and compatibility.
5. If custom code is created, explain why existing solutions were unsuitable.

---

## Block 3 — Learning loop, proctoring review, audit read side

| Feature | Decision | Existing solution | Why chosen / why custom | Dependencies added |
|---------|----------|-------------------|-------------------------|--------------------|
| Learning domain service | BUILD | `backend/services/allocation.py` pattern | Reuses the service-layer convention: deterministic core shared by REST + agent. | None |
| Summary grounding | REUSE | seeded `documents`/`document_chunks` tables + `tool_get_course_context` | Source-grounded summaries are a spec requirement (§6.5); no new storage needed. | None |
| Mock-exam generation | BUILD | seeded `past_exams.questions_json` bank | Blueprint counts must be deterministic; bank-first then deterministic pool. | None |
| Grading engine | BUILD | — | Exact MCQ key match + keyword-coverage scoring with per-question justification (AC-A3); no library fits. | None |
| Progress analysis | REUSE | `skill_scores` table from §7.2 schema | Spec-designed storage; computed weakness thresholds in code. | None |
| Proctoring review API | BUILD | seeded `proctoring_incidents`/`proctoring_sessions` | Only decision route: PATCH confirmed/dismissed + comment; privacy rules enforced in tests. | None |
| Session report aggregation | REUSE | SQLAlchemy `func.count` + joins | Standard aggregation; no PII in payload. | None |
| Audit read API | REUSE | `AuditLog` model + `log_audit` writer | Read side only: GET routes, pagination, action filter. | None |
| Frontend learning UI | BUILD | existing Tailwind card/table patterns, `HttpClient` services, role guards | Consistent with admin pages; signal-based state like other components. | None |
| Proctoring console UI | BUILD | existing filter-form + table patterns | Review form with mandatory comment; no identity columns rendered. | None |
| Audit viewer UI | BUILD | existing table + select filter patterns | Append-only notice surfaced. | None |
| Non-Docker startup | INTEGRATE | pip `pgserver` / `postgresql-binaries` + `pg_ctl` | AC-T2 without Docker Desktop; same schema/seed scripts reused. | None (environment tooling) |

---

## Integration milestones M1–M4 (open-source reuse)

| Capability | Source project & license | Reused code unit | Destination | Nature |
|---|---|---|---|---|
| Document chunking | RAGFlow (Apache-2.0) | mergeGeneralUnits*/mergeGeneralChunk (Go) | knowledge/rag_chunker.py | Direct port |
| Hybrid retrieval | kotaemon (Apache-2.0) | VectorRetrieval.run("hybrid") | knowledge/retrieval.py | Adapted port (+BM25, RRF, course scoping) |
| Socratic tutoring FSM | OpenTutor (MIT) | SocraticEngine + transitions + directives | tutoring/socratic_engine.py | Direct port |
| Spaced repetition | OpenTutor (MIT) | FSRS-5/6 scheduler + urgency | tutoring/fsrs.py | Direct port |
| Mastery scoring | DeepTutor (Apache-2.0) | compute_mastery | tutoring/mastery.py | Direct port |
| Teacher assistants | LAMB (GPL-3.0) | ScenarioStore semantics | tutoring/assistants.py | Behavioural re-implementation |
| Learning analytics | Moodle LA (GPL-3.0+) | quiz aggregation + privacy threshold | analytics/service.py | Behavioural re-implementation |
| Video indicators | AI-Proctor (no license) | optical-flow + EventTracker patterns | video/detectors.py | Behavioural re-implementation |
