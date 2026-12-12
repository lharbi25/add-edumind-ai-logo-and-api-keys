:
# TECHNICAL_COMPATIBILITY.md

## Scope

This report verifies the technical compatibility of the current EduMind AI baseline against the original specification (§2 and §10). It covers the declared stack, runtime versions, integration points, and security/privacy architecture. Where a compatibility issue exists, the recommended remediation is noted; no destructive upgrades are proposed.

---

## 1. Frontend — Angular 18 + Tailwind CSS

### Declared versions

| Component | Version in baseline | Spec requirement | Status |
|-----------|---------------------|------------------|--------|
| Angular core | 18.2.14 | Angular 18 | ✅ Compatible |
| Angular CLI | 18.2.21 | Angular 18 | ✅ Compatible |
| TypeScript | 5.5.4 | Typical for Angular 18 | ✅ Compatible |
| Node.js | 24.13.1 | Angular 18 supports Node 18.19+ / 20.x | ⚠️ Unsupported but functional |
| npm | 11.21.1 | — | ✅ Compatible |
| Tailwind CSS | 3.4.19 | Tailwind CSS | ✅ Compatible |
| rxjs | 7.8.2 | — | ✅ Compatible |
| zone.js | 0.14.10 | — | ✅ Compatible |

### Evidence

```text
Angular CLI: 18.2.21
Node: 24.13.1 (Unsupported)
Package Manager: npm 11.21.1
OS: win32 x64

Angular: 18.2.14
... animations, common, compiler, compiler-cli, core, forms, platform-browser, platform-browser-dynamic, router
```

### Compatibility assessment

- **Angular 18** is correctly installed and uses the expected package set.
- **Build** succeeds in development configuration (`ng build` completed without errors).
- **Tailwind CSS** is initialized and configured with `content: ["./src/**/*.{html,ts}"]` in `tailwind.config.js`.
- **Node.js 24** is **not in Angular 18's officially supported range**. The CLI explicitly prints `(Unsupported)`. During testing the build still succeeded, but this is a latent risk:
  - A future Angular CLI or dependency check could hard-fail.
  - Some build-tooling paths (e.g., `esbuild`, native optional dependencies) may behave differently on Node 24.
  - Team members on different Node versions could encounter lockfile or peer-dependency warnings.

### Recommendation

- **Preferred:** downgrade the demo machine to **Node.js 20 LTS** (or 18.19+). This matches Angular 18 support and removes the warning.
- **Fallback:** keep Node 24 but add a `packageManager`/`engines` note and run `ng build` on every target machine before the demo. Do not upgrade to Angular 19 mid-hackathon.

### Spec compliance

- §2.4, p. 10: Angular standalone components + Tailwind — ✅ satisfied.
- §3.2, p. 12: no custom CSS except global — ✅ Tailwind-only approach in place.

---

## 2. Backend — Python 3.11 + FastAPI

### Declared versions

| Component | Version in baseline | Spec requirement | Status |
|-----------|---------------------|------------------|--------|
| Python | 3.11.15 | Python 3.11 | ✅ Compatible |
| FastAPI | 0.166.0 | FastAPI | ✅ Compatible |
| uvicorn | 0.56.0 | ASGI server | ✅ Compatible |
| SQLAlchemy | 2.1.10 | SQLAlchemy 2 | ✅ Compatible |
| psycopg | 3.3.10 | PostgreSQL driver | ✅ Compatible |
| Pydantic | 2.14.4 | Validation | ✅ Compatible |
| pydantic-settings | 2.16.4 | Settings management | ✅ Compatible |
| python-dotenv | 1.2.4 | `.env` loading | ✅ Compatible |
| httpx | 0.29.0 | HTTP client for LLM calls | ✅ Compatible |
| pytest | 9.2.0 | Testing | ✅ Compatible |

### Evidence

```text
FastAPI 0.166.0
SQLAlchemy 2.1.10
Pydantic 2.14.4
httpx 0.29.0
```

### Compatibility assessment

