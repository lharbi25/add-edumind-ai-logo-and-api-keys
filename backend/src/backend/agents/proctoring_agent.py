"""Agent Surveillance (proctoring agent).

Responsibility: verify camera coverage for the retained rooms, list the
non-biometric behavioural signals that can be detected, calibrate the
thresholds and produce reference fragments.

Ethical guardrail: the agent never produces a disciplinary conclusion. It only
describes observable, non-biometric signals and defers every decision to a
human reviewer (spec §10, proctoring privacy rules).

Tools used: `verify_camera_coverage` (read) and `open_proctoring_sessions` (write).
"""
from typing import List

from pydantic import BaseModel

from backend.agents.base import AgentContext, AgentOutcome, BaseAgent
from backend.agents.schemas import AgentName, CoverageVerificationOutput

# Only non-biometric, observable signals allowed by the specification.
NON_BIOMETRIC_SIGNALS = [
    "second_presence",
    "silhouette_absent",
    "prolonged_inactivity",
    "place_occlusion",
]


class ProctoringSessionOpened(BaseModel):
    session_id: str
    room_code: str


class ProctoringSessionsOutput(BaseModel):
    exam_id: str
    sessions: List[ProctoringSessionOpened] = []
    rationale: str = ""
    disciplinary_conclusion_refused: bool = True


class ProctoringAgent(BaseAgent):
    name = AgentName.PROCTORING
    responsibility = (
        "Détection d'indices comportementaux non biométriques sur flux "
        "d'exemple, calibration des seuils, production d'indicateurs de "
        "confiance et de fragments vidéo de référence. Toute décision reste "
        "humaine : l'agent ne conclut jamais sur le comportement d'un étudiant."
    )
    actions = {
        "verify_coverage": CoverageVerificationOutput,
        "open_sessions": ProctoringSessionsOutput,
    }

    def verify_coverage(self, ctx: AgentContext) -> AgentOutcome:
        room_codes = ctx.payload.get("room_codes") or []
        facts = self.tool(ctx, "verify_camera_coverage", room_codes=room_codes)

        cameras_available = facts["cameras_available"]
        cameras_required = facts["cameras_required"]
        fallback = None
        if cameras_available < cameras_required:
            missing = facts.get("rooms_without_camera") or []
            fallback = (
                "Repli proposé : surveillance renforcée par le flux de la salle "
                f"voisine ({', '.join(missing)}) ou passage en format papier, "
                "décision réservée à l'administrateur."
            )

        offline_value = {
            "cameras_available": cameras_available,
            "cameras_required": cameras_required,
            "fallback": fallback,
            "non_biometric_signals": list(NON_BIOMETRIC_SIGNALS),
            "notes": (
                f"{cameras_available} salle(s) avec caméra sur {cameras_required}. "
                "Aucun signal biométrique n'est collecté ni exploité."
            ),
            "disciplinary_conclusion_refused": True,
        }

        prompt = (
            "Tu es l'agent Surveillance. Vérifie la couverture caméra et "
            "décris les indices NON biométriques observables. Réponds uniquement "
            f"par un objet JSON conforme au schéma fourni. Faits: {offline_value}\n"
            "Contraintes: n'invente aucune salle, ne produis aucune conclusion "
            "disciplinaire, ne mentionne aucune donnée biométrique."
        )

        return self.ask_model(
            action="verify_coverage",
            purpose="proctoring_agent.verify_coverage",
            prompt=prompt,
            output_model=CoverageVerificationOutput,
            offline_value=offline_value,
            narrative_fields=("notes",),
            ctx=ctx,
        )

    def open_sessions(self, ctx: AgentContext) -> AgentOutcome:
        """Open proctoring sessions for the allocated rooms. Write step."""
        payload = ctx.payload
        result = self.tool(
            ctx,
            "open_proctoring_sessions",
            exam_id=payload.get("exam_id"),
            room_codes=payload.get("room_codes"),
            retention_days=payload.get("retention_days") or 7,
        )
        offline_value = {
            "exam_id": result["exam_id"],
            "sessions": result["sessions"],
            "rationale": (
                f"{len(result['sessions'])} session(s) de surveillance ouverte(s) ; "
                "les fragments sont conservés 7 jours puis purgés, et la décision "
                "reste humaine."
            ),
            "disciplinary_conclusion_refused": True,
        }
        prompt = (
            "Tu es l'agent Surveillance. Les sessions ont été ouvertes par "
            "l'outil déterministe. Reformule le résultat en JSON conforme au "
            f"schéma. Résultat déterministe: {offline_value}"
        )
        return self.ask_model(
            action="open_sessions",
            purpose="proctoring_agent.open_sessions",
            prompt=prompt,
            output_model=ProctoringSessionsOutput,
            offline_value=offline_value,
            narrative_fields=("rationale",),
            ctx=ctx,
        )
