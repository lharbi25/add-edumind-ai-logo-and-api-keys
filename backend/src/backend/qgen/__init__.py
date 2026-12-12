"""Question generation engine recovered from open-source implementations.

Module provenance (see docs/OPEN_SOURCE_ATTRIBUTIONS.md):

- `SocraticQuestionAi/socratic_ai_backend` — behavioural reference for the
  document-based generation, similarity analysis/generation and refinement
  flows (`app/services/question_generator.py`, `app/schemas/questions.py`).
  License review (M11): the upstream README asserts the MIT License but the
  repository ships **no LICENSE file**, so no redistribution rights could be
  established. No upstream prompt text, docstring or field description is
  retained: the prompts in `prompts.py`, the schema descriptions in
  `schemas.py` and all service wording were independently authored for
  EduMind, preserving only the functional JSON contract (class/field names)
  and the uncopyrightable workflow design (two-step similarity, refinement
  loop), with credit in docs/OPEN_SOURCE_ATTRIBUTIONS.md. The upstream
  project is NOT claimed to be MIT.
- `felipepov/opentest` (MIT) — validation gates (`generation/validators.py`)
  and the corpus-signal difficulty heuristic (`generation/difficulty.py`,
  factors H, N, B, L, C, F with calibrated thresholds), plus the Bloom
  taxonomy prompt section and the Bloom action-verb lexicon (Newton, Da
  Silva, and Peters 2020 master list).
"""
