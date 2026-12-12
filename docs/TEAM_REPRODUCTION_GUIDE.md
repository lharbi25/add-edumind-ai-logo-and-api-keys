# TEAM_REPRODUCTION_GUIDE.md

## Purpose

This guide ensures that all three team members can independently reproduce the complete EduMind AI stack from the same validated baseline. Each member builds the full project (Angular frontend, FastAPI backend, PostgreSQL database, LLM client, agents, tests, and demo scenario) on their own machine or copy. Merges are frequent, but no member depends on another to run the demo.

---

## Shared baseline

- **Validated baseline commit:** `8454a0d`
- **Repository layout:** keep `frontend/`, `backend/`, `database/`, `docs/`, `evaluation/`, `.zcode/`
- **Do not rename folders** to match the spec's `apps/web/` layout unless explicitly decided later.

---

## Per-member setup

### Step 1 — Clone / fork the shared repository

```bash
git clone <shared-remote-url> edumind-ai
# OR fork on GitHub/GitLab and clone your fork
```

### Step 2 — Check out the validated baseline

```bash
cd edumind-ai
git fetch origin
git checkout 8454a0d
git checkout -b feat/<member>-foundation   # e.g., feat/m1-foundation
```

Replace `<member>` with `m1`, `m2`, or `m3`.

### Step 3 — Install prerequisites

| Tool | Required version | Verify |
|------|----------------|--------|
| Git | 2.40+ | `git --version` |
| Node.js | 18 or 20 LTS (24 works but unsupported) | `node --version` |
| npm | 9+ | `npm --version` |
| Angular CLI | 18 | `ng version` |
| Python | 3.11 | `python --version` |
| uv | 0.12+ | `uv --version` |
| Docker Desktop | any recent | `docker --version` |

> **Note:** Node.js 24 is currently installed in the reference environment and Angular 18 builds successfully, but the team should prefer Node 20 LTS to avoid unsupported-version warnings.

### Step 4 — Configure environment

```bash
cp .env.example .env
# Edit .env and set:
#   LLM_MODE=offline
#   DATABASE_URL=postgresql://edumind:edumind@localhost:5433/edumind
# Leave Z.ai and Ollama Cloud keys empty for offline reproduction.
```

Never commit `.env`.

### Step 5 — Start PostgreSQL

```bash
cd database
docker compose up -d
sleep 5
pg_isready -h localhost -p 5433 -U edumind
```

To recreate the database from scratch (drops the volume and re-applies the
schema and the seed scripts):

```bash
bash database/reset.sh      # Linux / macOS / Git Bash
powershell -File database/reset.ps1   # Windows PowerShell
```

The schema holds 17 base tables and 1 view since Block 2 (`agent_plans` was
added for the orchestrator). Verify with:

```bash
docker compose exec -T postgres psql -U edumind -d edumind \
  -c "SELECT table_type, COUNT(*) FROM information_schema.tables WHERE table_schema='public' GROUP BY table_type;"
```

### Step 6 — Install backend dependencies

```bash
cd backend
uv sync
uv run pytest -q   # should show 2 baseline tests passing
```

### Step 7 — Install frontend dependencies

```bash
cd frontend
npm install
ng build
ng test --watch=false --browsers=ChromeHeadless
```

---

## Independent implementation workflow

### Each member does the same sequence

1. **Block 0 (H0–H4):** schema, seed, auth/RBAC, audit log, LLMClient + offline fallback, Angular login shell.
2. **Block 1 (H4–H12):** rooms/booking/exams/allocation APIs, contract v0, mocks, admin UI.
3. **Block 2 (H12–H20):** UI on real APIs, teacher/student shells, orchestrator + plan viewer.
4. **Block 3 (H20–H30):** proctoring + learning APIs and UIs.
5. **Block 4 (H30–H38):** demo scenario, integration tests, single-command startup.
6. **Block 5 (H38–H46):** rehearsals, fallback paths, `demo-v1` tag.
7. **Block 6 (H46–H48):** delivery.

See [`docs/IMPLEMENTATION_ROADMAP_48H.md`](docs/IMPLEMENTATION_ROADMAP_48H.md) for detailed tasks.

### Git discipline

- **Branch naming:** `feat/m1-*`, `feat/m2-*`, `feat/m3-*`, `fix/*`.
- **Conventional commits:** `feat(api): add room booking conflict test [Txx]`.
- **Merge at least once per 6-hour block** into `main` on your own copy or into the shared `main` via pull request.
- **Never force-push to shared `main`.**
- **Tag the baseline on your copy:** `git tag baseline-8454a0d`.
- **Tag the demo:** `git tag demo-v1` at H44.

