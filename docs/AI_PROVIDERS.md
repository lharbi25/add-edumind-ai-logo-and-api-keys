# AI_PROVIDERS.md

## Providers

EduMind AI talks to its language models through a single adapter, `LLMClient`
(`backend/src/backend/llm/client.py`), which supports four modes selected by
the `LLM_MODE` environment variable:

| `LLM_MODE` | Provider | Endpoint | API key |
|-------------|----------|----------|---------|
| `offline` (**default**) | Deterministic substitute | none | none required |
| `local` | Ollama running on this machine | `http://localhost:11434/api/chat` | none required |
| `ollama` | Ollama Cloud | `https://ollama.com/v1` | `OLLAMA_CLOUD_API_KEY` |
| `zai` | Z.ai | `https://api.z.ai/api/paas/v4` | `ZAI_API_KEY` |

`offline` is the default on purpose: the test suite and the eight-minute
demonstration must be reproducible and must never depend on a hosted service.

---

## Ollama Local (offline AI, no API key)

This mode runs a real model on the same machine, with no cloud account and no
API key. It is the recommended mode when the network is unavailable but the
presentation should still use a live model.

### Windows 11 setup

1. Install Ollama from <https://ollama.com/download/windows>.
2. Download the model (once):

   ```powershell
   ollama pull qwen3.5:4b
   ```

3. Start the server (the Windows installer usually starts it automatically):

   ```powershell
   ollama serve
   ```

   `http://localhost:11434` must answer. A quick check is:

   ```powershell
   Invoke-RestMethod http://localhost:11434/api/tags
   ```

4. Configure `backend/.env`:

   ```dotenv
   LLM_MODE=local
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=qwen3.5:4b
   OLLAMA_TIMEOUT_SECONDS=120
   OLLAMA_TEMPERATURE=0.3
   OLLAMA_CONTEXT_WINDOW=4096
   ```

5. Restart the backend. The plan viewer and `/api/v1/info` show `local` as the
   active mode.

### Protocol

The adapter uses Ollama's native API, not the OpenAI-compatible one:

```http
POST http://localhost:11434/api/chat
Content-Type: application/json

{
  "model": "qwen3.5:4b",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": false,
  "format": "json",
  "options": {"temperature": 0.3, "num_ctx": 4096, "num_predict": 4096}
}
```

The shared educational system prompt lives in
`backend/src/backend/llm/prompts.py` (French, English, or Arabic; clear
explanations, examples, step-by-step code, uncertainty; strict JSON when a
schema is requested). It can be overridden per call with `system_prompt=`.

The async path (`LLMClient.generate_async`) uses `httpx.AsyncClient`, so async
request handlers do not block the event loop. Both paths accept an optional
`history=[{"role": "user"|"assistant", "content": "..."}]` list, inserted
between the system prompt and the current user message, so grounded tutor
conversations can keep their context. Responses expose the same `content`,
`model`, token counters and `raw_response` fields as the other providers;
Ollama's `prompt_eval_count` / `eval_count` become `prompt_tokens` /
`completion_tokens`.

If the server is stopped, the model is missing, the request times out, or the
answer is empty, the call reports `provider_error` and falls back to the
deterministic substitute. The trace/audit row records the failure instead of
pretending the model succeeded.

### Switching modes

Change one line in `backend/.env` and restart the backend:

```dotenv
LLM_MODE=offline   # deterministic, no network, no model
LLM_MODE=local     # local Ollama, no API key
LLM_MODE=ollama    # hosted Ollama Cloud
LLM_MODE=zai       # hosted Z.ai
```

### Tests

The local provider tests are fully mocked and need no running Ollama:

```powershell
cd backend
& .venv\Scripts\python.exe -m pytest tests/test_ollama_local.py -q
```

---

## Ollama Cloud (online mode)

### Configuration

Everything is read from `backend/.env` (never committed, already listed in
`.gitignore`):

```dotenv
LLM_MODE=ollama
OLLAMA_CLOUD_API_KEY=<your key>
OLLAMA_CLOUD_BASE_URL=https://ollama.com/v1
OLLAMA_CLOUD_MODEL=glm-5.3-flash
```

The base URL is the official OpenAI-compatible endpoint. The client calls
`POST {OLLAMA_CLOUD_BASE_URL}/chat/completions` with a Bearer token; it needs
no SDK, only `httpx` (already a dependency).

### Model identifier

`OLLAMA_CLOUD_MODEL` must be an identifier that exists in the account. The
available models are listed by the provider itself:

```bash
cd backend
uv run python scripts/check_ollama_cloud.py
```

The check prints the number of models, whether the configured one is among
them, and the latency and token usage of one real completion. **It never
prints the API key.**

The models available to the EduMind AI account at the time of writing are:

