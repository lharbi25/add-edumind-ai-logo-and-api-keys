"""Corpus-signal difficulty heuristic for generated questions.

Ported from felipepov/opentest (MIT) `src/opentest/generation/difficulty.py`.
Estimation is based on observable corpus signals, not LLM judgment (the
upstream project deliberately removed LLM self-assessed difficulty).

Preserved from upstream:
- Factor B Bloom action-verb lexicons EN + ES with tier scores
  (Newton, Da Silva, and Peters (2020) "A Pragmatic Master List of Action
  Verbs for Bloom's Taxonomy", Frontiers in Education 5:107 — Table 1 master
  list excluding the "Avoid" row; the Spanish list is the upstream one-to-one
  operational translation).
- Factor H (evidence integration): distinct cited chunks with cap 5,
  +0.10 per extra distinct source document.
- Factor N (negation cues): bilingual lexicon, cap 3, all-caps tripwire bonus.
- Factor C (conceptual load): exponential saturation 1 − exp(−num/tau_c)
  over weighted concept matches (required 1.0 / mentioned 0.4 / prereq +0.15).
- Factor F (familiarity / corpus rarity): smoothed log-IDF over concept
  document frequency.
- Factor L (explanation verbosity): word count with cap 200.
- Composite scoring with uniform weights normalized over present factors and
  the calibrated thresholds THRESHOLD_MEDIUM / THRESHOLD_HARD (33rd/66th
  percentiles of the upstream reference corpus).

Not ported: factor S (distractor plausibility via option embeddings) — it
requires the upstream retrieval workspace's embedding backend; EduMind's
hashed lexical embedding is not a semantic model and would degrade the
signal. The composite normalizes over present factors, exactly as upstream
does when S is absent.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

# ── Constants (upstream values) ─────────────────────────────────────────────

H_CAP = 5
"""Saturation cap for H factor: citing this many distinct chunks → h_score = 1.0."""

N_CAP = 3
"""Saturation cap for N factor: 3 or more weighted cue hits → n_score = 1.0."""

TAU_C: float = 1.442695
"""Decay constant for C factor exponential saturation (upstream calibrated)."""

EXP_CAP: int = 200
"""Saturation cap for L factor: explanations this many words long → l_score = 1.0."""

THRESHOLD_MEDIUM: float = 0.301944
"""Composite score below this → label 'easy' (33rd pct of reference corpus)."""

THRESHOLD_HARD: float = 0.392928
"""Composite score >= this → label 'hard' (66th pct of reference corpus)."""

UNIFORM_WEIGHTS: dict[str, float] = {
    k: 1 / 6 for k in ("h", "c", "n", "b", "f", "l")
}
"""Uniform factor weights over the six ported factors; normalized over present factors."""


# ── Negation cue lexicons (upstream, bilingual) ──────────────────────────────

_N_NORMAL_CUES: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in dict.fromkeys(
        (
            # English
            r"\bnot\b",
            r"\bno\b",
            r"\bnone\b",
            r"\bnever\b",
            r"\bexcept\b",
            r"\bunless\b",
            r"\bneither\b",
            r"\bnor\b",
            r"\bcannot\b",
            r"\bisn't\b",
            r"\baren't\b",
            r"\bdoesn't\b",
            r"\bdon't\b",
            r"\bdidn't\b",
            r"\bwon't\b",
            r"\bwouldn't\b",
            r"\bcan't\b",
            # French (EduMind courses are French — same style as the
            # upstream Spanish additions)
            r"\bne\s+pas\b",
            r"\bne\s+jamais\b",
            r"\bne\s+aucun\b",
            r"\bne\s+aucune\b",
            r"\bne\s+que\b",
            r"\bsauf\b",
            r"\bni\b",
            # Spanish (upstream)
            r"\bni\b",
            r"\bnunca\b",
            r"\bjamás\b",
            r"\bningún\b",
            r"\bninguna\b",
            r"\bninguno\b",
            r"\bexcepto\b",
            r"\bsalvo\b",
            r"\btampoco\b",
        )
    )
)

_N_TRIPWIRE_CUES: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"\bNOT\b",
        r"\bNO\b",
        r"\bEXCEPT\b",
        r"\bNUNCA\b",
        r"\bEXCEPTO\b",
    )
)


# ── Bloom action-verb lexicons (upstream, Newton et al. 2020) ────────────────

_B_LOW = 0.0
_B_MID = 0.5
_B_HIGH = 1.0

BLOOM_VERBS_EN: dict[str, float] = {
    # Knowledge + Comprehension
    "define": _B_LOW,
    "label": _B_LOW,
    "list": _B_LOW,
    "name": _B_LOW,
    "recall": _B_LOW,
    "repeat": _B_LOW,
    "state": _B_LOW,
    "classify": _B_LOW,
    "discuss": _B_LOW,
    "explain": _B_LOW,
    "generalize": _B_LOW,
    "locate": _B_LOW,
    "paraphrase": _B_LOW,
    "report": _B_LOW,
    "summarize": _B_LOW,
    "translate": _B_LOW,
    # Application
    "apply": _B_MID,
    "choose": _B_MID,
    "demonstrate": _B_MID,
    "operate": _B_MID,
    "prepare": _B_MID,
    "produce": _B_MID,
    "solve": _B_MID,
    "use": _B_MID,
    # Analysis + Synthesis + Evaluation
    "analyze": _B_HIGH,
    "argue": _B_HIGH,
    "assess": _B_HIGH,
    "calculate": _B_HIGH,
    "categorize": _B_HIGH,
    "compare": _B_HIGH,
    "compose": _B_HIGH,
    "contrast": _B_HIGH,
    "create": _B_HIGH,
    "design": _B_HIGH,
    "differentiate": _B_HIGH,
    "discriminate": _B_HIGH,
    "evaluate": _B_HIGH,
    "examine": _B_HIGH,
    "experiment": _B_HIGH,
    "formulate": _B_HIGH,
    "infer": _B_HIGH,
    "judge": _B_HIGH,
    "justify": _B_HIGH,
    "outline": _B_HIGH,
    "plan": _B_HIGH,
    "question": _B_HIGH,
    "rate": _B_HIGH,
    "revise": _B_HIGH,
    "support": _B_HIGH,
    "test": _B_HIGH,
    "distinguish": _B_HIGH,
}
"""Frozen English Bloom action-verb lexicon for factor B (upstream)."""

BLOOM_VERBS_ES: dict[str, float] = {
    # Knowledge + Comprehension
    "definir": _B_LOW,
    "etiquetar": _B_LOW,
    "listar": _B_LOW,
    "nombrar": _B_LOW,
    "recordar": _B_LOW,
    "repetir": _B_LOW,
    "enunciar": _B_LOW,
    "clasificar": _B_LOW,
    "discutir": _B_LOW,
    "explicar": _B_LOW,
    "generalizar": _B_LOW,
    "localizar": _B_LOW,
    "parafrasear": _B_LOW,
    "informar": _B_LOW,
    "resumir": _B_LOW,
    "traducir": _B_LOW,
    # Application
    "aplicar": _B_MID,
    "elegir": _B_MID,
    "demostrar": _B_MID,
    "operar": _B_MID,
    "preparar": _B_MID,
    "producir": _B_MID,
    "resolver": _B_MID,
    "usar": _B_MID,
    # Analysis + Synthesis + Evaluation
    "analizar": _B_HIGH,
    "argumentar": _B_HIGH,
    "evaluar": _B_HIGH,
    "calcular": _B_HIGH,
    "categorizar": _B_HIGH,
    "comparar": _B_HIGH,
    "componer": _B_HIGH,
    "contrastar": _B_HIGH,
    "crear": _B_HIGH,
    "diseñar": _B_HIGH,
    "diferenciar": _B_HIGH,
    "discriminar": _B_HIGH,
    "valorar": _B_HIGH,
    "examinar": _B_HIGH,
    "experimentar": _B_HIGH,
    "formular": _B_HIGH,
    "inferir": _B_HIGH,
    "juzgar": _B_HIGH,
    "justificar": _B_HIGH,
    "esquematizar": _B_HIGH,
    "planificar": _B_HIGH,
    "cuestionar": _B_HIGH,
    "calificar": _B_HIGH,
    "revisar": _B_HIGH,
    "respaldar": _B_HIGH,
    "probar": _B_HIGH,
    "distinguir": _B_HIGH,
}
"""Frozen Spanish Bloom action-verb lexicon for factor B (upstream)."""

# French surface aliases for the English lexicon (EduMind courses are French).
_BLOOM_ALIASES_FR: dict[str, tuple[str, ...]] = {
    "define": ("définir", "definir"),
    "label": ("étiqueter", "etiqueter"),
    "list": ("lister", "énumérer", "enumerer"),
    "name": ("nommer",),
    "recall": ("rappeler",),
    "repeat": ("répéter", "repetir"),
    "state": ("énoncer", "enoncer"),
    "classify": ("classer", "classifions"),
    "discuss": ("discuter",),
    "explain": ("expliquer", "expliquez", "explique"),
    "summarize": ("résumer", "resumer"),
    "translate": ("traduire",),
    "apply": ("appliquer", "appliquez", "applique"),
    "choose": ("choisir", "choisissez"),
    "demonstrate": ("démontrer", "demontrer", "montrer"),
    "prepare": ("préparer", "preparer"),
    "produce": ("produire",),
    "solve": ("résoudre", "resoudre", "résolvez"),
    "use": ("utiliser", "utilisez", "utilise"),
    "analyze": ("analyser", "analysez", "analyse"),
    "assess": ("évaluer", "evaluer", "évaluez"),
    "calculate": ("calculer", "calculez", "calcule"),
    "compare": ("comparer", "comparez", "compare"),
    "contrast": ("contraster",),
    "create": ("créer", "creer", "créez"),
    "design": ("concevoir", "concevez"),
    "differentiate": ("différencier", "differencier"),
    "evaluate": ("évaluer", "evaluer"),
    "examine": ("examiner", "examinez"),
    "formulate": ("formuler", "formulez"),
    "infer": ("déduire", "deduire", "inférer"),
    "judge": ("juger", "jugez"),
    "justify": ("justifier", "justifiez"),
    "outline": ("esquisser",),
    "plan": ("planifier",),
    "distinguish": ("distinguer", "distinguez"),
}

_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"[^\wàâäéèêëîïôöùûüçñ]+", re.UNICODE)


def _tokens(text: str) -> list[str]:
    return [
        t for t in _TOKEN_PATTERN.split(text.lower().strip()) if t
    ]


def _build_bloom_index() -> dict[tuple[str, ...], float]:
    """Upstream `_build_bloom_match_index`, single-score variant + FR aliases."""
    index: dict[tuple[str, ...], float] = {}
    for canonical, score in BLOOM_VERBS_EN.items():
        for surface in (canonical, *_BLOOM_ALIASES_FR.get(canonical, ())):
            toks = tuple(_tokens(surface))
            if toks:
                index[toks] = score
    for canonical, score in BLOOM_VERBS_ES.items():
        toks = tuple(_tokens(canonical))
        if toks:
            index.setdefault(toks, score)
    return index


_BLOOM_INDEX = _build_bloom_index()


# ── Factor computations (upstream functions) ────────────────────────────────

def compute_h_score(
    cited_evidence_ids: list[str],
    *,
    cited_sections: list[str] | None = None,
    h_cap: int = H_CAP,
) -> float:
    """H (evidence integration): distinct chunks / cap, +0.10 per extra document."""
    distinct = len(set(cited_evidence_ids))
    h_raw = min(distinct / h_cap, 1.0)
    if not cited_sections:
        return h_raw
    distinct_sections = len(set(cited_sections))
    return min(h_raw + 0.10 * (distinct_sections - 1), 1.0)


def compute_n_score(stem_text: str, *, n_cap: int = N_CAP) -> float:
    """N (negation / exception logic): weighted cue hits / cap."""
    count = sum(len(p.findall(stem_text)) for p in _N_NORMAL_CUES)
    count += sum(len(p.findall(stem_text)) for p in _N_TRIPWIRE_CUES)
    return min(count / n_cap, 1.0)


def compute_b_score(stem_text: str) -> float | None:
    """B (Bloom action verb): max matched verb tier, or None when absent."""
    stem_tokens = _tokens(stem_text)
    matches: list[float] = []
    for term_tokens, score in _BLOOM_INDEX.items():
        term_len = len(term_tokens)
        if any(
            tuple(stem_tokens[i: i + term_len]) == term_tokens
            for i in range(len(stem_tokens) - term_len + 1)
        ):
            matches.append(score)
    return max(matches) if matches else None


def compute_f_score(
    required_kcs: list[str],
    *,
    kc_df: dict[str, int],
    n_chunks: int,
) -> float | None:
    """F (familiarity / corpus rarity): smoothed log-IDF normalized to [0, 1]."""
    if not required_kcs:
        return None
    log_n1 = math.log(n_chunks + 1)
    rarities = [
        math.log((n_chunks + 1) / (kc_df.get(kc, 0) + 1)) / log_n1
        if log_n1 > 0
        else 1.0
        for kc in required_kcs
    ]
    return sum(rarities) / len(rarities)


def compute_c_score(
    matched: list[tuple[str, str, bool]],
    *,
    tau_c: float = TAU_C,
) -> tuple[float, float, int, int, int]:
    """C (conceptual load): exponential saturation over weighted matches.

    Weight per concept: 1.00 required / 0.40 mentioned / +0.15 prereq.
    Returns (c_score, numerator, required_count, mentioned_count, prereq_count).
    """
    numerator = 0.0
    required_count = 0
    mentioned_count = 0
    prereq_count = 0
    for _kc, role, is_prereq in matched:
        base = 1.00 if role == "required" else 0.40
        bonus = 0.15 if is_prereq else 0.0
        numerator += base + bonus
        if role == "required":
            required_count += 1
        else:
            mentioned_count += 1
        if is_prereq:
            prereq_count += 1
    c_score = 1.0 - math.exp(-numerator / tau_c)
    return c_score, numerator, required_count, mentioned_count, prereq_count


def compute_composite(
    factors: dict[str, float],
    weights: dict[str, float],
) -> float:
    """Weight-normalized composite over present factor scores (upstream)."""
    present = {f: s for f, s in factors.items() if f in weights}
    total_weight = sum(weights[f] for f in present)
    if not total_weight:
        return 0.0
    return sum(s * weights[f] for f, s in present.items()) / total_weight


def label_from_composite(
    composite: float,
    *,
    threshold_medium: float = THRESHOLD_MEDIUM,
    threshold_hard: float = THRESHOLD_HARD,
) -> str:
    """Map a composite score to a difficulty label (upstream thresholds)."""
    if composite < threshold_medium:
        return "easy"
    if composite < threshold_hard:
        return "medium"
    return "hard"


# ── Question-level orchestration (upstream estimate_question_difficulty) ────

@dataclass
class DifficultyEstimate:
    """Mirrors the upstream DifficultyEstimate for the ported factors."""

    h_score: float
    n_score: float
    l_score: float
    b_score: float | None = None
    c_score: float | None = None
    c_numerator: float | None = None
    f_score: float | None = None
    composite_score: float = 0.0
    label: str = "easy"
    factors_used: list[str] | None = None

    def as_dict(self) -> dict:
        return {
            "h": round(self.h_score, 4),
            "n": round(self.n_score, 4),
            "l": round(self.l_score, 4),
            "b": round(self.b_score, 4) if self.b_score is not None else None,
            "c": round(self.c_score, 4) if self.c_score is not None else None,
            "f": round(self.f_score, 4) if self.f_score is not None else None,
            "composite": round(self.composite_score, 4),
            "label": self.label,
        }


def _concept_tokens(kc: str) -> list[str]:
    return [t for t in _tokens(kc) if len(t) >= 3]


def estimate_question_difficulty(
    *,
    question_text: str,
    explanation: str,
    cited_chunk_ids: list[str] | None,
    cited_document_ids: list[str] | None = None,
    course_concepts: list[str] | None = None,
    concept_df: dict[str, int] | None = None,
    n_chunks: int = 0,
) -> DifficultyEstimate:
    """Estimate difficulty for one generated question.

    Context-dependent factors (C, F) activate when the course concept
    inventory (learning_objectives / skill_scores concepts) is provided,
    mirroring the upstream activation on the KeyConcept inventory.
    """
    h = compute_h_score(cited_chunk_ids or [], cited_sections=cited_document_ids)
    n = compute_n_score(question_text)
    b = compute_b_score(question_text)

    c: float | None = None
    c_num: float | None = None
    f: float | None = None
    if course_concepts:
        matched: list[tuple[str, str, bool]] = []
        required_kcs: list[str] = []
        question_tokens = set(_concept_tokens(question_text))
        for concept in sorted(set(course_concepts)):
            concept_tokens = _concept_tokens(concept)
            if not concept_tokens:
                continue
            in_question = all(t in question_tokens for t in concept_tokens)
            if not in_question:
                continue
            role = "required" if in_question else "mentioned"
            matched.append((concept, role, False))
            if role == "required":
                required_kcs.append(concept)
        if matched:
            c, c_num, _req, _men, _pre = compute_c_score(matched)
            f = compute_f_score(
                required_kcs, kc_df=concept_df or {}, n_chunks=n_chunks
            )

    explanation_tokens = len((explanation or "").split())
    l = min(explanation_tokens / EXP_CAP, 1.0)

    factor_scores: dict[str, float] = {"h": h, "n": n, "l": l}
    if b is not None:
        factor_scores["b"] = b
    if c is not None:
        factor_scores["c"] = c
    if f is not None:
        factor_scores["f"] = f

    composite = compute_composite(factor_scores, UNIFORM_WEIGHTS)
    label = label_from_composite(composite)
    return DifficultyEstimate(
        h_score=h,
        n_score=n,
        l_score=l,
        b_score=b,
        c_score=c,
        c_numerator=c_num,
        f_score=f,
        composite_score=composite,
        label=label,
        factors_used=sorted(factor_scores.keys()),
    )
