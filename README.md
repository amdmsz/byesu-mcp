# byesu-mcp

A lightweight, zero-dependency, read-only **Model Context Protocol (MCP)** server for [byesu.com](https://byesu.com) and [docs.byesu.com](https://docs.byesu.com).

Uses only Python 3's standard library (`json`, `urllib.request`) — no `pip install`, no API key required.

## Tools Exposed

| Tool | Description | Source |
|---|---|---|
| `get_llm_benchmarks` | Live weekly production TTFT p50/p95, uptime, and output tok/s (CC BY 4.0) | `https://byesu.com/benchmarks/latest.json` |
| `lookup_api_error` | Searches 31 code-level troubleshooting guides (Claude, OpenAI, Gemini, Claude Code, Codex) via `Accept: text/markdown` | `https://docs.byesu.com/{lang}/errors/...` |
| `get_client_setup` | Setup guides for Cursor, Cline, Aider, Continue, Kilo Code, Chatbox, Immersive Translate, Claude Code, Codex CLI, OpenCode, Cherry Studio, CC Switch, LiteLLM | `https://docs.byesu.com/{lang}/clients/...` |
| `get_gateway_overview` | Gateway endpoints (`/v1` & `/v1/messages`), model list, and token groups | `https://byesu.com/llms.txt` |

## Quick Setup (Claude Code / Cursor / Cline / Claude Desktop)

Add to your MCP configuration (`~/.claude.json`, Cursor MCP settings, or `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "byesu-docs": {
      "command": "python3",
      "args": ["/path/to/byesu-mcp/byesu_mcp.py"]
    }
  }
}
```

## Run Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT — data from `byesu.com/benchmarks` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
