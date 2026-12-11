# December 2026–2027 LLM Deprecation CI Scanner: OpenAI Dec 11 gpt-5/o3-pro -> gpt-6.2-sol & Google Dec 15 gemini-4-argon -> gemini-4-carbon Reroute

> **Key Takeaways (Verified December 2026)**
> - **December 11, 2026 OpenAI Hard `404` Cutoff (Active)**: OpenAI retired `gpt-5`, `gpt-5-mini`, `gpt-5-nano`, `gpt-5-pro`, `o3`, and `o3-pro` (plus dated snapshots), returning **HTTP `404 model_not_found`**. Official replacements map to **`gpt-6.2-sol`**, **`gpt-6.1-sol`**, and **`gpt-6-luna`**.
> - **December 15, 2026 Google Silent Auto-Reroute**: Google removes `gemini-4-argon` from AI Studio and automatically routes `gemini-4-argon` API calls to **`gemini-4-carbon`** with **HTTP `200`** — silently shifting production traffic from `11.64 s` to **`14.21 s` TTFT p50** (`70.37 s` p95) and deeper internal reasoning token spend (pin **`gemini-4-neon`** at **`6.55 s` TTFT p50** / Google official list `$3/$15` for low-latency workloads).
> - **Q1 2027 Upcoming Cutoffs**: OpenAI retires `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, and `gpt-4.1-mini` on **`2027-01-14`**; Anthropic retires `claude-opus-4-5` on **`2027-01-22`** (after retiring `claude-sonnet-4-5` earlier).
> - **3 non-obvious `HTTP 400` / billing migration traps**: **(1)** `max_tokens` fails on `gpt-6*` (use `max_completion_tokens` or `max_output_tokens >= 16,384`), **(2)** `gpt-6.2-sol` rejects `temperature != 1` and `reasoning.effort="none"|"minimal"`, and **(3)** crossing **`272,000` input tokens** on `gpt-6.2-sol` doubles OpenAI's official list input rate (`$2 -> $4/1M`) and steps output `1.5x` (`$10 -> $15/1M`) across the entire request.
> - **Zero-dependency CI PR gate**: Block retired model IDs, silent reroutes, and parameter traps in GitHub Actions with `uses: amdmsz/byesu-mcp@v0.6.1` (zero external dependencies, strict token-boundary regex so `gpt-5` never false-positives on `gpt-5.6-sol` or `gpt-image-2.5`).

---

## 1. Verified December 2026 – Q1 2027 Shutdown & Auto-Reroute Replacement Matrix

Data synchronized with the machine-readable **CC BY 4.0** feed ([`deprecations-2026.json`](https://docs.byesu.com/data/deprecations-2026.json) & [`amdmsz.github.io/llm-deprecations-2026/`](https://amdmsz.github.io/llm-deprecations-2026/)):

| Vendor | Retiring / Rerouting Model ID | Effective Date | Failure Mode | Recommended Replacement | Critical Migration Action |
| --- | --- | --- | --- | --- | --- |
| **OpenAI** | `gpt-5`, `o3` (+ dated snapshots) | **2026-12-11** | Hard `HTTP 404` | **`gpt-6.2-sol`** | Rename `max_tokens` -> `max_completion_tokens` / `max_output_tokens >= 16384`; drop `temperature != 1`; compact context below `260K` (`272K` vendor list tier cliff) |
| **OpenAI** | `gpt-5-pro`, `o3-pro` | **2026-12-11** | Hard `HTTP 404` | **`gpt-6.2-sol`** (`reasoning.mode: "pro"`) | Use native `/v1/responses` with `reasoning: {"mode": "pro"}` and `timeout >= 120s` |
| **OpenAI** | `gpt-5-mini` | **2026-12-11** | Hard `HTTP 404` | **`gpt-6.1-sol`** | `3.30 s` TTFT p50 / `15.36 s` p95 in Dec 2026 telemetry; supports `strict: true` schemas |
| **OpenAI** | `gpt-5-nano` | **2026-12-11** | Hard `HTTP 404` | **`gpt-6-luna`** | High-volume extraction & classification replacement |
| **Google** | `gemini-4-argon` | **2026-12-15** | **Silent Auto-Reroute (`HTTP 200`)** -> `gemini-4-carbon` | **`gemini-4-neon`** (interactive) or **`gemini-4-carbon`** (deep reasoning) | `gemini-4-carbon` (Google official list `$4/$20`) uses heavier thinking tokens (`>= 32,768` output cap required); pin `gemini-4-neon` (Google official list `$3/$15`, `6.55 s` TTFT p50) for low latency |
| **Google** | `gemini-2.5-pro`, `gemini-2.5-flash` | **2026-12-01** | Silent Auto-Reroute | **`gemini-4-neon`** / **`gemini-3.8-flash`** | Explicit version pinning avoids unexpected reasoning-token shifts |
| **OpenAI** | `gpt-4o`, `gpt-4o-mini`, `gpt-4.1`, `gpt-4.1-mini` | **2027-01-14** | Hard `HTTP 404` | **`gpt-6-luna`** / **`gpt-6.1-sol`** | Audit legacy `.env`, Dify/n8n JSON exports, and `litellm_config.yaml` before Jan 14 |
| **Anthropic** | `claude-opus-4-5` | **2027-01-22** | Hard `HTTP 404` | **`claude-opus-5-5`** | Native `/v1/messages` with `1.86 s` TTFT p50 / `5.17 s` p95 & `0.1x` `cache_control` reads |

---

## 2. GitHub Actions Pull-Request Gate (`uses: amdmsz/byesu-mcp@v0.6.1`)

Even after cleaning your main branch, long-lived feature branches, Helm `values.yaml` files, and exported workflow JSONs frequently re-introduce retired model IDs or `max_tokens` parameter traps. Add this zero-dependency composite action (pure Python 3 stdlib, zero `pip install` overhead, zero API keys required) to `.github/workflows/llm-deprecation-gate.yml`:

```yaml
name: LLM Model Deprecation & Silent-Reroute Gate

