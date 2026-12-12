# DEMO_SCENARIO.md

## Demo identity

- **Name:** EduMind AI
- **Tagline:** Agentic exam management and learning assistance, transparent and under human control.
- **Duration:** 8 minutes (hard ceiling).
- **Mode:** Offline deterministic fallback only — no live Z.ai or Ollama Cloud calls.
- **Baseline:** commit `8454a0d`.

---

## Pre-demo checklist (2 minutes before start)

1. `bash database/reset.sh` — recreates the volume, re-applies the schema and re-seeds a reproducible database.
2. `cd backend && uv run uvicorn backend.main:app --reload` (or production command).
3. `cd frontend && ng serve` (or `npm run start:demo`).
4. Verify `.env` contains `LLM_MODE=offline`.
5. Open browser at `http://localhost:4200`.
6. Have the demo cheat sheet visible (next slide or printed).
7. Projector: high-contrast mode, text ≥14 pt.
8. No live AI API keys are required or loaded.

**Optional (to show the motivated refusal live):** book the demo slot before the
demo so the room agent reports it in the "points d'attention" panel.

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@edumind.demo","password":"demo-admin-48"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
ROOM=$(curl -s http://localhost:8000/api/v1/rooms -H "Authorization: Bearer $TOKEN" \
  | python -c "import sys,json;print([r['id'] for r in json.load(sys.stdin) if r['code']=='AMPHI-A'][0])")