```
glm-5.3, glm-5.3-flash, glm-5.2, glm-5.4,
kimi-k2.6, kimi-k2.7-code, kimi-k3, kimi-k3.1-pro,
mistral-large-4, gemma4:31b, gpt-oss:20b, gpt-oss:120b,
minimax-m3, minimax-m3.1-flash, nemotron-3-super, nemotron-3-ultra,
deepseek-v4-pro:0813, deepseek-v4.1-flash, deepseek-v4.1-flash:1017,
mimo-v2.6-pro, mimo-v2.6-flash, muse-spark-open, ergo, beam, hy4,
inkling-2-small, clef:27b
```

**Default: `glm-5.3-flash`.** It answers in about one second, returns strict
JSON, and belongs to the same model family as the Z.ai configuration used by
the project. `glm-5.3` is the higher-quality alternative when the latency is
not a concern.

### Switching between offline and Ollama Cloud

The mode is read from the environment at runtime, so switching is a one-line
change in `backend/.env` followed by a backend restart:

```dotenv
LLM_MODE=offline   # deterministic, no network, no key — the demo default
LLM_MODE=ollama    # hosted provider
```

The plan viewer displays the active mode next to the plan status, so the
evaluator always sees which provider produced the plan.

### What the model is allowed to do

The online mode does **not** let the model drive the application:

- The deterministic keyword router decides which agents run; the model only
  classifies and justifies.
- The factual part of every agent output (selected rooms, assignment counts,
  camera coverage) comes from the allowlisted tools. The model may only fill
  the declared narrative fields (`rationale`, `notes`).
- Every model answer is validated against the Pydantic schema of the action.
  An invalid answer fails the step with `LLM_OUTPUT_INVALID` and produces no
  side effect.
- A proposal that contradicts the real state of the database fails with
  `PLAN_INCONSISTENT`.
- If the provider is unreachable, the step falls back to the deterministic
  substitute and the trace says so; the application never stops.

### Cost and latency

Every call is measured and written to `audit_log` with the action `LLM_CALL`:
provider, model, latency in milliseconds, token counters (from the provider
when available) and the estimated cost. The per-provider price is configurable
with `ZAI_PRICE_PER_MTOK_USD` and `OLLAMA_PRICE_PER_MTOK_USD`.

---

## Z.ai

### Configuration

```dotenv
ZAI_API_KEY=<your key>
ZAI_BASE_URL=https://api.z.ai/api/paas/v4
ZAI_MODEL=GLM-5.3
```

Same OpenAI-compatible protocol, same adapter.

---

## Connectivity test

### Standalone script

```bash
cd backend
uv run python scripts/check_ollama_cloud.py
```

Output (the key is never printed):

```
endpoint        : https://ollama.com/v1
configured model: glm-5.3-flash
api key         : present (57 characters, last 4 hidden)
LLM_MODE        : offline

models available: 27
  -> 'glm-5.3-flash' is available

chat completion:
  model              : glm-5.3-flash
  latency            : 1000.14 ms
  prompt tokens      : 32
  completion tokens  : 51
  strict JSON answer : True

RESULT: OK — Ollama Cloud is reachable and returns valid JSON.
```

Exit code `0` means the provider is usable, `1` means it is not.

### Automated test

The live tests are **opt-in**, so `uv run pytest` stays offline and
deterministic:

```bash
cd backend
EDUMIND_RUN_LIVE_PROVIDER_TESTS=1 uv run pytest tests/test_ollama_cloud.py -v
```

They check that the configured model exists in the account, that a completion
returns strict JSON, that the shared `LLMClient` targets the configured model
and endpoint, and that the API key never appears in a public configuration
object or in the provider answer.

---

## Security rules

- Never commit API keys to Git. `backend/.env` is ignored by `.gitignore`.
- Never print keys in logs, screenshots, audit rows or shared configuration.
  The `LLM_CALL` audit rows contain the provider, the model, the latency and
  the token counters — never the credential.
- Keep the key in `.env` only, and use the `security-secrets` Skill before
  every commit.
- `LLM_MODE=offline` is the default so that no secret is needed for the tests
  and for the demonstration.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `connection refused` in `provider_error` (`LLM_MODE=local`) | Ollama is not running | run `ollama serve` and check `http://localhost:11434/api/tags` |
| `HTTP 404: model not found` (`LLM_MODE=local`) | model not downloaded | run `ollama pull qwen3.5:4b` |
| timeout (`LLM_MODE=local`) | first load or large context is slow | raise `OLLAMA_TIMEOUT_SECONDS`, or use a smaller model |
| `RESULT: FAILED — OLLAMA_CLOUD_API_KEY is not set` | the key is missing from `backend/.env` | add `OLLAMA_CLOUD_API_KEY=...` to `backend/.env` |
| `RESULT: WARNING: '<model>' is NOT in the account's model list` | wrong model identifier | pick one of the identifiers printed by the script |
| `LLM_OUTPUT_INVALID` on a step | the answer did not match the schema | check the step output in the plan viewer; the deterministic facts are unaffected |
| `LLM_UNAVAILABLE` in the trace | the provider was unreachable | the step fell back to the deterministic substitute; check the network and the key |
| The plan looks like the offline one | `LLM_MODE` is still `offline` | set `LLM_MODE=ollama` in `backend/.env` and restart the backend |