- **FastAPI 0.166.0** is the latest available version at audit time and runs on Python 3.11.
- **Pydantic 2** is installed; this aligns with modern FastAPI.
- **SQLAlchemy 2** is installed as required by the spec.
- **psycopg** (version 3) is installed, matching the spec’s `psycopg` driver.
- **Uvicorn 0.56.0** works with FastAPI lifespan and async patterns.
- A deprecation warning is emitted by `fastapi.testclient` because it still imports from `starlette.testclient` and recommends `httpx2`. This is a **minor warning**, not a blocker, and does not affect runtime behavior.

### Spec compliance

- §2.4, p. 10: FastAPI + Pydantic + async support — ✅ satisfied.
- §2.4, p. 10: SQLAlchemy 2 + explicit queries — ⚠️ SQLAlchemy installed but not yet used in code.
- §4.7, p. 9: psycopg driver — ✅ satisfied.

### Recommendation

- Do not upgrade FastAPI or Pydantic during the hackathon; the current versions are recent and compatible.
- Address the testclient warning only if time permits; it is not demo-blocking.

---

## 3. Database — PostgreSQL 15

### Declared versions

| Component | Version in baseline | Spec requirement | Status |
|-----------|---------------------|------------------|--------|
| PostgreSQL image | 15-alpine | PostgreSQL 15 | ✅ Compatible |
| Docker Desktop | 29.8.0 | Docker for containerized DB | ✅ Compatible |
| btree_gist extension | available in PostgreSQL 15 | Exclusion constraint | ✅ Available |

### Evidence

```text
Container edumind-postgres
Image: postgres:15-alpine
Tables: exam_registrations, exams, room_bookings, rooms, students
Status: accepting connections
```

### Compatibility assessment

- PostgreSQL 15 container starts successfully via `docker compose up -d`.
- The container initializes `uuid-ossp` extension.
- `btree_gist` extension is available and can be enabled for the exclusion constraint required by §7.3.
- Current schema is **minimal and not aligned** with §7.2:
  - No `users` table; `students` is separate and incomplete.
  - `rooms` uses `name` instead of `code`, and `equipment` JSONB instead of `features text[]`.
  - `room_bookings` lacks `booked_by`, `booking_date`, status, and the EXCLUDE constraint.
  - `exams` lacks `course_id`, `status`, `created_by`.
  - No `allocations`, `courses`, `documents`, `mock_exams`, `proctoring_sessions`, `audit_log`, etc.

### Spec compliance

- §2.4, p. 10: PostgreSQL 15 in container — ✅ satisfied.
- §7.2–7.3, pp. 34–40: full schema — ⚠️ not satisfied; requires rewrite of `database/init/01_baseline.sql`.

### Recommendation

- Rewrite the schema file to match §7.2 exactly before building endpoints. This is the highest-impact foundation task.
- Keep the `postgres:15-alpine` image; do not change PostgreSQL version.

---

## 4. Frontend / backend communication

### Current state

- Backend runs on `http://127.0.0.1:8000` with prefix `/api/v1`.
- Frontend runs on `http://127.0.0.1:4200`.
- CORS middleware is configured to allow `http://localhost:4200`.

### Verified behavior

| Test | Result |
|------|--------|
| Backend `/api/v1/health` from browser origin `localhost:4200` | ✅ Returns `{"status":"ok"}` |
| Frontend `ng build` | ✅ Succeeds |
| Frontend `ng serve` on `localhost:4200` | ✅ Serves welcome page |
| Playwright MCP navigates Angular app | ✅ Snapshot returned |

### Spec compliance

- §6.1, p. 25: Base URL `http://localhost:8000/api/v1` — ✅ satisfied for existing routes.
- §6.1, p. 25: CORS not explicitly required, but needed for separate dev servers — ✅ satisfied.

### Gaps

- No actual business endpoints exist yet to test cross-origin communication with real payloads.
- No HTTP interceptors for JWT or error handling on the frontend.

### Recommendation

- Keep the current CORS policy for local development.
- Add Angular HTTP interceptors for `Authorization: Bearer` header and global error display.
- Do not move to a single combined server; the separated frontend/backend architecture is correct per the spec.