curl -s -X POST http://localhost:8000/api/v1/room-bookings \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"room_id\":\"$ROOM\",\"start_time\":\"2027-03-14T08:00:00Z\",\"end_time\":\"2027-03-14T10:00:00Z\"}"
```

---

## Demo accounts

| Role | Email | Password | Purpose |
|------|-------|----------|---------|
| Admin | `admin@edumind.demo` | `demo-admin-48` | Orchestrator + exam planning + proctoring review |
| Teacher | `teacher@edumind.demo` | `demo-teacher-48` | Course/document upload (optional, H16+) |
| Student | `student@edumind.demo` | `demo-student-48` | Learning summary + mock exam |

All accounts are seeded in `database/init/02_seed.sql` and are fictional.

---

## One coherent 8-minute scenario

### Narrative arc

An administrator uses EduMind AI to plan an exam for 120 students. The orchestrator proposes a plan, encounters a room-booking conflict, switches rooms, and finally allocates every student. The administrator reviews pre-recorded proctoring incidents. A student then opens a course summary, takes a generated mock exam, and receives graded feedback. Finally, the audit log proves every action was traced.

### Minute 0:00–0:45 — Welcome and framing

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 0:00 | Presenter | Title slide | "EduMind AI — agentic exam management with human oversight." | Audience sees title. |
| 0:15 | Presenter | Login page | Log in as **Admin**. | Role-specific navigation appears (Admin). |
| 0:30 | Presenter | Admin dashboard | Brief framing: "Today the AI proposes, the human decides, and every action is logged." | Dashboard loads with zero errors. |

**Key line:** *"No facial recognition, no automatic verdict, no live AI API — the demo runs entirely offline."*

---

### Minute 0:45–2:00 — Orchestrator: plan an exam

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 0:45 | Presenter | `/orchestrator` | The intent is pre-filled: *"Organise l'examen de manipulation de données du 14 mars pour 120 étudiants."* Click **Construire le plan**. | Orchestrator returns a plan with 6 traceable steps. |
| 1:00 | Presenter | Plan viewer | Walk through the steps: `classer_intention` → `selectionner_plan` → `select_rooms` (room_agent) → `propose_allocation` (allocation_agent) → `verify_coverage` (proctoring_agent) → `consolidate`. | Each step shows its agent, its duration, its status and its output. |
| 1:15 | Presenter | Plan viewer | Point at the **points d'attention** panel and the `requires_human_approval` badge. | "The agents propose; the code decides; the human disposes." |
| 1:30 | Presenter | Plan viewer | Narration: "No write happened yet — the plan is a read-only analysis." | Plan status is `awaiting_approval`; only read-only steps have run. |
| 1:40 | Presenter | Plan viewer | Click **Exécuter** is not available yet: approve first. | The approval buttons are the only way forward. |

**Requirement hit:** R-2.14, R-2.15, AC-I1, AC-I2.

---

### Minute 2:00–3:15 — Human approval and supervised execution

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 2:00 | Presenter | Plan viewer | Type a comment: *"Créneau validé, salle AMPHI-A retenue."* Click **Approuver le plan**. | Plan status becomes `approved`; four write steps appear, each flagged *validation requise*. |
| 2:15 | Presenter | Plan viewer | Click **Exécuter le plan**. | The four write steps run in order: `create_exam`, `book_rooms`, `apply_allocation`, `open_sessions`. |
| 2:35 | Presenter | Plan viewer | Point at the **Trace d'exécution** panel. | The trace lists every step with its agent and its timestamp, from `plan_created` to `plan_execution_finished`. |
| 2:50 | Presenter | Plan viewer | Narration: "The model only wrote the justification; the room, the seats and the sessions were computed by deterministic tools." | The agent outputs show the selected room, the assigned count and the camera coverage. |
| 3:05 | Presenter | Admin → Exams | Show the exam that was just created. | The exam exists with its registrations, its plan de salle and its sessions de surveillance. |

**Requirement hit:** R-2.5, R-2.6, R-4.8, AC-E2, AC-E3, AC-I2, AC-I4.

---

### Minute 3:15–4:15 — Motivated refusal on a taken slot

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 3:15 | Presenter | `/orchestrator` | Build a second plan on the same slot (the slot was pre-booked before the demo). | The **points d'attention** panel names the busy room and the reason: *"créneau déjà réservé"*. |
| 3:30 | Presenter | Plan viewer | Narration: "The agent did not overwrite the existing booking; it proposed another room and explained why." | The existing booking remains untouched in the database. |
| 3:45 | Presenter | Plan viewer | Approve and execute this second plan. | The booking step succeeds on the free room; every student still has a seat. |
| 4:05 | Presenter | Admin → Salles | Show the booked slots. | Bookings appear for the chosen rooms and time window only. |

**Requirement hit:** R-2.2, R-2.3, R-6.5, AC-S2, AC-S3, R-9.6 fallback #1.

---

### Minute 4:15–5:15 — Allocation and seating plan

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 4:15 | Presenter | Admin → Examens | Open the exam created by the orchestrator and click **Affecter**. | Allocation completes; the plan de salle is displayed. |
| 4:30 | Presenter | Seating plan | Show room by room: seat labels `AMPHI-A-001`… and the group of each student. | No duplicate seat; groups separated. |
| 4:50 | Presenter | Seating plan | Click **CSV**. | CSV download contains `seat_label, full_name, group_label, present`. |
| 5:05 | Presenter | CSV preview | Narration: "Every student has a unique seat; the system never leaves anyone behind." | 120 rows in CSV. |

**Requirement hit:** R-2.5, R-2.6, R-6.6, AC-E2, AC-E3, AC-E4.

---

### Minute 5:15–6:15 — Proctoring review _(Block 3 — not yet built)_

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 4:15 | Presenter | Proctoring → incidents | Switch to proctoring review console. | Pending incident queue loads (pre-seeded). |
| 4:30 | Presenter | Incident queue | Select an incident: type `second_presence`, confidence 0.72, seat label only. | No student identity, no face, no biometric data. |
| 4:45 | Presenter | Incident detail | Narration: "The system observes and signals; it does not condemn." | Decision choices are only **Confirm** or **Dismiss** with comment. |
| 5:00 | Presenter | Incident detail | Click **Confirm** and add comment: *"Deux silhouettes visibles sur le clip de référence."* | Decision saved; status becomes `confirmed`. |
| 5:15 | Presenter | Session report | Open session report: counts by indicator type and room, no PII. | Report aggregates without names. |

**Requirement hit:** R-2.7, R-2.8, R-2.9, R-6.11–R-6.13, AC-P1–AC-P4, R-10.1–R-10.4.

---

### Minute 6:15–7:15 — Student learning loop _(Block 3 — not yet built)_

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 5:30 | Presenter | Login page | Log out, then log in as **Student**. | Student dashboard appears. |
| 5:45 | Presenter | Course list | Open course *"Bases de données"*. | Summary loads: key concepts, Q/A, flashcards, sources. |
| 6:00 | Presenter | Course summary | Narration: "The summary is generated offline from seeded course documents." | Network tab shows no external LLM calls. |
| 6:15 | Presenter | Mock exam | Click **Generate mock exam** (10 questions). | Mock exam appears with timer. |
| 6:30 | Presenter | Mock exam | Submit answers. | Results page shows score, per-question feedback, weaknesses, recommendation. |

**Requirement hit:** R-2.10–R-2.13, R-6.7–R-6.9, AC-A1–AC-A4, AC-A5.

---

### Minute 7:15–7:50 — Audit trail and ethical limits

| Time | Speaker | Screen | Action | Verification |
|------|---------|--------|--------|--------------|
| 6:45 | Presenter | Admin → audit log | Log back in as **Admin** and open **Audit log**. | List shows every business action from the demo. |
| 7:00 | Presenter | Audit log | Filter by action `ALLOCATE` or `INCIDENT_REVIEW`. | Each row shows actor, action, entity, timestamp. |
| 7:15 | Presenter | Audit log | Narration: "Every decision is append-only: no edit, no delete." | No UPDATE/DELETE API routes exist for `audit_log`. |
| 7:30 | Presenter | Ethical limits slide | Show guardrails: no facial recognition, no automatic verdict, no biometric scoring, no automated exam grade. | Slide lists R-3.4, R-10.6, R-10.7. |
| 7:45 | Presenter | Closing slide | "EduMind AI: propose, assist, trace, leave the decision to humans." | Demo ends on time. |

**Requirement hit:** R-6.3, R-7.9, R-10.5, AC-T3.

---

## Fallback paths (rehearse all three)

### Fallback A — Motivated booking refusal

**Trigger:** orchestrator selects a room already booked.  
**Demonstration:** show 409 response with conflict details; re-plan with alternative rooms; no overwrite.  
**Time budget:** 30 seconds (already embedded in the main scenario).

### Fallback B — Invalid agent output

**Trigger:** manually inject an allocation JSON with duplicate seat labels.  
**Demonstration:** schema validation rejects the output; plan step fails; no DB write; error code `LLM_OUTPUT_INVALID`.  
**Time budget:** 30 seconds (optional reserve at minute 3:15 if main allocation is too fast).

### Fallback C — Offline demo

**Trigger:** `.env` has `LLM_MODE=offline` and no API keys.  
**Demonstration:** the entire main scenario runs this way by design. If a network issue occurs, point to the `.env` flag and continue.  
**Time budget:** 0 seconds (built-in).

---

## Timing cheat sheet

| Minute | Segment | Fallback reserve |
|--------|---------|------------------|
| 0:00–0:45 | Welcome + login | — |
| 0:45–2:00 | Orchestrator: build and read the plan | — |
| 2:00–3:15 | Human approval + supervised execution | Fallback A |
| 3:15–4:15 | Motivated refusal on a taken slot | Fallback A |
| 4:15–5:15 | Allocation + seating plan + CSV | Fallback B |
| 5:15–6:15 | Proctoring review _(Block 3)_ | — |
| 6:15–7:15 | Student learning loop _(Block 3)_ | — |
| 7:15–7:50 | Audit trail + ethical limits | — |
| 7:50 | Hard stop | — |

If running long, cut the optional teacher segment and the session report detail. Never cut login, orchestrator, allocation, audit log, or ethical limits.

---

## Verification commands (for dry runs)

```bash
# 1. Start stack offline with a reproducible database
bash database/reset.sh
cd ../backend && uv run uvicorn backend.main:app --port 8000
cd ../frontend && ng serve

