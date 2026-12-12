"""Agent Affectation (allocation agent).

Responsibility: choose the allocation strategy, compute the seating plan and
justify it, explicitly listing the constraints that could not be satisfied.

Tools used: `compute_allocation` (read) and `apply_allocation` (write).
"""
from typing import List, Optional

from pydantic import BaseModel

from backend.agents.base import AgentContext, AgentOutcome, BaseAgent
from backend.agents.schemas import AgentName, AllocationProposalOutput


class AllocationAppliedOutput(BaseModel):
    exam_id: str
    allocated: int = 0
    room_codes: List[str] = []
    rationale: str = ""


class AllocationAgent(BaseAgent):
    name = AgentName.ALLOCATION
    responsibility = (
        "Choix de la stratégie d'affectation (équilibrage, séparation des "
        "groupes, proximité), calcul du plan de salle et justification, "
        "explicitation des contraintes non satisfaites."
    )
    actions = {
        "propose_allocation": AllocationProposalOutput,
        "apply_allocation": AllocationAppliedOutput,
    }

    def propose_allocation(self, ctx: AgentContext) -> AgentOutcome:
        payload = ctx.payload
        if payload.get("exam_id"):
            facts = self.tool(
                ctx,
                "compute_allocation",
                exam_id=payload.get("exam_id"),
                room_codes=payload.get("room_codes"),
            )
        else:
            # Planning phase without an existing exam: project from the
            # expected headcount and the rooms retained by the room agent.
            facts = self.tool(
                ctx,
                "estimate_allocation",
                student_count=payload.get("student_count") or 0,
                room_codes=payload.get("room_codes"),
            )

        groups = facts.get("groups") or []
        strategy = "separation_groupes" if len(groups) > 1 else "equilibrage"
        rooms_used = [r["room_code"] for r in facts["per_room"] if r["assigned"] > 0]
        unmet: List[str] = []
        if facts["unassigned"] > 0:
            unmet.append(
                f"{facts['unassigned']} étudiant(s) sans place : capacité "
                f"insuffisante ({facts['registered']} inscrits pour "
                f"{facts['total_capacity']} places)."
            )
        if not facts["per_room"]:
            unmet.append("Aucune salle active n'est disponible pour l'affectation.")

        rationale = self._deterministic_rationale(strategy, facts, groups, unmet)

        offline_value = {
            "strategy": strategy,
            "assigned": facts["assigned"],
            "unassigned": facts["unassigned"],
            "rooms_used": rooms_used,
            "per_room": facts["per_room"],
            "rationale": rationale,
            "unmet_constraints": unmet,
        }

        prompt = (
            "Tu es l'agent Affectation. Choisis la stratégie d'affectation et "
            "justifie le plan. Réponds uniquement par un objet JSON conforme au "
            f"schéma fourni. Faits déterministes: {offline_value}\n"
            "Contraintes: n'invente aucune salle, conserve les chiffres de "
            "l'affectation, signale explicitement les contraintes non satisfaites."
        )

        outcome = self.ask_model(
            action="propose_allocation",
            purpose="allocation_agent.propose_allocation",
            prompt=prompt,
            output_model=AllocationProposalOutput,
            offline_value=offline_value,
            narrative_fields=("rationale",),
            ctx=ctx,
        )
        return outcome

    def apply_allocation(self, ctx: AgentContext) -> AgentOutcome:
        """Persist the seating plan. Write step, only after human approval."""
        payload = ctx.payload
        result = self.tool(
            ctx,
            "apply_allocation",
            exam_id=payload.get("exam_id"),
            room_codes=payload.get("room_codes"),
        )
        offline_value = {
            "exam_id": result["exam_id"],
            "allocated": result["allocated"],
            "room_codes": result.get("room_codes") or [],
            "rationale": (
                f"{result['allocated']} place(s) attribuée(s) selon la stratégie "
                "retenue ; plan de salle consultable et listes d'appel exportables."
            ),
        }
        prompt = (
            "Tu es l'agent Affectation. L'affectation a été appliquée par l'outil "
            "déterministe. Reformule le résultat en JSON conforme au schéma. "
            f"Résultat déterministe: {offline_value}"
        )
        return self.ask_model(
            action="apply_allocation",
            purpose="allocation_agent.apply_allocation",
            prompt=prompt,
            output_model=AllocationAppliedOutput,
            offline_value=offline_value,
            narrative_fields=("rationale",),
            ctx=ctx,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _deterministic_rationale(
        strategy: str,
        facts: dict,
        groups: List[str],
        unmet: List[str],
    ) -> str:
        base = (
            f"Stratégie « {strategy} » : {facts['assigned']} étudiant(s) affecté(s) "
            f"sur {facts['total_capacity']} places disponibles, réparti(s) dans "
            f"{len([r for r in facts['per_room'] if r['assigned'] > 0])} salle(s)."
        )
        if groups:
            base += f" Groupes distingués : {', '.join(groups)}."
        if unmet:
            base += " Contraintes non satisfaites : " + " ".join(unmet)
        return base
