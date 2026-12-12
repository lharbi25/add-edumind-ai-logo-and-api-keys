"""Unified LLM client with provider switch and deterministic offline fallback."""
import asyncio
import time
from typing import Any, Optional

import httpx

from backend.config import settings
from backend.llm.cache import response_cache
from backend.llm.config import llm_config
from backend.llm.fallback import fallback_llm
from backend.llm.prompts import EDUMIND_SYSTEM_PROMPT


class LLMClient:
    """Call Ollama Local, Ollama Cloud, Z.ai, or the offline fallback.

    Every call is timed and optionally cached. Ollama Cloud and Z.ai use
    OpenAI-compatible chat-completions endpoints; the local provider uses
    Ollama's native `/api/chat` API and needs no API key. Offline mode is the
    default and needs no network.
    """

    def __init__(self, mode: Optional[str] = None):
        # An explicit mode wins; otherwise the client follows the configured
        # provider, so switching `LLM_MODE` takes effect without a rebuild.
        self._mode_override = (mode or "").lower() or None
        self.timeout = httpx.Timeout(30.0, connect=5.0)

    @property
    def mode(self) -> str:
        return self._mode_override or llm_config.mode

    def generate(
        self,
        prompt: str,
        schema_hint: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        use_cache: bool = True,
        system_prompt: Optional[str] = None,
        history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        if use_cache:
            cached = response_cache.get(prompt, self.mode, schema_hint)
            if cached is not None:
                cached["cached"] = True
                return cached

        if max_tokens is None:
            max_tokens = settings.llm_max_tokens
        temperature = self._resolve_temperature(temperature)

        start = time.perf_counter()
        try:
            if self.mode == "offline":
                result = fallback_llm.generate(prompt, schema_hint)
            elif self.mode == "local":
                result = self._call_ollama_local(
                    prompt=prompt,
                    schema_hint=schema_hint,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    system_prompt=system_prompt,
                    history=history,
                )
            elif self.mode == "zai":
                result = self._call_provider(
                    base_url=llm_config.zai_base_url,
                    api_key=llm_config.zai_api_key,
                    prompt=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    model=llm_config.zai_model,
                    system_prompt=system_prompt,
                    history=history,
                )
            elif self.mode == "ollama":
                result = self._call_provider(
                    base_url=llm_config.ollama_cloud_base_url,
                    api_key=llm_config.ollama_cloud_api_key,
                    prompt=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    model=llm_config.ollama_cloud_model,
                    system_prompt=system_prompt,
                    history=history,
                )
            else:
                result = fallback_llm.generate(prompt, schema_hint)
                result["mode_warning"] = f"Unknown mode '{self.mode}', using offline fallback."
        except Exception as exc:
            result = fallback_llm.generate(prompt, schema_hint)
            result["provider_error"] = str(exc)

        return self._finalize(
            result, start, prompt, schema_hint, use_cache=use_cache
        )

    async def generate_async(
        self,
        prompt: str,
        schema_hint: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        use_cache: bool = True,
        system_prompt: Optional[str] = None,
        history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        """Async variant used from request handlers.

        The local provider uses `httpx.AsyncClient`. Other modes keep the
        synchronous implementation and run it in a worker thread so an async
        endpoint never blocks the event loop.
        """
        if self.mode != "local":
            return await asyncio.to_thread(
                self.generate,
                prompt=prompt,
                schema_hint=schema_hint,
                temperature=temperature,
                max_tokens=max_tokens,
                use_cache=use_cache,
                system_prompt=system_prompt,
                history=history,
            )

        if use_cache:
            cached = response_cache.get(prompt, self.mode, schema_hint)
            if cached is not None:
                cached["cached"] = True
                return cached

        if max_tokens is None:
            max_tokens = settings.llm_max_tokens
        temperature = self._resolve_temperature(temperature)

        start = time.perf_counter()
        try:
            result = await self._call_ollama_local_async(
                prompt=prompt,
                schema_hint=schema_hint,
                temperature=temperature,
                max_tokens=max_tokens,
                system_prompt=system_prompt,
                history=history,
            )
        except Exception as exc:
            result = fallback_llm.generate(prompt, schema_hint)
            result["provider_error"] = str(exc)

        return self._finalize(
            result, start, prompt, schema_hint, use_cache=use_cache
        )

    def _resolve_temperature(self, temperature: Optional[float]) -> float:
        if temperature is not None:
            return temperature
        if self.mode == "local":
            return llm_config.local_temperature
        return 0.0

    def _finalize(
        self,
        result: dict[str, Any],
        start: float,
        prompt: str,
        schema_hint: Optional[str],
        *,
        use_cache: bool,
    ) -> dict[str, Any]:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        result["latency_ms"] = duration_ms
        result["provider"] = self.mode

        if use_cache:
            response_cache.set(prompt, self.mode, schema_hint, result)

        return result

    @staticmethod
    def _build_messages(
        prompt: str,
        system_prompt: Optional[str],
        history: Optional[list[dict[str, str]]],
    ) -> list[dict[str, str]]:
        messages = []
        system = EDUMIND_SYSTEM_PROMPT if system_prompt is None else system_prompt
        if system:
            messages.append({"role": "system", "content": system})
        for item in history or []:
            role = item.get("role")
            content = item.get("content")
            if role in {"system", "user", "assistant"} and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": prompt})
        return messages

    def _local_payload(
        self,
        prompt: str,
        schema_hint: Optional[str],
        temperature: float,
        max_tokens: int,
        system_prompt: Optional[str],
        history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        messages = self._build_messages(prompt, system_prompt, history)

        payload: dict[str, Any] = {
            "model": llm_config.local_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": llm_config.local_context_window,
                "num_predict": max_tokens,
            },
        }
        if schema_hint:
            payload["format"] = "json"
        return payload

    @staticmethod
    def _local_result(data: dict[str, Any], model_id: str) -> dict[str, Any]:
        message = data.get("message") or {}
        content = message.get("content") or ""
        if not content.strip():
            raise RuntimeError("Ollama local returned an empty answer")
        return {
            "content": content,
            "model": data.get("model") or model_id,
            "prompt_tokens": data.get("prompt_eval_count"),
            "completion_tokens": data.get("eval_count"),
            "raw_response": data,
        }

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            body = (exc.response.text or "")[:300]
            raise RuntimeError(
                f"Ollama local returned HTTP {exc.response.status_code}: {body}"
            ) from exc

    def _call_ollama_local(
        self,
        prompt: str,
        schema_hint: Optional[str],
        temperature: float,
        max_tokens: int,
        system_prompt: Optional[str],
        history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        model_id = llm_config.local_model
        payload = self._local_payload(
            prompt, schema_hint, temperature, max_tokens, system_prompt, history
        )
        timeout = httpx.Timeout(llm_config.local_timeout_seconds, connect=5.0)
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                f"{llm_config.local_base_url.rstrip('/')}/api/chat",
                json=payload,
            )
            self._raise_for_status(response)
            data = response.json()

        return self._local_result(data, model_id)

    async def _call_ollama_local_async(
        self,
        prompt: str,
        schema_hint: Optional[str],
        temperature: float,
        max_tokens: int,
        system_prompt: Optional[str],
        history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        model_id = llm_config.local_model
        payload = self._local_payload(
            prompt, schema_hint, temperature, max_tokens, system_prompt, history
        )
        timeout = httpx.Timeout(llm_config.local_timeout_seconds, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{llm_config.local_base_url.rstrip('/')}/api/chat",
                json=payload,
            )
            self._raise_for_status(response)
            data = response.json()

        return self._local_result(data, model_id)

    def _call_provider(
        self,
        base_url: str,
        api_key: str,
        prompt: str,
        temperature: float,
        max_tokens: int,
        model: Optional[str] = None,
        system_prompt: Optional[str] = None,
        history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        if not api_key:
            raise RuntimeError(f"API key missing for provider {self.mode}")

        model_id = model or llm_config.model_for(self.mode)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model_id,
            "messages": self._build_messages(prompt, system_prompt, history),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        message = data.get("choices", [{}])[0].get("message", {}) or {}
        content = message.get("content") or ""
        usage = data.get("usage") or {}
        return {
            "content": content,
            "model": data.get("model") or model_id,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "raw_response": data,
            "provider": self.mode,
        }


# Module-level convenience instance
llm_client = LLMClient()
