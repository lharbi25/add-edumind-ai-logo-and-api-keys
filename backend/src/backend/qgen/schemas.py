"""Structured output schemas for AI question generation.

License note (M11 compliance review): the field *structure* of these models
(item / analysis / refinement shapes) mirrors the JSON contract of
SocraticQuestionAi/socratic_ai_backend `app/schemas/questions.py`, which we
used as the behavioural reference. That repository declares MIT in its README
but ships **no LICENSE file**, so its text could not be redistributed: every
docstring and field description below has been written from scratch for
EduMind, and the class/field names are kept only because they are the
functional JSON contract consumed by the validators, the generator and
persisted rows. Upstream is credited for the schema design in
docs/OPEN_SOURCE_ATTRIBUTIONS.md and is NOT claimed to be MIT here.

Three fields are EduMind additions required by the opentest (MIT)
validation gates: `bloom_level`, `cited_chunk_ids` and `source_quote`
(see validators.py for how they are checked).
"""
from pydantic import BaseModel, Field

QUESTION_TYPES = ("mcq", "open_ended")
DIFFICULTIES = ("easy", "medium", "hard", "mixed")
BLOOM_LEVELS = (
    "remember",
    "understand",
    "apply",
    "analyze",
    "evaluate",
    "create",
)


class MCQOptionSchema(BaseModel):
    """One multiple-choice option (label, wording, correctness flag)."""

    label: str = Field(description="Letter identifying the option: A, B, C or D")
    text: str = Field(description="Wording of this option")
    is_correct: bool = Field(description="True when this option is the expected answer")


class GeneratedQuestion(BaseModel):
    """One generated item.

    EduMind additions on the reference shape: `bloom_level` (Bloom's taxonomy
    target), `cited_chunk_ids` (knowledge-chunk ids grounding the item) and
    `source_quote` (the verbatim sentence supporting the item — checked by
    the groundedness validator).
    """

    question_text: str = Field(description="Full wording of the item")
    question_type: str = Field(
        description="Item type: 'mcq' or 'open_ended'"
    )
    difficulty: str = Field(
        description="Calibration of the item: 'easy', 'medium' or 'hard'"
    )
    topic: str = Field(description="Subject area the item belongs to")
    explanation: str = Field(
        description="Reasoned walkthrough leading to the expected answer"
    )

    # MCQ-specific (unused for open-ended items)
    options: list[MCQOptionSchema] | None = Field(
        default=None,
        description="The four options of an MCQ; unused for open-ended items.",
    )
    correct_answer: str = Field(
        description=(
            "Expected answer: the option label (A/B/C/D) for MCQ, "
            "a model answer for open-ended items."
        ),
    )

    # Quality metadata
    confidence_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Self-reported quality of the item, from 0.0 to 1.0",
    )

    # EduMind additions (opentest grounding gates)
    bloom_level: str | None = Field(
        default=None,
        description="Bloom's taxonomy level targeted by the question",
    )
    cited_chunk_ids: list[str] | None = Field(
        default=None,
        description="Ids of the knowledge chunks that ground this question",
    )
    source_quote: str | None = Field(
        default=None,
        description=(
            "One verbatim sentence from the cited chunks that most directly "
            "grounds the question"
        ),
    )


class GeneratedQuestions(BaseModel):
    """A batch of generated items plus a short set summary."""

    questions: list[GeneratedQuestion] = Field(
        description="The generated items"
    )
    generation_summary: str = Field(
        description=(
            "One-paragraph summary of the set: themes covered and how "
            "difficulty is distributed"
        )
    )


class SimilarityAnalysis(BaseModel):
    """Blueprint of an existing item, used to brief the variant writer.

    Field set mirrors the reference analysis contract (flat layout for
    provider compatibility); descriptions rewritten for EduMind.
    """

    topic: str = Field(description="Subject the item examines")
    subtopic: str = Field(description="Finer subtopic, when one is identifiable")
    difficulty: str = Field(description="Reading on the easy / medium / hard scale")
    question_type: str = Field(description="Item type: mcq or open_ended")
    key_concepts: list[str] = Field(
        description="Concepts and skills the item checks"
    )
    mathematical_operations: list[str] | None = Field(
        default=None,
        description="Computations the solver must carry out, if any",
    )
    format_style: str = Field(
        description="Shape and phrasing conventions of the item"
    )

    # Variation suggestions
    variation_suggestions: list[str] = Field(
        description="Concrete angles for writing a parallel variant"
    )


class RefinedQuestion(BaseModel):
    """An item after applying one refinement request."""

    question_text: str = Field(description="Wording of the item after the edit")
    question_type: str = Field(description="Item type: mcq or open_ended")
    difficulty: str = Field(description="Calibration of the item")
    topic: str | None = Field(default=None, description="Subject area, when it changed")
    explanation: str = Field(description="Explanation resynchronised with the edit")

    # MCQ-specific
    options: list[MCQOptionSchema] | None = Field(
        default=None,
        description="Options of the MCQ after the edit",
    )
    correct_answer: str = Field(description="Expected answer after the edit")

    # Refinement metadata
    changes_made: str = Field(
        description="What the editor altered, for reviewer verification"
    )
    confidence_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Self-reported quality of the edit, from 0.0 to 1.0",
    )
