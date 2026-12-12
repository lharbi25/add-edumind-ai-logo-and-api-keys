# ENVIRONMENT_REPORT.md

## Machine

- **OS**: Windows 11 (win32 10.0.26300 x64)
- **Shell**: Git Bash
- **Primary workspace**: `C:\Users\adamh\.zcode\workspace\draft-92172913-a8ff-4fcc-bc32-af20c8b10efa`

## Installed software

| Tool | Version | Status |
|------|---------|--------|
| Git | 2.53.0.windows.1 | OK |
| Node.js | 24.13.1 | OK (Angular 18 reports unsupported but builds) |
| npm | 11.21.1 | OK |
| Python | 3.11.15 | OK |
| uv | 0.12.15 | OK |
| Angular CLI | 18.2.21 | OK |
| FastAPI | 0.166.0 | OK |
| PostgreSQL | 15-alpine (Docker) | OK |
| Docker Desktop | 29.8.0 | OK (started manually) |
| Playwright | 1.65.2 / @playwright/mcp 0.0.86 | OK (Chromium installed) |
| Pandoc | 3.13 | OK |

## Test results

| Test | Result |
|------|--------|
| Backend `/api/v1/health` | OK |
| Backend `/api/v1/info` | OK |
| Backend `uv run pytest` | 2 passed |
| Frontend `ng build` | OK |
| Frontend `ng serve` on `http://127.0.0.1:4200` | OK |
| PostgreSQL container accepts connections | OK |
| Filesystem MCP tool call | OK |
| Git MCP tool call | OK |
| Playwright MCP opens Angular app | OK |
| Context7 MCP resolves Angular library | OK |
| Sequential Thinking MCP tool call | OK |
| Z.ai live request | **Pending API key** |
| Ollama Cloud live request | **Pending API key and model ID** |

## Compatibility notes

- Node.js 24 is not in Angular 18's officially supported range. The build succeeds, but team members should prefer Node 18/20 if possible to avoid warnings.
- npm reports 68 vulnerabilities in the generated Angular dependencies; these are inherited from the Angular 18 ecosystem. Address with `npm audit fix` before the final demo if time permits.
- Docker Desktop must be running before `docker compose up -d` in the `database/` folder.

## What is still required

1. Real Z.ai API key and subscription endpoint confirmation.
2. Real Ollama Cloud API key and exact model ID.
3. Push the baseline to the shared remote.
4. Implement feature-level tests and the demo replay script.
