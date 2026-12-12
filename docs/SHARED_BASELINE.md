# SHARED_BASELINE.md

## Common baseline

The repository at `C:\Users\adamh\.zcode\workspace\draft-92172913-a8ff-4fcc-bc32-af20c8b10efa` is the shared baseline for the three EduMind AI team members.

Baseline commit: `09591dd`.

Every member must:

1. Clone or copy this exact baseline.
2. Work from the same stack: Angular 18 + Tailwind, Python 3.11 + FastAPI, PostgreSQL 15, Z.ai / Ollama Cloud.
3. Develop the **complete** project independently, not separate modules.
4. Reuse existing code before creating new files.
5. Never commit API keys, secrets, or local `.env` files.

## How to reproduce the baseline on another computer

1. **Copy the repository** (or clone from the shared remote).
2. **Install prerequisites**:
   - Git, Node.js 18–20 (or 24 with caution), npm.
   - Python 3.11 and `uv`.
   - Docker Desktop (for PostgreSQL).
3. **Start PostgreSQL**:
   ```bash
   cd database
   docker compose up -d
   ```
4. **Install frontend dependencies**:
   ```bash
   cd frontend
   npm install
   ```
5. **Install backend dependencies**:
   ```bash
   cd backend
   uv sync
   cp .env.example .env
   # fill in real AI provider keys in .env
   ```
6. **Start the backend**:
   ```bash
   uv run uvicorn backend.main:app --reload --port 8000
   ```
7. **Start the frontend**:
   ```bash
   cd frontend
   ng serve
   ```

## Commit instructions

Use the baseline commit as the starting point:

```bash
git checkout 09591dd
```

Each member should create a personal branch for their work and merge back to the shared baseline at least once per six-hour block. Do not push directly to the shared baseline without team review.

## Synchronization rules

- Schema changes are owned by the backend lead and announced to the team.
- API contract changes are recorded in `docs/DECISIONS.md`.
- New dependencies require team approval to avoid version conflicts.
- Any member blocked by another's interface must flag it within 15 minutes.
