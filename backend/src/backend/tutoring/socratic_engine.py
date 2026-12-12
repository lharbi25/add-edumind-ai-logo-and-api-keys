"""Socratic questioning engine — ported from OpenTutor (MIT License).

Ported from:
  zijinz456/OpenTutor @ 27ddd7de89595fee0cc4a242dac2a1ae4f3fd94f
  apps/api/services/agent/socratic_engine.py

The original implements a finite-state machine that tracks where the student
is in understanding and generates targeted teaching directives for the LLM.
This port keeps the state machine, transition table, directives, the
scaffold-turn escape hatch and the initial-state heuristics identical;
storage is adapted from OpenTutor's agent_kv to EduMind's
`tutor_conversations.socratic_state` column, and response-quality
classification is deterministic keyword scoring (offline-first; an LLM
classifier would run through the existing LLMClient when configured).

License: MIT — © 2026 Zijin Zhang (OpenTutor). Notice preserved in
docs/OPEN_SOURCE_ATTRIBUTIONS.md.
"""
from enum import Enum


class SocraticState(str, Enum):
    PROBE = "probe"
    CLARIFY = "clarify"
    CONFRONT = "confront"
    SCAFFOLD = "scaffold"
    CONFIRM = "confirm"


# State transition table: (current_state, response_quality) -> next_state
_TRANSITIONS: dict[tuple[SocraticState, str], SocraticState] = {
    # PROBE: open-ended question asked
    (SocraticState.PROBE, "correct"): SocraticState.CONFIRM,
    (SocraticState.PROBE, "partial"): SocraticState.CLARIFY,
    (SocraticState.PROBE, "wrong"): SocraticState.CONFRONT,
    (SocraticState.PROBE, "confused"): SocraticState.SCAFFOLD,
    (SocraticState.PROBE, "no_response"): SocraticState.SCAFFOLD,
    # CLARIFY: narrowing question asked
    (SocraticState.CLARIFY, "correct"): SocraticState.CONFIRM,
    (SocraticState.CLARIFY, "partial"): SocraticState.SCAFFOLD,
    (SocraticState.CLARIFY, "wrong"): SocraticState.CONFRONT,
    (SocraticState.CLARIFY, "confused"): SocraticState.SCAFFOLD,
    (SocraticState.CLARIFY, "no_response"): SocraticState.SCAFFOLD,
    # CONFRONT: counterexample presented
    (SocraticState.CONFRONT, "correct"): SocraticState.CONFIRM,
    (SocraticState.CONFRONT, "partial"): SocraticState.CLARIFY,
    (SocraticState.CONFRONT, "wrong"): SocraticState.SCAFFOLD,
    (SocraticState.CONFRONT, "confused"): SocraticState.SCAFFOLD,
    (SocraticState.CONFRONT, "no_response"): SocraticState.SCAFFOLD,
    # SCAFFOLD: hint given
    (SocraticState.SCAFFOLD, "correct"): SocraticState.PROBE,
    (SocraticState.SCAFFOLD, "partial"): SocraticState.CLARIFY,
    (SocraticState.SCAFFOLD, "wrong"): SocraticState.SCAFFOLD,
    (SocraticState.SCAFFOLD, "confused"): SocraticState.SCAFFOLD,
    (SocraticState.SCAFFOLD, "no_response"): SocraticState.SCAFFOLD,
    # CONFIRM: transfer question asked
    (SocraticState.CONFIRM, "correct"): SocraticState.PROBE,
    (SocraticState.CONFIRM, "partial"): SocraticState.CLARIFY,
    (SocraticState.CONFIRM, "wrong"): SocraticState.CLARIFY,
    (SocraticState.CONFIRM, "confused"): SocraticState.SCAFFOLD,
    (SocraticState.CONFIRM, "no_response"): SocraticState.SCAFFOLD,
}

# Prompt directives per state
_DIRECTIVES: dict[SocraticState, str] = {
    SocraticState.PROBE: (
        "Posez à l'étudiant une question ouverte sur ce concept. "
        "Ne donnez PAS la réponse. Laissez-le raisonner. "
        "Exemple : « Que se passe-t-il selon vous quand… ? »"
    ),
    SocraticState.CLARIFY: (
        "La compréhension de l'étudiant est vague. Posez une question plus précise "
        "pour cerner ce qu'il comprend et ce qui lui échappe. "
        "Exemple : « Quand vous dites X, voulez-vous dire A ou B ? »"
    ),
    SocraticState.CONFRONT: (
        "L'étudiant a une idée reçue. Présentez un contre-exemple qui met sa "
        "compréhension à l'épreuve. Ne dites PAS « vous vous trompez » : laissez le "
        "contre-exemple créer le conflit cognitif. "
        "Exemple : « Si c'était vrai, que se passerait-il dans ce cas… ? »"
    ),
    SocraticState.SCAFFOLD: (
        "L'étudiant est bloqué. Donnez UN indice court qui le fait avancer sans "
        "donner la réponse complète. Ramenez le problème à une étape plus petite. "
        "Exemple : « Commençons par la première partie : qu'est-ce que X ? »"
    ),
    SocraticState.CONFIRM: (
        "L'étudiant semble avoir compris. Vérifiez avec une question de transfert : "
        "demandez-lui d'appliquer le même concept dans un contexte un peu différent. "
        "Exemple : « Bien ! Et si on remplaçait X par Y ? »"
    ),
}

