"""Simple in-memory response cache for LLM calls."""
import hashlib
import json
from typing import Any, Optional


class ResponseCache:
    """Deterministic cache keyed by prompt + mode fingerprint."""

    def __init__(self):
        self._store: dict[str, Any] = {}

    @staticmethod
    def _fingerprint(prompt: str, mode: str, schema_hint: Optional[str]) -> str:
        key = f"{mode}|{schema_hint or ''}|{prompt}"
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    def get(self, prompt: str, mode: str, schema_hint: Optional[str]) -> Optional[Any]:
        return self._store.get(self._fingerprint(prompt, mode, schema_hint))

    def set(self, prompt: str, mode: str, schema_hint: Optional[str], value: Any):
        self._store[self._fingerprint(prompt, mode, schema_hint)] = value

    def clear(self):
        self._store.clear()


response_cache = ResponseCache()