---

## 5. AI provider architecture

### Current state

- Two OpenAI-compatible providers added to `C:\Users\adamh\.zcode\v2\config.json`:
  - `edumind-zai` pointing to `https://api.z.ai/api/paas/v4`.
  - `edumind-ollama-cloud` pointing to `https://ollama.com/v1`.
- API keys are empty (pending user input).
- No backend `LLMClient` exists yet.

### Verified behavior

| Test | Result |
|------|--------|
| Provider skeletons present | ✅ Yes |
| Z.ai live request | ⚠️ Not tested (no key) |
| Ollama Cloud live request | ⚠️ Not tested (no key / model ID) |
| Backend adapter | ❌ Not implemented |

### Compatibility assessment

- Both providers use the OpenAI-compatible request/response format, which is the same format consumed by `httpx` + manual JSON or by `openai` SDK if added later.
- The **Coding Plan endpoint** (`https://api.z.ai/api/coding/paas/v4`) and **General API endpoint** (`https://api.z.ai/api/paas/v4`) are documented as separate; the skeleton currently uses the General API endpoint and must be switched if the subscription is a Coding Plan.

### Spec compliance

- §3.4, p. 14: model adapter, cache, offline fallback — ❌ not implemented.
- §4.4, p. 9: `LLMClient.generate()` — ❌ not implemented.
- §6.1, p. 25: error code `LLM_UNAVAILABLE` and fallback — ❌ not implemented.

### Recommendation

1. Obtain the user’s Z.ai subscription type and key; set the correct endpoint.
2. Obtain the Ollama Cloud key and exact model ID; update `edumind-ollama-cloud.models`.
3. Implement a thin `LLMClient` wrapper using `httpx` with:
   - configurable provider (env var `LLM_PROVIDER=zai|ollama|offline`),
   - timeout and retry,
   - schema validation of outputs,
   - deterministic offline fallback that returns canned but context-aware responses.
4. Do **not** hardcode keys in source; store them only in `backend/.env` and the ZCode provider config.

---

## 6. Offline fallback

### Current state

- No offline mode exists.
- The `/api/v1/info` endpoint claims `offline_fallback: true`, but this is declarative only.

### Spec requirements

- §1.1, p. 5: deterministic offline substitute so the demo never depends on external services.
- §9.1, p. 46: offline mode active by default during the demo.
- §9.3, p. 49: offline demo as a fallback path.
- §9.4, p. 49: model unavailable → fallback activated.

### Compatibility assessment

- The architecture supports an offline switch (provider selection by env var), but the implementation is missing.
- The deterministic fallback must cover:
  - room selection (capacity + camera filter),
  - allocation strategy,
  - course summary structure,
  - mock exam blueprint,
  - mock exam grading.

### Recommendation

- Implement offline fallback **before** any cloud LLM feature so the demo is always resilient.
- Use rule-based templates and cached historical examples rather than stochastic generation.
- Add an environment variable `EDUMIND_OFFLINE=true` that forces all `LLMClient` calls to the deterministic path.

---

## 7. Authentication and authorization

### Current state

- No auth endpoint, no users table, no password hashing, no role guards.
- CORS is open to `localhost:4200` but no resource is protected.

### Spec requirements

- §6.2, p. 25: `POST /api/v1/auth/login` with signed 8-hour Bearer token.
- §6.1, p. 25: error code `AUTH_REQUIRED` (401) and `FORBIDDEN` (403).
- §10.5, p. 53: salted adjustable-cost password hashing; server-side authorization for each resource.
- §10.1, p. 50: proctoring routes write-only for admin/teacher; read own incidents only for students.

### Compatibility assessment

- FastAPI has no built-in auth; the team must add it. This is normal and expected.
- Pydantic and SQLAlchemy 2 are compatible with JWT libraries such as `python-jose` and password hashing with `passlib`/`bcrypt`.

### Recommendation