# Maximum turns in SCAFFOLD before giving up and providing direct explanation
_MAX_SCAFFOLD_TURNS = 4


class SocraticEngine:
    """Stateful Socratic teaching strategy engine (OpenTutor port)."""

    def __init__(
        self,
        mastery: float = 0.5,
        cognitive_load: float = 0.0,
        error_type: str | None = None,
        state: SocraticState | None = None,
        turns_in_state: int = 0,
    ):
        self.mastery = mastery
        self.cognitive_load = cognitive_load
        self.error_type = error_type
        self.turns_in_state = turns_in_state

        if state is not None:
            self.state = state
        else:
            self.state = self._initial_state()

    def _initial_state(self) -> SocraticState:
        """Determine starting state based on student context."""
        if self.cognitive_load > 0.7:
            return SocraticState.SCAFFOLD
        if self.mastery < 0.3:
            return SocraticState.SCAFFOLD
        if self.mastery > 0.7:
            return SocraticState.PROBE
        if self.error_type == "conceptual":
            return SocraticState.CONFRONT
        if self.error_type in ("procedural", "computational"):
            return SocraticState.SCAFFOLD
        return SocraticState.CLARIFY

    def transition(self, response_quality: str) -> SocraticState:
        """Advance the state machine based on student response quality.

        response_quality: one of "correct", "partial", "wrong", "confused", "no_response".
        """
        new_state = _TRANSITIONS.get((self.state, response_quality), SocraticState.SCAFFOLD)

        if new_state == self.state:
            self.turns_in_state += 1
        else:
            self.turns_in_state = 0
            self.state = new_state

        return self.state

    def get_prompt_directive(self) -> str:
        """Generate the teaching instruction for the tutor turn."""
        directive = _DIRECTIVES[self.state]

        # Escape hatch (OpenTutor): too many scaffold turns → direct explanation
        if self.state == SocraticState.SCAFFOLD and self.turns_in_state >= _MAX_SCAFFOLD_TURNS:
            directive = (
                "L'étudiant est en difficulté depuis plusieurs tours. Donnez une "
                "explication claire et directe avec un exemple résolu, puis posez une "
                "question de vérification simple."
            )

        return f"\n## Stratégie pédagogique : {self.state.value.upper()}\n{directive}"

    def to_dict(self) -> dict:
        return {
            "state": self.state.value,
            "turns_in_state": self.turns_in_state,
            "mastery": self.mastery,
            "cognitive_load": self.cognitive_load,
            "error_type": self.error_type,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SocraticEngine":
        state_str = data.get("state")
        state = SocraticState(state_str) if state_str else None
        return cls(
            mastery=data.get("mastery", 0.5),
            cognitive_load=data.get("cognitive_load", 0.0),
            error_type=data.get("error_type"),
            state=state,
            turns_in_state=data.get("turns_in_state", 0),
        )


# ---------------------------------------------------------------------------
# Response quality classification — deterministic offline classifier.
# A hosted LLM classifier would run through the existing LLMClient; the
# keyword scorer below keeps the same contract (one of the five labels).
# ---------------------------------------------------------------------------
_POSITIVE = {"correct", "exact", "vrai", "c'est", "oui", "donc", "parce", "car"}
_CONFUSED = {"je comprends pas", "je ne comprends", "aide", "explique", "perdu", "?"}


def classify_response_quality(tutor_message: str, student_message: str) -> str:
    """Classify the student's answer quality for the FSM transition.

    Kept deterministic: keyword + length scoring, same output vocabulary as
    OpenTutor's LLM classifier (correct|partial|wrong|confused|no_response).
    """
    text = (student_message or "").strip().lower()
    if not text or len(text) < 4 or text in {"ok", "d'accord", "je sais pas", "?"}:
        return "no_response"
    if any(marker in text for marker in _CONFUSED):
        return "confused"
    words = text.split()
    hits = sum(1 for w in words if any(w.startswith(p[:4]) for p in _POSITIVE))
    if hits >= 3 and len(words) >= 5:
        return "correct"
    if hits >= 1:
        return "partial"
    return "partial" if len(words) >= 8 else "wrong"
