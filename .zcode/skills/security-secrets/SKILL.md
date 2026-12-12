---
name: security-secrets
description: Protect secrets validate security and prevent accidental credential exposure in EduMind AI.
version: 1.0.0
---

# Skill: security-secrets

## Purpose

Keep the EduMind AI project secure:
- Protect API keys and credentials in `.env` files.
- Configure environment variables correctly.
- Prevent accidental secret exposure in code commits logs screenshots and shared config.
- Check authentication authorization and input validation.
- Review dependencies for known vulnerabilities.
- Verify that no secrets are committed to Git.

## Conventions

- All secrets live in `.env` (not committed).
- Use `.env.example` as a template with empty values.
- Load secrets with `pydantic-settings` or `python-dotenv`.
- Use `git-secrets` or `truffleHog` style checks in CI.
- Validate and sanitize every user input on the backend.

## When to invoke

- Setting up the project on a new machine.
- Before every commit.
- When adding a new API integration or dependency.

## Workflow

1. Verify `.gitignore` includes `.env`, `.env.*.local`, logs, and local credential files.
2. Check `git status` for accidental secret files.
3. Run a grep scan for common secret patterns (keys tokens passwords).
4. Review `backend/src/backend/` for input validation and authentication.
5. Run `npm audit` and `uv run pip audit` (or `pip-audit`) if available.
6. Document security decisions in `docs/DECISIONS.md`.

## Invocation

> "Run a security scan and ensure no secrets are committed."

## Tests

- `git ls-files | grep -E "\.env|secret|key"` returns only `.env.example` or safe documentation.
- `npm audit` is reviewed and high/critical issues are documented.
- No hardcoded API key or password in source code.

## Location

`.zcode/skills/security-secrets/SKILL.md`