- Add `python-jose[cryptography]` and `passlib[bcrypt]` to `backend/pyproject.toml`.
- Store only password hashes in the database; never plaintext.
- Implement a FastAPI dependency `get_current_user` that validates the JWT and returns the user with role.
- Implement role-based access control (RBAC) dependencies: `require_admin`, `require_teacher_or_admin`, `require_owner_or_admin` for incidents.
- Do not rely on frontend role checks for security.

---

## 8. Proctoring evidence and audit trail

### Current state

- No proctoring tables, no detector, no review queue, no audit log.
- Privacy guardrails are documented in [`docs/DECISIONS.md`](docs/DECISIONS.md) and the `proctoring-privacy` Skill.

### Spec requirements

- §10.1–10.4, pp. 50–53:
  - No facial recognition or biometric identification.
  - No automatic sanction/scoring/disqualification.
  - Incident status limited to `pending`/`confirmed`/`dismissed`.
  - Seat label instead of identity; no PII in incident fields.
  - Audit log append-only.
- §7.2, p. 39: `proctoring_sessions` and `proctoring_incidents` tables.
- §7.3, p. 40: index on pending incidents, 7-day video retention, 90-day metadata retention.

### Compatibility assessment

- The chosen stack can enforce all of the above:
  - PostgreSQL constraints can limit `incident_type` to allowed non-biometric signals.
  - `requires_human_review` default `true` can be enforced at the schema level.
  - No `score` or `sanction` columns will exist in the table.
  - Audit log can be made append-only by exposing only INSERT via the API.
- The detector logic should run on **sample clips stored as files**, not on real camera streams, to respect §1.3 and §10.

### Recommendation

- Create the `proctoring_incidents` table with only the fields listed in §7.2.
- Explicitly reject any feature request that adds facial recognition, speaker identification, emotion detection, or automatic verdict fields.
- Use sample video files under `backend/media/samples/` and reference them by path, never by student identity.
- Implement a nightly/startup purge job that deletes fragments whose `retention_until` has passed.

---

## 9. Dependency security

### Current state

- `npm audit` reports 68 vulnerabilities in the frontend dependency tree (6 low, 39 moderate, 20 high, 3 critical). These are inherited from the Angular 18 / npm ecosystem generated by `ng new`.
- No Python vulnerabilities were checked (no `pip-audit` installed).
- No secrets are committed; `.env` is ignored.

### Recommendation

- Do **not** run `npm audit fix --force` during the hackathon; it could upgrade Angular to an incompatible version.
- If time permits at H40+, run `npm audit fix` (without `--force`) and test `ng build` immediately.
- Add `pip-audit` as a dev tool and run it before the final demo.
- Continue to use `.env` for all secrets and keep it out of Git.

---

## 10. Summary of compatibility verdicts

| Area | Verdict | Notes |
|------|---------|-------|
| Angular 18 stack | ✅ Compatible | Node 24 unsupported but functional; prefer Node 20. |
| FastAPI / Python 3.11 | ✅ Compatible | Recent versions, no blockers. |
| PostgreSQL 15 | ✅ Compatible | Schema needs complete rewrite to match spec. |
| Frontend/backend comms | ✅ Compatible | CORS configured; real endpoints missing. |
| AI providers | ⚠️ Configured but untested | Keys pending; adapter not built. |
| Offline fallback | ❌ Not implemented | Must be built before demo. |
| Auth / RBAC | ❌ Not implemented | Required before any protected feature. |
| Proctoring / privacy | ❌ Not implemented | Schema and guardrails missing. |
| Security scan | ⚠️ npm audit warnings | Inherited; avoid forced upgrades. |

---

## 11. Actions requiring approval

1. **Node.js version:** downgrade to Node 20 LTS on the demo machine (recommended but not mandatory).
2. **Repository layout:** keep `frontend/`, `backend/`, `database/` instead of spec’s `apps/web/`, `apps/api/`, `db/` (recommended to avoid churn).
3. **Z.ai endpoint:** confirm whether the subscription is General API or Coding Plan so the correct `baseURL` can be set.
4. **Ollama Cloud model ID:** provide the exact model ID available in the account.
