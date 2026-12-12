"""Question generation engine.

Workflow informed by SocraticQuestionAi/socratic_ai_backend
`app/services/question_generator.py` (behavioural reference only — see the
license note below):

- `generate_from_evidence` — document-based generation (temperature 0.7).
- `analyze_question` — similarity analysis step (temperature 0.3).
- `generate_similar` — similar-question generation from the analysis
  (temperature 0.8, higher for variety).
- `refine_question` — natural-language refinement (temperature 0.5).

License note (M11 compliance review): the upstream README asserts the MIT
License but the repository ships **no LICENSE file**, so no text could be
redistributed. The prompt strings, builders and schema descriptions in this
package were independently authored for EduMind; only the uncopyrightable
process design (method flow, temperatures, two-step similarity) follows the
reference, with credit in docs/OPEN_SOURCE_ATTRIBUTIONS.md.

The structured-output approach mirrors how the rest of EduMind consumes
LLM output: the Pydantic model's JSON schema is passed to
`llm_client.generate_async` as the `schema_hint` and the model text is
parsed back through the same model.

Offline determinism: when the provider is offline (or fails), the service
falls back to deterministic constructors that build questions from the
retrieved evidence itself (cloze MCQs and term-based open questions, each
carrying its verbatim `source_quote` and `cited_chunk_ids`). Every fallback
answer is flagged `fallback: True` / `provider: "offline"` so the platform
never claims a model produced it.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from pydantic import ValidationError

from backend.llm.client import llm_client
from backend.qgen.prompts import (
    UNTRUSTED_CONTENT_DIRECTIVE,
    build_document_user_prompt,
    build_generation_system_prompt,
    build_refinement_message,
    build_similarity_analysis_prompt,
    build_similarity_generation_prompt,
    format_question_state,
)
from backend.qgen.schemas import (
    GeneratedQuestion,
    GeneratedQuestions,
    RefinedQuestion,
    SimilarityAnalysis,
)


def _extract_json(content: str) -> Any:
    """Tolerant JSON extractor (same strategy as agents/llm_bridge.py)."""
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _call_model(prompt: str, system_prompt: str, schema, temperature: float) -> tuple[Optional[Any], dict]:
    """Call the LLM with a schema hint; return (parsed_model, raw_result)."""
    result = llm_client.generate(
        prompt=prompt,
        schema_hint=json.dumps(schema.model_json_schema(), ensure_ascii=False),
        system_prompt=system_prompt,
        temperature=temperature,
        use_cache=False,
    )
    if result.get("provider_error") or result.get("fallback"):
        return None, result
    content = result.get("content")
    if not isinstance(content, str) or not content.strip():
        return None, result
    try:
        return schema.model_validate(_extract_json(content)), result
    except (json.JSONDecodeError, ValidationError):
        return None, result# ---------------------------------------------------------------------------
# Deterministic offline constructors (EduMind offline-mode pattern)
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[\wàâäéèêëîïôöùûüçñ'-]+", re.UNICODE)


def _significant_terms(text: str) -> list[str]:
    """Terms worth blanking: capitalized or long tokens, most frequent first."""
    counts: dict[str, int] = {}
    for tok in _WORD_RE.findall(text):
        if len(tok) < 5 or tok.lower() in _STOPWORDS:
            continue
        counts[tok] = counts.get(tok, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [t for t, _ in ranked]


_STOPWORDS = {
    "dans", "avec", "pour", "cette", "cet", "cette", "ainsi", "leurs", "donc",
    "entre", "chaque", "leur", "sont", "être", "peut", "plus", "comme", "sans",
    "these", "those", "which", "where", "their", "about", "other", "would",
    "there", "should", "could", "through", "between", "because", "while",
}


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 40]


def _deterministic_questions(
    evidence: list[dict],
    num_questions: int,
    question_types: list[str],
    difficulty: str,
) -> GeneratedQuestions:
    """Cloze/open questions built directly from the retrieved evidence."""
    questions: list[GeneratedQuestion] = []
    per_type = (
        ["mcq"] * num_questions if len(question_types) == 1 and "mcq" in question_types
        else ["open_ended"] * num_questions
        if len(question_types) == 1
        else None
    )
    if per_type is None:  # mixed → alternate
        per_type = ["mcq" if i % 2 == 0 else "open_ended" for i in range(num_questions)]

    corpus_terms = [t for ev in evidence for t in _significant_terms(ev["content"])]
    corpus_terms = list(dict.fromkeys(corpus_terms))

    idx = 0
    for ev in evidence:
        for sentence in _split_sentences(ev["content"]):
            if len(questions) >= num_questions:
                break
            qtype = per_type[len(questions)]
            terms = [t for t in _significant_terms(sentence) if t in corpus_terms]
            if not terms:
                continue
            target = terms[0]
            chunk_id = ev["chunk_id"]
            diff = difficulty if difficulty in ("easy", "medium", "hard") else "medium"

            if qtype == "mcq":
                distractors = [t for t in corpus_terms if t != target][:3]
                if len(distractors) < 3:
                    continue  # not enough corpus signal for a solid MCQ
                blanked = sentence.replace(target, "______", 1)
                options = [
                    {"label": "A", "text": target, "is_correct": True},
                    {"label": "B", "text": distractors[0], "is_correct": False},
                    {"label": "C", "text": distractors[1], "is_correct": False},
                    {"label": "D", "text": distractors[2], "is_correct": False},
                ]
                questions.append(
                    GeneratedQuestion(
                        question_text=(
                            f"Complétez : « {blanked} » (quel terme complète "
                            f"correctement l'énoncé tiré du document « {ev['document_title']} » ?)"
                        ),
                        question_type="mcq",
                        difficulty=diff,
                        topic=ev.get("document_title", "")[:80],
                        explanation=(
                            f"Le document « {ev['document_title']} » indique : « {sentence} ». "
                            f"Le terme manquant est donc « {target} »."
                        ),
                        options=options,
                        correct_answer="A",
                        confidence_score=0.6,
                        bloom_level="remember",
                        cited_chunk_ids=[chunk_id],
                        source_quote=sentence,
                    )
                )
            else:
                questions.append(
                    GeneratedQuestion(
                        question_text=(
                            f"Expliquez le rôle de « {target} » à partir du document "
                            f"« {ev['document_title']} » (page {ev.get('page') or '—'})."
                        ),
                        question_type="open_ended",
                        difficulty=diff,
                        topic=ev.get("document_title", "")[:80],
                        explanation=(
                            f"Éléments attendus : le document « {ev['document_title']} » "
                            f"précise que « {sentence} »."
                        ),
                        options=None,
                        correct_answer=f"{target} : {sentence}",
                        confidence_score=0.6,
                        bloom_level="understand",
                        cited_chunk_ids=[chunk_id],
                        source_quote=sentence,
                    )
                )
            idx += 1
        if len(questions) >= num_questions:
            break

    return GeneratedQuestions(
        questions=questions[:num_questions],
        generation_summary=(
            f"Génération déterministe hors ligne : {len(questions)} question(s) "
            f"construites depuis {len({e['chunk_id'] for e in evidence})} extrait(s) "
            f"du corpus du cours."
        ),
    )


def _deterministic_analysis(question_text: str, options: list[dict] | None) -> SimilarityAnalysis:
    terms = _significant_terms(question_text)
    return SimilarityAnalysis(
        topic=terms[0] if terms else "général",
        subtopic=terms[1] if len(terms) > 1 else "non spécifié",
        difficulty="medium" if len(question_text) > 80 else "easy",
        question_type="mcq" if options else "open_ended",
        key_concepts=terms[:3] or ["concept"],
        mathematical_operations=None,
        format_style="question directe à réponse courte",
        variation_suggestions=[
            "changer le contexte applicatif",
            "remplacer les valeurs numériques",
            "reformuler l'énoncé avec un autre exemple",
        ],
    )


def _deterministic_similar(
    question_text: str, analysis: SimilarityAnalysis, num_questions: int
) -> GeneratedQuestions:
    """Template variation of the original question (context/value swap)."""
    questions = []
    concepts = analysis.key_concepts or ["concept"]
    contexts = ["une petite entreprise", "un projet universitaire", "une administration publique"]
    for i in range(num_questions):
        context = contexts[i % len(contexts)]
        concept = concepts[i % len(concepts)]
        q = (
            f"Dans le contexte de {context}, reformulez et expliquez en quoi "
            f"« {concept} » s'applique différemment que dans l'énoncé suivant : « {question_text} »"
        )
        questions.append(
            GeneratedQuestion(
                question_text=q,
                question_type="open_ended",
                difficulty=analysis.difficulty,
                topic=analysis.topic,
                explanation=(
                    f"Variante déterministe hors ligne : la question teste le même "
                    f"concept (« {concept} ») dans un contexte différent ({context})."
                ),
                options=None,
                correct_answer=(
                    f"Réponse attendue : application de « {concept} » dans le contexte {context}."
                ),
                confidence_score=0.5,
                bloom_level="apply",
                cited_chunk_ids=None,
                source_quote=None,
            )
        )
    return GeneratedQuestions(
        questions=questions,
        generation_summary=(
            "Génération similaire déterministe hors ligne : variants contextuels "
            "du même objectif d'apprentissage."
        ),
    )


def _deterministic_refine(question_state: dict, instruction: str) -> RefinedQuestion:
    return RefinedQuestion(
        question_text=question_state.get("question_text", ""),
        question_type=question_state.get("question_type", "mcq"),
        difficulty=question_state.get("difficulty", "medium"),
        topic=question_state.get("topic"),
        explanation=(
            f"Reprise hors ligne de l'explication d'origine. "
            f"Instruction non appliquée par modèle : « {instruction} »."
        ),
        options=question_state.get("options"),
        correct_answer=question_state.get("correct_answer", ""),
        changes_made=(
            "Fallback hors ligne : aucun modèle disponible, la question est "
            "renvoyée inchangée à des fins de relecture manuelle."
        ),
        confidence_score=0.0,
    )


# ---------------------------------------------------------------------------
# Recovered service (upstream QuestionGeneratorService flows)
# ---------------------------------------------------------------------------

class QuestionGeneratorService:
    """Recovered from socratic_ai_backend `QuestionGeneratorService`.

    All four upstream workflows are preserved: document-based generation,
    similarity analysis, similar-question generation and refinement. The
    `generate_from_document` signature gains an `evidence` block of retrieved
    course chunks (EduMind's RAG) and the batch limits of the upstream HTTP
    routes (1–20 questions, 1–10 similar) are enforced by the router.
    """

    async def generate_from_evidence(
        self,
        evidence: list[dict],
        num_questions: int = 5,
        question_types: list[str] | None = None,
        difficulty: str = "mixed",
        topic_focus: str | None = None,
        bloom_level: str | None = None,
    ) -> tuple[GeneratedQuestions, dict]:
        """Upstream `generate_from_document`, grounded on retrieved chunks."""
        if question_types is None:
            question_types = ["mcq", "open_ended"]

        content_blocks = []
        for ev in evidence:
            page = f", page {ev['page']}" if ev.get("page") else ""
            content_blocks.append(
                f"<chunk id={ev['chunk_id']} document=\"{ev['document_title']}\"{page}>\n"
                f"{ev['content']}\n</chunk>"
            )
        content = "\n\n".join(content_blocks)

        system_prompt = (
            build_generation_system_prompt(bloom_level)
            + UNTRUSTED_CONTENT_DIRECTIVE
        )
        user_prompt = build_document_user_prompt(
            content=content,
            num_questions=num_questions,
            question_types=question_types,
            difficulty=difficulty,
            topic_focus=topic_focus,
        )

        parsed, result = _call_model(
            user_prompt, system_prompt, GeneratedQuestions, temperature=0.7
        )
        if parsed is not None:
            return parsed, {"provider": result.get("provider"), "fallback": False}

        fallback = _deterministic_questions(evidence, num_questions, question_types, difficulty)
        return fallback, {"provider": "offline", "fallback": True}

    async def analyze_question(
        self, question_text: str, options: list[dict] | None = None
    ) -> tuple[SimilarityAnalysis, dict]:
        """Upstream `analyze_question` (temperature 0.3)."""
        from backend.qgen.prompts import SIMILARITY_ANALYSIS_SYSTEM_PROMPT

        user_prompt = build_similarity_analysis_prompt(question_text, options)
        parsed, result = _call_model(
            user_prompt, SIMILARITY_ANALYSIS_SYSTEM_PROMPT, SimilarityAnalysis,
            temperature=0.3,
        )
        if parsed is not None:
            return parsed, {"provider": result.get("provider"), "fallback": False}
        return _deterministic_analysis(question_text, options), {
            "provider": "offline", "fallback": True,
        }

    async def generate_similar(
        self,
        original_question: str,
        analysis: SimilarityAnalysis,
        num_questions: int = 3,
        options: list[dict] | None = None,
    ) -> tuple[GeneratedQuestions, dict]:
        """Upstream `generate_similar` (temperature 0.8 for variety)."""
        from backend.qgen.prompts import SIMILARITY_GENERATION_SYSTEM_PROMPT

        user_prompt = build_similarity_generation_prompt(
            original_question=original_question,
            analysis_topic=analysis.topic,
            analysis_subtopic=analysis.subtopic,
            analysis_difficulty=analysis.difficulty,
            analysis_key_concepts=analysis.key_concepts,
            analysis_format_style=analysis.format_style,
            analysis_variation_suggestions=analysis.variation_suggestions,
            num_questions=num_questions,
            options=options,
        )
        parsed, result = _call_model(
            user_prompt, SIMILARITY_GENERATION_SYSTEM_PROMPT, GeneratedQuestions,
            temperature=0.8,
        )
        if parsed is not None:
            return parsed, {"provider": result.get("provider"), "fallback": False}
        return _deterministic_similar(original_question, analysis, num_questions), {
            "provider": "offline", "fallback": True,
        }

    async def refine_question(
        self,
        question_state: dict,
        instruction: str,
        conversation_history: list[dict] | None = None,
    ) -> tuple[RefinedQuestion, dict]:
        """Upstream `refine_question` (temperature 0.5, Canvas flow)."""
        from backend.qgen.prompts import REFINEMENT_SYSTEM_PROMPT

        state_text = format_question_state(question_state)
        messages = list(conversation_history or [])
        messages.append(
            {"role": "user", "content": build_refinement_message(state_text, instruction)}
        )
        history_tail = messages[:-1]
        current = messages[-1]["content"]

        result = llm_client.generate(
            prompt=current,
            schema_hint=json.dumps(RefinedQuestion.model_json_schema(), ensure_ascii=False),
            system_prompt=REFINEMENT_SYSTEM_PROMPT,
            temperature=0.5,
            history=history_tail,
            use_cache=False,
        )
        parsed = None
        if not result.get("provider_error") and not result.get("fallback"):
            content = result.get("content")
            if isinstance(content, str) and content.strip():
                try:
                    parsed = RefinedQuestion.model_validate(_extract_json(content))
                except (json.JSONDecodeError, ValidationError):
                    parsed = None
        if parsed is not None:
            return parsed, {"provider": result.get("provider"), "fallback": False}
        return _deterministic_refine(question_state, instruction), {
            "provider": "offline", "fallback": True,
        }


question_generator = QuestionGeneratorService()
