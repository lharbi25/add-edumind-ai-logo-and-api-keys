"""Agent Apprentissage (learning agent).

Responsibility: produce a structured summary of a course, and — in the next
block — generate a mock exam aligned on an evaluation blueprint, grade it with
a readable justification and analyse the student's progression.

Block 2 delivers the summary action, which is the part used by the
orchestrator. The mock exam, grading and progression actions are declared here
and scheduled with the student learning loop (Block 3), so that the agent
contract stays explicit without pulling the learning UI into this block.

Tools used: `get_course_context` (read).
"""
from typing import List

from backend.agents.base import AgentContext, AgentOutcome, BaseAgent
from backend.agents.schemas import AgentName, CourseSummaryOutput


class LearningAgent(BaseAgent):
    name = AgentName.LEARNING
    responsibility = (
        "Résumé structuré d'un cours, génération d'épreuve blanche alignée sur "
        "un modèle d'évaluation (répartition par type de question et "
        "pondération), correction avec justification, analyse de progression "
        "et recommandations."
    )
    actions = {
        "summarize_course": CourseSummaryOutput,
    }

    def summarize_course(self, ctx: AgentContext) -> AgentOutcome:
        payload = ctx.payload
        facts = self.tool(ctx, "get_course_context", course_id=payload.get("course_id"))

        documents = facts.get("documents") or []
        key_concepts = [
            f"{title} — notion issue du document de cours"
            for title in (documents[:3] or [facts.get("title", "Cours")])
        ]
        offline_value = {
            "key_concepts": key_concepts,
            "qa": [
                {
                    "question": f"Quelle est la structure du cours {facts.get('code')} ?",
                    "answer": facts.get("description")
                    or "Cours structuré en concepts, questions et fiches de révision.",
                },
                {
                    "question": "Quels supports sont mobilisés ?",
                    "answer": ", ".join(documents) if documents else "Aucun document indexé.",
                },
            ],
            "flashcards": [
                {"front": facts.get("title", "Cours"), "back": facts.get("description", "")},
                {
                    "front": "Supports disponibles",
                    "back": ", ".join(documents) if documents else "Aucun document indexé",
                },
            ],
            "sources": documents or [],
        }

        prompt = (
            "Tu es l'agent Apprentissage. Produis un résumé structuré du cours "
            "fourni. Réponds uniquement par un objet JSON conforme au schéma. "
            f"Faits déterministes: {offline_value}\n"
            "Contraintes: n'invente aucune source, reste factuel."
        )

        return self.ask_model(
            action="summarize_course",
            purpose="learning_agent.summarize_course",
            prompt=prompt,
            output_model=CourseSummaryOutput,
            offline_value=offline_value,
            narrative_fields=("key_concepts", "qa", "flashcards"),
            ctx=ctx,
        )
