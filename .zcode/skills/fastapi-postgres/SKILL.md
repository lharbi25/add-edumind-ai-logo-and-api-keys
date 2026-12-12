---
name: fastapi-postgres
description: Develop and maintain the Python 3.11 FastAPI backend and PostgreSQL 15 database for EduMind AI.
version: 1.0.0
---

# Skill: fastapi-postgres

## Purpose

Build extend and test the EduMind AI backend and database:
- FastAPI endpoints Pydantic validation authentication and error handling.
- PostgreSQL 15 schemas migrations and transactions.
- Deterministic business logic for room booking and student allocation.
- Integration tests against the real database.

## Conventions

- Python 3.11 with type hints.
- Use `pydantic-settings` for configuration.
- Use SQLAlchemy 2 with explicit transactions.
- Database URL from environment variable `DATABASE_URL`.
- All routes under `/api/v1`.
- Use `psycopg` driver.

## When to invoke

- Adding or editing API endpoints models or schemas.
- Changing the PostgreSQL schema.
- Debugging database connections or migrations.

## Workflow

1. Run `codebase-audit` and `reuse-before-build` first.
2. Update SQL migration files in `database/init/` if the schema changes.
3. Implement FastAPI routers in `backend/src/backend/`.
4. Add tests in `backend/tests/`.
5. Run the backend with `uv run uvicorn backend.main:app --reload`.
6. Validate with `pytest` and a direct database query.

## Common commands

```bash
cd database && docker compose up -d    # Start PostgreSQL
cd backend
cp .env.example .env
uv run uvicorn backend.main:app --reload --port 8000
uv run pytest
```

## Invocation

> "Add a FastAPI endpoint to create an exam with conflict detection."

## Tests

- Backend starts and `/api/v1/health` returns `{"status":"ok"}`.
- `uv run pytest` passes.
- Database seed data is accessible via the API or `psql`.

## Location

`.zcode/skills/fastapi-postgres/SKILL.md`
