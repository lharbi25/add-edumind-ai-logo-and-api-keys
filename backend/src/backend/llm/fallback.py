"""Deterministic offline fallback for LLM calls.

This module returns plausible, deterministic outputs when no live AI provider is
available. It is the default for the EduMind AI demo and removes any dependency
on external API keys during the 8-minute presentation.
"""
import json
import re
from typing import Any, Optional


class FallbackLLM:
    """Returns deterministic responses based on prompt intent."""

    def generate(self, prompt: str, schema_hint: Optional[str] = None) -> dict[str, Any]:
        prompt_lower = prompt.lower()

        if any(k in prompt_lower for k in ("plan", "orchestr", "étape", "step", "organise")):
            return self._orchestrator_plan(prompt, schema_hint)
        if any(k in prompt_lower for k in ("salle", "room", "réserver", "book")):
            return self._room_selection(prompt, schema_hint)
        if any(k in prompt_lower for k in ("placer", "alloc", "siège", "seat", "étudiant")):
            return self._allocation(prompt, schema_hint)
        if any(k in prompt_lower for k in ("résum", "summar", "cours", "course")):
            return self._course_summary(prompt, schema_hint)
        if any(k in prompt_lower for k in ("exam", "qcm", "question", "mock")):
            return self._mock_exam(prompt, schema_hint)
        if any(k in prompt_lower for k in ("corriger", "grader", "notation", "score")):
            return self._grade(prompt, schema_hint)

        return self._generic(prompt, schema_hint)

    @staticmethod
    def _extract_count(text: str) -> int:
        match = re.search(r"(\d+)", text)
        return int(match.group(1)) if match else 10

    def _room_selection(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        return {
            "selected_room_ids": [],
            "reason": "Fallback room selection: needs human confirmation before booking.",
            "fallback": True,
        }

    def _allocation(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        return {
            "allocations": [],
            "reason": "Fallback allocation: deterministic seat assignment requires exam context.",
            "fallback": True,
        }

    def _course_summary(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        return {
            "key_concepts": [
                "Concept A (fallback)",
                "Concept B (fallback)",
                "Concept C (fallback)",
            ],
            "qa": [
                {"question": "What is Concept A?", "answer": "A placeholder concept from offline fallback."},
                {"question": "Why use fallback?", "answer": "To keep the demo reproducible without external API keys."},
            ],
            "flashcards": [
                {"front": "Concept A", "back": "Placeholder definition"},
                {"front": "Offline mode", "back": "Deterministic response used when no provider is available"},
            ],
            "sources": ["seeded course document (offline fallback)"],
            "fallback": True,
        }

    def _mock_exam(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        count = self._extract_count(prompt)
        count = max(1, min(count, 20))
        questions = []
        for i in range(count):
            questions.append(
                {
                    "id": f"q{i+1}",
                    "type": "mcq" if i % 2 == 0 else "open",
                    "text": f"Question {i+1} (offline fallback)",
                    "options": ["A", "B", "C", "D"] if i % 2 == 0 else None,
                    "correct": 0 if i % 2 == 0 else None,
                    "weight": 1,
                }
            )
        return {
            "title": "Mock exam (offline fallback)",
            "blueprint": {"mcq": (count + 1) // 2, "open": count // 2, "total": count},
            "questions": questions,
            "fallback": True,
        }

    def _grade(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        return {
            "score": 7,
            "max_score": 10,
            "per_question_feedback": [
                {"question_id": "q1", "correct": True, "feedback": "Correct (fallback)."},
                {"question_id": "q2", "correct": False, "feedback": "Incorrect (fallback)."},
            ],
            "weaknesses": ["fallback topic 1", "fallback topic 2"],
            "recommendation": "Review the course chapters flagged as weak (offline fallback).",
            "fallback": True,
        }

    def _orchestrator_plan(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        return {
            "intent": "exam_planning",
            "steps": [
                {
                    "agent": "rooms",
                    "action": "select_rooms",
                    "description": "Select available rooms for the requested exam slot.",
                    "estimated_duration_seconds": 1,
                    "requires_approval": True,
                },
                {
                    "agent": "rooms",
                    "action": "book_rooms",
                    "description": "Reserve the selected rooms, rejecting on conflict.",
                    "estimated_duration_seconds": 1,
                    "requires_approval": True,
                },
                {
                    "agent": "allocation",
                    "action": "propose_allocation",
                    "description": "Assign each registered student to a unique seat.",
                    "estimated_duration_seconds": 2,
                    "requires_approval": True,
                },
                {
                    "agent": "proctoring",
                    "action": "verify_coverage",
                    "description": "Verify camera coverage for the selected rooms.",
                    "estimated_duration_seconds": 1,
                    "requires_approval": False,
                },
            ],
            "attention_points": [
                "Booking conflicts will result in a motivated refusal and a new proposal.",
                "No DB write happens before human approval.",
            ],
            "requires_human_approval": True,
            "fallback": True,
        }

    def _generic(self, prompt: str, schema_hint: Optional[str]) -> dict[str, Any]:
        return {
            "response": "This is a deterministic offline fallback response.",
            "prompt_snippet": prompt[:80],
            "fallback": True,
        }


fallback_llm = FallbackLLM()
