# DEVELOPMENT_GUIDE.md

## Start the full stack

1. **Terminal 1 — PostgreSQL**
   ```bash
   cd database
   docker compose up -d
   ```

2. **Terminal 2 — Backend**
   ```bash
   cd backend
   cp .env.example .env
   # `LLM_MODE=offline` (the default) needs no key and no network.
   # To use the hosted provider, set OLLAMA_CLOUD_API_KEY in .env and
   # LLM_MODE=ollama — see docs/AI_PROVIDERS.md.
   uv run uvicorn backend.main:app --reload --port 8000
   ```

3. **Terminal 3 — Frontend**
   ```bash
   cd frontend
   ng serve --host 127.0.0.1 --port 4200
   ```

4. **Open the app**
   - Frontend: http://localhost:4200
   - Backend docs: http://localhost:8000/docs
   - Backend health: http://localhost:8000/api/v1/health

## AI provider configuration

`LLM_MODE` selects the provider used by the orchestrator:

| Value | Behaviour | Key required |
|-------|-----------|--------------|
| `offline` (default) | deterministic substitute, no network | no |
| `ollama` | Ollama Cloud, OpenAI-compatible endpoint | `OLLAMA_CLOUD_API_KEY` |
| `zai` | Z.ai, OpenAI-compatible endpoint | `ZAI_API_KEY` |

Check the hosted provider without exposing the key:

```bash
cd backend
uv run python scripts/check_ollama_cloud.py
```

Full documentation: `docs/AI_PROVIDERS.md`.

## Daily workflow

1. Run `git status` and sync with the shared baseline.
2. Load the relevant Skill before coding:
   - Frontend work → `angular-frontend`
   - Backend/database work → `fastapi-postgres`
   - AI/agent work → `agentic-llm-integration`
   - Proctoring → `proctoring-privacy`
   - Testing → `testing-demo-readiness`
   - Security → `security-secrets`
3. Before creating new code, run `codebase-audit` and `reuse-before-build`.
4. Write or update tests for any changed logic.
5. Validate in a browser with the Playwright MCP.
6. Run a security scan before committing.

## Useful commands

### Frontend

```bash
cd frontend
ng serve
ng build
ng test --watch=false --browsers=ChromeHeadless
```

### Backend

```bash
cd backend
uv run uvicorn backend.main:app --reload --port 8000
uv run pytest
```

### Database

```bash
cd database
docker compose up -d
docker exec -it edumind-postgres psql -U edumind -d edumind
```

### Security scan

```bash
# Frontend
npm audit

# Backend
uv run pip-audit  # if installed
```

## Coding conventions

- TypeScript: strict mode enabled; use signals for local state.
- Python: type hints, Pydantic validation, explicit SQLAlchemy transactions.
- All routes under `/api/v1`.
- No secrets in source; use `.env`.
- Tailwind classes only; minimum UI text `text-sm` on white.
