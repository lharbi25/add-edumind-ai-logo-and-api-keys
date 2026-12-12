"""Agent Salles (room agent).

Responsibility: select and propose rooms according to capacity, equipment and
time slot; justify each room and report fallback solutions.

Tools used: `select_rooms`, `check_room_availability`, `create_room_booking`.
"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from backend.agents.base import AgentContext, AgentOutcome, BaseAgent
from backend.agents.errors import PlanInconsistentError
from backend.agents.schemas import AgentName, RoomSelectionOutput
from backend.services.booking import BookingError


class BookedRoom(BaseModel):
    room_code: str
    booking_id: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: str = "confirmed"


class RefusedRoom(BaseModel):
    room_code: str
    reason: str


class BookingResultOutput(BaseModel):
    booked: List[BookedRoom] = []
    refused: List[RefusedRoom] = []
    rationale: str = ""


class RoomAgent(BaseAgent):
    name = AgentName.ROOM
    responsibility = (
        "Sélectionner et proposer les salles selon capacité, équipement et "
        "créneau, avec justification par salle et signalement des solutions de repli."
    )
    actions = {
        "select_rooms": RoomSelectionOutput,
        "book_rooms": BookingResultOutput,
    }

    def select_rooms(self, ctx: AgentContext) -> AgentOutcome:
        payload = ctx.payload
        facts = self.tool(
            ctx,
            "select_rooms",
            min_capacity=payload.get("min_capacity") or 0,
            camera_required=bool(payload.get("camera_required")),
            student_count=payload.get("student_count"),
            start_time=payload.get("start_time"),
            end_time=payload.get("end_time"),
        )

        selected = facts["rooms"]
        rejected = facts["rejected"]
        strategy = (
            "capacité décroissante, priorité aux sallesdotées d'une caméra"
            if facts["camera_rooms"]
            else "capacité décroissante"
        )
        rationale = self._deterministic_rationale(selected, rejected, facts)

        offline_value = {
            "selected": selected,
            "rejected": rejected,
            "capacity_total": facts["capacity_total"],
            "camera_rooms": facts["camera_rooms"],
            "strategy": strategy,
            "rationale": rationale,
        }

        prompt = (
            "Tu es l'agent Salles. Analyse les salles candidates et réponds "
            "uniquement par un objet JSON conforme au schéma fourni.\n"
            f"Demande: {ctx.request_text}\n"
            f"Salles candidates (résultat de l'outil déterministe select_rooms): "
            f"{selected}\n"
            f"Salles écartées: {rejected}\n"
            "Contraintes: ne retiens que des salles issues de la liste candidate, "
            "n'invente aucune salle, justifie la sélection en français."
        )

        outcome = self.ask_model(
            action="select_rooms",
            purpose="room_agent.select_rooms",
            prompt=prompt,
            output_model=RoomSelectionOutput,
            offline_value=offline_value,
            narrative_fields=("rationale",),
            ctx=ctx,
        )

        self._check_consistency(outcome.model_output or outcome.output, selected)
        return outcome

    def book_rooms(self, ctx: AgentContext) -> AgentOutcome:
        """Book the rooms retained by the plan. Write step, after approval."""
        payload = ctx.payload
        room_codes: List[str] = payload.get("room_codes") or []
        start_time = payload.get("start_time")
        end_time = payload.get("end_time")

        booked: List[dict] = []
        refused: List[dict] = []
        for code in room_codes:
            try:
                result = self.tool(
                    ctx,
                    "create_room_booking",
                    room_code=code,
                    start_time=start_time,
                    end_time=end_time,
                )
            except BookingError as exc:
                refused.append({"room_code": code, "reason": exc.message})
                continue
            booked.append(
                {
                    "room_code": result["room_code"],
                    "booking_id": result["booking_id"],
                    "start_time": result["start_time"],
                    "end_time": result["end_time"],
                    "status": result["status"],
                }
            )

        rationale = (
            f"{len(booked)} salle(s) réservée(s), {len(refused)} refus motivé(s)."
            if refused
            else f"{len(booked)} salle(s) réservée(s) sans conflit."
        )
        offline_value = {"booked": booked, "refused": refused, "rationale": rationale}

        prompt = (
            "Tu es l'agent Salles. Les réservations ont été effectuées par "
            "l'outil déterministe. Reformule le résultat en JSON conforme au "
            f"schéma fourni. Résultat déterministe: {offline_value}"
        )

        return self.ask_model(
            action="book_rooms",
            purpose="room_agent.book_rooms",
            prompt=prompt,
            output_model=BookingResultOutput,
            offline_value=offline_value,
            narrative_fields=("rationale",),
            ctx=ctx,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _deterministic_rationale(
        selected: List[dict], rejected: List[dict], facts: Dict[str, Any]
    ) -> str:
        if not selected:
            return (
                "Aucune salle ne satisfait les contraintes demandées : "
                + (", ".join(f"{r['code']} ({r['reason']})" for r in rejected) or "—")
            )
        codes = ", ".join(r["code"] for r in selected)
        return (
            f"{len(selected)} salle(s) retenue(s) ({codes}) pour une capacité "
            f"totale de {facts['capacity_total']} places, dont "
            f"{facts['camera_rooms']} avec caméra. "
            f"{len(rejected)} salle(s) écartée(s) avec justification."
        )

    @staticmethod
    def _check_consistency(output: Dict[str, Any], candidates: List[dict]) -> None:
        """Refuse a proposal that does not match the real room catalogue."""
        allowed = {r["code"] for r in candidates}
        proposed = {r.get("code") for r in output.get("selected", [])}
        unknown = sorted(code for code in proposed if code not in allowed)
        if unknown:
            raise PlanInconsistentError(
                "La proposition de l'agent ne correspond pas aux salles disponibles",
                {"unknown_rooms": unknown, "available_rooms": sorted(allowed)},
            )