### What to share

- API contract changes (must be identical across copies).
- Schema changes (M2 lead approves, but all members must apply the same schema to their own database init scripts).
- Demo account credentials and seed data.
- Offline fallback templates and prompt wording.

### What not to divide

- Do **not** split features by member. Every member implements every feature.
- Do **not** make one member wait for another's backend to build their frontend.
- Do **not** share compiled secrets, `.env` files, or personal API keys.

---

## Per-member verification checklist

Before any sync meeting, each member must be able to check every box on their own machine:

### Block 0

- [ ] `docker compose up` in `database/` recreates schema + seed.
- [ ] `uv run pytest` passes login + RBAC + audit tests.
- [ ] `ng build` succeeds.
- [ ] Login as admin/teacher/student works locally.
- [ ] `LLMClient.generate()` returns deterministic text in offline mode.

### Block 1

- [ ] `GET /api/v1/rooms` with filters returns correct data.
- [ ] `POST /api/v1/room-bookings` returns 409 on overlap.
- [ ] `POST /api/v1/exams/{id}/allocate` covers all registered students.
- [ ] Admin UI pages render against mocks and real API.
- [ ] `docs/api-contract.md` v0 exists and matches implementation.

### Block 2

- [ ] Login → create exam → allocate → view seating plan works end-to-end.
- [ ] Orchestrator returns a plan with ≥3 steps.
- [ ] Unapproved plan execution is rejected.
- [ ] Plan viewer renders real data.

### Block 3

- [ ] Proctoring review console polls and records decisions.
- [ ] Student course summary, mock exam, and grading work offline.
- [ ] Privacy guardrails: no biometric/sanction fields in code.

### Block 4

- [ ] `docs/DEMO_SCENARIO.md` runs in ≤8 minutes offline.
- [ ] Single-command startup works from a clean clone.
- [ ] All acceptance tests in `docs/ACCEPTANCE_TESTS.md` pass.
- [ ] No secrets committed (`git grep` returns no keys).

### Block 5

- [ ] Member can demo solo in <8 minutes.
- [ ] Three fallback paths rehearsed.
- [ ] `demo-v1` tag pushed.

---

## Sync meeting protocol

### H4, H8, H16, H26, H34, H42 syncs (15–30 min)

1. **Round-robin demo:** each member shows their copy running the current block's deliverable.
2. **Contract check:** read one representative request/response; all copies must match.
3. **Test report:** each member reports `uv run pytest` and `ng test` counts.
4. **Decision log:** M2 lead records schema/API arbitrage in `docs/DECISIONS.md`.
5. **Merge:** merge approved branches into `main` and push.

---

## Single-command startup (target state)

From the repository root:

```bash
# Unix / macOS / Git Bash
./start-demo.sh

# Windows PowerShell
.\start-demo.ps1
```

Expected behavior:

1. Starts PostgreSQL container.
2. Runs `database/init/01_baseline.sql` and `02_seed.sql` if tables do not exist.
3. Starts FastAPI backend on `http://localhost:8000`.
4. Starts Angular frontend on `http://localhost:4200`.
5. Prints demo credentials and `LLM_MODE`.
6. All services healthy within 60 seconds.

Until this script exists, use the manual steps in "Per-member setup".

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `docker compose` fails | Docker Desktop not running | Start Docker Desktop |
| `uv run pytest` fails | Python version mismatch | Use Python 3.11; check `pyproject.toml` |
| `ng build` fails with Node 24 | Angular 18 unsupported warning | Switch to Node 20 LTS if possible |
| `npm install` audit warnings | Inherited from Angular 18 | Do not force-upgrade; run `npm audit fix` only if time permits at H38 |
| Offline fallback returns empty | `LLM_MODE` not set | Set `LLM_MODE=offline` in `.env` and restart backend |
| Cross-member schema mismatch | Independent edits diverged | Sync at next meeting; M2 lead decides canonical schema |

---

## Reference documents

- [`docs/IMPLEMENTATION_ROADMAP_48H.md`](docs/IMPLEMENTATION_ROADMAP_48H.md) — hour-by-hour plan.
- [`docs/DEMO_SCENARIO.md`](docs/DEMO_SCENARIO.md) — 8-minute demo script.
- [`docs/ACCEPTANCE_TESTS.md`](docs/ACCEPTANCE_TESTS.md) — per-feature tests.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — technical arbitrage log.
- [`docs/REQUIREMENTS_TRACEABILITY.md`](docs/REQUIREMENTS_TRACEABILITY.md) — 94 traced requirements.
- [`AGENTS.md`](AGENTS.md) — engineering rules for coding agents.
