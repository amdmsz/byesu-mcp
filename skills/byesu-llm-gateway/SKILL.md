---
name: byesu-llm-gateway
description: Configure, verify, benchmark, and troubleshoot multi-model OpenAI-compatible (/v1/chat/completions, /v1/responses, /v1/images/generations) and Anthropic-native (/v1/messages with 0.1x prompt caching and thinking signatures) LLM API workflows, diagnose coding agent .env/settings.json/config.toml traps, scan repos for 2026-2027 model deprecations, and fix strict JSON schemas.
---

# Byesu Multi-Model LLM Gateway & Protocol Engineering Skill

Use this skill in **Claude Code, Cursor, Codex CLI, Cline, and Antigravity** (`npx skills add amdmsz/byesu-mcp`) whenever configuring multi-model LLM clients, diagnosing `.env` / `settings.json` / `config.toml` traps, troubleshooting HTTP `4xx/5xx` API errors, auditing 2026–2027 model retirements, optimizing `0.1x` prompt caching, or wiring production failover routers.

## 1. Companion MCP Server & Zero-Install CLI Tools

Mount the zero-dependency `byesu-mcp` (`v0.6.1`, 15 read-only tools) if not already active:

```bash
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp byesu-mcp
```

Key CLI diagnostics (pure Python 3.9+ stdlib, zero external packages):
- **1-Line Coding Agent Environment Doctor (`.env`, `~/.claude/settings.json`, `~/.codex/config.toml`, proxies & auth conflicts)**:
  ```bash
  curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3
  ```
- **Repo Deprecation & Strict Schema CI Audit**:
  ```bash
  python3 byesu_mcp.py --ci-scan . --strict --schema-glob "*schema*.json"
  ```
- **5-Step Dual-Protocol & Token-Group Terminal Doctor**:
  ```bash
  curl -fsSL https://docs.byesu.com/setup/test.sh | bash -s -- sk-YOUR_TOKEN
  ```
- **Streaming TTFT, Fake-Stream Cadence, `thinking.signature` & Stateful Prompt Cache Verifier (`llm-latency` `v0.5.0`)**:
  ```bash
  LLM_API_KEY=sk-YOUR_TOKEN uvx --from git+https://github.com/amdmsz/llm-latency@v0.5.0 llm-latency \
    --api anthropic --base-url https://byesu.com --model claude-opus-5-5 \
    --full-audit --compare-baseline --markdown
  ```

## 2. Wire Protocol & Endpoint Invariants

Never mix Anthropic root URLs and OpenAI `/v1` base URLs:

| Wire Protocol | Base URL (`global` / `cn` / `ru`) | Native Features Preserved | Primary Clients |
|---|---|---|---|
| **Anthropic Native** (`POST /v1/messages`, `POST /v1/messages/count_tokens`) | `https://byesu.com` / `https://byesu.si` / `https://ru.byesu.com` (**omit `/v1`**) | Cryptographic `thinking.signature`, up to 4 `cache_control` breakpoints (`0.1x` cached reads), native tool blocks | Claude Code (`ANTHROPIC_BASE_URL`), Anthropic SDK, LiteLLM `anthropic/*`, New-API `Type 14` |
| **OpenAI Responses** (`POST /v1/responses`) | `https://byesu.com/v1` / `https://byesu.si/v1` / `https://ru.byesu.com/v1` | `reasoning.mode: "pro"`, `max_output_tokens`, `input_tokens_details.cached_tokens` (`0.1x` reads) | Codex CLI (`wire_api = "responses"`), OpenAI Agents SDK |
| **OpenAI Chat & Images** (`POST /v1/chat/completions`, `POST /v1/images/generations`) | `https://byesu.com/v1` / `https://byesu.si/v1` / `https://ru.byesu.com/v1` | `strict: true` JSON Schema, `stream_options.include_usage`, flat-rate 4K/8K image generation | Cursor, Cline, Roo Code, Windsurf, Dify, n8n, LangGraph, Vercel AI SDK |

## 3. Token Group Routing (Prevents `no available channel`)

