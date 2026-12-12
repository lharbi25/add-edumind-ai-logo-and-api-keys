---
name: codebase-audit
description: Audit the EduMind AI repository to map architecture dependencies existing features technical debt and missing pieces.
version: 1.0.0
---

# Skill: codebase-audit

## Purpose

Inspect the entire EduMind AI repository and produce a structured audit:
- Frontend backend database and AI architecture.
- Existing features and completeness.
- Bugs incomplete code duplicated code and technical debt.
- Dependencies versions and compatibility.
- Missing features relative to the baseline plan.

## When to invoke

- At the start of every new block or feature.
- Before proposing a new implementation.
- When onboarding or syncing with the shared baseline.
- After a major merge to update the audit report.

## Workflow

1. Use the Filesystem MCP to explore `frontend/`, `backend/`, `database/`, `docs/`, `evaluation/`.
2. Use the Git MCP to identify the current baseline commit and branch.
3. Read `README.md`, `AGENTS.md`, `pyproject.toml`, `frontend/package.json`, `database/docker-compose.yml`.
4. List routes components database tables and configuration files.
5. Compare findings with `docs/BASELINE_AUDIT.md` and update it.
6. Output a concise report with architecture status feature inventory missing inventory dependency report baseline commit.

## Invocation

No special command required. The skill is loaded automatically when the agent works in this repository. To force an audit ask:

> "Run codebase-audit on the EduMind AI repository and update docs/BASELINE_AUDIT.md."

## Tests

- Verify the report covers frontend backend database and AI layers.
- Verify the baseline commit recorded matches `git rev-parse HEAD`.
- Verify no generated or secret files are included in the audit.

## Location

`.zcode/skills/codebase-audit/SKILL.md`
