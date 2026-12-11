# Claude Code ANTHROPIC_BASE_URL Troubleshooting: Fixing /v1/v1/messages 404, Dual Auth 401s, count_tokens & 0.1x Prompt Cache Misses

> **Key Takeaways (Verified December 2026)**
> - **Root origin rule for `ANTHROPIC_BASE_URL`**: The Anthropic SDK and Claude Code automatically append `/v1/messages` and `/v1/messages/count_tokens`. Setting `ANTHROPIC_BASE_URL=https://byesu.com/v1` triggers **HTTP `404` on `/v1/v1/messages`** — always set the bare origin (`https://byesu.com`), whereas OpenAI / Codex CLI `base_url` requires the `/v1` suffix (`https://byesu.com/v1`).
> - **Dual-authentication HTTP `401` trap**: Exporting `ANTHROPIC_API_KEY` in `.zshrc` while setting `ANTHROPIC_AUTH_TOKEN` in `~/.claude/settings.json` (or keeping a stale `claude /login` OAuth keychain token active) produces conflicting `x-api-key` and `Authorization: Bearer` headers.
> - **Stateful `0.1x` prompt cache thresholds**: Anthropic prompt caching activates at **`>= 2,048` prefix tokens** (`4,096` on select Haiku tiers) with a **`1.25x` (5m TTL)** or **`2.0x` (1h TTL)** write multiplier and **`0.1x`** cached read multiplier. Losing cache continuity across a `25`-turn, `90%`-shared-prefix repo session raises effective input token spend from **`0.23x` to `1.00x–1.25x`** (`> 4.3x` higher spend).
> - **1-line local diagnostics (`sk-***` masked)**: Run `curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3` or invoke `diagnose_agent_env` in **`amdmsz/byesu-mcp` (`v0.6.1`)** to detect all **7** workstation configuration traps offline without transmitting secrets.
> - **Production latency baseline**: On native `/v1/messages` (`2026-11-30 → 2026-12-06` CC BY 4.0 feed), `claude-opus-5-5` delivers **`1.86 s` TTFT p50 / `5.17 s` p95** (`133.5 tok/s`) and `claude-sonnet-5-5` delivers **`1.82 s` TTFT p50 / `5.55 s` p95** (`124.1 tok/s`).

---

## 1. The 7 Claude Code `ANTHROPIC_BASE_URL` Failure Modes & Deterministic Fixes

| Symptom / HTTP Error | Root Cause | Deterministic Fix |
| --- | --- | --- |
| **`HTTP 404 Not Found` on first prompt** | `ANTHROPIC_BASE_URL` ends with `/v1` (`https://.../v1`), producing `POST /v1/v1/messages` | Strip `/v1`: set `"ANTHROPIC_BASE_URL": "https://byesu.com"` (or regional mirror `https://byesu.si` / `https://ru.byesu.com`) |
| **`HTTP 401 authentication_error` or `Auth conflict` banner** | Both `ANTHROPIC_API_KEY` (shell env) and `ANTHROPIC_AUTH_TOKEN` (`settings.json`) are set, or a `claude /login` OAuth session is active | Run `/logout` inside Claude Code, unset `ANTHROPIC_API_KEY` in `.zshrc` / `.bashrc`, and define only `ANTHROPIC_AUTH_TOKEN` inside `~/.claude/settings.json` |
| **Multi-second terminal freeze or TLS `ECONNRESET`** | System `HTTPS_PROXY` / `ALL_PROXY` routes gateway SSE traffic through a buffering local proxy | Add target host to `NO_PROXY`: `"NO_PROXY": "localhost,127.0.0.1,byesu.com,byesu.si"` |
| **Auto-compact fails or context overflows mid-task** | Upstream translation proxy returns `404` on `POST /v1/messages/count_tokens` | Use a gateway with native `/v1/messages/count_tokens` pass-through (`Δ = 0` token parity against `usage.input_tokens`) |
| **Tool-use loops lose reasoning quality on Turn 2+** | Proxy translates `/v1/messages` -> `/v1/chat/completions`, stripping `thinking.signature` | Audit with `llm-latency --api anthropic --verify-signature -n 0` (`v0.5.0`) to confirm cryptographic signature preservation |
| **`cache_read_input_tokens: 0` on every turn** | Stateless proxy strips `cache_control`, mutates `system` headers, or user pauses `> 5m` between turns | Verify gateway statefulness via `llm-latency --verify-cache`; note that single isolated turns (`N = 1` per `5m` TTL) pay a `1.25x` write premium |
| **`HTTP 400` / `model_not_found` on sub-agent calls** | Background file-search sub-agent defaults to a retired or unmapped Haiku model ID | Explicitly pin both `"ANTHROPIC_MODEL": "claude-opus-5-5"` and `"ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-5-5"` |

