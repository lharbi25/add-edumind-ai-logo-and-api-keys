"""Validation gates for generated questions.

Ported from felipepov/opentest (MIT) `src/opentest/generation/validators.py`
and `src/opentest/generation/review.py`:

- `compute_edit_distance` / `classify_edit` — normalized edit distance and the
  minor/moderate/major classification (upstream validators.py:663-678 and
  review.py; thresholds preserved verbatim).
- `StemGroundednessValidator` — the source_quote verbatim check with
  whitespace-normalized matching (upstream validators.py:184-215).
- `StemDuplicateDetectionValidator` — near-duplicate detection with
  SequenceMatcher ratio >= 0.80 against session stems and prior accepted
  stems (upstream validators.py:247-281).
- `StemBloomAlignmentValidator` — warning when stem keywords indicate a
  Bloom level lower than requested (upstream validators.py:284+, keyword
  list preserved).
- `compute_mcq_integrity_issues` — EduMind adapter applying the opentest
  stem schema-integrity rules to the qgen question shape (EduMind's JSON
  contract; see schemas.py license note)
  (exactly 4 labelled options, exactly one correct, no duplicate option
  texts, correct_answer matches the correct label).

Every generated question passes through these gates before persistence;
`error` severity blocks a question, `warning` leaves it reviewable.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Edit distance (upstream validators.py:663 / review.py)
# ---------------------------------------------------------------------------

def compute_edit_distance(original: str, edited: str) -> float:
    """Normalized edit-similarity using difflib.SequenceMatcher (upstream)."""
    return difflib.SequenceMatcher(None, original, edited).ratio()


def classify_edit(ratio: float) -> str:
    """Classify an edit by similarity ratio (upstream review.py thresholds)."""
    if ratio > 0.85:
        return "minor"
    if ratio >= 0.50:
        return "moderate"
    return "major"


# ---------------------------------------------------------------------------
# Issue model (upstream ValidationIssue)
# ---------------------------------------------------------------------------

@dataclass
class ValidationIssue:
    severity: str  # "error" | "warning"
    validator: str
    message: str


@dataclass
class QuestionValidationReport:
    """Per-question validation result (errors block, warnings inform)."""

    question_index: int
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return any(i.severity == "error" for i in self.issues)

    @property
    def status(self) -> str:
        if any(i.severity == "error" for i in self.issues):
            return "blocked"
        if self.issues:
            return "review"
        return "ok"

    def as_dict(self) -> dict:
        return {
            "question_index": self.question_index,
            "status": self.status,
            "issues": [
                {"severity": i.severity, "validator": i.validator, "message": i.message}
                for i in self.issues
            ],
        }


def _fold_whitespace(text: str) -> str:
    """Whitespace-normalized comparison form (upstream helper)."""
    return re.sub(r"\s+", " ", text).strip().lower()


# ---------------------------------------------------------------------------
# Groundedness (upstream StemGroundednessValidator)
# ---------------------------------------------------------------------------

def validate_groundedness(
    source_quote: str | None,
    cited_chunk_ids: list[str] | None,
    chunk_text_lookup: dict[str, str],
) -> list[ValidationIssue]:
    """source_quote must appear verbatim (whitespace-normalized) in a cited chunk."""
    if not source_quote:
        return [
            ValidationIssue(
                severity="warning",
                validator="groundedness",
                message="No grounding quote provided — verify claim is supported by evidence.",
            )
        ]
    normalized_quote = _fold_whitespace(source_quote)
    for cid in cited_chunk_ids or []:
        chunk_text = chunk_text_lookup.get(cid, "")
        if normalized_quote and normalized_quote in _fold_whitespace(chunk_text):
            return []
    return [
        ValidationIssue(
            severity="warning",
            validator="groundedness",
            message=(
                "Source quote not found verbatim in cited chunks — "
                "LLM may have paraphrased or hallucinated the quote."
            ),
        )
    ]


# ---------------------------------------------------------------------------
# Source traceability (upstream StemSourceTraceabilityValidator, adapted)
# ---------------------------------------------------------------------------

def validate_source_traceability(
    cited_chunk_ids: list[str] | None,
    retrieved_chunk_ids: set[str],
) -> list[ValidationIssue]:
    """All cited chunk ids must exist in the retrieved evidence set."""
    issues: list[ValidationIssue] = []
    if not cited_chunk_ids:
        issues.append(
            ValidationIssue(
                severity="warning",
                validator="source_traceability",
                message="Question has no cited evidence chunks.",
            )
        )
        return issues
    unknown = [cid for cid in cited_chunk_ids if cid not in retrieved_chunk_ids]
    for cid in unknown:
        issues.append(
            ValidationIssue(
                severity="error",
                validator="source_traceability",
                message=f"Cited chunk '{cid}' is not in the retrieved evidence set.",
            )
        )
    return issues


# ---------------------------------------------------------------------------
# Duplicate detection (upstream StemDuplicateDetectionValidator)
# ---------------------------------------------------------------------------

DUPLICATE_THRESHOLD = 0.80  # upstream near-duplicate threshold


def validate_duplicate(
    question_text: str,
    session_stem_texts: list[str],
    prior_accepted_texts: list[str],
) -> list[ValidationIssue]:
    """Near-duplicate detection against session + prior accepted questions."""
    text = question_text.strip().lower()
    for existing in session_stem_texts:
        if compute_edit_distance(text, existing.strip().lower()) >= DUPLICATE_THRESHOLD:
            return [
                ValidationIssue(
                    severity="error",
                    validator="duplicate_detection",
                    message="Question is a near-duplicate of another question in this batch.",
                )
            ]
    for existing in prior_accepted_texts:
        if compute_edit_distance(text, existing.strip().lower()) >= DUPLICATE_THRESHOLD:
            return [
                ValidationIssue(
                    severity="error",
                    validator="duplicate_detection",
                    message="Question is a near-duplicate of a previously accepted question.",
                )
            ]
    return []


# ---------------------------------------------------------------------------
# Bloom alignment (upstream StemBloomAlignmentValidator)
# ---------------------------------------------------------------------------

_BLOOM_ORDER = [
    "remember",
    "understand",
    "apply",
    "analyze",
    "evaluate",
    "create",
]

_BLOOM_KEYWORDS = {
    "remember": ["define", "list", "recall", "name", "identify", "state", "label"],
    "understand": ["explain", "describe", "summarize", "discuss", "paraphrase"],
    "apply": ["apply", "use", "demonstrate", "solve", "implement"],
    "analyze": ["analyze", "compare", "contrast", "differentiate", "examine"],
    "evaluate": ["evaluate", "judge", "justify", "critique", "assess"],
    "create": ["create", "design", "compose", "formulate", "plan"],
}


def validate_bloom_alignment(
    question_text: str, requested_level: str | None
) -> list[ValidationIssue]:
    """Warn when stem keywords indicate a Bloom level lower than requested."""
    if not requested_level:
        return []
    text = question_text.lower()
    requested_idx = _BLOOM_ORDER.index(requested_level)
    for lower_level in _BLOOM_ORDER[: max(requested_idx, 0)]:
        for keyword in _BLOOM_KEYWORDS[lower_level]:
            if re.search(rf"\b{re.escape(keyword)}\b", text):
                return [
                    ValidationIssue(
                        severity="warning",
                        validator="bloom_alignment",
                        message=(
                            f"Question wording suggests the '{lower_level}' level, "
                            f"lower than the requested '{requested_level}'."
                        ),
                    )
                ]
    return []


# ---------------------------------------------------------------------------
# MCQ integrity (upstream StemSchemaIntegrityValidator rules, applied to the
# EduMind qgen GeneratedQuestion shape)
# ---------------------------------------------------------------------------

def validate_mcq_integrity(question) -> list[ValidationIssue]:
    """Schema-integrity rules for an MCQ-shaped GeneratedQuestion."""
    issues: list[ValidationIssue] = []
    options = question.options or []
    if len(options) != 4:
        issues.append(
            ValidationIssue(
                severity="error",
                validator="mcq_integrity",
                message=f"MCQ must have exactly 4 options (got {len(options)}).",
            )
        )
    correct = [o for o in options if o.is_correct]
    if len(correct) != 1:
        issues.append(
            ValidationIssue(
                severity="error",
                validator="mcq_integrity",
                message=f"MCQ must have exactly one correct option (got {len(correct)}).",
            )
        )
    texts = [o.text.strip().lower() for o in options]
    if len(set(texts)) != len(texts):
        issues.append(
            ValidationIssue(
                severity="error",
                validator="mcq_integrity",
                message="MCQ options contain duplicate texts.",
            )
        )
    if correct and question.correct_answer:
        correct_labels = {o.label for o in correct}
        if question.correct_answer not in correct_labels:
            issues.append(
                ValidationIssue(
                    severity="error",
                    validator="mcq_integrity",
                    message="correct_answer does not match the correct option label.",
                )
            )
    labels = [o.label for o in options]
    if labels and len(set(labels)) != len(labels):
        issues.append(
            ValidationIssue(
                severity="error",
                validator="mcq_integrity",
                message="MCQ option labels are not unique.",
            )
        )
    return issues


def validate_question(
    question,
    index: int,
    *,
    chunk_text_lookup: dict[str, str],
    retrieved_chunk_ids: set[str],
    session_stem_texts: list[str],
    prior_accepted_texts: list[str],
    requested_bloom_level: str | None = None,
) -> QuestionValidationReport:
    """Run all gates for one generated question (upstream validate_stems flow)."""
    report = QuestionValidationReport(question_index=index)

    if question.question_type == "mcq":
        report.issues.extend(validate_mcq_integrity(question))
    elif question.question_type == "open_ended":
        if not question.correct_answer or not question.correct_answer.strip():
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    validator="open_integrity",
                    message="Open-ended question must carry a model answer.",
                )
            )

    report.issues.extend(
        validate_source_traceability(question.cited_chunk_ids, retrieved_chunk_ids)
    )
    report.issues.extend(
        validate_groundedness(question.source_quote, question.cited_chunk_ids, chunk_text_lookup)
    )
    # duplicate detection: this question against everything already accepted
    # in this batch (excluding itself) and against prior accepted questions
    others = [t for i, t in enumerate(session_stem_texts) if i != index]
    report.issues.extend(
        validate_duplicate(question.question_text, others, prior_accepted_texts)
    )
    report.issues.extend(
        validate_bloom_alignment(question.question_text, requested_bloom_level)
    )
    return report
