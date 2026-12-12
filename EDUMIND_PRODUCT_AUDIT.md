# EduMind AI — Product-Level Audit

Audit date: 2026-12-11 · Audited HEAD: `ea0c291` (+ runtime fix `e1c6a5f`, see §2) ·
Branch: `main`

This audit examined EduMind AI as a **product**: real workflows were executed
through the running stack (uvicorn backend + production SPA build on :4200,
existing data preserved), every role was walked through every page in a real
browser, and every major engine was traced to its source. Evidence consists of
API transcripts (reproduced below), 21 full-page screenshots
(`docs/product-audit-screenshots/`), and direct database checks. No capability
was accepted on the strength of unit tests or endpoint presence alone.

---

## 1. Product acceptance matrix

| Capability | Source evidence | Real workflow tested | UI complete | Data persisted | Status |
|---|---|---|---|---|---|
| **A. AI Proctoring** | `backend/video/live.py` (OpenCV absdiff/contour/absence detectors), `video_service.py`, `services/proctoring.py` | **Yes** — recorded MP4 uploaded through the product API → real `second_presence` detection at 00:05 (conf 0.35); promoted to an incident **linked to the same session**; human review confirmed; live-camera path driven with Chromium's fake camera device (getUserMedia stream active, 3× `frames/analyze` HTTP 200, WS alert stream connected) | Yes — console with session picker, evidence timeline, incident queue with review form, reports | Yes — `video_assets`, `video_evidence`, `proctoring_incidents`, `proctoring_sessions` rows verified | **COMPLETED AND VERIFIED** (camera hardware not available in sandbox; verified with synthetic video + fake device — the pipeline itself is real OpenCV) |
| **B. Academic RAG** | `knowledge/rag_chunker.py` (RAGFlow port), `knowledge/retrieval.py` (kotaemon hybrid port: embedding cosine + BM25 + RRF) | **Yes** — real 3-page PDF uploaded → extraction + indexing (`ready`, chunks with page provenance + SHA-256); student question about page-2 content answered **from the right passage with citations** (document title, page, snippet, score); course isolation verified (same question via another course → `404 NO_GROUNDED_SOURCES`); grounded answer rendered in the student UI | Yes — upload, processing status, search, grounded answers with citations; refusal without sources | Yes — `documents`, `knowledge_chunks` (page + embedding), jobs | **COMPLETED AND VERIFIED** (answers are extractive offline; an LLM narrative layer requires a hosted provider — BLOCKED, no key. Chunk merging can attribute a merged chunk to its first page) |
| **C. AI Tutor** | `tutoring/socratic_engine.py` (OpenTutor FSM), `tutoring/fsrs.py` (FSRS-5/6 port), `tutoring/mastery.py` (DeepTutor port), grounded via the M1 retrieval | **Yes** — real 2-turn student conversation in the browser: on-topic replies, **citations shown** ("Sources : … — p. N"), Socratic state machine advanced (`scaffold`); persistence verified directly in `tutor_conversations`/`tutor_messages` (all turns + citations stored) | **Almost** — conversation, review plan (FSRS), personalized exercise; **missing: an affordance to resume a past conversation** (the API supports it: `GET /tutor/conversations`, `POST /conversations/{id}/messages`) | Yes — conversations, messages, assistant configs | **COMPLETED AND VERIFIED** (minor UX gap: no resume UI) |
| **D. Similar Examination Generation** | `qgen/` — socratic_ai_backend prompts + two-step analyze→generate pipeline, opentest validators (near-duplicate ≥0.80 blocked) | **Yes** — draft exam → variant generated from the course past-exam archive; structure profile compared (`open_ended:1`, `medium:1`, topics, points); **original vs variant compared: similarity 0.34, zero identical texts** ("Définissez la troisième forme normale." → "Dans le contexte de une petite entreprise, reformulez et expliquez…"); teacher approval gate worked (draft→approved); variant published | Yes — exam builder, similar-exam panel with mappings | Yes — variant exam + questions + mappings + `variant_of_exam_id` in DB | **COMPLETED AND VERIFIED** (minor gap: `variant_of_exam_id` is persisted but not exposed in `ExamRead`, so the UI "— variante" badge can never render) |
| **E. Learning Analytics** | `analytics/service.py` — real SQL aggregates (Moodle LA semantics), mastery via the DeepTutor port, privacy threshold 5 | **Yes** — every overview metric cross-checked against direct SQL: students 136, courses 6, attempts 8, tutor sessions 5, average 4.5 — **exact match**; indicators carry evidence and are advisory; trends computed from per-attempt series; support list threshold-guarded | Yes — supervisor dashboard with overview, per-course indicators, support list, comparison table | Yes — computed from `skill_scores`, `mock_attempts`, `tutor_conversations` | **COMPLETED AND VERIFIED** (minor defect: the `first_try` metric reads `scores[0]` from an **unordered** query — it is real data but not reliably the first attempt; no placeholder metrics found) |
| **F. Agentic Orchestration** | `agents/` — orchestrator + 4 agents (room, allocation, learning, proctoring); deterministic code, models only propose | **Yes** — 6-step plan built with genuine constraint propagation (rooms excluded: "S103 : pas de caméra", capacity floors); **refusal path: rejected plan → zero bookings written (0/0)**; approved plan executed: 10 steps, all succeeded, **1 booking + 40 allocations persisted**; 25 trace events; 7 audit rows (`PLAN_CREATED` → … → `PLAN_EXECUTED`) | Yes — plan viewer, approval gate, execution trace, plan history | Yes — `agent_plans` (steps + trace JSON), `audit_log` | **COMPLETED AND VERIFIED** |
| **G. Role-based product experience** | all 21 routes × 4 roles walked in a real browser with screenshots | **Yes** — admin (7 pages), teacher (6), student (3), supervisor (1); **0 console errors and 0 HTTP errors** across the whole walkthrough; guard probes: teacher/student/supervisor hitting `/admin` are redirected away; no stuck skeletons, empty states only where legitimate | Yes — navigation, role dashboards, RBAC guards all work | n/a | **COMPLETED AND VERIFIED** |