- **`auto` (Default)**: Unified group for Claude 5.5/5.2 (`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`), GPT-6.2/6.1/6 (`gpt-6.2-sol`, `gpt-6.2-astra`, `gpt-6.1-sol`, `gpt-6-luna`), Gemini 4/3.8 (`gemini-4-carbon`, `gemini-4-neon`, `gemini-3.8-flash`), `grok-4.7`, and `deepseek-v4-pro` / `deepseek-v4.1-flash`. Uniform relative token formula: **`1x` input · `5x` output · `0.1x` cached reads** (billed pay-as-you-go at a fraction of official vendor list rates).
- **`media` (`media-gen`)**: Dedicated token group required for `/v1/images/generations` and `/v1/images/edits` — flat per-image pricing across 1K/2K/4K (`gemini-3.1-flash-image-ultra` `$0.007/img`, `gemini-nano-banana-2.1-ultra` `$0.008/img`, `gpt-image-2` / `gpt-image-2.5` / `gemini-3.0-pro-image-ultra` `$0.009/img`, `gemini-nano-banana-3-ultra` `$0.010/img` up to 8K).
- **`Glm` & `Kimi`**: Create dedicated group tokens for `glm-5.3` (`Glm`) and `kimi-k3` (`Kimi`).

## 4. 2026–2027 Deprecation & Parameter Guardrails

1. **Dec 11, 2026 OpenAI Hard `404` Shutdown**: Migrate `gpt-5`, `o3`, `gpt-5-pro`, `o3-pro` -> `gpt-6.2-sol`; `gpt-5-mini` -> `gpt-6.1-sol`; `gpt-5-nano` -> `gpt-6-luna`.
2. **Dec 15, 2026 Google Reroute & Jan 14, 2027 OpenAI Shutdown**: Pin `gemini-4-argon` workloads explicitly to `gemini-4-carbon` (deep reasoning) or `gemini-4-neon` (lower TTFT); migrate `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, `gpt-4.1-mini` -> `gpt-6-luna` before `2027-01-14`.
3. **Breaking Parameter Traps**:
   - Replace `max_tokens` on `gpt-6*` and OpenAI reasoning models with `max_completion_tokens` (`/v1/chat/completions`) or `max_output_tokens` (`/v1/responses`).
   - Always set `max_tokens` and omit deprecated `temperature` / `top_p` overrides on Claude 5.5 `/v1/messages` payloads; remove `speed: "fast"` on `claude-opus-4-8` (or upgrade to `claude-opus-5-5`).
   - For OpenAI `strict: true` Structured Outputs, every object node requires `"additionalProperties": false`, every property key listed in `"required"` (use nullable union `["string", "null"]` for optional fields), and `anyOf` instead of `oneOf` — auto-patch via `validate_strict_json_schema`.

## 5. Recommended Agent Tool Dispatch (`byesu-mcp` `v0.6.1`)

- **Async Batch (`0.50x`) vs Real-Time `0.1x` Prompt Cache Break-Even**: Call `simulate_batch_vs_cache_roi` (`shared_prefix_ratio`, `request_count`, `cache_hit_rate`, `cache_mode`, `output_to_input_ratio`) to compute exact input & blended multipliers, shared-prefix break-even thresholds, and honest `<2s` TTFT vs `24h` Batch SLA verdicts.
- **Coding Agent Config & Environment Doctor**: Call `diagnose_agent_env` (`config_text`, optional `client`, `region`) to mask `sk-***` tokens, catch `ANTHROPIC_BASE_URL` trailing `/v1`, `OPENAI_BASE_URL` missing `/v1`, dual `ANTHROPIC_API_KEY` + `ANTHROPIC_AUTH_TOKEN` conflicts, `HTTP_PROXY` hijacks missing `NO_PROXY`, image models in chat configs, retired model IDs, and `/v1/messages` payload traps.
- **Repo Migration & CI Gate**: Call `scan_codebase_deprecations` (`strict=True`) or add `uses: amdmsz/byesu-mcp@v0.6.1` to `.github/workflows/`.
- **Prompt Cache Cost Leaks**: Pass JSON/JSONL/console usage logs to `analyze_cache_trace` to spot `5m` TTL thrashing and stripped `cache_control`.
- **Multimodal Vision & 4K Batch Planning**: Call `estimate_multimodal_4k_batch` to compare exact Claude 5.5 vs GPT-6.2 vs Gemini 4 vision tile token counts and flat-rate 4K image batch TCO.
- **High-Availability Routing**: Call `generate_failover_router_config` (`coding_agent_ha`, `deep_reasoning`, `high_throughput`, `dec_2026_migration_shield`) for LiteLLM YAML, Python, and TypeScript TTFT circuit-breaker clients, or `generate_upstream_peering_config` for B2B `New-API` / `One-API` / `LiteLLM` channels.
- **Live Benchmarks & Troubleshooting**: Call `get_llm_benchmarks`, `lookup_api_error`, `compare_models`, `get_client_setup`, and `generate_verification_suite`.
