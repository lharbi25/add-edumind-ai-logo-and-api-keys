# MCP_SETUP.md

## Installed MCP servers

All MCP servers are configured in `.zcode/config.json` (workspace scope) and scoped to the EduMind AI repository.

| Name | Package | Transport | Command | Status |
|------|---------|-----------|---------|--------|
| `edumind-filesystem` | `@modelcontextprotocol/server-filesystem` 2.4.2 | stdio | `cmd /c npx -y @modelcontextprotocol/server-filesystem <repo>` | Connected — 16 tools |
| `edumind-git` | `mcp-server-git` (PyPI, via `uvx`) | stdio | `uvx mcp-server-git --repository <repo>` | Connected — 14 tools |
| `edumind-playwright` | `@playwright/mcp` 0.0.86 | stdio | `cmd /c npx -y @playwright/mcp@latest --headless` | Connected — 25 tools |
| `edumind-context7` | `@upstash/context7-mcp` 4.9.8 | stdio | `cmd /c npx -y @upstash/context7-mcp@latest` | Connected — 2 tools |
| `edumind-sequential-thinking` | `@modelcontextprotocol/server-sequential-thinking` 2.2.1 | stdio | `cmd /c npx -y @modelcontextprotocol/server-sequential-thinking` | Connected — 1 tool |

## Configuration snippet

```json
{
  "mcp": {
    "servers": {
      "edumind-filesystem": {
        "type": "stdio",
        "command": "cmd",
        "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-filesystem", "C:/Users/adamh/.zcode/workspace/draft-92172913-a8ff-4fcc-bc32-af20c8b10efa"],
        "enabled": true,
        "timeoutMs": 60000
      },
      "edumind-git": {
        "type": "stdio",
        "command": "uvx",
        "args": ["mcp-server-git", "--repository", "C:/Users/adamh/.zcode/workspace/draft-92172913-a8ff-4fcc-bc32-af20c8b10efa"],
        "enabled": true,
        "timeoutMs": 60000
      },
      "edumind-playwright": {
        "type": "stdio",
        "command": "cmd",
        "args": ["/c", "npx", "-y", "@playwright/mcp@latest", "--headless"],
        "enabled": true,
        "timeoutMs": 120000
      },
      "edumind-context7": {
        "type": "stdio",
        "command": "cmd",
        "args": ["/c", "npx", "-y", "@upstash/context7-mcp@latest"],
        "enabled": true,
        "timeoutMs": 120000
      },
      "edumind-sequential-thinking": {
        "type": "stdio",
        "command": "cmd",
        "args": ["/c", "npx", "-y", "@modelcontextprotocol/server-sequential-thinking"],
        "enabled": true,
        "timeoutMs": 60000
      }
    }
  }
}
```

## Tool tests performed

- **Filesystem**: `read_text_file` on `README.md` returned the file contents.
- **Git**: `git_status` returned the current working tree status.
- **Playwright**: `browser_navigate` to `http://127.0.0.1:4200` loaded the EduMind AI welcome page and `browser_snapshot` returned the accessibility tree.
- **Context7**: `resolve-library-id` for "Angular" returned Context7-compatible library IDs.
- **Sequential Thinking**: `sequentialthinking` accepted the first thought and returned structured state.

## Reproduction on another computer

1. Install Node.js, npm, Python 3.11, uv, and Docker Desktop.
2. Copy `.zcode/config.json` into your repository.
3. Adjust the absolute repository path in `edumind-filesystem` and `edumind-git` to your local copy.
4. Restart the ZCode session and open **Settings → MCP** to verify all servers are connected.

## Troubleshooting

- **Server not listed**: validate JSON syntax; ensure the `.zcode` file uses `mcp.servers` (not `mcpServers`).
- **`spawn npx ENOENT`**: on Windows use `cmd` + `/c` wrapper, not `npx` directly.
- **Playwright times out**: install Chromium with `npx playwright install chromium`.
- **Context7 needs an API key?** The tested package did not require one for `resolve-library-id`; if a key is later required, add it to the server `env`.