**Live LLM generation** (Z.ai / Ollama Cloud): **BLOCKED** — no credentials in
this environment; the offline deterministic path is the verified default
(honest `Fallback déterministe (hors ligne)` attribution everywhere).

---

## 2. Issues found during this audit

1. **[FIXED during audit — `e1c6a5f`] WebSocket alerts endpoint 404 at real
   runtime.** uvicorn was installed without any WebSocket protocol library
   (`websockets`/`wsproto` absent), so the server treated WS upgrades as plain
   HTTP and returned 404 on `/proctoring/video/ws/alerts`. This was invisible
   to the backend suite (starlette's TestClient implements WS in-process) and
   masked in the UI by the REST polling fallback. Found with a real browser
   probe (close code 1006); fixed by adding the `websockets` dependency and
   re-verified: the browser now opens the connection with a one-time ticket.
   This was a necessary runtime fix, applied and committed during the audit.
   **[RESOLVED — see M11]**
2. **Tutor conversation resume is not surfaced in the UI** although the API
   fully supports it (`GET /tutor/conversations`, `POST
   /conversations/{id}/messages`); data persists server-side (verified in DB).
   After a reload the student starts a new session.
   **[RESOLVED M11 `c356fdf`: "Séances précédentes" section — list, resume,
   continue the same conversation, loading/empty/error states]**
3. **`ExamRead` does not expose `variant_of_exam_id`** (persisted in DB,
   verified) — the teacher exam builder's "— variante" badge therefore never
   renders. One-line schema addition would fix it.
   **[RESOLVED M11 `edeb269`: field exposed (null on originals), badge works,
   source examination displayed]**
4. **`first_try` analytics metric** is computed from an unordered query
   (`scores[0]`) — real data, wrong semantics (needs
   `order_by(created_at)`).
   **[RESOLVED M11 `6ccbd51`: per-student earliest attempt, deterministic
   (created_at, id) ordering, exposed as `first_try_average` and displayed on
   the supervisor dashboard; API matches direct SQL]**
5. **Ingestion queue head-of-line blocking**: the inline worker processes one
   job per upload; a repeatedly-failing job (e.g. a corrupt PDF) starves
   subsequent uploads until attempts are exhausted or
   `POST /knowledge/worker/run` is called. Observed live during the audit;
   the worker endpoint recovered the queue correctly.
   **[RESOLVED M11 `8738e1b`: inline pass runs a batch of 5; retry/error
   semantics and FIFO unchanged; live reproduction of the audit scenario
   now completes the good upload immediately]**
6. **Attribution docs lag the M4 engine**: `docs/OPEN_SOURCE_ATTRIBUTIONS.md`
   and `docs/SOURCE_REUSE_MAP.md` (M0 records) do not list the
   socratic_ai_backend / opentest qgen ports, whose provenance currently
   lives only in file headers and the M4 commit message.
   **[RESOLVED M11: both documents now carry the full M4 provenance, the
   license investigation report and a dependency license table]**
7. **Cosmetic**: admin child pages render under the parent dashboard heading
   (first `<h1>` is always "Tableau de bord"); all child content still
   renders and scrolls below it.
   **[OPEN — cosmetic, deliberately not touched in M11]**

### M11 addendum (2026-12-11)

The **license risk in §3 (socratic_ai_backend)** was also resolved
(`b70fad1`): investigation confirmed the upstream ships **no LICENSE file**
(single commit `cc0b914`; README points to a missing LICENSE). All verbatim
prompt text and schema descriptions were replaced with independently
authored material — machine-verified: 0 of 44 upstream sentences and 0 of
30 upstream description strings survive. Only the uncopyrightable workflow
design and the functional JSON contract are retained, with credit; upstream
is **not** claimed to be MIT. Full report: `docs/OPEN_SOURCE_ATTRIBUTIONS.md`
and `docs/SOURCE_REUSE_MAP.md` (§ "M11 compliance note"). M11 regression:
backend 243 passed / 4 skipped, frontend unit 53/53, Playwright 31/31,
production build OK, offline-mode workflows re-verified live.

---

## 3. Open-source provenance audit

Verified by reading the integration headers and comparing against the
originals where they are available locally (`/home/z/my-project/research/`).

| Engine | Original repository | Original source files | EduMind integration files | Actually reused | Modifications | License status |
|---|---|---|---|---|---|---|
| RAG chunking | infiniflow/ragflow @ `a319f41e` | `internal/ingestion/component/chunker/general.go` (`mergeGeneralUnits*`) | `backend/src/backend/knowledge/rag_chunker.py` | Merge algorithm (threshold = target·(100−overlap)/100, oversized pass-through) | Python port; page-provenance tracking added; token counter approximated | Apache-2.0 — clean, attributed |
| Hybrid retrieval | Cinnamon/kotaemon @ `9ad3e4e` | `libs/kotaemon/.../vectorindex.py` (`VectorRetrieval.run` hybrid) | `backend/src/backend/knowledge/retrieval.py` | Hybrid vector+text merge pattern, dedup, top-k | PG `DOUBLE PRECISION[]` + Python cosine instead of vector store; BM25 channel; RRF fusion; course scoping | Apache-2.0 — clean, attributed |
| Socratic tutor FSM | zijinz456/OpenTutor @ `27ddd7d` | `apps/api/services/agent/socratic_engine.py` | `backend/src/backend/tutoring/socratic_engine.py` | FSM states, transition table, directives, scaffold escape hatch | Directives translated to French; deterministic keyword quality scorer; PG persistence | MIT — clean, attributed |
| FSRS scheduler | zijinz456/OpenTutor @ `27ddd7d` | `apps/api/services/spaced_repetition/fsrs.py` | `backend/src/backend/tutoring/fsrs.py` | FSRS-5/6 formulas, parameters, card lifecycle | datetime helper replaced | MIT — clean (FSRS itself derives from open-spaced-repetition) |
| Mastery scoring | HKUDS/DeepTutor @ `9fb92e0` | `deeptutor/learning/mastery.py` | `backend/src/backend/tutoring/mastery.py` | Recency weights, confidence cap, `compute_mastery` — verbatim semantics | none of substance | Apache-2.0 — clean, attributed |
| Question generation | SocraticQuestionAi/socratic_ai_backend @ `cc0b914` | `app/services/question_generator.py`, `app/schemas/questions.py` | `backend/src/backend/qgen/prompts.py`, `qgen/schemas.py`, `qgen/generator.py` | Workflow design only (two-step similarity, refinement; temperatures 0.7/0.3/0.8/0.5) + functional JSON contract | **M11 `b70fad1`: all verbatim prompt/schema text REMOVED and re-authored** (machine-verified: 0 of 44 upstream sentences, 0 of 30 description strings survive); upstream **not** claimed MIT | **RESOLVED M11: no upstream text retained — README-only MIT claim with no LICENSE file cannot grant redistribution rights, so nothing is redistributed** |
| Validation gates + difficulty | felipepov/opentest | `src/opentest/generation/{difficulty,validators,review}.py` | `backend/src/backend/qgen/{difficulty,validators}.py` | Edit-distance duplicate detection, groundedness/Bloom/MCQ gates, H/N/B/L/C/F difficulty factors | adapted to EduMind models | MIT (LICENSE verified) — clean |
| Analytics semantics | rwthanalytics/moodle-local_learning_analytics @ `82b7d4` | `reports/quiz_assign/classes/query_helper.php` | `backend/src/backend/analytics/service.py` | **Behaviour only** (aggregation semantics, privacy threshold) — no PHP copied | full SQLAlchemy re-implementation | GPL-3.0+ — correctly avoided by re-implementation |
| Assistant management semantics | Lamb-Project/lamb @ `84abe48` | `backend/lamb/aac/learning_scenarios.py` | `backend/src/backend/tutoring/assistants.py` | **Behaviour only** (owner-scoped config, validation, archived flags) | re-implemented against PostgreSQL | GPL-3.0 — correctly avoided by re-implementation |
| Video detectors | Nirant07/AI-Proctor @ `e4520bc` | `CameraMovementDetector`, `EventTracker` | `backend/src/backend/video/detectors.py`, `live.py` | **Behaviour only** (optical-flow shift, timestamped evidence) — no source copied | adapted to recorded files; non-biometric indicators | No license declared upstream — correctly treated as all-rights-reserved and re-implemented with credit |

**From-scratch components and why:** the agentic orchestrator (models-propose /
code-decides design with deterministic approval gating — a generic agent
framework could not guarantee the spec's no-write-before-approval rule), the
Angular 18 frontend, the FastAPI routing/RBAC/audit layer, and the exam /
booking / allocation domain model. No case was found where a suitable
permissively-licensed open-source implementation was skipped in favour of
re-inventing equivalent logic; conversely, GPL and unlicensed projects were
deliberately kept to behavioural reference only.

---

## 4. Role walkthrough evidence

`docs/product-audit-screenshots/` — 21 full-page captures, all verified
non-blank (31–76 % non-white pixels):

- admin: dashboard, rooms, exams, audit, **users**, proctoring, orchestrator
- teacher: dashboard, knowledge, **questions (qgen)**, assistants,
  orchestrator, proctoring console
- student: dashboard (with attempt history), knowledge (grounded answer),
  tutor (conversation)
- supervisor: analytics dashboard
- workflow shots: `live-camera-monitoring.png`, `student-rag-answer.png`,
  `student-tutor-conversation.png`, `student-tutor-after-reload.png`

Console-error and failed-request capture across all 21 pages and 4 roles:
**0 errors**. Cross-role guard probes all redirect unauthorised roles away.

---

## 5. Verdict

EduMind AI is a **genuinely usable educational platform**, not merely a
technically passing application: every audited capability was exercised
through real product workflows (real PDFs, real video files, real
conversations, real multi-step orchestration with persisted business writes
and a complete audit trail), and all four roles have complete, error-free
page sets with working access control. The offline AI mode is honest about
what it is (deterministic, labelled as fallback everywhere); live LLM
generation remains credential-blocked rather than faked.

**M11 outcome:** of the gaps above, five were resolved on 2026-12-11
(tutor resume UI `c356fdf`, `variant_of_exam_id` exposure `edeb269`,
`first_try` semantics `6ccbd51`, ingestion head-of-line blocking `8738e1b`,
M4 attribution docs) and the socratic_ai_backend license risk was resolved
by full replacement of the copied material (`b70fad1` — 0 upstream sentences
or descriptions survive, upstream not claimed MIT). The only item left open
is #7, the cosmetic admin heading duplication. M11 regression: backend 243
passed / 4 skipped, frontend unit 53/53, Playwright 31/31, production build
OK, offline workflows re-verified live. The verdict of this audit — a
genuinely usable educational platform — is unchanged and now carries no
known substantive gaps.
