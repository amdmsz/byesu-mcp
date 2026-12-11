# byesu-mcp: 15-Tool LLM Benchmarks, Strict JSON Schema Fixer, Deprecation CI Action & Claude Code Doctor MCP Server

**English** · [Русский](./README.ru.md) · [فارسی](./README.fa.md) · [Engineering Hub (`amdmsz.github.io`)](https://amdmsz.github.io/)

> **Key Takeaways (Verified December 2026)**
> - **Official MCP Registry ID `io.github.amdmsz/byesu-mcp` (`v0.6.1`)**: Pure Python 3.9+ standard-library package (`0` external runtime dependencies, `0` API keys required) shipping **15 read-only MCP tools**, **3 MCP Resources**, **3 MCP Prompts**, a **Composite GitHub Action** (`uses: amdmsz/byesu-mcp@v0.6.1`), and an **Installable Coding Agent Skill** (`npx skills add amdmsz/byesu-mcp`).
> - **Weekly CC BY 4.0 real-traffic telemetry (`55` models, `>= 500` requests/model)**: Queries live `TTFT p50/p95`, tail spread, success rate, and output `tok/s` (`claude-opus-5-5` `1.86 s` p50 / `5.17 s` p95, `gpt-6.2-sol` `4.30 s` p50 / `19.59 s` p95, `gemini-4-neon` `6.55 s` p50 vs `gemini-4-carbon` `14.21 s` p50) with embedded offline fallback snapshots.
> - **Async Batch (`0.50x`) vs Stateful Prompt Cache (`0.10x`) ROI Simulator**: `simulate_batch_vs_cache_roi` models `anthropic_5m` (`1.25x` write), `anthropic_1h` (`2.0x` write), and `openai_30m` (`1.25x` write) break-even turn thresholds (`~4–5` turns at `80%` shared prefix) with `5x` output weighting.
> - **Automated Dec 2026–2027 Deprecation & `strict: true` JSON Schema CI Gate**: Flags Dec 11 OpenAI `gpt-5` / `o3-pro` hard `404` shutdowns, Dec 15 Google `gemini-4-argon -> gemini-4-carbon` silent auto-reroutes, `max_tokens` parameter traps, and `HTTP 400 invalid_json_schema` AST errors (`additionalProperties: false`, complete `required`, nullable unions).
> - **Offline Coding Agent Workstation Doctor**: `diagnose_agent_env` masks `sk-***` tokens and catches `ANTHROPIC_BASE_URL` trailing `/v1` (`/v1/v1/messages` `404`), `OPENAI_BASE_URL` missing `/v1`, dual Anthropic auth `401` conflicts, and `HTTPS_PROXY` hijacks across **46** client ecosystems.

[![byesu-mcp MCP server](https://glama.ai/mcp/servers/amdmsz/byesu-mcp/badges/score.svg)](https://glama.ai/mcp/servers/amdmsz/byesu-mcp)

A lightweight, zero-dependency **Triple-Threat** engineering package (`io.github.amdmsz/byesu-mcp`) maintained by the [byesu.com](https://byesu.com) / [docs.byesu.com](https://docs.byesu.com/en/) team:

1. **15-Tool Read-Only MCP Server** (`JSON-RPC 2.0` over `stdio`, 3 MCP Resources, 3 MCP Prompts)
2. **Zero-Dependency Composite GitHub Action** (`uses: amdmsz/byesu-mcp@v0.6.1` + `--ci-scan` CLI gate)
3. **Installable Universal Coding Agent Skill** (`npx skills add amdmsz/byesu-mcp` for Claude Code, Cursor, Codex, Cline, and Antigravity)

---

## Single-Topic Engineering & Troubleshooting Guides (`docs/`)

| Engineering Guide | Problem Solved |
| --- | --- |
| **[`docs/openai-strict-json-schema-fixer.md`](./docs/openai-strict-json-schema-fixer.md)** | Fix OpenAI `/v1/responses` & `/v1/chat/completions` and Claude `HTTP 400 invalid_json_schema` (`additionalProperties: false`, complete `required` arrays, nullable `["string", "null"]` unions, `anyOf` vs `oneOf`, bare `$ref` rules + pure-stdlib Python transformer) |
| **[`docs/claude-code-anthropic-base-url-doctor.md`](./docs/claude-code-anthropic-base-url-doctor.md)** | Fix Claude Code `ANTHROPIC_BASE_URL` `/v1/v1/messages` `404`, dual `ANTHROPIC_API_KEY` + `ANTHROPIC_AUTH_TOKEN` `401`s, proxy SSE stalls, `/v1/messages/count_tokens` parity, and `0.1x` prompt cache misses |
| **[`docs/december-2026-llm-deprecation-ci-gate.md`](./docs/december-2026-llm-deprecation-ci-gate.md)** | Gate CI pull requests against OpenAI Dec 11 `gpt-5` / `o3-pro` -> `gpt-6.2-sol` hard `404`s, Google Dec 15 `gemini-4-argon` -> `gemini-4-carbon` silent reroutes, Jan 14 `gpt-4o` / `gpt-4.1` retirements, and `272K` context tier traps |

---

## 15 Read-Only Tools Exposed

| Tool | Description | Source / Reference |
| --- | --- | --- |
| `simulate_batch_vs_cache_roi` | Pure-multiplier ROI & SLA simulator comparing **Async 24h Batch (`0.50x` flat)** vs **Real-Time Sync `0.1x` Prompt Caching** (`anthropic_5m` `1.25x` write, `anthropic_1h` `2.0x` write, `openai_30m` `1.25x` write + `5x` output weight) — returning exact effective input & blended multipliers, shared-prefix break-even thresholds, `<2s` TTFT vs `24h` queue SLA comparison, honest "when Batch wins vs when `0.1x` Cache wins" verdict, and native `/v1/messages` `cache_control` snippets | `https://docs.byesu.com/en/tools/prompt-cache-analyzer` |
| `diagnose_agent_env` | Masks `sk-***` secrets and diagnoses `.env`, shell exports, Claude Code `settings.json`, Codex `config.toml`, Cursor/Cline JSON, and `curl` payloads for `ANTHROPIC_BASE_URL` trailing `/v1` (`/v1/v1/messages` 404), `OPENAI_BASE_URL` missing `/v1`, dual `ANTHROPIC_API_KEY` + `ANTHROPIC_AUTH_TOKEN` conflicts, `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` hijacks without `byesu.com` in `NO_PROXY`, pure image models used as chat models, retired/invalid model IDs (`gpt-5`, `o3`, `o3-pro`, `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-3-flash`, `claude-sonnet-4-5`), and `/v1/messages` missing `max_tokens` or deprecated `temperature`/`top_p` — returning region-aware (`global` / `cn` / `ru`) `clean_configs` | `https://docs.byesu.com/setup/doctor-env.py` |
| `get_llm_benchmarks` | Live weekly production TTFT p50/p95, uptime, and output tok/s across 55 tracked models (CC BY 4.0) | `https://byesu.com/benchmarks/latest.json` |
| `audit_model_deprecations` | Scans `.env`, LiteLLM YAML, or code snippets for 2026–2027 hard 404 shutdowns & silent reroutes (CC BY 4.0) | `https://docs.byesu.com/data/deprecations-2026.json` |
| `scan_codebase_deprecations` | Multi-file line-numbered codebase auditor (`files` or `snippet` + `strict`) with strict token-boundary matching (`gpt-5` never false-matches `gpt-5.6-sol` or `gpt-image-2.5`), parameter-trap detection (`max_tokens` on GPT-6/reasoning, `speed: "fast"` on `claude-opus-4-8`), unified replacement diffs, and 1-line CI command | `https://docs.byesu.com/setup/check-deprecations.py` |
| `generate_upstream_peering_config` | Generates ready-to-paste B2B upstream channel definitions for `New-API`, `One-API`, and `LiteLLM` across `global` (`byesu.com`), `cn` (`byesu.si`), and `ru` (`ru.byesu.com`) — splitting native Anthropic (`Type 14` `/v1/messages`), OpenAI (`Type 1` `/v1`), and isolated `media` / `Glm` / `Kimi` token groups with `curl` smoke tests | `https://docs.byesu.com/en/wholesale` |
| `estimate_multimodal_4k_batch` | Exact Vision Input Tile & Token Breakdown across **Claude 5.5** (`1568px` / `1.15MP` scaling + `0.1x` multi-turn `cache_control`), **GPT-6.2** (`low` vs `high` `512px` tiles), and **Gemini 4** (`384px` / `768px` `258`-token crops), plus flat-rate 4K/8K batch image TCO (`$0.007–$0.010/img` on `media` group vs `$0.16–$0.24/img` official vendor 4K tiers) | `https://docs.byesu.com/en/tools/image-cost-calculator` |
| `generate_failover_router_config` | Generates multi-model failover & TTFT circuit-breaker artifacts (`coding_agent_ha`, `deep_reasoning`, `high_throughput`, `dec_2026_migration_shield`) in **LiteLLM YAML**, zero-dep **Python** (`urllib` / `AsyncOpenAI` + native `/v1/messages` `0.1x` `cache_control` primary -> `/v1/chat/completions` fallback), and **TypeScript `fetch`** (`AbortController` TTFT deadline + jittered backoff) | `https://docs.byesu.com/en/tools/config-generator` |
| `validate_strict_json_schema` | Validates & auto-patches JSON Schemas for OpenAI `strict: true` and Claude `input_schema` (`400 invalid_json_schema`) | `https://docs.byesu.com/en/tools/json-schema-validator` |
| `analyze_cache_trace` | Parses Claude `/v1/messages`, OpenAI, DeepSeek & Claude Code `usage` logs (JSON/JSONL/text) to diagnose `5m` TTL thrashing, stripped `cache_control`, prefix mutations & `0.1x` cache savings | `https://docs.byesu.com/en/tools/prompt-cache-analyzer` |
| `generate_verification_suite` | Generates a 5-probe Python or `curl` script to verify thinking `signature`, strict JSON schema, prompt cache hits & SSE TTFT cadence | `https://docs.byesu.com/en/tools/api-verifier` |
| `lookup_api_error` | Searches 34 code-level troubleshooting guides (Claude, OpenAI, Gemini, Cursor, Claude Code, Codex) via `Accept: text/markdown` | `https://docs.byesu.com/en/errors` |
| `compare_models` | Side-by-side flagship, client & gateway comparisons (`opus 5.5 vs gpt 6.2`, `gpt 6.2 vs deepseek v4`, `cursor vs claude code vs cline`, `openrouter`, `image pricing`) | `https://docs.byesu.com/en/compare/claude-opus-5-5-vs-gpt-6-2` |
| `get_client_setup` | Setup guides for 46 coding IDEs, agents, workflows & SDKs (Cursor, Windsurf, Zed, Trae, Cline, OpenHands, Goose, Neovim, Aider, Dify, n8n, LobeChat, Open WebUI, Vercel AI SDK, LangGraph, LangChain, CrewAI, AutoGen, LlamaIndex, PydanticAI, Claude Code, Codex CLI) | `https://docs.byesu.com/en/clients` |
| `get_gateway_overview` | Gateway endpoints (`/v1` & `/v1/messages`), model list, and token groups | `https://byesu.com/llms.txt` |

---

## 1-Line Terminal Environment Doctor & CI Scanner (`v0.6.1`)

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
      - uses: amdmsz/byesu-mcp@v0.6.1
        with:
          path: "."
          strict: "true"
          schema-glob: "*schema*.json"
```

Or run the CLI scanner locally in any repository:

```bash
python3 byesu_mcp.py --ci-scan . --strict
python3 byesu_mcp.py --ci-scan . --strict --schema-glob "*schema*.json" --json
```

---

## One-Line Zero-Clone Setup (`uvx` / `pipx` / Agent Skill)

### Claude Code CLI & Universal Agent Skill
```bash
# 1) Mount 15-tool read-only MCP server
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp byesu-mcp

# 2) Install universal coding agent skill (Claude Code, Cursor, Codex, Cline, Antigravity)
npx skills add amdmsz/byesu-mcp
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

### Local Clone Fallback (Pure Python 3, No `uv` Required)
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

---

## MCP Resources & Prompts (`v0.6.1`)

- **Resources (`resources/list` & `resources/read`)**:
  - `byesu://gateway/endpoints` — Global (`https://byesu.com`), CN (`https://byesu.si`), and RU (`https://ru.byesu.com`) OpenAI & Anthropic base URLs, `auto` / `media` / `Glm` / `Kimi` token groups, and diagnostic one-liners.
  - `byesu://deprecations/2026` — Verified 2026–2027 multi-vendor model shutdown and silent-reroute schedule (CC BY 4.0).
  - `byesu://benchmarks/latest` — Live/cached weekly production `TTFT p50/p95`, success rate, and `tok/s` snapshot (CC BY 4.0).
- **Prompts (`prompts/list` & `prompts/get`)**: `audit-repo-deprecations`, `diagnose-gateway-error`, and `configure-b2b-upstream`.

---

## Open-Source Engineering Ecosystem & CC BY 4.0 Datasets

| Resource / Specification | Scope & License | Direct URL |
| --- | --- | --- |
| **`amdmsz/llm-latency` (`v0.5.0`)** | 5-probe gateway verifier (`--verify-signature`, `--verify-schema`, `--verify-cache`, `--detect-fake-stream`, `--full-audit`) & TTFT benchmark CLI (`MIT`) | [github.com/amdmsz/llm-latency](https://github.com/amdmsz/llm-latency) |
| **Static Engineering & Telemetry Hub (`amdmsz.github.io`)** | 9 zero-framework static HTML5 engineering specs, calculators & datasets | [amdmsz.github.io](https://amdmsz.github.io/) |
| **Strict JSON Schema Converter Online** | Pure client-side recursive `strict: true` AST fixer & `400 invalid_json_schema` table | [amdmsz.github.io/strict-json-schema-converter/](https://amdmsz.github.io/strict-json-schema-converter/) |
| **Gemini 4 Argon -> Carbon Dec 15 Reroute Guide** | Latency (`14.21s` vs `6.55s` Neon), thinking token budget & migration runbook | [amdmsz.github.io/gemini-4-argon-carbon-december-15-reroute/](https://amdmsz.github.io/gemini-4-argon-carbon-december-15-reroute/) |
| **2026 OpenRouter Alternatives & `0.1x` Cache Matrix** | 7-gateway protocol fidelity (`/v1/messages`, `/v1/responses`), `0%` fee & `0.1x` cache table | [amdmsz.github.io/openrouter-alternatives-prompt-caching/](https://amdmsz.github.io/openrouter-alternatives-prompt-caching/) |
| **55-Model Real-Traffic Latency Benchmarks** | Pre-rendered static HTML5 `TTFT p50/p95` & tail ratio table + live JSON/CSV (`CC BY 4.0`) | [amdmsz.github.io/benchmarks-46-models/](https://amdmsz.github.io/benchmarks-46-models/) · [byesu.com/benchmarks](https://byesu.com/benchmarks) |
| **5-Probe Gateway Verification & Dual-Protocol Specs** | `thinking.signature` tamper math, SSE cadence & Claude Code + Codex setup | [5-Probe Spec](https://amdmsz.github.io/llm-gateway-verification/) · [Claude Code Dual-Protocol](https://amdmsz.github.io/claude-code-dual-protocol/) |
| **`amdmsz/ai-api-china-guide`** | Global EN / ZH / RU dual-protocol gateway & USDT/Alipay no-foreign-card guide (`CC0-1.0`) | [github.com/amdmsz/ai-api-china-guide](https://github.com/amdmsz/ai-api-china-guide) |
| **Glama MCP Directory & Online Inspector** | Inspect all 15 tools, 3 resources & 3 prompts online | [glama.ai/mcp/servers/amdmsz/byesu-mcp](https://glama.ai/mcp/servers/amdmsz/byesu-mcp) |

## Run Tests & Build Wheel/Sdist

```bash
python3 -m unittest discover -s tests -v
uv build --out-dir dist
```

MIT License — telemetry from `byesu.com/benchmarks` and `deprecations-2026.json` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