# 2. Confirm offline mode
curl -s http://localhost:8000/api/v1/info | grep -i offline

# 3. Run acceptance tests
cd backend && uv run pytest
cd frontend && ng test --watch=false --browsers=ChromeHeadless
cd frontend && npx playwright test
```

---

## Success criteria

- [ ] Demo starts from a clean environment in ≤2 minutes (`database/reset.sh`).
- [ ] No live AI API key is used.
- [ ] All three roles log in successfully.
- [ ] Orchestrator produces a ≥3-step plan requiring human approval.
- [ ] The plan viewer shows the agent, the status, the duration and the output of every step.
- [ ] The execution trace is readable by a human evaluator.
- [ ] A taken slot is handled with a motivated refusal and another proposal.
- [ ] 120 students are allocated with unique seats.
- [ ] Proctoring incident review uses only seat labels, no biometric data.
- [ ] Student receives course summary, mock exam, and graded feedback offline.
- [ ] Audit log shows every business action, including the `LLM_CALL` rows.
- [ ] Demo finishes in exactly 8 minutes.

---

## Update 2026-12-10 — proctoring and learning segments are now built

Minute 5:15–6:15 (proctoring) and 6:15–7:15 (learning) are no longer
"Block 3 — not yet built":

- Proctoring review console: `/admin/proctoring` — queue of pending
  incidents (seat labels only), review form with mandatory comment,
  session report aggregated by type/room without PII.
- Student learning loop: `/student` — course summary (source-grounded),
  mock exam generation (10 questions, blueprint respected), deterministic
  grading with per-question justification, weaknesses, recommendation,
  progress bars.
- Audit log viewer: `/admin/audit` — the final demo segment, filterable by
  action, append-only.

Start everything with one command (Docker or user-space PostgreSQL):

```bash
bash scripts/start-demo.sh
```

Verified end-to-end offline: plan → approve → execute → allocation →
proctoring review → student summary → mock exam → grading → progress →
audit trail (11 Playwright E2E + 113 backend tests green).
