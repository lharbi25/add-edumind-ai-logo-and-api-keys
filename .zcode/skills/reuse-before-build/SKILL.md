---
name: reuse-before-build
description: Search the existing EduMind AI codebase for reusable components services APIs and schemas before creating anything new.
version: 1.0.0
---

# Skill: reuse-before-build

## Purpose

Enforce the project-wide rule: **reuse before build**.
- Search existing components functions services endpoints models and database tables.
- Reuse existing implementations when they fit the need.
- Avoid unnecessary dependencies and duplicated code.
- Document clearly when reuse is impossible and a new implementation is required.

## When to invoke

- Before creating any new file function component endpoint or table.
- When a new feature overlaps with an existing one.
- During code review to detect duplication.

## Workflow

1. Ask the user for the intent (feature fix refactor).
2. Search the repository with the Filesystem MCP and Git MCP.
3. Check the following locations:
   - `frontend/src/app/components/`
   - `frontend/src/app/services/`
   - `backend/src/backend/`
   - `database/init/`
   - `docs/BASELINE_AUDIT.md`
4. If a reusable asset exists prefer extending it over creating a new one.
5. If reuse is impossible document the reason in the code comment or in `docs/DECISIONS.md`.

## Decision log format

When creating new code add a note:

```text
Decision: New implementation required.
Reason: Existing <asset> does not cover <requirement> because <justification>.
```

## Invocation

> "Check if we already have a room-booking service before creating a new one."

## Tests

- For every new file created verify no equivalent file already exists.
- Review `docs/DECISIONS.md` for documented reuse decisions.

## Location

`.zcode/skills/reuse-before-build/SKILL.md`
