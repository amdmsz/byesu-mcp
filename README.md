# byesu-mcp

[![byesu-mcp MCP server](https://glama.ai/mcp/servers/amdmsz/byesu-mcp/badges/score.svg)](https://glama.ai/mcp/servers/amdmsz/byesu-mcp)

A lightweight, zero-dependency, read-only **Model Context Protocol (MCP)** server for [byesu.com](https://byesu.com) and [docs.byesu.com](https://docs.byesu.com).

Uses only Python 3's standard library (`json`, `urllib.request`) — zero external dependencies, no API key required.

## Tools Exposed

| Tool | Description | Source |
|---|---|---|
| `get_llm_benchmarks` | Live weekly production TTFT p50/p95, uptime, and output tok/s (CC BY 4.0) | `https://byesu.com/benchmarks/latest.json` |
| `audit_model_deprecations` | Scans `.env`, LiteLLM YAML, or code snippets for 2026–2027 hard 404 shutdowns & silent reroutes (CC BY 4.0) | `https://docs.byesu.com/data/deprecations-2026.json` |
| `validate_strict_json_schema` | Validates & auto-patches JSON Schemas for OpenAI `strict: true` and Claude `input_schema` (`400 invalid_json_schema`) | `https://docs.byesu.com/en/tools/json-schema-validator` |
| `analyze_cache_trace` | Parses Claude `/v1/messages`, OpenAI, DeepSeek & Claude Code `usage` logs (JSON/JSONL/text) to diagnose `5m` TTL thrashing, stripped `cache_control`, prefix mutations & `0.1x` cache savings | `https://docs.byesu.com/en/tools/prompt-cache-analyzer` |
| `generate_verification_suite` | Generates a 5-probe Python or `curl` script to verify thinking `signature`, strict JSON schema, prompt cache hits & SSE TTFT cadence | `https://docs.byesu.com/en/tools/api-verifier` |
| `lookup_api_error` | Searches 34 code-level troubleshooting guides (Claude, OpenAI, Gemini, Cursor, Claude Code, Codex) via `Accept: text/markdown` | `https://docs.byesu.com/en/errors` |
| `compare_models` | Side-by-side flagship, client & gateway comparisons (`opus 5.5 vs gpt 6.2`, `gpt 6.2 vs deepseek v4`, `cursor vs claude code vs cline`, `openrouter`, `image pricing`) | `https://docs.byesu.com/en/compare/claude-opus-5-5-vs-gpt-6-2` |
| `get_client_setup` | Setup guides for 46 coding IDEs, agents, workflows & SDKs (Cursor, Windsurf, Zed, Trae, Cline, OpenHands, Goose, Neovim, Aider, Dify, n8n, LobeChat, Open WebUI, Vercel AI SDK, LangGraph, LangChain, CrewAI, AutoGen, LlamaIndex, PydanticAI, Claude Code, Codex CLI) | `https://docs.byesu.com/en/clients` |
| `get_gateway_overview` | Gateway endpoints (`/v1` & `/v1/messages`), model list, and token groups | `https://byesu.com/llms.txt` |

## One-Line Zero-Clone Setup (`uvx`)

### Claude Code CLI
```bash
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp byesu-mcp
```

### Cursor / Cline / Windsurf / Claude Desktop (`mcpServers`)
```json
{
  "mcpServers": {
    "byesu-docs": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/amdmsz/byesu-mcp", "byesu-mcp"]
    }
  }
}
```

### Local Clone Fallback (No `uv` Needed — Pure Python 3)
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

## Glama MCP Directory & Online Inspector

Listed on the [Glama MCP Server Directory (`amdmsz/byesu-mcp`)](https://glama.ai/mcp/servers/amdmsz/byesu-mcp), where you can:
- Browse all 9 exposed read-only tools and check the server's quality & security score
- Test `byesu-mcp` online before installing using the [Glama MCP Inspector](https://glama.ai/mcp/inspector)

## Run Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT — data from `byesu.com/benchmarks` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
