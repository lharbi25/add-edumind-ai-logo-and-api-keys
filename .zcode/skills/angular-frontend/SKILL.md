---
name: angular-frontend
description: Work professionally with Angular 18 and Tailwind CSS for the EduMind AI frontend.
version: 1.0.0
---

# Skill: angular-frontend

## Purpose

Build extend and test the EduMind AI Angular 18 frontend:
- Reusable standalone components.
- Routing guards services forms signals-based state.
- API integration with the FastAPI backend.
- Consistent Tailwind CSS usage responsive design and accessibility.
- Browser-based UX validation.

## Conventions

- Use **standalone components** (`standalone: true`).
- Prefer Angular **signals** for local component state.
- Services are injectable and use `HttpClient`.
- API base URL: `http://localhost:8000/api/v1`.
- Tailwind utility classes only; no custom CSS except in `styles.scss`.
- Minimum body text: 14 pt equivalent (`text-sm` minimum for UI copy `text-base` for body).
- Contrast must be AA-compliant; avoid greys below `text-slate-500` on white.

## When to invoke

- Creating or editing frontend features.
- Refactoring components routes or services.
- Running frontend tests or validating in a browser.

## Workflow

1. Run `codebase-audit` and `reuse-before-build` first.
2. Check `frontend/src/app/` for existing modules and naming conventions.
3. Implement in small focused files.
4. Add or update unit tests in `.spec.ts` files.
5. Run `ng serve` and open the application with the Playwright MCP to verify.
6. Document notable UI decisions in `docs/DECISIONS.md`.

## Common commands

```bash
cd frontend
ng serve                     # Dev server on http://localhost:4200
ng test --watch=false       # Run unit tests once
ng build                    # Production build
```

## Invocation

> "Add an Angular room list page using the existing API service."

## Tests

- `ng build` succeeds.
- `ng test` passes for any changed `.spec.ts`.
- The Playwright MCP can load `http://localhost:4200` without console errors.

## Location

`.zcode/skills/angular-frontend/SKILL.md`
