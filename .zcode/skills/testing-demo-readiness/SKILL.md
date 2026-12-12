---
name: testing-demo-readiness
description: Write tests validate user journeys prepare demo data and verify demo readiness for EduMind AI.
version: 1.0.0
---

# Skill: testing-demo-readiness

## Purpose

Ensure the prototype is testable and demo-ready:
- Frontend unit and integration tests.
- Backend and database integration tests.
- API integration tests.
- Reproducible demo data and scripts.
- Offline functionality verification.
- Startup and recovery procedures.
- Identify and fix demo-blocking bugs.

## When to invoke

- After every major feature.
- Before a demo rehearsal.
- When preparing the final checklist.

## Workflow

1. Run the full test suites:
   - `frontend`: `ng test --watch=false --browsers=ChromeHeadless`.
   - `backend`: `uv run pytest`.
2. Start the application stack and run end-to-end checks with the Playwright MCP.
3. Verify the main user journeys: login room list exam creation allocation proctoring review.
4. Run the offline fallback scenario.
5. Update `evaluation/RESULTS.md` with test outcomes.

## Demo data

- Seed scripts live in `database/init/`.
- A re-play script should reset the database and re-seed before each demo.

## Invocation

> "Run the full test suite and report any demo-blocking issues."

## Tests

- `ng test` and `uv run pytest` pass.
- The Playwright MCP can navigate the main pages.
- Offline fallback returns a valid response.
- Startup commands in `docs/DEVELOPMENT_GUIDE.md` work end to end.

## Location

`.zcode/skills/testing-demo-readiness/SKILL.md`