---

## 2. Clean Dual-Protocol Workstation Config (`Claude Code` + `Codex CLI` Side-by-Side)

Keep Claude Code on native Anthropic `/v1/messages` (no `/v1` suffix) and OpenAI Codex CLI on native `/v1/responses` (with `/v1` suffix) so neither tool pollutes the other's environment variables:

### `~/.claude/settings.json`

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "https://byesu.com",
    "ANTHROPIC_AUTH_TOKEN": "sk-YOUR_TOKEN",
    "ANTHROPIC_MODEL": "claude-opus-5-5",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-5-5",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-5-5",
    "NO_PROXY": "localhost,127.0.0.1,byesu.com,byesu.si"
  }
}
```

### `~/.codex/config.toml`

```toml
model = "gpt-6.2-sol"
model_provider = "byesu"

[model_providers.byesu]
name = "Byesu Native Responses"
base_url = "https://byesu.com/v1"
env_key = "BYESU_API_KEY"
wire_api = "responses"
```

---

## 3. 1-Line Offline Workstation Audit & 5-Probe Gateway Verification

### Step 1: Audit Local `.env`, `~/.claude/settings.json`, `~/.codex/config.toml` & Proxy Vars

Runs locally in pure Python 3 standard library and masks every `sk-*` token to `sk-***`:

```bash
curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3
```

Or mount **`amdmsz/byesu-mcp` (`v0.6.1`)** inside Claude Code so the agent can self-diagnose environment snippets via `diagnose_agent_env` and model Batch `0.5x` vs `0.1x` Prompt Cache break-even via `simulate_batch_vs_cache_roi`:

```bash
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp@v0.6.1 byesu-mcp
```

### Step 2: Verify `count_tokens`, `thinking.signature`, Fake-Stream Cadence & `0.1x` Cache Hits

```bash
# 1) Verify native /v1/messages/count_tokens returns exact pre-flight input_tokens
curl -sS "${ANTHROPIC_BASE_URL:-https://byesu.com}/v1/messages/count_tokens" \
  -H "x-api-key: $LLM_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "claude-sonnet-5-5",
    "messages": [{"role": "user", "content": "Verify native count_tokens endpoint parity."}]
  }'

# 2) Run full 5-probe authenticity & TTFT p50/p95 scorecard (llm-latency v0.5.0)
LLM_API_KEY=sk-YOUR_TOKEN uvx --from git+https://github.com/amdmsz/llm-latency@v0.5.0 llm-latency \
  --api anthropic --base-url https://byesu.com \
  --model claude-opus-5-5 -n 10 --full-audit --compare-baseline --markdown
```

---

## 4. Further Specifications & Tools

- **Claude Code Dual-Protocol Architecture & Batch `0.5x` vs Cache `0.1x` Break-Even Spec**: <https://amdmsz.github.io/claude-code-dual-protocol/>
- **5-Probe LLM Gateway Verification Protocol**: <https://amdmsz.github.io/llm-gateway-verification/>
- **Browser Prompt Cache Hit-Rate & Cost-Leak Analyzer (Zero Key Input)**: <https://docs.byesu.com/en/tools/prompt-cache-analyzer>
- **46 Coding IDE & Agent Framework Configs**: <https://docs.byesu.com/en/clients>
