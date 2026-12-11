# byesu-mcp (`v0.3.0`)

[![byesu-mcp MCP server](https://glama.ai/mcp/servers/amdmsz/byesu-mcp/badges/score.svg)](https://glama.ai/mcp/servers/amdmsz/byesu-mcp)

A lightweight, zero-dependency, read-only **Model Context Protocol (MCP)** server (`io.github.amdmsz/byesu-mcp`) for [byesu.com](https://byesu.com) and [docs.byesu.com](https://docs.byesu.com).

Uses only Python 3's standard library (`json`, `urllib.request`) — zero external runtime dependencies, no API key required, with embedded CC BY 4.0 fallback snapshots for offline resilience.

## 11 Read-Only Tools Exposed

| Tool | Description | Source / Reference |
|---|---|---|
| `get_llm_benchmarks` | Live weekly production TTFT p50/p95, uptime, and output tok/s (CC BY 4.0) | `https://byesu.com/benchmarks/latest.json` |
| `audit_model_deprecations` | Scans `.env`, LiteLLM YAML, or code snippets for 2026–2027 hard 404 shutdowns & silent reroutes (CC BY 4.0) | `https://docs.byesu.com/data/deprecations-2026.json` |
| `scan_codebase_deprecations` | **New in `v0.3.0`**: Multi-file line-numbered codebase auditor (`files` or `snippet` + `strict`) with strict token-boundary matching (`gpt-5` never false-matches `gpt-5.6-sol` or `gpt-image-2.5`), parameter-trap detection (`max_tokens` on GPT-6/reasoning, `speed: "fast"` on `claude-opus-4-8`), unified replacement diffs, and 1-line CI command | `https://docs.byesu.com/setup/check-deprecations.py` |
| `generate_upstream_peering_config` | **New in `v0.3.0`**: Generates ready-to-paste B2B upstream channel definitions for `New-API`, `One-API`, and `LiteLLM` across `global` (`byesu.com`), `cn` (`byesu.si`), and `ru` (`ru.byesu.com`) — splitting native Anthropic (`Type 14` `/v1/messages`), OpenAI (`Type 1` `/v1`), and isolated `media` / `Glm` / `Kimi` token groups with `curl` smoke tests | `https://docs.byesu.com/en/wholesale` |
| `validate_strict_json_schema` | Validates & auto-patches JSON Schemas for OpenAI `strict: true` and Claude `input_schema` (`400 invalid_json_schema`) | `https://docs.byesu.com/en/tools/json-schema-validator` |
| `analyze_cache_trace` | Parses Claude `/v1/messages`, OpenAI, DeepSeek & Claude Code `usage` logs (JSON/JSONL/text) to diagnose `5m` TTL thrashing, stripped `cache_control`, prefix mutations & `0.1x` cache savings | `https://docs.byesu.com/en/tools/prompt-cache-analyzer` |
| `generate_verification_suite` | Generates a 5-probe Python or `curl` script to verify thinking `signature`, strict JSON schema, prompt cache hits & SSE TTFT cadence | `https://docs.byesu.com/en/tools/api-verifier` |
| `lookup_api_error` | Searches 34 code-level troubleshooting guides (Claude, OpenAI, Gemini, Cursor, Claude Code, Codex) via `Accept: text/markdown` | `https://docs.byesu.com/en/errors` |
| `compare_models` | Side-by-side flagship, client & gateway comparisons (`opus 5.5 vs gpt 6.2`, `gpt 6.2 vs deepseek v4`, `cursor vs claude code vs cline`, `openrouter`, `image pricing`) | `https://docs.byesu.com/en/compare/claude-opus-5-5-vs-gpt-6-2` |
| `get_client_setup` | Setup guides for 46 coding IDEs, agents, workflows & SDKs (Cursor, Windsurf, Zed, Trae, Cline, OpenHands, Goose, Neovim, Aider, Dify, n8n, LobeChat, Open WebUI, Vercel AI SDK, LangGraph, LangChain, CrewAI, AutoGen, LlamaIndex, PydanticAI, Claude Code, Codex CLI) | `https://docs.byesu.com/en/clients` |
| `get_gateway_overview` | Gateway endpoints (`/v1` & `/v1/messages`), model list, and token groups | `https://byesu.com/llms.txt` |

## MCP Resources & Prompts (`v0.3.0`)

### Resources (`resources/list` & `resources/read`)
- `byesu://gateway/endpoints` (`application/json`) — Global (`https://byesu.com`), CN (`https://byesu.si`), and RU (`https://ru.byesu.com`) OpenAI & Anthropic base URLs, `auto` / `media` / `Glm` / `Kimi` token groups, and diagnostic CLI one-liners.
- `byesu://deprecations/2026` (`application/json`) — Verified 15-entry 2026–2027 multi-vendor model shutdown and silent-reroute schedule (CC BY 4.0).
- `byesu://benchmarks/latest` (`application/json`) — Live/cached weekly 46-model production `TTFT p50/p95`, success rate, and `tok/s` snapshot (CC BY 4.0).

### Prompts (`prompts/list` & `prompts/get`)
- `audit-repo-deprecations` — Guides an AI agent through scanning `.env` and config files with `scan_codebase_deprecations`.
- `diagnose-gateway-error` — Accepts `status_code` and `error_message` to drive root-cause lookup and schema/group fixes.
- `configure-b2b-upstream` — Accepts `platform` (`new-api`, `one-api`, `litellm`, or `all`) and `region` to produce copy-ready B2B upstream channel definitions.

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
- Browse all 11 exposed read-only tools, 3 resources, and 3 prompts and check the server's quality & security score
- Test `byesu-mcp` online before installing using the [Glama MCP Inspector](https://glama.ai/mcp/inspector)

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — data from `byesu.com/benchmarks` and `deprecations-2026.json` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
