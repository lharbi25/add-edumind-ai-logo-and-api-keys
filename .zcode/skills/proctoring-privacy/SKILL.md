---
name: proctoring-privacy
description: Implement proctoring evidence and review workflows while respecting strict privacy and ethics limits.
version: 1.0.0
---

# Skill: proctoring-privacy

## Purpose

Build the proctoring evidence and review workflows:
- Ingest example video streams and detect only non-biometric indicators.
- Maintain evidence traceability and audit logs.
- Require human review for every suspicious indicator.
- Produce session reports with indicator counts by type and room.

## Strict limitations

- **No facial recognition.**
- **No biometric identity verification.**
- **No automatic cheating verdict.**
- **No automated student scoring.**
- **No real-time multi-camera video processing.**

## Allowed indicators

Examples of non-biometric indicators:
- Unusual keyboard/mouse activity (if available from sample metadata).
- Screen focus changes (from sample metadata).
- Audio volume anomalies (not speaker identification).
- Timestamped events only; no identity inference.

## When to invoke

- Implementing or reviewing proctoring features.
- Adding new indicators or review workflows.
- Validating privacy compliance before a demo.

## Workflow

1. Run `codebase-audit` and `reuse-before-build` first.
2. Use sample video/audio files stored under `backend/media/samples/`.
3. Record events in the `proctoring_events` table with session timestamp type confidence and raw fragment path.
4. Present events in a human review queue in the Angular console.
5. Log reviewer decision and motivation in `review_decisions`.
6. Never infer identity or cheating; label only: "indicator to review."

## Invocation

> "Add a review queue endpoint that lists proctoring indicators pending human validation."

## Tests

- Verify no facial or biometric code exists in the repository (`grep -R -i "face\|biometric\|identity\|recognition"`).
- Verify the review queue requires a human decision before any flag is shown to students.
- Verify sample media are stored locally and not streamed from a real camera.

## Location

`.zcode/skills/proctoring-privacy/SKILL.md`
