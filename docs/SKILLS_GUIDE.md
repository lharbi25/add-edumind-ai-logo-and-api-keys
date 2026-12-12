# SKILLS_GUIDE.md

## Overview

Eight custom Skills are installed as workspace-scoped instructions under `.zcode/skills/`. They are loaded automatically when the coding agent works in this repository.

| Skill | Location | Purpose |
|-------|----------|---------|
| `codebase-audit` | `.zcode/skills/codebase-audit/SKILL.md` | Inspect the repository and produce an architecture/implementation audit. |
| `reuse-before-build` | `.zcode/skills/reuse-before-build/SKILL.md` | Search existing code before creating anything new. |
| `angular-frontend` | `.zcode/skills/angular-frontend/SKILL.md` | Work with Angular 18 + Tailwind CSS. |
| `fastapi-postgres` | `.zcode/skills/fastapi-postgres/SKILL.md` | Work with Python 3.11 FastAPI and PostgreSQL 15. |
| `agentic-llm-integration` | `.zcode/skills/agentic-llm-integration/SKILL.md` | Integrate Z.ai and Ollama Cloud with deterministic offline fallback. |
| `proctoring-privacy` | `.zcode/skills/proctoring-privacy/SKILL.md` | Implement proctoring with strict privacy limits. |
| `testing-demo-readiness` | `.zcode/skills/testing-demo-readiness/SKILL.md` | Test, validate user journeys, and prepare demo data. |
| `security-secrets` | `.zcode/skills/security-secrets/SKILL.md` | Protect secrets and run security checks. |

## How to invoke a Skill

Skills are not slash commands; they are instructions loaded into context. To use one, ask the agent directly, for example:

> "Run `codebase-audit` and update `docs/BASELINE_AUDIT.md`."

> "Check `reuse-before-build` before adding a new room-booking service."

> "Use `angular-frontend` to create a room list page."

## Skill installation details

All Skills are **custom-created** because no trusted source offered the exact names required by the mission. Each `SKILL.md` contains:

- Frontmatter with `name`, `description`, and `version`.
- Purpose and conventions.
- When to invoke.
- Workflow steps.
- Example invocation.
- Tests and verification steps.
- Exact file location.

## Updating Skills

If the team wants to refine a Skill, edit the corresponding `.zcode/skills/<name>/SKILL.md` and commit the change to the shared baseline.