on:
  pull_request:
    paths:
      - "**/*.py"
      - "**/*.ts"
      - "**/*.tsx"
      - "**/*.js"
      - "**/*.go"
      - "**/*.yaml"
      - "**/*.yml"
      - "**/*.json"
      - "**/*.toml"
      - ".env*"
  schedule:
    - cron: "0 2 * * 1"
  workflow_dispatch:

jobs:
  deprecation-audit:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Audit retired model IDs, Dec 15 silent reroutes & strict schemas
        uses: amdmsz/byesu-mcp@v0.6.1
        with:
          path: "."
          strict: "true"
          schema-glob: "*schema*.json"
```

---

## 3. Local CLI One-Liner & IDE Agent MCP Workflow

### A. 1-Line Zero-Install Terminal Audit

```bash
# Scan current repository (add --strict to exit 1 on findings, or --json for machine output)
curl -fsSL https://docs.byesu.com/setup/check-deprecations.py | python3 - . --strict

# Or run directly from a local byesu-mcp checkout / package
python3 byesu_mcp.py --ci-scan . --strict --schema-glob "*schema*.json"
```

### B. Automated Refactoring Inside Claude Code / Cursor / Cline (`byesu-mcp v0.6.1`)

```bash
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp@v0.6.1 byesu-mcp
```

Your coding agent can then call:
- `scan_codebase_deprecations` — returns exact `file:line` matches, official replacement IDs, parameter warnings, and unified replacement diffs.
- `generate_failover_router_config` (`preset="dec_2026_migration_shield"`) — generates ready-to-deploy LiteLLM YAML, Python, or TypeScript `AbortController` TTFT circuit-breaker failover routers across `gpt-6.2-sol`, `claude-sonnet-5-5`, and `gemini-4-neon`.

---

## 4. Deep-Dive Migration Runbooks

- **Static Dec 2026–2027 Deprecation Matrix & JSON Feed**: <https://amdmsz.github.io/llm-deprecations-2026/>
- **Gemini 4 Argon -> Carbon December 15 Auto-Reroute Engineering Guide**: <https://amdmsz.github.io/gemini-4-argon-carbon-december-15-reroute/>
- **OpenAI Dec 11 `gpt-5` / `o3-pro` Shutdown Runbook**: <https://docs.byesu.com/en/guide/openai-gpt-5-o3-shutdown-2026-12-11>
- **Browser `.env` / YAML Deprecation Visual Scanner (Zero Key Input)**: <https://docs.byesu.com/en/tools/deprecation-checker>
