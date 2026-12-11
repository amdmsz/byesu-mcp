# byesu-mcp (`v0.6.0`)

[![byesu-mcp MCP server](https://glama.ai/mcp/servers/amdmsz/byesu-mcp/badges/score.svg)](https://glama.ai/mcp/servers/amdmsz/byesu-mcp)

A lightweight, zero-dependency **Triple-Threat** developer package (`io.github.amdmsz/byesu-mcp`) for [byesu.com](https://byesu.com) and [docs.byesu.com](https://docs.byesu.com):

1. **15-Tool Read-Only MCP Server** (`JSON-RPC 2.0` over `stdio`, 3 MCP Resources, 3 MCP Prompts)
2. **Zero-Dependency Composite GitHub Action** (`uses: amdmsz/byesu-mcp@v0.6.0` + `--ci-scan` CLI gate)
3. **Installable Universal Coding Agent Skill** (`npx skills add amdmsz/byesu-mcp` for Claude Code, Cursor, Codex, Cline, and Antigravity)

Uses only Python 3.9+'s standard library (`json`, `urllib.request`, `argparse`) — zero external runtime dependencies, no API key required, full PEP 621 `pyproject.toml` console entrypoint (`byesu-mcp`), and embedded CC BY 4.0 fallback snapshots for offline resilience.

## 15 Read-Only Tools Exposed

| Tool | Description | Source / Reference |
|---|---|---|
| `simulate_batch_vs_cache_roi` | **New in `v0.6.0`**: Pure-multiplier ROI & SLA simulator comparing **Async 24h Batch (`0.50x` flat)** vs **Real-Time Sync `0.1x` Prompt Caching** (`anthropic_5m` `1.25x` write, `anthropic_1h` `2.0x` write, `openai_30m` `1.25x` write + `5x` output weight) — returning exact effective input & blended multipliers, shared-prefix break-even thresholds, `<2s` TTFT vs `24h` queue SLA comparison, honest "when Batch wins vs when `0.1x` Cache wins" verdict, and native `/v1/messages` `cache_control` snippets | `https://docs.byesu.com/en/tools/prompt-cache-analyzer` |
| `diagnose_agent_env` | Masks `sk-***` secrets and diagnoses `.env`, shell exports, Claude Code `settings.json`, Codex `config.toml`, Cursor/Cline JSON, and `curl` payloads for `ANTHROPIC_BASE_URL` trailing `/v1` (`/v1/v1/messages` 404), `OPENAI_BASE_URL` missing `/v1`, dual `ANTHROPIC_API_KEY` + `ANTHROPIC_AUTH_TOKEN` conflicts, `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` hijacks without `byesu.com` in `NO_PROXY`, pure image models used as chat models, retired/invalid model IDs (`gpt-5`, `o3`, `o3-pro`, `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-3-flash`, `claude-sonnet-4-5`), and `/v1/messages` missing `max_tokens` or deprecated `temperature`/`top_p` — returning region-aware (`global` / `cn` / `ru`) `clean_configs` | `https://docs.byesu.com/setup/doctor-env.py` |
| `get_llm_benchmarks` | Live weekly production TTFT p50/p95, uptime, and output tok/s (CC BY 4.0) | `https://byesu.com/benchmarks/latest.json` |
| `audit_model_deprecations` | Scans `.env`, LiteLLM YAML, or code snippets for 2026–2027 hard 404 shutdowns & silent reroutes (CC BY 4.0) | `https://docs.byesu.com/data/deprecations-2026.json` |
| `scan_codebase_deprecations` | Multi-file line-numbered codebase auditor (`files` or `snippet` + `strict`) with strict token-boundary matching (`gpt-5` never false-matches `gpt-5.6-sol` or `gpt-image-2.5`), parameter-trap detection (`max_tokens` on GPT-6/reasoning, `speed: "fast"` on `claude-opus-4-8`), unified replacement diffs, and 1-line CI command | `https://docs.byesu.com/setup/check-deprecations.py` |
| `generate_upstream_peering_config` | Generates ready-to-paste B2B upstream channel definitions for `New-API`, `One-API`, and `LiteLLM` across `global` (`byesu.com`), `cn` (`byesu.si`), and `ru` (`ru.byesu.com`) — splitting native Anthropic (`Type 14` `/v1/messages`), OpenAI (`Type 1` `/v1`), and isolated `media` / `Glm` / `Kimi` token groups with `curl` smoke tests | `https://docs.byesu.com/en/wholesale` |
| `estimate_multimodal_4k_batch` | Exact Vision Input Tile & Token Breakdown across **Claude 5.5** (`1568px` / `1.15MP` scaling + `0.1x` multi-turn `cache_control`), **GPT-6.2** (`low` vs `high` `512px` tiles), and **Gemini 4** (`384px` / `768px` `258`-token crops), plus flat-rate 4K/8K batch image TCO (`$0.007–$0.010/img` on `media` group vs `$0.16–$0.24/img` official 4K tiers) | `https://docs.byesu.com/en/tools/image-cost-calculator` |
| `generate_failover_router_config` | Generates multi-model failover & TTFT circuit-breaker artifacts (`coding_agent_ha`, `deep_reasoning`, `high_throughput`, `dec_2026_migration_shield`) in **LiteLLM YAML**, zero-dep **Python** (`urllib` / `AsyncOpenAI` + native `/v1/messages` `0.1x` `cache_control` primary -> `/v1/chat/completions` fallback), and **TypeScript `fetch`** (`AbortController` TTFT deadline + jittered backoff) | `https://docs.byesu.com/en/tools/config-generator` |
| `validate_strict_json_schema` | Validates & auto-patches JSON Schemas for OpenAI `strict: true` and Claude `input_schema` (`400 invalid_json_schema`) | `https://docs.byesu.com/en/tools/json-schema-validator` |
| `analyze_cache_trace` | Parses Claude `/v1/messages`, OpenAI, DeepSeek & Claude Code `usage` logs (JSON/JSONL/text) to diagnose `5m` TTL thrashing, stripped `cache_control`, prefix mutations & `0.1x` cache savings | `https://docs.byesu.com/en/tools/prompt-cache-analyzer` |
| `generate_verification_suite` | Generates a 5-probe Python or `curl` script to verify thinking `signature`, strict JSON schema, prompt cache hits & SSE TTFT cadence | `https://docs.byesu.com/en/tools/api-verifier` |
| `lookup_api_error` | Searches 34 code-level troubleshooting guides (Claude, OpenAI, Gemini, Cursor, Claude Code, Codex) via `Accept: text/markdown` | `https://docs.byesu.com/en/errors` |
| `compare_models` | Side-by-side flagship, client & gateway comparisons (`opus 5.5 vs gpt 6.2`, `gpt 6.2 vs deepseek v4`, `cursor vs claude code vs cline`, `openrouter`, `image pricing`) | `https://docs.byesu.com/en/compare/claude-opus-5-5-vs-gpt-6-2` |
| `get_client_setup` | Setup guides for 46 coding IDEs, agents, workflows & SDKs (Cursor, Windsurf, Zed, Trae, Cline, OpenHands, Goose, Neovim, Aider, Dify, n8n, LobeChat, Open WebUI, Vercel AI SDK, LangGraph, LangChain, CrewAI, AutoGen, LlamaIndex, PydanticAI, Claude Code, Codex CLI) | `https://docs.byesu.com/en/clients` |
| `get_gateway_overview` | Gateway endpoints (`/v1` & `/v1/messages`), model list, and token groups | `https://byesu.com/llms.txt` |

## 1-Line Terminal Environment Doctor & CI Scanner (`v0.6.0`)

Diagnose local coding agent environments (`~/.claude/settings.json`, `~/.codex/config.toml`, `.env`, shell proxy variables, and auth conflicts) without uploading secrets:

```bash
curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3
```

Block PRs that reference retired 2026–2027 model IDs (`gpt-5`, `o3`, `o3-pro`, `claude-sonnet-4-5`), silently rerouted models (`gemini-4-argon`, `gemini-2.5-pro`), breaking parameter traps (`max_tokens` on GPT-6/reasoning, `speed: "fast"` on `claude-opus-4-8`), or malformed strict JSON schemas — with zero `pip install` latency:

```yaml
# .github/workflows/llm-deprecation-gate.yml
name: LLM Model Deprecation & Strict Schema Gate
on: [push, pull_request]

jobs:
  audit-llm-models:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: amdmsz/byesu-mcp@v0.6.0
        with:
          path: "."
          strict: "true"
```

Or run the CLI scanner locally in any repository:

```bash
python3 byesu_mcp.py --ci-scan . --strict
python3 byesu_mcp.py --ci-scan . --strict --schema-glob "*schema*.json" --json
```

## Installable Coding Agent Skill (`v0.6.0`)

Install the universal `byesu-llm-gateway` skill (`skills/byesu-llm-gateway/SKILL.md`) into Claude Code, Cursor, Codex CLI, Cline, or Antigravity:

```bash
npx skills add amdmsz/byesu-mcp
```

## MCP Resources & Prompts (`v0.6.0`)

### Resources (`resources/list` & `resources/read`)
- `byesu://gateway/endpoints` (`application/json`) — Global (`https://byesu.com`), CN (`https://byesu.si`), and RU (`https://ru.byesu.com`) OpenAI & Anthropic base URLs, `auto` / `media` / `Glm` / `Kimi` token groups, and diagnostic CLI one-liners (`doctor-env.py`, `test.sh`, `check-deprecations.py`).
- `byesu://deprecations/2026` (`application/json`) — Verified 15-entry 2026–2027 multi-vendor model shutdown and silent-reroute schedule (CC BY 4.0).
- `byesu://benchmarks/latest` (`application/json`) — Live/cached weekly 46-model production `TTFT p50/p95`, success rate, and `tok/s` snapshot (CC BY 4.0).

### Prompts (`prompts/list` & `prompts/get`)
- `audit-repo-deprecations` — Guides an AI agent through scanning `.env` and config files with `scan_codebase_deprecations`.
- `diagnose-gateway-error` — Accepts `status_code` and `error_message` to drive root-cause lookup and schema/group fixes.
- `configure-b2b-upstream` — Accepts `platform` (`new-api`, `one-api`, `litellm`, or `all`) and `region` to produce copy-ready B2B upstream channel definitions.

## One-Line Zero-Clone Setup (`uvx` / `pipx` / `pyproject.toml`)

`byesu-mcp` ships a standard PEP 621 `pyproject.toml` (`[project.scripts] byesu-mcp = "byesu_mcp:main"`, zero runtime dependencies) plus automated wheel/sdist builds and PyPI Trusted Publisher (OIDC) CI in `.github/workflows/publish-pypi.yml`.

### Claude Code CLI
```bash
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp byesu-mcp
# Or via pipx:
pipx install git+https://github.com/amdmsz/byesu-mcp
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
- Browse all 15 exposed read-only tools, 3 resources, and 3 prompts and check the server's quality & security score
- Test `byesu-mcp` online before installing using the [Glama MCP Inspector](https://glama.ai/mcp/inspector)

## Run Tests & Build Wheel/Sdist

```bash
python3 -m unittest discover -s tests -v
python3 -m build && twine check dist/*
```

## License

MIT — data from `byesu.com/benchmarks` and `deprecations-2026.json` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
