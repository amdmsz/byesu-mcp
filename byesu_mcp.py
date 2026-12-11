#!/usr/bin/env python3
"""byesu-mcp: Lightweight, zero-dependency read-only MCP server & CI auditor for byesu.com & docs.byesu.com.

Speaks Model Context Protocol (JSON-RPC 2.0 over stdio) using Python's standard library only,
and includes a zero-dependency `--ci-scan` CLI mode for GitHub Actions & pre-deploy checks.
Exposes fifteen read-only developer tools, three MCP resources, and three MCP prompts:
  Tools (15):
    - get_llm_benchmarks: live weekly production TTFT p50/p95, uptime & output speed (CC BY 4.0)
    - audit_model_deprecations: scans snippets or model IDs for 2026-2027 shutdowns & silent reroutes
    - validate_strict_json_schema: validates & auto-patches OpenAI/Claude strict JSON schemas (400 invalid_json_schema)
    - generate_verification_suite: generates a 5-probe Python/curl LLM API gateway authenticity & protocol verifier
    - lookup_api_error: fetches code-level troubleshooting guides via Accept: text/markdown
    - compare_models: fetches side-by-side LLM & gateway comparison guides via Accept: text/markdown
    - get_client_setup: fetches client integration guides (Claude Code, Cursor, Cline, Dify, n8n, etc.)
    - get_gateway_overview: fetches byesu.com/llms.txt
    - analyze_cache_trace: diagnoses 5m TTL thrashing, stripped cache_control, prefix mutations & 0.1x cache savings
    - scan_codebase_deprecations: multi-file line-numbered deprecation & parameter-trap auditor with replacement diffs
    - generate_upstream_peering_config: generates ready-to-paste New-API, One-API & LiteLLM B2B upstream channel configs
    - estimate_multimodal_4k_batch: exact Claude 5.5 / GPT-6.2 / Gemini 4 vision tile-token math & flat-rate 4K batch TCO
    - generate_failover_router_config: multi-model TTFT circuit-breaker & failover configs (LiteLLM YAML, Python, TypeScript)
    - diagnose_agent_env: masks sk-*** secrets & diagnoses coding agent .env / settings.json / config.toml / curl traps
    - simulate_batch_vs_cache_roi: compares Async 24h Batch (0.50x) vs Real-Time 0.1x Prompt Cache multipliers, break-even & SLA
  Resources (3):
    - byesu://gateway/endpoints
    - byesu://deprecations/2026
    - byesu://benchmarks/latest
  Prompts (3):
    - audit-repo-deprecations
    - diagnose-gateway-error
    - configure-b2b-upstream
"""
import argparse
import copy
from datetime import datetime
import fnmatch
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SERVER_VERSION = "0.6.1"
SERVER_INFO = {"name": "byesu-mcp", "version": SERVER_VERSION}
PROTOCOL_VERSION = "2024-11-05"
USER_AGENT = f"byesu-mcp/{SERVER_VERSION} (+https://byesu.com)"

DEPRECATIONS_FEED_URL = "https://docs.byesu.com/data/deprecations-2026.json"
BENCHMARKS_FEED_URL = "https://byesu.com/benchmarks/latest.json"
DEPRECATION_CLI_ONE_LINER = "curl -fsSL https://docs.byesu.com/setup/check-deprecations.py | python3 - ."
DUAL_PROTOCOL_DOCTOR_CLI = "curl -fsSL https://docs.byesu.com/setup/test.sh | bash -s -- sk-YOUR_TOKEN"
AGENT_ENV_DOCTOR_CLI = "curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3"

REGION_ORIGINS = {
    "global": "https://byesu.com",
    "cn": "https://byesu.si",
    "ru": "https://ru.byesu.com",
}

PEERING_FAMILY_MODELS = {
    "claude": [
        "claude-opus-5-5",
        "claude-fable-5-2",
        "claude-sonnet-5-5",
        "claude-haiku-5-5",
        "claude-opus-5",
        "claude-opus-4-8",
        "claude-sonnet-5",
    ],
    "openai": [
        "gpt-6.2-sol",
        "gpt-6.2-astra",
        "gpt-6.1-sol",
        "gpt-6-sol",
        "gpt-6-astra",
        "gpt-6-luna",
        "gpt-5.6-sol",
        "gpt-5.6-terra",
        "gpt-5.6-luna",
    ],
    "gemini": [
        "gemini-4-carbon",
        "gemini-4-neon",
        "gemini-4-argon",
        "gemini-3.8-flash",
    ],
    "grok_deepseek": [
        "grok-4.7",
        "grok-4.6",
        "grok-4.5",
        "deepseek-v4-pro",
        "deepseek-v4.1-flash",
    ],
    "image_4k": [
        "gpt-image-2",
        "gpt-image-2.5",
        "gemini-nano-banana-3-ultra",
        "gemini-3.0-pro-image-ultra",
        "gemini-nano-banana-2.1-ultra",
        "gemini-3.1-flash-image-ultra",
    ],
    "glm_kimi": [
        "glm-5.3",
        "glm-5.2",
        "kimi-k3",
    ],
}

GLM_MODELS = ["glm-5.3", "glm-5.2"]
KIMI_MODELS = ["kimi-k3"]

# Verified 15-entry CC BY 4.0 fallback snapshot matching https://docs.byesu.com/data/deprecations-2026.json
FALLBACK_DEPRECATIONS_FEED = {
    "schema_version": "2026-12-07",
    "license": "CC BY 4.0",
    "source": "https://docs.byesu.com/en/tools/deprecation-checker",
    "verified_at": "2026-12-07",
    "entries": [
        {
            "vendor": "OpenAI",
            "legacy_ids": ["gpt-5", "gpt-5-2025-08-07"],
            "action": "hard_shutdown_404",
            "effective_date": "2026-12-11",
            "official_replacement": "gpt-6.2-sol",
            "byesu_model": "gpt-6.2-sol",
            "breaking_changes": [
                "Replace max_tokens with max_completion_tokens (/v1/chat/completions) or max_output_tokens (/v1/responses)",
                "Remove temperature!=1, top_p, and reasoning.effort='none'|'minimal'",
                "Input >272,000 tokens triggers full-request 2x input ($4/1M) and 1.5x output ($15/1M) official tier",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["o3", "o3-2025-04-16"],
            "action": "hard_shutdown_404",
            "effective_date": "2026-12-11",
            "official_replacement": "gpt-6.2-sol",
            "byesu_model": "gpt-6.2-sol",
            "breaking_changes": [
                "Allocate >=16,384 max_completion_tokens / max_output_tokens so reasoning tokens do not starve visible output",
                "Keep agent history compaction <=260K tokens to avoid the 272K full-request pricing step",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["gpt-5-pro", "gpt-5-pro-2025-10-06", "o3-pro", "o3-pro-2025-06-10"],
            "action": "hard_shutdown_404",
            "effective_date": "2026-12-11",
            "official_replacement": "gpt-6.2-sol",
            "byesu_model": "gpt-6.2-sol",
            "breaking_changes": [
                "Requires /v1/responses endpoint with reasoning.mode='pro'",
                "Set HTTP read timeout >=180s or use SSE streaming",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["gpt-5-mini", "gpt-5-mini-2025-08-07"],
            "action": "hard_shutdown_404",
            "effective_date": "2026-12-11",
            "official_replacement": "gpt-6.1-terra",
            "byesu_model": "gpt-6.1-sol",
            "breaking_changes": [
                "Use max_completion_tokens or max_output_tokens instead of max_tokens",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["gpt-5-nano", "gpt-5-nano-2025-08-07"],
            "action": "hard_shutdown_404",
            "effective_date": "2026-12-11",
            "official_replacement": "gpt-6-luna",
            "byesu_model": "gpt-6-luna",
            "breaking_changes": [
                "Supports low-latency classification and extraction; official list rate $0.10/$0.50 per 1M tokens",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "Anthropic",
            "legacy_ids": ["claude-sonnet-4-5", "claude-sonnet-4-5-20250929"],
            "action": "retired_404",
            "effective_date": "2026-11-30",
            "official_replacement": "claude-sonnet-5-5",
            "byesu_model": "claude-sonnet-5-5",
            "breaking_changes": [
                "Already returning 404 not_found_error since 2026-11-30",
                "Check API version 2026-10-21 rules: omit simultaneous temperature + top_p and assistant prefill where unsupported",
            ],
            "official_source": "https://docs.anthropic.com/en/docs/about-claude/model-deprecations",
        },
        {
            "vendor": "Google",
            "legacy_ids": ["gemini-4-argon"],
            "action": "silent_reroute",
            "effective_date": "2026-12-15",
            "official_replacement": "gemini-4-carbon",
            "byesu_model": "gemini-4-carbon",
            "breaking_changes": [
                "Removed from Google AI Studio on 2026-12-15; API requests auto-route to gemini-4-carbon ($4/$20 Google list, higher thinking token spend) or migrate explicitly to gemini-4-neon ($3/$15 Google list) for lower latency",
                "Scale max_output_tokens (>=32,768) and HTTP read timeouts; prefer thinking_level over legacy thinking_budget",
            ],
            "official_source": "https://ai.google.dev/gemini-api/docs/deprecations",
        },
        {
            "vendor": "Google",
            "legacy_ids": ["gemini-2.5-pro", "gemini-2.5-pro-preview"],
            "action": "silent_reroute",
            "effective_date": "2026-12-01",
            "official_replacement": "gemini-3.8-flash",
            "byesu_model": "gemini-4-neon",
            "breaking_changes": [
                "Returns HTTP 200 without error while silently routing to gemini-3.8-flash (or migrate explicitly to gemini-4-neon / gemini-4-carbon for frontier reasoning)",
                "Note: gemini-3.8-flash promotional official rate ($0.75/$3.75) rises to $1.50/$7.50 on 2027-01-01",
            ],
            "official_source": "https://ai.google.dev/gemini-api/docs/deprecations",
        },
        {
            "vendor": "Google",
            "legacy_ids": ["gemini-2.5-flash"],
            "action": "silent_reroute",
            "effective_date": "2026-12-01",
            "official_replacement": "gemini-3.5-flash-lite",
            "byesu_model": "gemini-3.8-flash",
            "breaking_changes": [
                "Silently rerouted on Google's backend since 2026-12-01; pin explicit model ID to avoid formatting drift",
            ],
            "official_source": "https://ai.google.dev/gemini-api/docs/deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["gpt-image-1.5", "gpt-image-1.5-2025-12-16", "gpt-image-1-mini", "chatgpt-image-latest"],
            "action": "retired_404",
            "effective_date": "2026-12-01",
            "official_replacement": "gpt-image-2.6-sunburst",
            "byesu_model": "gpt-image-2.6",
            "breaking_changes": [
                "Returns 404 model_not_found since 2026-12-01; migrate image generation calls to gpt-image-2.6 or gpt-image-2.5",
                "Ensure API key or group includes media/image model access on /v1/images/generations",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "xAI",
            "legacy_ids": ["grok-imagine-image-quality", "grok-build-0.1"],
            "action": "silent_reroute",
            "effective_date": "2026-11-19",
            "official_replacement": "grok-4.7",
            "byesu_model": "grok-4.7",
            "breaking_changes": [
                "grok-build-0.1 reached EOL on 2026-11-19 (migrate coding workflows to grok-4.7 500K context)",
                "grok-imagine-image-quality auto-routes to grok-imagine-image-2.0 with quality='low'",
            ],
            "official_source": "https://docs.x.ai/docs/models",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["tts-1", "tts-1-hd", "gpt-4o-mini-tts"],
            "action": "hard_shutdown_404",
            "effective_date": "2027-01-06",
            "official_replacement": "gpt-realtime-2.1-mini",
            "byesu_model": None,
            "breaking_changes": [
                "Legacy speech synthesis endpoints retire on 2027-01-06",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": [
                "gpt-4o",
                "gpt-4o-2024-08-06",
                "gpt-4o-2024-11-20",
                "gpt-4o-mini",
                "gpt-4o-mini-2024-07-18",
                "gpt-4.1",
                "gpt-4.1-2025-04-14",
                "gpt-4.1-mini",
                "gpt-4.1-mini-2025-04-14",
            ],
            "action": "hard_shutdown_404",
            "effective_date": "2027-01-14",
            "official_replacement": "gpt-6-luna",
            "byesu_model": "gpt-6-luna",
            "breaking_changes": [
                "Context expands from 128K to 1.05M; verify structured output and prompt formatting before 2027-01-14",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
        {
            "vendor": "Anthropic",
            "legacy_ids": ["claude-opus-4-5", "claude-opus-4-5-20251101"],
            "action": "hard_shutdown_404",
            "effective_date": "2027-01-22",
            "official_replacement": "claude-opus-5-5",
            "byesu_model": "claude-opus-5-5",
            "breaking_changes": [
                "Migrate to claude-opus-5-5 prior to 2027-01-22 retirement",
            ],
            "official_source": "https://docs.anthropic.com/en/docs/about-claude/model-deprecations",
        },
        {
            "vendor": "OpenAI",
            "legacy_ids": ["gpt-image-2"],
            "action": "hard_shutdown_404",
            "effective_date": "2027-02-10",
            "official_replacement": "gpt-image-2.6-sunburst",
            "byesu_model": "gpt-image-2.5",
            "breaking_changes": [
                "OpenAI retires first-party gpt-image-2 on 2027-02-10; plan transition to newer image series",
            ],
            "official_source": "https://developers.openai.com/api/docs/deprecations",
        },
    ],
}

# Offline fallback snapshot for byesu://benchmarks/latest (CC BY 4.0)
FALLBACK_BENCHMARKS_FEED = {
    "week": "2026-11-23 -> 2026-11-29",
    "method": "https://byesu.com/benchmarks",
    "license": "https://creativecommons.org/licenses/by/4.0/",
    "attribution": "byesu (https://byesu.com/benchmarks)",
    "note": "cached_fallback_snapshot",
    "models": [
        {
            "model": "claude-opus-5-5",
            "provider": "Anthropic",
            "kind": "text",
            "success_rate": 99.99,
            "ttft_p50_s": 1.93,
            "ttft_p95_s": 5.32,
            "output_tokens_per_s": 139.9,
        },
        {
            "model": "claude-sonnet-5-5",
            "provider": "Anthropic",
            "kind": "text",
            "success_rate": 99.97,
            "ttft_p50_s": 1.90,
            "ttft_p95_s": 4.97,
            "output_tokens_per_s": 132.4,
        },
        {
            "model": "claude-haiku-5-5",
            "provider": "Anthropic",
            "kind": "text",
            "success_rate": 99.95,
            "ttft_p50_s": 0.94,
            "ttft_p95_s": 2.41,
            "output_tokens_per_s": 168.2,
        },
        {
            "model": "gpt-6.2-sol",
            "provider": "OpenAI",
            "kind": "text",
            "success_rate": 97.64,
            "ttft_p50_s": 6.32,
            "ttft_p95_s": 34.56,
            "output_tokens_per_s": 46.6,
        },
        {
            "model": "gpt-6.1-sol",
            "provider": "OpenAI",
            "kind": "text",
            "success_rate": 99.73,
            "ttft_p50_s": 3.58,
            "ttft_p95_s": 14.21,
            "output_tokens_per_s": 54.6,
        },
        {
            "model": "deepseek-v4-pro",
            "provider": "DeepSeek",
            "kind": "text",
            "success_rate": 99.90,
            "ttft_p50_s": 3.16,
            "ttft_p95_s": 14.50,
            "output_tokens_per_s": 86.6,
        },
        {
            "model": "gemini-4-argon",
            "provider": "Google",
            "kind": "text",
            "success_rate": 87.61,
            "ttft_p50_s": 11.06,
            "ttft_p95_s": 86.59,
            "output_tokens_per_s": 74.4,
        },
        {
            "model": "grok-4.7",
            "provider": "xAI",
            "kind": "text",
            "success_rate": 95.08,
            "ttft_p50_s": 3.18,
            "ttft_p95_s": 113.29,
            "output_tokens_per_s": 54.0,
        },
    ],
}

_FEED_CACHE = {}

ERROR_CATALOG = [
    ("no-available-channel-error", "no available channel group routing auto media glm kimi"),
    ("insufficient-quota-402-billing-errors", "402 insufficient quota balance cap billing"),
    ("claude-api-401-authentication-error", "claude 401 unauthorized authentication_error x-api-key bearer"),
    ("anthropic-api-403-permission-error", "anthropic claude 403 forbidden permission_error waf region"),
    ("claude-api-model-not-found-404", "claude 404 model not found not_found_error"),
    ("claude-api-400-messages-role-alternation", "claude 400 roles must alternate user assistant system"),
    ("claude-api-400-temperature-top-p-not-supported", "claude 400 temperature top_p top_k 2026-10-21 extra inputs"),
    ("claude-api-400-prompt-too-long", "claude 400 prompt is too long context window"),
    ("claude-api-400-prefill-not-supported", "claude 400 prefill assistant not supported"),
    ("claude-api-400-tool-choice-not-supported", "claude 400 forced tool_choice not supported"),
    ("claude-api-400-thinking-disabled-not-supported", "claude 400 thinking cannot be disabled"),
    ("claude-api-400-thinking-type-enabled-not-supported", "claude 400 thinking.type.enabled not supported"),
    ("claude-api-400-thinking-blocks-cannot-be-modified", "claude 400 thinking blocks cannot be modified signature"),
    ("claude-api-400-max-tokens-too-large", "claude 400 max_tokens too large"),
    ("claude-api-400-tool-use-without-tool-result", "claude 400 tool_use without tool_result"),
    ("claude-api-413-request-too-large", "claude 413 request too large payload"),
    ("claude-api-429-vs-529", "claude 429 rate limit vs 529 overloaded"),
    ("anthropic-api-error-529-overloaded", "anthropic 529 overloaded_error"),
    ("anthropic-api-timeout", "anthropic claude timeout 504"),
    ("streaming-connection-dropped", "sse stream disconnected dropped connection reset"),
    ("openai-api-401-invalid-api-key", "openai 401 invalid_api_key unauthorized bearer"),
    ("openai-api-404-model-not-found", "openai 404 model_not_found does not exist gpt-5 o3 retired"),
    ("openai-api-429-rate-limit-vs-quota", "openai 429 rate_limit_exceeded insufficient_quota"),
    ("openai-400-invalid-json-schema", "openai 400 invalid_json_schema structured outputs additionalProperties required strict"),
    ("openai-unsupported-parameter-max-tokens", "openai unsupported parameter max_tokens max_completion_tokens"),
    ("openai-reasoning-effort-unsupported-value", "openai reasoning_effort reasoning.effort unsupported"),
    ("openai-context-length-exceeded", "openai context_length_exceeded maximum context length"),
    ("openai-previous-response-not-found", "openai previous_response_id not found responses api"),
    ("gemini-api-429-resource-exhausted", "gemini 429 resource_exhausted quota"),
    ("gemini-api-400-invalid-argument", "gemini 400 invalid_argument"),
    ("gemini-api-404-model-not-found", "gemini 404 not_found v1beta models"),
    ("cursor-custom-base-url-errors", "cursor override openai base url verify 404 401 403 streaming"),
    ("claude-code-custom-base-url-errors", "claude code anthropic_base_url 404 v1/v1/messages auth"),
    ("codex-cli-custom-provider-errors", "codex cli config.toml wire_api provider errors"),
]

COMPARE_CATALOG = [
    ("claude-opus-5-5-vs-gpt-6-2", "claude opus 5.5 vs gpt 6.2 sol astra coding flagship"),
    ("gpt-6-2-vs-deepseek-v4", "gpt 6.2 sol astra vs deepseek v4 pro flash"),
    ("claude-sonnet-5-5-vs-deepseek-v4", "claude sonnet 5.5 vs deepseek v4 pro flash"),
    ("claude-opus-5-5-vs-gemini-4-argon", "claude opus 5.5 vs gemini 4 argon 1m multimodal"),
    ("cursor-vs-claude-code-vs-cline", "cursor vs claude code vs cline byok coding agent api"),
    ("claude-opus-5-5-vs-gpt-6-1-sol", "claude opus 5.5 vs gpt 6.1 sol"),
    ("claude-opus-5-5-vs-sonnet-5-5", "claude opus 5.5 vs sonnet 5.5"),
    ("gpt-6-1-sol-vs-gpt-6-astra", "gpt 6.1 sol vs gpt 6 astra"),
    ("image-video-api-pricing", "image generation api pricing gpt-image-2 nano banana 4k"),
    ("byesu-vs-openrouter", "byesu vs openrouter gateway fee caching"),
    ("openrouter-alternatives", "openrouter alternatives gateway comparison"),
    ("claude-code-api-gateways", "claude code third party api gateways messages"),
    ("byesu-vs-litellm", "byesu vs litellm"),
    ("byesu-vs-requesty", "byesu vs requesty"),
    ("byesu-vs-vercel-ai-gateway", "byesu vs vercel ai gateway"),
    ("byesu-vs-portkey", "byesu vs portkey"),
]

CLIENT_SLUGS = {
    "claude-code": "claude-cli",
    "claude-cli": "claude-cli",
    "codex": "codex-cli",
    "codex-cli": "codex-cli",
    "cursor": "cursor",
    "windsurf": "windsurf",
    "codeium": "windsurf",
    "zed": "zed",
    "trae": "trae",
    "cline": "cline",
    "aider": "aider",
    "continue": "continue",
    "kilo-code": "kilo-code",
    "kilocode": "kilo-code",
    "chatbox": "chatbox",
    "immersive-translate": "immersive-translate",
    "dify": "dify",
    "n8n": "n8n",
    "lobechat": "lobechat",
    "lobe-chat": "lobechat",
    "lobehub": "lobechat",
    "open-webui": "open-webui",
    "openwebui": "open-webui",
    "nextchat": "nextchat",
    "chatgpt-next-web": "nextchat",
    "sillytavern": "sillytavern",
    "silly-tavern": "sillytavern",
    "vercel-ai-sdk": "vercel-ai-sdk",
    "ai-sdk": "vercel-ai-sdk",
    "langchain": "langchain",
    "langgraph": "langgraph",
    "lang-graph": "langgraph",
    "openhands": "openhands",
    "open-hands": "openhands",
    "opendevin": "openhands",
    "goose": "goose",
    "block-goose": "goose",
    "neovim": "neovim",
    "nvim": "neovim",
    "avante": "neovim",
    "avante.nvim": "neovim",
    "codecompanion": "neovim",
    "codecompanion.nvim": "neovim",
    "openai-agents-sdk": "openai-agents-sdk",
    "openai-agents": "openai-agents-sdk",
    "crewai": "crewai",
    "crew-ai": "crewai",
    "autogen": "autogen",
    "ag2": "autogen",
    "llamaindex": "llamaindex",
    "llama-index": "llamaindex",
    "pydantic-ai": "pydantic-ai",
    "pydanticai": "pydantic-ai",
    "opencode": "opencode",
    "roo-code": "roo-code",
    "cherry-studio": "cherry-studio",
    "cc-switch": "cc-switch",
    "litellm": "litellm",
}

TOOLS = [
    {
        "name": "get_llm_benchmarks",
        "description": "Fetch live weekly real-traffic LLM API benchmarks (TTFT p50/p95, uptime, output tok/s, CC BY 4.0) from byesu.com/benchmarks/latest.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": "Optional substring filter for model ID (e.g. 'claude-opus', 'gpt-6', 'gemini', 'deepseek').",
                }
            },
        },
    },
    {
        "name": "audit_model_deprecations",
        "description": "Scan code snippets, .env files, LiteLLM YAML configs, or model IDs against verified 2026-2027 OpenAI/Anthropic/Google hard 404 shutdowns and silent backend reroutes (CC BY 4.0).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snippet": {
                    "type": "string",
                    "description": "Optional code/config/.env text or model ID (e.g. 'gpt-5-2025-08-07', 'gemini-2.5-pro', 'o3'). Omit to return the full deprecation feed.",
                }
            },
        },
    },
    {
        "name": "validate_strict_json_schema",
        "description": "Validate and auto-fix a JSON Schema for OpenAI Structured Outputs (strict: true) and Anthropic tool input_schema, preventing 400 invalid_json_schema errors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {
                    "type": "string",
                    "description": "JSON Schema string (raw schema, response_format wrapper, or tool definition) to validate and auto-patch.",
                }
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_verification_suite",
        "description": "Generate a zero-dependency 5-probe Python or curl verification script to audit any LLM API gateway's thinking signature, strict JSON schema, prompt cache hits, and SSE TTFT cadence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_url": {
                    "type": "string",
                    "description": "Gateway root URL (default 'https://byesu.com').",
                    "default": "https://byesu.com",
                },
                "model": {
                    "type": "string",
                    "description": "Model ID to verify (e.g. 'claude-opus-5-5', 'gpt-6.2-sol', 'gemini-4-carbon').",
                    "default": "claude-opus-5-5",
                },
                "runner": {
                    "type": "string",
                    "enum": ["python", "curl"],
                    "default": "python",
                },
            },
        },
    },
    {
        "name": "lookup_api_error",
        "description": "Look up a code-level API troubleshooting guide (34 guides for Claude, OpenAI, Gemini, Cursor, Claude Code, Codex) and return clean Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Error message snippet or HTTP status code (e.g. '529 overloaded', 'temperature 400', '429 rate_limit_exceeded').",
                },
                "lang": {
                    "type": "string",
                    "enum": ["en", "zh", "ru", "ja", "fr", "vi"],
                    "default": "en",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "compare_models",
        "description": "Fetch side-by-side LLM, coding client, or gateway comparisons (specs, official list rates, real production TTFT/uptime) as clean Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Models, clients, or gateways to compare (e.g. 'opus 5.5 vs gpt 6.2', 'gpt 6.2 vs deepseek v4', 'cursor vs claude code vs cline', 'openrouter', 'image pricing').",
                },
                "lang": {
                    "type": "string",
                    "enum": ["en", "zh", "ru", "ja", "fr", "vi"],
                    "default": "en",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_client_setup",
        "description": "Fetch setup instructions for connecting an AI coding, workflow, SDK, or desktop client (cursor, windsurf, zed, trae, cline, roo-code, openhands, goose, neovim, aider, continue, kilo-code, dify, n8n, lobechat, open-webui, nextchat, sillytavern, vercel-ai-sdk, langgraph, langchain, openai-agents-sdk, crewai, autogen, llamaindex, pydantic-ai, chatbox, immersive-translate, claude-code, codex, opencode, cherry-studio, cc-switch, litellm) to byesu.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client": {"type": "string", "description": "Client or SDK name (e.g. 'cursor', 'cline', 'dify', 'n8n', 'lobechat', 'vercel-ai-sdk', 'langchain', 'claude-code')."},
                "lang": {"type": "string", "enum": ["en", "zh", "ru", "ja", "fr", "vi"], "default": "en"},
            },
            "required": ["client"],
        },
    },
    {
        "name": "get_gateway_overview",
        "description": "Fetch byesu AI API gateway overview, endpoints, groups, and machine-readable agent discovery metadata.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "analyze_cache_trace",
        "description": "Analyze Anthropic /v1/messages, OpenAI /v1/chat/completions or /v1/responses, DeepSeek, or Claude Code usage logs (JSON, JSONL, or console text) to detect 5m TTL thrashing, stripped cache_control, prefix mutations, and 0.1x prompt cache savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_text": {
                    "type": "string",
                    "description": "Usage trace as JSON array, JSONL lines, single usage JSON object, or console/log text containing token counters.",
                }
            },
            "required": ["trace_text"],
        },
    },
    {
        "name": "scan_codebase_deprecations",
        "description": "Audit multi-file codebases (.env, YAML, JSON, TOML, Python, TS/JS, Go, Shell) or snippets for 2026-2027 retired/rerouted LLM models (Dec 11 GPT-5/o3 shutdown, Dec 15 gemini-4-argon reroute, etc.) and parameter traps (max_tokens on GPT-6/reasoning, speed='fast' on claude-opus-4-8), returning line-numbered findings and replacement diffs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "description": "Optional array of {'path': str, 'content': str} file objects to scan.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Relative or absolute file path."},
                            "content": {"type": "string", "description": "UTF-8 file content."},
                        },
                        "required": ["path", "content"],
                    },
                },
                "snippet": {
                    "type": "string",
                    "description": "Optional single .env, config.yaml, or source snippet to scan.",
                },
                "strict": {
                    "type": "boolean",
                    "description": "If true, fails strict status when any retired/rerouted model or parameter trap is detected.",
                    "default": False,
                },
            },
        },
    },
    {
        "name": "generate_upstream_peering_config",
        "description": "Generate ready-to-paste B2B upstream channel peering definitions for New-API, One-API, and LiteLLM (native Anthropic Type 14 /v1/messages, OpenAI Type 1 /v1, isolated media/Glm/Kimi token groups, router_settings, and smoke-test curl commands).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {
                    "type": "string",
                    "enum": ["new-api", "one-api", "litellm", "all"],
                    "default": "all",
                    "description": "Target downstream gateway platform (default 'all').",
                },
                "families": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["claude", "openai", "gemini", "grok_deepseek", "image_4k", "glm_kimi"],
                    },
                    "description": "Optional subset of model families to peer (default: all 6 families).",
                },
                "region": {
                    "type": "string",
                    "enum": ["global", "cn", "ru"],
                    "default": "global",
                    "description": "Upstream endpoint region: 'global' (byesu.com), 'cn' (byesu.si), or 'ru' (ru.byesu.com).",
                },
            },
        },
    },
    {
        "name": "estimate_multimodal_4k_batch",
        "description": "Compute exact Vision Input Tile & Token Breakdown across Claude 5.5 (1568px / 1.15MP scaling & 0.1x multi-turn cache_control), GPT-6.2 (low vs high 512px tiles), and Gemini 4 (384px / 768px 258-token crops), plus 4K/8K flat-rate batch image generation TCO ($0.007-$0.010/img on media group vs $0.16-$0.24/img official 4K tiers).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {
                    "type": "integer",
                    "default": 2048,
                    "description": "Image width in pixels (default 2048).",
                },
                "height": {
                    "type": "integer",
                    "default": 2048,
                    "description": "Image height in pixels (default 2048).",
                },
                "image_count": {
                    "type": "integer",
                    "default": 1000,
                    "description": "Batch image count for vision token totals and 4K generation TCO (default 1000).",
                },
                "vision_turns": {
                    "type": "integer",
                    "default": 1,
                    "description": "Number of conversation turns referencing the image(s) to simulate 0.1x cached vision reads on turns 2..N (default 1).",
                },
            },
        },
    },
    {
        "name": "generate_failover_router_config",
        "description": "Generate production multi-model failover & TTFT circuit-breaker artifacts in LiteLLM YAML, zero-dep Python (native /v1/messages preserving 0.1x cache_control -> /v1/chat/completions fallback), and TypeScript fetch (AbortController TTFT deadline + jittered backoff).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {
                    "type": "string",
                    "enum": [
                        "coding_agent_ha",
                        "deep_reasoning",
                        "high_throughput",
                        "dec_2026_migration_shield",
                    ],
                    "default": "coding_agent_ha",
                    "description": "Routing preset profile (default 'coding_agent_ha').",
                },
                "primary_model": {
                    "type": "string",
                    "description": "Optional primary model ID override.",
                },
                "fallback_models": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional ordered fallback model ID list override.",
                },
                "ttft_timeout_ms": {
                    "type": "integer",
                    "default": 6000,
                    "description": "First-token / response-header circuit-breaker timeout in milliseconds (default 6000).",
                },
                "max_retries": {
                    "type": "integer",
                    "default": 2,
                    "description": "Max per-model retries on HTTP 429/502/503/524/529 or timeout before advancing fallback chain (default 2).",
                },
                "preserve_prompt_cache": {
                    "type": "boolean",
                    "default": True,
                    "description": "Route Claude models over native /v1/messages with cache_control (0.1x cache reads) before failing over to /v1/chat/completions (default true).",
                },
                "region": {
                    "type": "string",
                    "enum": ["global", "cn", "ru"],
                    "default": "global",
                    "description": "Gateway region: 'global' (byesu.com), 'cn' (byesu.si), or 'ru' (ru.byesu.com).",
                },
            },
        },
    },
    {
        "name": "diagnose_agent_env",
        "description": "Diagnose coding agent .env, shell exports, Claude Code settings.json, Codex config.toml, Cursor/Cline JSON, or curl snippets (masking sk-*** secrets) for ANTHROPIC_BASE_URL trailing /v1, OPENAI_BASE_URL missing /v1, dual Anthropic auth conflicts, proxy hijacks, image models used as chat models, retired/invalid model IDs, and /v1/messages max_tokens or temperature/top_p traps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config_text": {
                    "type": "string",
                    "description": "Raw .env, shell exports, Claude Code settings.json, Codex config.toml, Cursor/Cline JSON, or curl snippet (any sk-... tokens are automatically masked as sk-***).",
                },
                "client": {
                    "type": "string",
                    "enum": ["auto", "claude-code", "cursor", "codex", "cline", "openai-sdk"],
                    "default": "auto",
                    "description": "Target client hint (default 'auto').",
                },
                "region": {
                    "type": "string",
                    "enum": ["global", "cn", "ru"],
                    "default": "global",
                    "description": "Gateway region for clean replacement configs: 'global' (https://byesu.com), 'cn' (https://byesu.si), or 'ru' (https://ru.byesu.com).",
                },
            },
            "required": ["config_text"],
        },
    },
    {
        "name": "simulate_batch_vs_cache_roi",
        "description": "Simulate Async 24h Batch API (0.50x flat) vs Real-Time Sync 0.1x Prompt Caching (1.25x 5m/30m or 2.0x 1h write + 0.1x cached read + 5x output weight): returns exact effective input & blended total multipliers, shared-prefix break-even thresholds, latency SLA comparison (~1-2s streaming TTFT vs up to 24h batch queue), honest verdict on when Batch vs 0.1x Cache wins, and native /v1/messages cache_control snippets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shared_prefix_ratio": {
                    "type": "number",
                    "default": 0.75,
                    "description": "Fraction of each prompt that is a byte-identical shared static prefix (0.10-0.95, or 10-95 percentage; default 0.75).",
                },
                "request_count": {
                    "type": "integer",
                    "default": 100,
                    "description": "Number of requests sharing the static prefix within the active TTL window (5-5000, default 100).",
                },
                "cache_hit_rate": {
                    "type": "number",
                    "default": 0.88,
                    "description": "Cache read hit rate across follow-up requests after the initial cold write (0.20-0.98, or 20-98 percentage; default 0.88).",
                },
                "cache_mode": {
                    "type": "string",
                    "enum": ["anthropic_5m", "anthropic_1h", "openai_30m"],
                    "default": "anthropic_5m",
                    "description": "Provider cache mechanics preset: 'anthropic_5m' (1.25x write / 0.1x read), 'anthropic_1h' (2.0x write / 0.1x read), or 'openai_30m' (GPT-5.6+/6.2 30m cache, 1.25x write / 0.1x read).",
                },
                "output_to_input_ratio": {
                    "type": "number",
                    "default": 0.2,
                    "description": "Average output-to-input token ratio (0.05-1.0, default 0.2), weighted at 5x input units per output token.",
                },
            },
        },
    },
]

RESOURCES = [
    {
        "uri": "byesu://gateway/endpoints",
        "name": "Byesu Gateway Endpoints & Token Groups",
        "description": "Global, CN, and RU OpenAI & Anthropic base URLs, token groups (auto/media/Glm/Kimi), and diagnostic CLI one-liners.",
        "mimeType": "application/json",
    },
    {
        "uri": "byesu://deprecations/2026",
        "name": "2026-2027 Multi-Vendor LLM Deprecation & Reroute Dataset",
        "description": "Verified CC BY 4.0 OpenAI, Anthropic, Google, and xAI model shutdown and silent backend reroute schedule.",
        "mimeType": "application/json",
    },
    {
        "uri": "byesu://benchmarks/latest",
        "name": "Weekly 46-Model Production TTFT & Uptime Snapshot",
        "description": "Live/cached weekly real-traffic TTFT p50/p95, success rate, and output tok/s dataset (CC BY 4.0).",
        "mimeType": "application/json",
    },
]

PROMPTS = [
    {
        "name": "audit-repo-deprecations",
        "description": "Scan a repository's .env, YAML/JSON configs, and source files for 2026-2027 model shutdowns, silent reroutes, and parameter traps via scan_codebase_deprecations.",
        "arguments": [
            {
                "name": "target_paths",
                "description": "Optional comma-separated files or folders to inspect (e.g. '.env,config.yaml,src/').",
                "required": False,
            },
            {
                "name": "strict",
                "description": "Set 'true' for CI-grade zero-tolerance audit.",
                "required": False,
            },
        ],
    },
    {
        "name": "diagnose-gateway-error",
        "description": "Diagnose an HTTP 4xx/5xx LLM API or gateway error and fetch the matching code-level fix.",
        "arguments": [
            {
                "name": "status_code",
                "description": "HTTP status code returned by the endpoint (e.g. '400', '401', '404', '429', '529').",
                "required": True,
            },
            {
                "name": "error_message",
                "description": "Error message or response body snippet (e.g. 'no available channel', 'invalid_json_schema', 'max_tokens').",
                "required": True,
            },
        ],
    },
    {
        "name": "configure-b2b-upstream",
        "description": "Generate ready-to-paste upstream peering channel configs for New-API, One-API, or LiteLLM via generate_upstream_peering_config.",
        "arguments": [
            {
                "name": "platform",
                "description": "Target gateway platform: 'new-api', 'one-api', 'litellm', or 'all'.",
                "required": False,
            },
            {
                "name": "region",
                "description": "Optional upstream region: 'global' (byesu.com), 'cn' (byesu.si), or 'ru' (ru.byesu.com).",
                "required": False,
            },
        ],
    },
]


def _http_get(url, accept="application/json", timeout=20):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _get_cached_json_feed(url, fallback, ttl_sec=300, timeout=5):
    now = time.time()
    cached = _FEED_CACHE.get(url)
    if cached and (now - cached[0]) < ttl_sec:
        return cached[1], "cached_remote"
    try:
        raw = _http_get(url, accept="application/json", timeout=timeout)
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            _FEED_CACHE[url] = (now, parsed)
            return parsed, "remote"
    except Exception:
        pass
    if cached:
        return cached[1], "stale_cache"
    return copy.deepcopy(fallback), "embedded_fallback"


def _get_deprecations_feed():
    return _get_cached_json_feed(DEPRECATIONS_FEED_URL, FALLBACK_DEPRECATIONS_FEED)


def _get_benchmarks_feed():
    return _get_cached_json_feed(BENCHMARKS_FEED_URL, FALLBACK_BENCHMARKS_FEED)


def _lang_prefix(lang):
    return "" if lang == "zh" else f"/{lang}"


def _match_catalog(query, catalog):
    tokens = [t for t in query.lower().replace("/", " ").replace("_", " ").replace("-", " ").split() if t]
    best_slug, best_score = None, 0
    for slug, kw in catalog:
        hay = (slug.replace("-", " ") + " " + kw).lower()
        score = sum(2 if t in slug.replace("-", " ").split() else (1 if t in hay else 0) for t in tokens)
        if score > best_score:
            best_slug, best_score = slug, score
    return best_slug


def match_error_slug(query):
    return _match_catalog(query, ERROR_CATALOG)


def match_compare_slug(query):
    return _match_catalog(query, COMPARE_CATALOG)


_UNSUPPORTED_STRICT_BOUNDS = (
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "patternProperties",
)


def _make_nullable_type(node):
    t = node.get("type")
    if isinstance(t, str) and t != "null":
        node["type"] = [t, "null"]
    elif isinstance(t, list) and "null" not in t:
        node["type"] = list(t) + ["null"]
    elif "anyOf" in node and isinstance(node["anyOf"], list):
        if not any(isinstance(b, dict) and b.get("type") == "null" for b in node["anyOf"]):
            node["anyOf"].append({"type": "null"})


def lint_and_fix_strict_schema(payload):
    doc = copy.deepcopy(payload)
    # Unwrap response_format or tools[].input_schema if passed wrapped
    root = doc
    if isinstance(doc, dict) and doc.get("type") == "json_schema" and isinstance(doc.get("json_schema"), dict):
        root = doc["json_schema"].get("schema", doc["json_schema"])
    elif isinstance(doc, dict) and isinstance(doc.get("input_schema"), dict):
        root = doc["input_schema"]
    elif isinstance(doc, dict) and isinstance(doc.get("parameters"), dict):
        root = doc["parameters"]

    issues = []

    if not isinstance(root, dict) or root.get("type") != "object":
        issues.append({"path": "$", "rule": "root_object", "message": "Root schema must set \"type\": \"object\"."})
        if isinstance(root, dict):
            root["type"] = "object"

    def walk(node, path):
        if not isinstance(node, dict):
            return
        if "oneOf" in node and isinstance(node["oneOf"], list):
            issues.append({"path": path, "rule": "oneOf_unsupported", "message": "OpenAI strict mode rejects oneOf; converted to anyOf."})
            node["anyOf"] = node.pop("oneOf")

        removed_hints = []
        for kw in _UNSUPPORTED_STRICT_BOUNDS:
            if kw in node:
                val = node.pop(kw)
                issues.append({"path": path, "rule": f"unsupported_{kw}", "message": f"Strict mode rejects '{kw}'; moved constraint into description."})
                removed_hints.append(f"{kw}={val}")
        if removed_hints:
            existing_desc = str(node.get("description") or "").strip()
            suffix = "Constraints: " + ", ".join(removed_hints)
            node["description"] = f"{existing_desc} ({suffix})".strip() if existing_desc else suffix

        is_obj = node.get("type") == "object" or (isinstance(node.get("type"), list) and "object" in node["type"]) or isinstance(node.get("properties"), dict)
        if is_obj:
            if node.get("additionalProperties") is not False:
                issues.append({"path": path, "rule": "additionalProperties_false", "message": "Every object schema must set \"additionalProperties\": false."})
                node["additionalProperties"] = False
            props = node.get("properties")
            if isinstance(props, dict):
                orig_req = set(node.get("required") or [])
                all_keys = list(props.keys())
                missing_req = [k for k in all_keys if k not in orig_req]
                if missing_req or "required" not in node:
                    issues.append(
                        {
                            "path": path,
                            "rule": "required_all_properties",
                            "message": f"All property keys must appear in required (made optional keys nullable: {missing_req}).",
                        }
                    )
                    for k in missing_req:
                        if isinstance(props.get(k), dict):
                            _make_nullable_type(props[k])
                    node["required"] = all_keys
                for k, child in props.items():
                    walk(child, f"{path}/properties/{k}")

        if isinstance(node.get("items"), dict):
            walk(node["items"], f"{path}/items")
        for defs_key in ("$defs", "definitions"):
            if isinstance(node.get(defs_key), dict):
                for k, child in node[defs_key].items():
                    walk(child, f"{path}/{defs_key}/{k}")
        for comb_key in ("anyOf", "allOf"):
            if isinstance(node.get(comb_key), list):
                for idx, branch in enumerate(node[comb_key]):
                    walk(branch, f"{path}/{comb_key}/{idx}")

    walk(root, "$")
    return {
        "valid": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
        "fixed_schema": doc,
        "web_tool": "https://docs.byesu.com/en/tools/json-schema-validator",
    }


def build_verification_suite(base_url="https://byesu.com", model="claude-opus-5-5", runner="python"):
    clean_root = re.sub(r"/v1/?$", "", (base_url or "https://byesu.com").strip().rstrip("/"))
    is_claude = model.lower().startswith("claude")
    if runner == "curl":
        msg_probe = (
            f'# Probe 1: Native Anthropic /v1/messages thinking signature check\n'
            f'curl -sS "{clean_root}/v1/messages" \\\n'
            f'  -H "Authorization: Bearer $API_KEY" -H "anthropic-version: 2023-06-01" -H "Content-Type: application/json" \\\n'
            f'  -d \'{{"model":"{model}","max_tokens":1024,"thinking":{{"type":"adaptive"}},"messages":[{{"role":"user","content":"Compute 37*43 and reply concisely."}}]}}\' | python3 -m json.tool\n'
            if is_claude
            else f'# Probe 1: Reasoning & model echo check\n'
            f'curl -sS "{clean_root}/v1/chat/completions" \\\n'
            f'  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \\\n'
            f'  -d \'{{"model":"{model}","max_completion_tokens":512,"messages":[{{"role":"user","content":"Compute 37*43 and reply with the integer."}}]}}\' | python3 -m json.tool\n'
        )
        return (
            f"#!/usr/bin/env bash\n"
            f"# 5-Probe LLM API Gateway Verification Suite ({clean_root} | {model})\n"
            f"# Interactive UI & Docs: https://docs.byesu.com/en/tools/api-verifier\n"
            f"# Live TTFT Baseline:    https://byesu.com/benchmarks\n"
            f"set -euo pipefail\n"
            f': "${{API_KEY:?Export API_KEY=sk-... before running}}"\n\n'
            f"{msg_probe}\n"
            f'# Probe 2: Strict JSON Schema fidelity\n'
            f'curl -sS "{clean_root}/v1/chat/completions" \\\n'
            f'  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \\\n'
            f'  -d \'{{"model":"{model}","max_completion_tokens":256,"messages":[{{"role":"user","content":"Extract name=Ada and year=1815"}}],"response_format":{{"type":"json_schema","json_schema":{{"name":"check","strict":true,"schema":{{"type":"object","properties":{{"name":{{"type":"string"}},"year":{{"type":"integer"}}}},"required":["name","year"],"additionalProperties":false}}}}}}}}\' | python3 -m json.tool\n\n'
            f'# Probe 3 & 4: Prompt Cache hit counter + SSE TTFT streaming cadence\n'
            f'curl -N -w "\\nTTFT_s=%{{time_starttransfer}} Total_s=%{{time_total}}\\n" -sS "{clean_root}/v1/chat/completions" \\\n'
            f'  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \\\n'
            f'  -d \'{{"model":"{model}","stream":true,"max_completion_tokens":128,"messages":[{{"role":"user","content":"Count 1 to 5."}}]}}\'\n'
        )

    return (
        f'#!/usr/bin/env python3\n'
        f'"""Zero-dependency 5-Probe LLM API Gateway Verifier ({clean_root} | {model}).\n'
        f'Web UI: https://docs.byesu.com/en/tools/api-verifier | Benchmarks: https://byesu.com/benchmarks\n'
        f'Usage:  API_KEY=sk-... python3 verify_gateway.py\n'
        f'"""\n'
        f'import json, os, sys, time, urllib.request\n\n'
        f'ROOT = {json.dumps(clean_root)}\n'
        f'MODEL = {json.dumps(model)}\n'
        f'KEY = os.environ.get("API_KEY") or os.environ.get("BYESU_API_KEY") or ""\n'
        f'if not KEY:\n'
        f'    sys.exit("Set API_KEY=sk-... before running.")\n\n'
        f'def post(path, payload, extra_headers=None):\n'
        f'    headers = {{"Authorization": f"Bearer {{KEY}}", "Content-Type": "application/json"}}\n'
        f'    if extra_headers:\n'
        f'        headers.update(extra_headers)\n'
        f'    req = urllib.request.Request(ROOT + path, data=json.dumps(payload).encode(), headers=headers)\n'
        f'    with urllib.request.urlopen(req, timeout=90) as r:\n'
        f'        return json.loads(r.read().decode())\n\n'
        f'# 1. Thinking / Model Identity Probe\n'
        + (
            'r1 = post("/v1/messages", {"model": MODEL, "max_tokens": 1024, "thinking": {"type": "adaptive"}, "messages": [{"role": "user", "content": "Compute 37*43."}]}, {"anthropic-version": "2023-06-01"})\n'
            'sigs = [b.get("signature") for b in r1.get("content", []) if b.get("type") == "thinking" and b.get("signature")]\n'
            'print("[Probe 1] Native thinking signature present:", bool(sigs), "| model:", r1.get("model"))\n\n'
            if is_claude
            else 'r1 = post("/v1/chat/completions", {"model": MODEL, "max_completion_tokens": 256, "messages": [{"role": "user", "content": "Compute 37*43 and include 1591."}]})\n'
            'print("[Probe 1] Model echo & math check:", "1591" in json.dumps(r1), "| model:", r1.get("model"))\n\n'
        )
        + '# 2. Strict JSON Schema Fidelity Probe\n'
        'schema = {"type": "object", "properties": {"product": {"type": "string"}, "code": {"type": "integer"}}, "required": ["product", "code"], "additionalProperties": False}\n'
        'r2 = post("/v1/chat/completions", {"model": MODEL, "max_completion_tokens": 256, "messages": [{"role": "user", "content": "Return product=Gateway and code=200"}], "response_format": {"type": "json_schema", "json_schema": {"name": "probe", "strict": True, "schema": schema}}})\n'
        'parsed = json.loads(r2["choices"][0]["message"]["content"])\n'
        'print("[Probe 2] Strict JSON Schema valid:", set(parsed.keys()) == {"product", "code"})\n\n'
        '# 3. Prompt Cache Counter Probe (>=2,200-token prefix)\n'
        'prefix = "Protocol specification clause: verify deterministic token accounting across turns. " * 220\n'
        '_ = post("/v1/chat/completions", {"model": MODEL, "max_completion_tokens": 32, "messages": [{"role": "system", "content": prefix}, {"role": "user", "content": "Reply OK 1"}]})\n'
        'r3 = post("/v1/chat/completions", {"model": MODEL, "max_completion_tokens": 32, "messages": [{"role": "system", "content": prefix}, {"role": "user", "content": "Reply OK 2"}]})\n'
        'cached = (r3.get("usage", {}).get("prompt_tokens_details") or {}).get("cached_tokens", 0)\n'
        'print("[Probe 3] Cached prompt tokens on turn 2:", cached)\n\n'
        '# 4 & 5. True SSE Streaming TTFT & Cadence + Token Usage Invariant\n'
        'req = urllib.request.Request(ROOT + "/v1/chat/completions", data=json.dumps({"model": MODEL, "stream": True, "max_completion_tokens": 128, "messages": [{"role": "user", "content": "List 5 prime numbers."}]}).encode(), headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})\n'
        't0, first_ms, stamps = time.perf_counter(), None, []\n'
        'with urllib.request.urlopen(req, timeout=90) as resp:\n'
        '    for raw_line in resp:\n'
        '        if raw_line.startswith(b"data: ") and not raw_line.startswith(b"data: [DONE]"):\n'
        '            now_ms = round((time.perf_counter() - t0) * 1000, 1)\n'
        '            first_ms = now_ms if first_ms is None else first_ms\n'
        '            stamps.append(now_ms)\n'
        'print(f"[Probe 4 & 5] TTFT={first_ms}ms | SSE chunks={len(stamps)} | progressive={len(set(stamps)) > 1}")\n'
    )


def scan_deprecations(snippet, feed):
    entries = feed.get("entries") or []
    text = (snippet or "").strip()
    if not text:
        return {
            "verified_at": feed.get("verified_at"),
            "license": feed.get("license", "CC BY 4.0"),
            "source": feed.get("source", "https://docs.byesu.com/en/tools/deprecation-checker"),
            "entries": entries,
        }
    matches = []
    for entry in entries:
        hit_ids = []
        for legacy_id in entry.get("legacy_ids") or []:
            pattern = r"(?<![a-zA-Z0-9_.-])" + re.escape(legacy_id) + r"(?![a-zA-Z0-9_.-])"
            if re.search(pattern, text, flags=re.IGNORECASE):
                hit_ids.append(legacy_id)
        if hit_ids:
            matches.append(
                {
                    "matched_ids": hit_ids,
                    "vendor": entry.get("vendor"),
                    "action": entry.get("action"),
                    "effective_date": entry.get("effective_date"),
                    "official_replacement": entry.get("official_replacement"),
                    "byesu_model": entry.get("byesu_model"),
                    "breaking_changes": entry.get("breaking_changes") or [],
                    "official_source": entry.get("official_source"),
                }
            )
    return {
        "verified_at": feed.get("verified_at"),
        "license": feed.get("license", "CC BY 4.0"),
        "source": feed.get("source", "https://docs.byesu.com/en/tools/deprecation-checker"),
        "matched_count": len(matches),
        "matches": matches,
    }


_MAX_TOKENS_PARAM_RE = re.compile(r"(?<![A-Za-z0-9_])(?:openai_)?max_tokens(?![A-Za-z0-9_])", re.IGNORECASE)
_GPT6_OR_REASONING_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(?:gpt-6(?:\.[0-9]+)?-[a-z0-9-]+|o[134](?:-[a-z0-9-]+)?)(?![A-Za-z0-9_.-])",
    re.IGNORECASE,
)
_OPUS_48_RE = re.compile(r"(?<![A-Za-z0-9_.-])claude-opus-4[-.]8(?![A-Za-z0-9_.-])", re.IGNORECASE)
_SPEED_FAST_RE = re.compile(r"""(?<![A-Za-z0-9_])["']?speed["']?\s*[:=]\s*["']fast["']""", re.IGNORECASE)


def _build_strict_model_matcher(entries):
    id_to_entry = {}
    canonical_case = {}
    for entry in entries:
        for mid in entry.get("legacy_ids") or []:
            if isinstance(mid, str) and mid:
                low = mid.lower()
                id_to_entry[low] = entry
                canonical_case[low] = mid
    sorted_ids = sorted(canonical_case.values(), key=lambda s: (-len(s), s))
    if not sorted_ids:
        return None, id_to_entry, canonical_case
    alternation = "|".join(re.escape(mid) for mid in sorted_ids)
    pattern = re.compile(r"(?<![A-Za-z0-9_.-])(" + alternation + r")(?![A-Za-z0-9_.-])", re.IGNORECASE)
    return pattern, id_to_entry, canonical_case


def scan_codebase_deprecations(files=None, snippet=None, strict=False, feed=None, feed_source=None):
    if feed is None:
        feed, feed_source = _get_deprecations_feed()
    entries = feed.get("entries") or []
    model_re, id_to_entry, canonical_case = _build_strict_model_matcher(entries)

    targets = []
    if isinstance(files, list):
        for idx, f_obj in enumerate(files):
            if isinstance(f_obj, dict):
                fpath = str(f_obj.get("path") or f"file_{idx + 1}")
                fcontent = str(f_obj.get("content") or "")
                targets.append({"path": fpath, "content": fcontent})
    if isinstance(snippet, str) and snippet.strip():
        targets.append({"path": "<snippet>", "content": snippet})

    findings = []
    parameter_warnings = []
    replacement_diffs = []

    for target in targets:
        fpath = target["path"]
        text = target["content"]
        lines = text.splitlines()
        uses_responses_api = "/v1/responses" in text or "responses.create" in text
        replacement_param = "max_output_tokens" if uses_responses_api else "max_completion_tokens"

        file_findings = []
        diff_hunks = []

        for line_no, raw_line in enumerate(lines, start=1):
            seen_on_line = set()
            updated_line = raw_line
            if model_re is not None:
                for m in model_re.finditer(raw_line):
                    hit_raw = m.group(1)
                    low = hit_raw.lower()
                    canon_id = canonical_case.get(low, hit_raw)
                    if canon_id in seen_on_line:
                        continue
                    seen_on_line.add(canon_id)
                    entry = id_to_entry[low]
                    target_model = entry.get("byesu_model") or entry.get("official_replacement")
                    single_re = re.compile(
                        r"(?<![A-Za-z0-9_.-])" + re.escape(hit_raw) + r"(?![A-Za-z0-9_.-])",
                        re.IGNORECASE,
                    )
                    if target_model:
                        updated_line = single_re.sub(target_model, updated_line)
                    line_suggested = single_re.sub(target_model, raw_line) if target_model else raw_line
                    file_findings.append(
                        {
                            "file": fpath,
                            "line": line_no,
                            "model": canon_id,
                            "vendor": entry.get("vendor"),
                            "action": entry.get("action"),
                            "effective_date": entry.get("effective_date"),
                            "official_replacement": entry.get("official_replacement"),
                            "byesu_model": entry.get("byesu_model"),
                            "breaking_changes": entry.get("breaking_changes") or [],
                            "official_source": entry.get("official_source"),
                            "original_line": raw_line.strip(),
                            "suggested_line": line_suggested.strip(),
                            "diff": f"@@ -{line_no},1 +{line_no},1 @@\n-{raw_line}\n+{line_suggested}",
                        }
                    )
            if updated_line != raw_line:
                diff_hunks.append(f"@@ -{line_no},1 +{line_no},1 @@\n-{raw_line}\n+{updated_line}")

        findings.extend(file_findings)

        has_openai_migration = any(f.get("vendor") == "OpenAI" for f in file_findings)
        if has_openai_migration or _GPT6_OR_REASONING_RE.search(text):
            for line_no, raw_line in enumerate(lines, start=1):
                m_tok = _MAX_TOKENS_PARAM_RE.search(raw_line)
                if m_tok:
                    patched = _MAX_TOKENS_PARAM_RE.sub(replacement_param, raw_line)
                    parameter_warnings.append(
                        {
                            "file": fpath,
                            "line": line_no,
                            "trap": "max_tokens_on_gpt6_or_reasoning",
                            "parameter": m_tok.group(0),
                            "replacement_parameter": replacement_param,
                            "message": (
                                "GPT-6 and OpenAI reasoning models reject max_tokens with HTTP 400; "
                                "use max_completion_tokens (/v1/chat/completions) or max_output_tokens (/v1/responses)."
                            ),
                            "original_line": raw_line.strip(),
                            "suggested_line": patched.strip(),
                        }
                    )
                    diff_hunks.append(f"@@ -{line_no},1 +{line_no},1 @@\n-{raw_line}\n+{patched}")

        if _OPUS_48_RE.search(text):
            for line_no, raw_line in enumerate(lines, start=1):
                if _SPEED_FAST_RE.search(raw_line):
                    parameter_warnings.append(
                        {
                            "file": fpath,
                            "line": line_no,
                            "trap": "opus_4_8_speed_fast_removed",
                            "parameter": 'speed: "fast"',
                            "replacement_parameter": None,
                            "message": (
                                "Anthropic removed speed='fast' on claude-opus-4-8 (Nov 30, 2026); "
                                "remove the speed parameter or migrate to claude-opus-5-5."
                            ),
                            "original_line": raw_line.strip(),
                        }
                    )

        if diff_hunks:
            replacement_diffs.append(
                {
                    "file": fpath,
                    "diff": f"--- a/{fpath}\n+++ b/{fpath}\n" + "\n".join(diff_hunks),
                }
            )

    hard_404_count = sum(1 for f in findings if f.get("action") in ("hard_shutdown_404", "retired_404"))
    reroute_count = sum(1 for f in findings if f.get("action") == "silent_reroute")
    has_blocking = bool(findings or parameter_warnings)
    strict_bool = bool(strict)
    strict_passed = not (strict_bool and has_blocking)

    return {
        "schema_version": feed.get("schema_version") or feed.get("verified_at") or "2026-12-07",
        "feed_source": feed_source or "embedded_fallback",
        "license": feed.get("license", "CC BY 4.0"),
        "scanned_files": len(targets),
        "strict": strict_bool,
        "strict_passed": strict_passed,
        "exit_code": 0 if strict_passed else 1,
        "summary": {
            "total_model_findings": len(findings),
            "hard_shutdown_or_retired_404": hard_404_count,
            "silent_reroute": reroute_count,
            "parameter_warnings": len(parameter_warnings),
        },
        "findings": findings,
        "parameter_warnings": parameter_warnings,
        "replacement_diffs": replacement_diffs,
        "cli_one_liner": DEPRECATION_CLI_ONE_LINER,
        "cli_strict_ci": f"{DEPRECATION_CLI_ONE_LINER} --strict",
        "web_tool": "https://docs.byesu.com/en/tools/deprecation-checker",
        "feed_url": DEPRECATIONS_FEED_URL,
    }


def generate_upstream_peering_config(platform="all", families=None, region="global"):
    plat = (platform or "all").strip().lower()
    if plat not in ("new-api", "one-api", "litellm", "all"):
        raise ValueError(f"Invalid platform '{platform}': choose from 'new-api', 'one-api', 'litellm', or 'all'.")

    reg = (region or "global").strip().lower()
    if reg not in REGION_ORIGINS:
        raise ValueError(f"Invalid region '{region}': choose from 'global', 'cn', or 'ru'.")
    origin = REGION_ORIGINS[reg]
    openai_base = f"{origin}/v1"

    all_family_order = ["claude", "openai", "gemini", "grok_deepseek", "image_4k", "glm_kimi"]
    if not families:
        selected = list(all_family_order)
    else:
        selected = []
        for raw_f in families:
            norm_f = str(raw_f or "").strip().lower()
            if norm_f == "image":
                norm_f = "image_4k"
            if norm_f in PEERING_FAMILY_MODELS and norm_f not in selected:
                selected.append(norm_f)
        if not selected:
            selected = list(all_family_order)

    selected_set = set(selected)
    claude_models = list(PEERING_FAMILY_MODELS["claude"]) if "claude" in selected_set else []
    openai_auto_models = []
    for fam_key in ("openai", "gemini", "grok_deepseek"):
        if fam_key in selected_set:
            openai_auto_models.extend(PEERING_FAMILY_MODELS[fam_key])
    image_models = list(PEERING_FAMILY_MODELS["image_4k"]) if "image_4k" in selected_set else []
    include_glm_kimi = "glm_kimi" in selected_set

    result = {
        "platform": plat,
        "region": reg,
        "origin": origin,
        "anthropic_native_base_url": origin,
        "openai_compatible_base_url": openai_base,
        "selected_families": selected,
        "token_group_isolation_notes": {
            "auto": "Default unified group for Claude 5.5/5.2, GPT-6.2/6.1/6, Gemini 4/3.8, Grok 4.7, and DeepSeek V4 (1x input, 5x output, 0.1x cached reads).",
            "media": (
                "Dedicated media (media-gen) group token required for 4K image models: "
                "gpt-image-2, gpt-image-2.5, gemini-nano-banana-3-ultra, gemini-3.0-pro-image-ultra, "
                "gemini-nano-banana-2.1-ultra, gemini-3.1-flash-image-ultra ($0.007-$0.009/image flat across 1K/2K/4K)."
            ),
            "Glm": "Dedicated Glm group token required for glm-5.3 (and glm-5.2).",
            "Kimi": "Dedicated Kimi group token required for kimi-k3.",
        },
    }

    if plat in ("new-api", "one-api", "all"):
        channels = []
        blueprint_lines = [
            f"# Byesu Upstream Channel Blueprint ({plat.upper()} | region={reg} | origin={origin})",
            "# Split channels by wire protocol and Byesu token group to prevent protocol loss and 'no available channel' errors.",
        ]
        if claude_models:
            csv_claude = ",".join(claude_models)
            channels.append(
                {
                    "name": "Byesu Anthropic Claude Native",
                    "type_id": 14,
                    "channel_type": "Anthropic Claude (Type 14)",
                    "base_url": origin,
                    "byesu_token_group": "auto",
                    "api_key_placeholder": "sk-YOUR_BYESU_AUTO_TOKEN",
                    "models": claude_models,
                    "models_csv": csv_claude,
                    "protocol_notes": (
                        f"Set Base URL to '{origin}' WITHOUT '/v1' so native /v1/messages, /v1/messages/count_tokens, "
                        "0.1x cache_control prompt cache reads, and cryptographic thinking.signature blocks pass through intact."
                    ),
                }
            )
            blueprint_lines.extend(
                [
                    "",
                    "[Channel 1 - Native Anthropic Claude (Type 14)]",
                    "Channel Type : Anthropic Claude (Type 14)",
                    f"Base URL     : {origin}   # IMPORTANT: omit /v1",
                    "Token Group  : auto (sk-YOUR_BYESU_AUTO_TOKEN)",
                    f"Models       : {csv_claude}",
                ]
            )

        if openai_auto_models:
            csv_auto = ",".join(openai_auto_models)
            channels.append(
                {
                    "name": "Byesu OpenAI / Gemini / Grok / DeepSeek Core",
                    "type_id": 1,
                    "channel_type": "OpenAI (Type 1)",
                    "base_url": openai_base,
                    "new_api_root_url_note": f"Use '{origin}' if your New-API/One-API build auto-appends '/v1', otherwise '{openai_base}'.",
                    "byesu_token_group": "auto",
                    "api_key_placeholder": "sk-YOUR_BYESU_AUTO_TOKEN",
                    "models": openai_auto_models,
                    "models_csv": csv_auto,
                    "protocol_notes": "Supports /v1/responses (GPT-6.2 reasoning), /v1/chat/completions, strict JSON Schema, and 0.1x prefix cache reads.",
                }
            )
            blueprint_lines.extend(
                [
                    "",
                    "[Channel 2 - OpenAI-Compatible Frontier Text (Type 1)]",
                    "Channel Type : OpenAI (Type 1)",
                    f"Base URL     : {openai_base}   # (or {origin} if New-API auto-appends /v1)",
                    "Token Group  : auto (sk-YOUR_BYESU_AUTO_TOKEN)",
                    f"Models       : {csv_auto}",
                ]
            )

        if image_models:
            csv_img = ",".join(image_models)
            channels.append(
                {
                    "name": "Byesu 4K Image Generation (Isolated media Group)",
                    "type_id": 1,
                    "channel_type": "OpenAI (Type 1)",
                    "base_url": openai_base,
                    "byesu_token_group": "media",
                    "api_key_placeholder": "sk-YOUR_BYESU_MEDIA_TOKEN",
                    "models": image_models,
                    "models_csv": csv_img,
                    "protocol_notes": "Requires dedicated media (media-gen) token; flat $0.007-$0.009/image across 1K/2K/4K.",
                }
            )
            blueprint_lines.extend(
                [
                    "",
                    "[Channel 3 - 4K Image Generation (Isolated media Token Group)]",
                    "Channel Type : OpenAI (Type 1)",
                    f"Base URL     : {openai_base}",
                    "Token Group  : media / media-gen (sk-YOUR_BYESU_MEDIA_TOKEN)",
                    f"Models       : {csv_img}",
                ]
            )

        if include_glm_kimi:
            csv_glm = ",".join(GLM_MODELS)
            csv_kimi = ",".join(KIMI_MODELS)
            channels.append(
                {
                    "name": "Byesu GLM Dedicated Group",
                    "type_id": 1,
                    "channel_type": "OpenAI (Type 1)",
                    "base_url": openai_base,
                    "byesu_token_group": "Glm",
                    "api_key_placeholder": "sk-YOUR_BYESU_GLM_TOKEN",
                    "models": GLM_MODELS,
                    "models_csv": csv_glm,
                    "protocol_notes": "Bind glm-5.3 to a dedicated Glm group token.",
                }
            )
            channels.append(
                {
                    "name": "Byesu Kimi Dedicated Group",
                    "type_id": 1,
                    "channel_type": "OpenAI (Type 1)",
                    "base_url": openai_base,
                    "byesu_token_group": "Kimi",
                    "api_key_placeholder": "sk-YOUR_BYESU_KIMI_TOKEN",
                    "models": KIMI_MODELS,
                    "models_csv": csv_kimi,
                    "protocol_notes": "Bind kimi-k3 to a dedicated Kimi group token.",
                }
            )
            blueprint_lines.extend(
                [
                    "",
                    "[Channel 4 - GLM Dedicated Group]",
                    "Channel Type : OpenAI (Type 1)",
                    f"Base URL     : {openai_base}",
                    "Token Group  : Glm (sk-YOUR_BYESU_GLM_TOKEN)",
                    f"Models       : {csv_glm}",
                    "",
                    "[Channel 5 - Kimi Dedicated Group]",
                    "Channel Type : OpenAI (Type 1)",
                    f"Base URL     : {openai_base}",
                    "Token Group  : Kimi (sk-YOUR_BYESU_KIMI_TOKEN)",
                    f"Models       : {csv_kimi}",
                ]
            )

        result["new_api_channels"] = channels
        result["new_api_blueprint"] = "\n".join(blueprint_lines)

    if plat in ("litellm", "all"):
        yaml_lines = [
            f"# LiteLLM Upstream Peering Configuration (region={reg} | origin={origin})",
            '# export BYESU_API_KEY="sk-YOUR_BYESU_AUTO_TOKEN"',
        ]
        if image_models:
            yaml_lines.append('# export BYESU_MEDIA_API_KEY="sk-YOUR_BYESU_MEDIA_TOKEN"')
        if include_glm_kimi:
            yaml_lines.append('# export BYESU_GLM_API_KEY="sk-YOUR_BYESU_GLM_TOKEN" BYESU_KIMI_API_KEY="sk-YOUR_BYESU_KIMI_TOKEN"')
        yaml_lines.extend(["", "model_list:"])

        if claude_models:
            yaml_lines.append("  # Anthropic Claude Native (/v1/messages, 0.1x cache_control & thinking.signature)")
            for m in claude_models:
                yaml_lines.extend(
                    [
                        f"  - model_name: {m}",
                        "    litellm_params:",
                        f"      model: anthropic/{m}",
                        f"      api_base: {origin}",
                        "      api_key: os.environ/BYESU_API_KEY",
                    ]
                )

        if openai_auto_models:
            yaml_lines.append("  # OpenAI / Gemini / Grok / DeepSeek (auto group)")
            for m in openai_auto_models:
                yaml_lines.extend(
                    [
                        f"  - model_name: {m}",
                        "    litellm_params:",
                        f"      model: openai/{m}",
                        f"      api_base: {openai_base}",
                        "      api_key: os.environ/BYESU_API_KEY",
                    ]
                )

        if image_models:
            yaml_lines.append("  # 4K Image Generation (dedicated media group token)")
            for m in image_models:
                yaml_lines.extend(
                    [
                        f"  - model_name: {m}",
                        "    litellm_params:",
                        f"      model: openai/{m}",
                        f"      api_base: {openai_base}",
                        "      api_key: os.environ/BYESU_MEDIA_API_KEY",
                    ]
                )

        if include_glm_kimi:
            yaml_lines.append("  # Dedicated Glm & Kimi Token Groups")
            for m in GLM_MODELS:
                yaml_lines.extend(
                    [
                        f"  - model_name: {m}",
                        "    litellm_params:",
                        f"      model: openai/{m}",
                        f"      api_base: {openai_base}",
                        "      api_key: os.environ/BYESU_GLM_API_KEY",
                    ]
                )
            for m in KIMI_MODELS:
                yaml_lines.extend(
                    [
                        f"  - model_name: {m}",
                        "    litellm_params:",
                        f"      model: openai/{m}",
                        f"      api_base: {openai_base}",
                        "      api_key: os.environ/BYESU_KIMI_API_KEY",
                    ]
                )

        yaml_lines.extend(
            [
                "",
                "router_settings:",
                "  routing_strategy: simple-shuffle",
                "  num_retries: 2",
                "  timeout: 120",
                "  allowed_fails: 2",
                "  cooldown_time: 30",
            ]
        )
        result["litellm_config_yaml"] = "\n".join(yaml_lines)

    smoke_lines = [
        "#!/usr/bin/env bash",
        f"# Byesu Upstream Peering Smoke Test ({origin})",
        "set -euo pipefail",
        'BYESU_API_KEY="${BYESU_API_KEY:-sk-YOUR_BYESU_AUTO_TOKEN}"',
        "",
        "# 1) Model catalog check",
        f'curl -sS --max-time 20 "{openai_base}/models" -H "Authorization: Bearer ${{BYESU_API_KEY}}" | head -c 300',
        "",
        "# 2) Native Anthropic /v1/messages probe",
        f'curl -sS --max-time 60 "{origin}/v1/messages" \\',
        '  -H "Authorization: Bearer ${BYESU_API_KEY}" \\',
        '  -H "anthropic-version: 2023-06-01" -H "Content-Type: application/json" \\',
        '  -d \'{"model":"claude-sonnet-5-5","max_tokens":64,"messages":[{"role":"user","content":"Reply PEERING_MESSAGES_OK"}]}\'',
        "",
        "# 3) Native OpenAI /v1/responses probe",
        f'curl -sS --max-time 60 "{openai_base}/responses" \\',
        '  -H "Authorization: Bearer ${BYESU_API_KEY}" -H "Content-Type: application/json" \\',
        '  -d \'{"model":"gpt-6.2-sol","max_output_tokens":128,"input":"Reply PEERING_RESPONSES_OK"}\'',
    ]
    if image_models:
        smoke_lines.extend(
            [
                "",
                "# 4) 4K Image channel probe (requires BYESU_MEDIA_API_KEY from media group)",
                'if [ -n "${BYESU_MEDIA_API_KEY:-}" ]; then',
                f'  curl -sS --max-time 90 "{openai_base}/images/generations" \\',
                '    -H "Authorization: Bearer ${BYESU_MEDIA_API_KEY}" -H "Content-Type: application/json" \\',
                '    -d \'{"model":"gemini-3.1-flash-image-ultra","prompt":"Isometric gateway server icon","size":"1024x1024"}\'',
                "fi",
            ]
        )

    result["smoke_test_curl"] = "\n".join(smoke_lines)
    result["wholesale_contact"] = {
        "docs_url": "https://docs.byesu.com/en/wholesale",
        "telegram": "@byesu_support_bot",
        "email": "business@byesu.com",
        "notes": (
            "Self-serve pay-as-you-go starts at $1 via Alipay or on-chain USDT (0% platform top-up fee). "
            "Contact @byesu_support_bot or business@byesu.com for custom B2B group multipliers and dedicated high-RPM concurrency."
        ),
    }
    return result


MULTIMODAL_MEDIA_MODELS = [
    {
        "model": "gemini-3.1-flash-image-ultra",
        "provider": "Google",
        "flat_rate_per_image_usd": 0.007,
        "max_resolution": "4K",
    },
    {
        "model": "gemini-nano-banana-2.1-ultra",
        "provider": "Google",
        "flat_rate_per_image_usd": 0.008,
        "max_resolution": "4K",
    },
    {
        "model": "gpt-image-2",
        "provider": "OpenAI",
        "flat_rate_per_image_usd": 0.009,
        "max_resolution": "4K",
    },
    {
        "model": "gpt-image-2.5",
        "provider": "OpenAI",
        "flat_rate_per_image_usd": 0.009,
        "max_resolution": "4K",
    },
    {
        "model": "gemini-3.0-pro-image-ultra",
        "provider": "Google",
        "flat_rate_per_image_usd": 0.009,
        "max_resolution": "4K",
    },
    {
        "model": "gemini-nano-banana-3-ultra",
        "provider": "Google",
        "flat_rate_per_image_usd": 0.010,
        "max_resolution": "8K",
    },
]

FAILOVER_PRESETS = {
    "coding_agent_ha": {
        "primary_model": "claude-sonnet-5-5",
        "fallback_models": ["claude-opus-5-5", "gpt-6.2-sol", "deepseek-v4-pro"],
        "summary": "High-availability coding agent chain preserving native /v1/messages 0.1x cache_control on Claude turns with automatic OpenAI /v1/chat/completions failover.",
    },
    "deep_reasoning": {
        "primary_model": "claude-opus-5-5",
        "fallback_models": ["gpt-6.2-sol", "gemini-4-carbon", "deepseek-v4-pro"],
        "summary": "Frontier architecture, formal verification, and complex debugging chain across Anthropic, OpenAI, Google, and DeepSeek.",
    },
    "high_throughput": {
        "primary_model": "claude-haiku-5-5",
        "fallback_models": ["gemini-3.8-flash", "gpt-6-luna", "deepseek-v4.1-flash"],
        "summary": "Low-TTFT, high-concurrency subagent routing, structured extraction, and classification chain.",
    },
    "dec_2026_migration_shield": {
        "primary_model": "gpt-6.2-sol",
        "fallback_models": ["gpt-6.1-sol", "claude-sonnet-5-5", "gemini-4-neon"],
        "summary": "Resilience shield for workloads migrating off retired Dec 11 gpt-5/o3 and Dec 15 rerouted gemini-4-argon models.",
    },
}


def estimate_multimodal_4k_batch(width=2048, height=2048, image_count=1000, vision_turns=1):
    w = int(width if width is not None else 2048)
    h = int(height if height is not None else 2048)
    count = int(image_count if image_count is not None else 1000)
    turns = int(vision_turns if vision_turns is not None else 1)
    if w < 1 or h < 1:
        raise ValueError("width and height must be positive integers (>= 1).")
    if count < 1:
        raise ValueError("image_count must be a positive integer (>= 1).")
    if turns < 1:
        raise ValueError("vision_turns must be a positive integer (>= 1).")

    # 1) Anthropic Claude 5.5 (claude-opus-5-5 / claude-sonnet-5-5 / claude-haiku-5-5)
    # Proportional downscale if longest edge > 1568 px or total pixels > 1,150,000
    claude_edge_scale = 1568.0 / max(w, h) if max(w, h) > 1568 else 1.0
    claude_area_scale = math.sqrt(1_150_000.0 / (w * h)) if (w * h) > 1_150_000 else 1.0
    claude_scale = min(1.0, claude_edge_scale, claude_area_scale)
    claude_w = max(1, int(math.floor(w * claude_scale + 1e-9)))
    claude_h = max(1, int(math.floor(h * claude_scale + 1e-9)))
    while claude_w * claude_h > 1_150_000 and max(claude_w, claude_h) > 1:
        if claude_w >= claude_h and claude_w > 1:
            claude_w -= 1
        elif claude_h > 1:
            claude_h -= 1
    claude_tokens_per_img = int(math.ceil((claude_w * claude_h) / 750.0))
    claude_single_turn_batch = claude_tokens_per_img * count
    claude_uncached_units = round(claude_single_turn_batch * float(turns), 2)
    claude_cache_mult_total = 1.25 + (turns - 1) * 0.1
    claude_cached_units = round(claude_single_turn_batch * claude_cache_mult_total, 2)
    claude_eff_per_turn_mult = round(claude_cache_mult_total / turns, 4)
    claude_savings_pct = round(max(0.0, (1.0 - (claude_cache_mult_total / turns)) * 100.0), 2)

    # 2) OpenAI GPT-6.2 (gpt-6.2-sol / gpt-6.2-astra)
    # detail="low" -> 85 tokens; detail="high" -> bound inside 2048x2048, scale shortest side to 768px (if >768), 512x512 tiles
    gpt_bound_scale = 2048.0 / max(w, h) if max(w, h) > 2048 else 1.0
    gpt_bw = w * gpt_bound_scale
    gpt_bh = h * gpt_bound_scale
    gpt_short_scale = 768.0 / min(gpt_bw, gpt_bh) if min(gpt_bw, gpt_bh) > 768.0 else 1.0
    gpt_w = max(1, int(math.floor(gpt_bw * gpt_short_scale + 1e-9)))
    gpt_h = max(1, int(math.floor(gpt_bh * gpt_short_scale + 1e-9)))
    gpt_tiles_x = int(math.ceil(gpt_w / 512.0))
    gpt_tiles_y = int(math.ceil(gpt_h / 512.0))
    gpt_tiles = gpt_tiles_x * gpt_tiles_y
    gpt_low_tokens = 85
    gpt_high_tokens = 85 + 170 * gpt_tiles
    gpt_high_single_turn_batch = gpt_high_tokens * count
    gpt_uncached_units = round(gpt_high_single_turn_batch * float(turns), 2)
    gpt_auto_cache_mult_total = 1.0 + (turns - 1) * 0.1
    gpt_cached_units = round(gpt_high_single_turn_batch * gpt_auto_cache_mult_total, 2)

    # 3) Google Gemini 4 (gemini-4-carbon / gemini-4-neon)
    # <= 384x384 -> 1 tile (258 tokens); larger -> ceil(w / 768) * ceil(h / 768) crops at 258 tokens/tile
    if w <= 384 and h <= 384:
        gem_tiles_x, gem_tiles_y, gem_tiles = 1, 1, 1
    else:
        gem_tiles_x = int(math.ceil(w / 768.0))
        gem_tiles_y = int(math.ceil(h / 768.0))
        gem_tiles = gem_tiles_x * gem_tiles_y
    gem_tokens_per_img = 258 * gem_tiles
    gem_single_turn_batch = gem_tokens_per_img * count
    gem_uncached_units = round(gem_single_turn_batch * float(turns), 2)
    gem_cache_mult_total = 1.0 + (turns - 1) * 0.1
    gem_cached_units = round(gem_single_turn_batch * gem_cache_mult_total, 2)

    # 4) 4K / 8K Batch Image Generation Flat-Rate TCO (Byesu media group vs official 4K list pricing $0.16-$0.24/img)
    official_4k_low_per_img = 0.16
    official_4k_high_per_img = 0.24
    official_batch_low_usd = round(count * official_4k_low_per_img, 2)
    official_batch_high_usd = round(count * official_4k_high_per_img, 2)

    media_tco_rows = []
    for item in MULTIMODAL_MEDIA_MODELS:
        rate = item["flat_rate_per_image_usd"]
        batch_usd = round(count * rate, 2)
        save_low_pct = round((1.0 - (rate / official_4k_low_per_img)) * 100.0, 1)
        save_high_pct = round((1.0 - (rate / official_4k_high_per_img)) * 100.0, 1)
        media_tco_rows.append(
            {
                "model": item["model"],
                "provider": item["provider"],
                "max_resolution": item["max_resolution"],
                "flat_rate_per_image_usd": rate,
                "batch_total_usd": batch_usd,
                "savings_vs_official_4k_low_usd": round(official_batch_low_usd - batch_usd, 2),
                "savings_vs_official_4k_high_usd": round(official_batch_high_usd - batch_usd, 2),
                "savings_vs_official_4k_pct_range": f"{save_low_pct}%-{save_high_pct}%",
            }
        )

    lowest_vision = min(
        [
            ("claude_5_5", claude_tokens_per_img),
            ("gpt_6_2_high", gpt_high_tokens),
            ("gemini_4", gem_tokens_per_img),
        ],
        key=lambda pair: pair[1],
    )

    return {
        "inputs": {
            "width": w,
            "height": h,
            "megapixels": round((w * h) / 1_000_000.0, 3),
            "image_count": count,
            "vision_turns": turns,
        },
        "vision_input_breakdown": {
            "anthropic_claude_5_5": {
                "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
                "scaled_width": claude_w,
                "scaled_height": claude_h,
                "scale_factor": round(claude_scale, 4),
                "formula": "ceil((scaled_w * scaled_h) / 750) after proportional downscale to <=1568px longest edge and <=1,150,000 total pixels",
                "tokens_per_image": claude_tokens_per_img,
                "batch_tokens_single_turn": claude_single_turn_batch,
                "uncached_total_token_units": claude_uncached_units,
                "cache_control_total_token_units": claude_cached_units,
                "cache_control_per_turn_multiplier": claude_eff_per_turn_mult,
                "cache_control_recommended": turns >= 2,
                "cache_control_token_unit_savings_pct": claude_savings_pct,
                "billing_note": "Relative token units only (1x uncached input, 1.25x 5m cache_control write, 0.1x cache_control read on turns 2..N).",
            },
            "openai_gpt_6_2": {
                "models": ["gpt-6.2-sol", "gpt-6.2-astra"],
                "scaled_width": gpt_w,
                "scaled_height": gpt_h,
                "tiles_x": gpt_tiles_x,
                "tiles_y": gpt_tiles_y,
                "tiles": gpt_tiles,
                "formula": "detail='low': 85 tokens; detail='high': bound within 2048x2048, scale shortest side to 768px, 85 + 170 * ceil(w/512) * ceil(h/512)",
                "tokens_per_image_low_detail": gpt_low_tokens,
                "tokens_per_image_high_detail": gpt_high_tokens,
                "batch_tokens_single_turn_low_detail": gpt_low_tokens * count,
                "batch_tokens_single_turn_high_detail": gpt_high_single_turn_batch,
                "uncached_total_token_units_high_detail": gpt_uncached_units,
                "auto_cached_total_token_units_high_detail": gpt_cached_units,
                "auto_cached_per_turn_multiplier": round(gpt_auto_cache_mult_total / turns, 4),
            },
            "google_gemini_4": {
                "models": ["gemini-4-carbon", "gemini-4-neon"],
                "tiles_x": gem_tiles_x,
                "tiles_y": gem_tiles_y,
                "tiles": gem_tiles,
                "formula": "<=384x384: 258 tokens (1 tile); larger: ceil(width/768) * ceil(height/768) crops * 258 tokens/tile",
                "tokens_per_image": gem_tokens_per_img,
                "batch_tokens_single_turn": gem_single_turn_batch,
                "uncached_total_token_units": gem_uncached_units,
                "cached_total_token_units": gem_cached_units,
                "cached_per_turn_multiplier": round(gem_cache_mult_total / turns, 4),
            },
            "most_token_efficient_high_detail_family": lowest_vision[0],
        },
        "image_generation_4k_batch_tco": {
            "image_count": count,
            "endpoint": "POST https://byesu.com/v1/images/generations",
            "required_token_group": "media",
            "token_group_aliases": ["media", "media-gen"],
            "token_group_reminder": (
                "Create a dedicated token in the 'media' (media-gen) group for /v1/images/generations and /v1/images/edits; "
                "calling image models with a default 'auto' text token returns 'no available channel'. Failed generations are not billed."
            ),
            "official_4k_reference": {
                "per_image_usd_range": "$0.16-$0.24",
                "batch_total_low_usd": official_batch_low_usd,
                "batch_total_high_usd": official_batch_high_usd,
                "attribution": "First-party resolution-tiered 4K image API list pricing benchmark ($0.16-$0.24/image).",
            },
            "byesu_flat_rate_models": media_tco_rows,
        },
        "web_calculator": "https://docs.byesu.com/en/tools/image-cost-calculator",
    }


def generate_failover_router_config(
    preset="coding_agent_ha",
    primary_model=None,
    fallback_models=None,
    ttft_timeout_ms=6000,
    max_retries=2,
    preserve_prompt_cache=True,
    region="global",
):
    preset_key = (preset or "coding_agent_ha").strip().lower()
    if preset_key not in FAILOVER_PRESETS:
        raise ValueError(
            f"Invalid preset '{preset}': choose from {', '.join(sorted(FAILOVER_PRESETS.keys()))}."
        )
    reg = (region or "global").strip().lower()
    if reg not in REGION_ORIGINS:
        raise ValueError(f"Invalid region '{region}': choose from 'global', 'cn', or 'ru'.")

    ttft_ms = int(ttft_timeout_ms if ttft_timeout_ms is not None else 6000)
    retries = int(max_retries if max_retries is not None else 2)
    if ttft_ms < 250:
        raise ValueError("ttft_timeout_ms must be >= 250 ms.")
    if retries < 0:
        raise ValueError("max_retries must be >= 0.")
    keep_cache = bool(True if preserve_prompt_cache is None else preserve_prompt_cache)

    spec = FAILOVER_PRESETS[preset_key]
    primary = (primary_model or "").strip() or spec["primary_model"]
    if isinstance(fallback_models, list) and any(str(m or "").strip() for m in fallback_models):
        raw_fallbacks = [str(m).strip() for m in fallback_models if str(m or "").strip()]
    else:
        raw_fallbacks = list(spec["fallback_models"])

    fallbacks = []
    for candidate in raw_fallbacks:
        if candidate != primary and candidate not in fallbacks:
            fallbacks.append(candidate)
    if not fallbacks:
        default_backup = "gpt-6.2-sol" if primary != "gpt-6.2-sol" else "claude-sonnet-5-5"
        fallbacks.append(default_backup)

    chain = [primary] + fallbacks
    origin = REGION_ORIGINS[reg]
    openai_base = f"{origin}/v1"
    ttft_sec = round(ttft_ms / 1000.0, 2)
    retryable_statuses = [429, 502, 503, 524, 529]

    # 1) LiteLLM YAML (model_list + router_settings with fallbacks, allowed_fails, cooldown_time)
    yaml_lines = [
        f"# LiteLLM Multi-Model Failover & TTFT Circuit-Breaker ({preset_key} | region={reg})",
        f"# Primary: {primary} -> Fallbacks: {', '.join(fallbacks)}",
        '# export BYESU_API_KEY="sk-YOUR_BYESU_AUTO_TOKEN"',
        "",
        "model_list:",
    ]
    for m in chain:
        use_native_anthropic = keep_cache and m.lower().startswith("claude-")
        provider_prefix = "anthropic" if use_native_anthropic else "openai"
        api_base = origin if use_native_anthropic else openai_base
        yaml_lines.extend(
            [
                f"  - model_name: {m}",
                "    litellm_params:",
                f"      model: {provider_prefix}/{m}",
                f"      api_base: {api_base}",
                "      api_key: os.environ/BYESU_API_KEY",
                f"      stream_timeout: {ttft_sec}",
                "      timeout: 120",
            ]
        )
    fallbacks_inline = "[" + ", ".join(f'"{m}"' for m in fallbacks) + "]"
    yaml_lines.extend(
        [
            "",
            "router_settings:",
            "  routing_strategy: simple-shuffle",
            f"  num_retries: {retries}",
            "  allowed_fails: 2",
            "  cooldown_time: 30",
            f"  timeout: 120",
            "  fallbacks:",
            f'    - {{"{primary}": {fallbacks_inline}}}',
            "  context_window_fallbacks:",
            f'    - {{"{primary}": {fallbacks_inline}}}',
        ]
    )
    litellm_yaml = "\n".join(yaml_lines)

    # 2) Python Client (zero-dep urllib + AsyncOpenAI reference; native /v1/messages preserving 0.1x cache_control -> /v1/chat/completions fallback)
    python_client = (
        '#!/usr/bin/env python3\n'
        f'"""Multi-model failover & TTFT circuit-breaker client ({preset_key} | {origin}).\n'
        'Primary Claude calls use native /v1/messages to preserve 0.1x cache_control reads,\n'
        'with automatic OpenAI /v1/chat/completions failover on 429/502/503/524/529 or timeout.\n'
        '# Optional SDK usage: AsyncOpenAI(base_url="' + openai_base + '", api_key=os.environ["BYESU_API_KEY"], max_retries=' + str(retries) + ')\n'
        '"""\n'
        'import json\n'
        'import os\n'
        'import random\n'
        'import time\n'
        'import urllib.error\n'
        'import urllib.request\n\n'
        f'ORIGIN = {json.dumps(origin)}\n'
        f'PRIMARY_MODEL = {json.dumps(primary)}\n'
        f'FALLBACK_MODELS = {json.dumps(fallbacks)}\n'
        f'TTFT_TIMEOUT_S = {ttft_sec}\n'
        f'MAX_RETRIES = {retries}\n'
        f'PRESERVE_PROMPT_CACHE = {keep_cache}\n'
        'RETRYABLE_STATUSES = {429, 502, 503, 524, 529}\n\n\n'
        'def call_with_failover(system_prompt: str, user_prompt: str, max_output_tokens: int = 1024, api_key: str = ""):\n'
        '    key = api_key or os.environ.get("BYESU_API_KEY") or os.environ.get("API_KEY") or ""\n'
        '    if not key:\n'
        '        raise RuntimeError("Export BYESU_API_KEY=sk-... before calling.")\n'
        '    models = [PRIMARY_MODEL] + list(FALLBACK_MODELS)\n'
        '    last_err = None\n\n'
        '    for model in models:\n'
        '        use_messages = PRESERVE_PROMPT_CACHE and model.lower().startswith("claude-")\n'
        '        url = f"{ORIGIN}/v1/messages" if use_messages else f"{ORIGIN}/v1/chat/completions"\n'
        '        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}\n'
        '        if use_messages:\n'
        '            headers["anthropic-version"] = "2023-06-01"\n'
        '            sys_blocks = [{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}] if system_prompt else []\n'
        '            payload = {"model": model, "max_tokens": max_output_tokens, "system": sys_blocks, "messages": [{"role": "user", "content": user_prompt}]}\n'
        '        else:\n'
        '            msgs = ([{"role": "system", "content": system_prompt}] if system_prompt else []) + [{"role": "user", "content": user_prompt}]\n'
        '            payload = {"model": model, "max_completion_tokens": max_output_tokens, "messages": msgs}\n\n'
        '        for attempt in range(MAX_RETRIES + 1):\n'
        '            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)\n'
        '            try:\n'
        '                with urllib.request.urlopen(req, timeout=TTFT_TIMEOUT_S) as resp:\n'
        '                    data = json.loads(resp.read().decode("utf-8"))\n'
        '                    if use_messages:\n'
        '                        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")\n'
        '                    else:\n'
        '                        text = data["choices"][0]["message"]["content"]\n'
        '                    return {"served_model": model, "wire_protocol": "anthropic_messages" if use_messages else "openai_chat", "text": text, "usage": data.get("usage", {})}\n'
        '            except urllib.error.HTTPError as exc:\n'
        '                last_err = f"{model} HTTP {exc.code}"\n'
        '                if exc.code not in RETRYABLE_STATUSES:\n'
        '                    break\n'
        '            except Exception as exc:\n'
        '                last_err = f"{model} {type(exc).__name__}: {exc}"\n'
        '            if attempt < MAX_RETRIES:\n'
        '                backoff = min(4.0, 0.35 * (2 ** attempt)) + random.uniform(0.05, 0.25)\n'
        '                time.sleep(backoff)\n\n'
        '    raise RuntimeError(f"All failover routes exhausted ({models}); last_error={last_err}")\n'
    )

    # 3) TypeScript fetch (AbortController TTFT deadline + exponential backoff with jitter)
    ts_preserve = "true" if keep_cache else "false"
    typescript_fetch = (
        f"// Multi-model failover & AbortController TTFT deadline router ({preset_key} | {origin})\n"
        f"const ORIGIN = {json.dumps(origin)};\n"
        f"const MODEL_CHAIN = {json.dumps(chain)} as const;\n"
        f"const TTFT_TIMEOUT_MS = {ttft_ms};\n"
        f"const MAX_RETRIES = {retries};\n"
        f"const PRESERVE_PROMPT_CACHE = {ts_preserve};\n"
        "const RETRYABLE = new Set([429, 502, 503, 524, 529]);\n\n"
        "const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));\n\n"
        "export async function generateWithFailover(\n"
        "  systemPrompt: string,\n"
        "  userPrompt: string,\n"
        "  apiKey = process.env.BYESU_API_KEY ?? \"\",\n"
        "  maxOutputTokens = 1024,\n"
        ") {\n"
        "  if (!apiKey) throw new Error(\"Missing BYESU_API_KEY\");\n"
        "  let lastError = \"unknown\";\n\n"
        "  for (const model of MODEL_CHAIN) {\n"
        "    const useMessages = PRESERVE_PROMPT_CACHE && model.toLowerCase().startsWith(\"claude-\");\n"
        "    const url = useMessages ? `${ORIGIN}/v1/messages` : `${ORIGIN}/v1/chat/completions`;\n"
        "    const headers: Record<string, string> = {\n"
        "      Authorization: `Bearer ${apiKey}`,\n"
        "      \"Content-Type\": \"application/json\",\n"
        "      ...(useMessages ? { \"anthropic-version\": \"2023-06-01\" } : {}),\n"
        "    };\n"
        "    const body = useMessages\n"
        "      ? {\n"
        "          model,\n"
        "          max_tokens: maxOutputTokens,\n"
        "          system: systemPrompt\n"
        "            ? [{ type: \"text\", text: systemPrompt, cache_control: { type: \"ephemeral\" } }]\n"
        "            : undefined,\n"
        "          messages: [{ role: \"user\", content: userPrompt }],\n"
        "        }\n"
        "      : {\n"
        "          model,\n"
        "          max_completion_tokens: maxOutputTokens,\n"
        "          messages: [\n"
        "            ...(systemPrompt ? [{ role: \"system\", content: systemPrompt }] : []),\n"
        "            { role: \"user\", content: userPrompt },\n"
        "          ],\n"
        "        };\n\n"
        "    for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {\n"
        "      const controller = new AbortController();\n"
        "      const ttftTimer = setTimeout(() => controller.abort(new Error(`TTFT deadline ${TTFT_TIMEOUT_MS}ms exceeded`)), TTFT_TIMEOUT_MS);\n"
        "      try {\n"
        "        const res = await fetch(url, {\n"
        "          method: \"POST\",\n"
        "          headers,\n"
        "          body: JSON.stringify(body),\n"
        "          signal: controller.signal,\n"
        "        });\n"
        "        clearTimeout(ttftTimer);\n"
        "        if (!res.ok) {\n"
        "          lastError = `${model} HTTP ${res.status}`;\n"
        "          if (!RETRYABLE.has(res.status)) break;\n"
        "        } else {\n"
        "          const data: any = await res.json();\n"
        "          const text = useMessages\n"
        "            ? (data.content ?? []).filter((b: any) => b.type === \"text\").map((b: any) => b.text).join(\"\")\n"
        "            : data.choices?.[0]?.message?.content ?? \"\";\n"
        "          return { servedModel: model, wireProtocol: useMessages ? \"anthropic_messages\" : \"openai_chat\", text, usage: data.usage };\n"
        "        }\n"
        "      } catch (err: any) {\n"
        "        clearTimeout(ttftTimer);\n"
        "        lastError = `${model} ${err?.message ?? String(err)}`;\n"
        "      }\n"
        "      if (attempt < MAX_RETRIES) {\n"
        "        const jitterMs = Math.floor(Math.random() * 200) + 50;\n"
        "        await sleep(Math.min(4000, 350 * 2 ** attempt) + jitterMs);\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "  throw new Error(`Failover chain exhausted (${MODEL_CHAIN.join(\" -> \")}): ${lastError}`);\n"
        "}\n"
    )

    return {
        "preset": preset_key,
        "preset_summary": spec["summary"],
        "region": reg,
        "origin": origin,
        "anthropic_native_base_url": origin,
        "openai_compatible_base_url": openai_base,
        "primary_model": primary,
        "fallback_models": fallbacks,
        "model_chain": chain,
        "ttft_timeout_ms": ttft_ms,
        "max_retries": retries,
        "preserve_prompt_cache": keep_cache,
        "retryable_http_statuses": retryable_statuses,
        "litellm_yaml": litellm_yaml,
        "python_client": python_client,
        "typescript_fetch": typescript_fetch,
    }


def build_gateway_endpoints_resource():
    return {
        "gateway": "byesu",
        "version": SERVER_INFO["version"],
        "regions": {
            "global": {
                "origin": "https://byesu.com",
                "anthropic_base_url": "https://byesu.com",
                "openai_base_url": "https://byesu.com/v1",
            },
            "cn": {
                "origin": "https://byesu.si",
                "anthropic_base_url": "https://byesu.si",
                "openai_base_url": "https://byesu.si/v1",
            },
            "ru": {
                "origin": "https://ru.byesu.com",
                "anthropic_base_url": "https://ru.byesu.com",
                "openai_base_url": "https://ru.byesu.com/v1",
            },
        },
        "native_protocols": [
            "POST /v1/messages",
            "POST /v1/messages/count_tokens",
            "POST /v1/responses",
            "POST /v1/chat/completions",
            "POST /v1/images/generations",
            "POST /v1/images/edits",
            "GET /v1/models",
        ],
        "token_groups": {
            "auto": {
                "families": ["claude", "openai", "gemini", "grok_deepseek"],
                "billing_formula": "1x input, 5x output, 0.1x cached reads (pay-as-you-go at a fraction of official list rates)",
            },
            "media": {
                "aliases": ["media-gen"],
                "models": PEERING_FAMILY_MODELS["image_4k"],
                "billing_formula": "$0.007-$0.009/image flat across 1K, 2K, and 4K",
            },
            "Glm": {"models": GLM_MODELS},
            "Kimi": {"models": KIMI_MODELS},
        },
        "diagnostic_cli_one_liners": {
            "agent_env_doctor": AGENT_ENV_DOCTOR_CLI,
            "dual_protocol_doctor": DUAL_PROTOCOL_DOCTOR_CLI,
            "repo_deprecation_scanner": DEPRECATION_CLI_ONE_LINER,
            "repo_deprecation_scanner_strict_ci": f"{DEPRECATION_CLI_ONE_LINER} --strict",
            "latency_benchmark_cli": (
                "uvx --from git+https://github.com/amdmsz/llm-latency llm-latency "
                "--api responses --base-url https://byesu.com/v1 --model gpt-6.2-sol --detect-fake-stream --compare-baseline"
            ),
        },
        "links": {
            "docs": "https://docs.byesu.com/en/",
            "benchmarks": "https://byesu.com/benchmarks",
            "status": "https://byesu.com/status",
            "wholesale": "https://docs.byesu.com/en/wholesale",
            "openapi": "https://byesu.com/openapi.json",
            "llms_txt": "https://byesu.com/llms.txt",
        },
    }


def read_resource_uri(uri):
    if uri == "byesu://gateway/endpoints":
        data = build_gateway_endpoints_resource()
        return {"uri": uri, "mimeType": "application/json", "text": json.dumps(data, ensure_ascii=False, indent=2)}
    if uri == "byesu://deprecations/2026":
        feed, _ = _get_deprecations_feed()
        return {"uri": uri, "mimeType": "application/json", "text": json.dumps(feed, ensure_ascii=False, indent=2)}
    if uri == "byesu://benchmarks/latest":
        bench, _ = _get_benchmarks_feed()
        return {"uri": uri, "mimeType": "application/json", "text": json.dumps(bench, ensure_ascii=False, indent=2)}
    raise ValueError(f"Unknown resource URI: {uri}")


def get_prompt_payload(name, arguments=None):
    args = arguments or {}
    if name == "audit-repo-deprecations":
        targets = (args.get("target_paths") or ".env, .env.*, config.yaml, litellm_config.yaml, settings.json, and source files").strip()
        strict_flag = str(args.get("strict") or "false").lower() in ("true", "1", "yes")
        text = (
            f"Audit the current workspace ({targets}) for 2026-2027 retired or silently rerouted LLM model IDs "
            f"(including the 2026-12-11 OpenAI gpt-5/o3/o3-pro hard 404 shutdown and 2026-12-15 gemini-4-argon reroute) "
            f"and breaking parameter traps (max_tokens on GPT-6/reasoning models, speed='fast' on claude-opus-4-8).\n\n"
            f"Steps:\n"
            f"1. Read candidate config/code files and pass them as `files=[{{'path': ..., 'content': ...}}]` "
            f"(with `strict={strict_flag}`) to the `scan_codebase_deprecations` MCP tool.\n"
            f"2. Present every line-numbered finding, breaking parameter warning, and suggested unified diff.\n"
            f"3. Provide the zero-dependency CI check command: `{DEPRECATION_CLI_ONE_LINER}`."
        )
        return {
            "description": "Audit repository configs and code for 2026-2027 LLM model shutdowns and parameter traps.",
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }

    if name == "diagnose-gateway-error":
        status_code = str(args.get("status_code") or "").strip() or "unknown"
        error_message = str(args.get("error_message") or "").strip() or "unspecified error"
        text = (
            f"Diagnose the following LLM API / gateway error:\n"
            f"- HTTP Status Code: `{status_code}`\n"
            f"- Error Payload / Message: `{error_message}`\n\n"
            f"Steps:\n"
            f"1. Call `lookup_api_error` (alias `diagnose_api_error`) with `query=\"{status_code} {error_message}\"` to retrieve the exact troubleshooting runbook.\n"
            f"2. If the error mentions `model_not_found` or `404`, also run `scan_codebase_deprecations` to check for retired model IDs.\n"
            f"3. If the error mentions `invalid_json_schema`, validate the schema with `validate_strict_json_schema`; "
            f"if it mentions `no available channel`, check Byesu token-group routing (`auto` vs `media` vs `Glm` vs `Kimi`) from `byesu://gateway/endpoints`.\n"
            f"4. Return the root cause and a minimal copy-paste fix."
        )
        return {
            "description": f"Troubleshoot HTTP {status_code} LLM API error.",
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }

    if name == "configure-b2b-upstream":
        platform = str(args.get("platform") or "all").strip().lower()
        region = str(args.get("region") or "global").strip().lower()
        text = (
            f"Generate a production-ready B2B upstream channel peering configuration for `{platform}` (region: `{region}`).\n\n"
            f"Steps:\n"
            f"1. Call `generate_upstream_peering_config` with `platform=\"{platform}\"` and `region=\"{region}\"`.\n"
            f"2. Ensure Anthropic Claude models use native `/v1/messages` (`Type 14` in New-API/One-API or `anthropic/<model>` in LiteLLM, Base URL WITHOUT `/v1`) "
            f"so `thinking.signature` and `0.1x` `cache_control` reads are preserved.\n"
            f"3. Highlight isolated token groups (`media` for 4K image models, `Glm` for `glm-5.3`, `Kimi` for `kimi-k3`) and include the `curl` smoke tests."
        )
        return {
            "description": f"Generate {platform} B2B upstream peering configuration ({region}).",
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }

    raise ValueError(f"Unknown prompt: {name}")


def _to_token_int(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)) and val >= 0:
        return int(round(val))
    if isinstance(val, str):
        cleaned = val.strip().replace(",", "")
        m = re.match(r"^(\d+(?:\.\d+)?)\s*([kKmM])?$", cleaned)
        if not m:
            return None
        base = float(m.group(1))
        unit = (m.group(2) or "").lower()
        factor = 1_000_000 if unit == "m" else (1_000 if unit == "k" else 1)
        return int(round(base * factor))
    return None


def _parse_ts_seconds(obj):
    if not isinstance(obj, dict):
        return None
    raw = None
    for k in ("timestamp", "created_at", "created", "time", "ts"):
        if obj.get(k) is not None:
            raw = obj.get(k)
            break
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw) / 1000.0 if raw > 1e12 else float(raw)
    if isinstance(raw, str) and raw.strip():
        s = raw.strip()
        try:
            num = float(s)
            if num > 1e8:
                return num / 1000.0 if num > 1e12 else num
        except ValueError:
            pass
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        try:
            return datetime.fromisoformat(iso).timestamp()
        except ValueError:
            return None
    return None


def _extract_cache_turn(item):
    if not isinstance(item, dict):
        return None
    usage = item.get("usage")
    if not isinstance(usage, dict):
        if isinstance(item.get("message"), dict) and isinstance(item["message"].get("usage"), dict):
            usage = item["message"]["usage"]
        elif isinstance(item.get("response"), dict) and isinstance(item["response"].get("usage"), dict):
            usage = item["response"]["usage"]
        else:
            usage = item

    prompt_tokens = _to_token_int(usage.get("prompt_tokens"))
    input_tokens = _to_token_int(usage.get("input_tokens"))
    write_raw = _to_token_int(usage.get("cache_creation_input_tokens"))
    if write_raw is None:
        write_raw = _to_token_int(usage.get("cache_write_tokens")) or 0

    cc_sub = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    write_1h = _to_token_int(cc_sub.get("ephemeral_1h_input_tokens")) or 0
    write_5m_sub = _to_token_int(cc_sub.get("ephemeral_5m_input_tokens"))
    write_5m = write_5m_sub if write_5m_sub is not None else max(0, write_raw - write_1h)
    if (item.get("ttl") == "1h" or usage.get("ttl") == "1h") and write_1h == 0 and write_5m > 0:
        write_1h, write_5m = write_5m, 0

    anthropic_read = _to_token_int(usage.get("cache_read_input_tokens"))
    if anthropic_read is None:
        anthropic_read = _to_token_int(usage.get("cache_read_tokens"))

    pt_details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    in_details = usage.get("input_tokens_details") if isinstance(usage.get("input_tokens_details"), dict) else {}
    openai_cached = _to_token_int(usage.get("cached_tokens"))
    if openai_cached is None:
        openai_cached = _to_token_int(pt_details.get("cached_tokens"))
    if openai_cached is None:
        openai_cached = _to_token_int(in_details.get("cached_tokens"))

    ds_hit = _to_token_int(usage.get("prompt_cache_hit_tokens"))
    ds_miss = _to_token_int(usage.get("prompt_cache_miss_tokens"))

    has_any = any(
        v is not None
        for v in (
            prompt_tokens,
            input_tokens,
            usage.get("cache_creation_input_tokens"),
            usage.get("cache_read_input_tokens"),
            openai_cached,
            ds_hit,
            ds_miss,
        )
    )
    if not has_any:
        return None

    cache_read = max(anthropic_read or 0, openai_cached or 0, ds_hit or 0)
    total_write = write_5m + write_1h

    if ds_miss is not None and prompt_tokens is None and input_tokens is None:
        uncached = ds_miss
    elif prompt_tokens is not None:
        if anthropic_read is not None and input_tokens is not None and (input_tokens + total_write + cache_read > prompt_tokens):
            uncached = input_tokens
        else:
            uncached = max(0, prompt_tokens - cache_read - total_write)
    elif input_tokens is not None:
        is_responses_openai = (
            anthropic_read is None
            and usage.get("cache_creation_input_tokens") is None
            and (bool(in_details) or usage.get("cached_tokens") is not None)
            and input_tokens >= cache_read
        )
        uncached = max(0, input_tokens - cache_read - total_write) if is_responses_openai else input_tokens
    else:
        uncached = 0

    idle_sec = _to_token_int(item.get("idle_seconds") if item.get("idle_seconds") is not None else item.get("gap_seconds"))
    if idle_sec is None:
        idle_sec = _to_token_int(usage.get("idle_seconds"))

    ts_sec = _parse_ts_seconds(item)
    if ts_sec is None:
        ts_sec = _parse_ts_seconds(usage)

    return {
        "ts_sec": ts_sec,
        "idle_sec": idle_sec,
        "uncached": uncached,
        "write_5m": write_5m,
        "write_1h": write_1h,
        "read": cache_read,
    }


def _parse_free_text_cache_turns(text):
    patterns = {
        "input_tokens": re.compile(r"\binput_tokens\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", re.I),
        "prompt_tokens": re.compile(r"\bprompt_tokens\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", re.I),
        "write": re.compile(r"\b(?:cache_creation_input_tokens|cache_write(?:_tokens)?|write)\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", re.I),
        "read": re.compile(r"\b(?:cache_read_input_tokens|cache_read(?:_tokens)?|read)\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", re.I),
        "cached": re.compile(r"\bcached_tokens\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", re.I),
        "uncached": re.compile(r"\buncached\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", re.I),
        "idle": re.compile(r"\b(?:idle_seconds|gap_seconds|idle)\s*[:=]\s*([\d,]+)", re.I),
    }
    turns = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        hits = {k: p.search(line) for k, p in patterns.items()}
        token_hits = [hits[k] for k in ("input_tokens", "prompt_tokens", "write", "read", "cached", "uncached") if hits[k]]
        if len(token_hits) >= 2 or hits["prompt_tokens"] or hits["input_tokens"]:
            if len(token_hits) == 1 and "tokens" not in line.lower() and "cached" not in line.lower():
                continue
            syn = {}
            if hits["input_tokens"]:
                syn["input_tokens"] = _to_token_int(hits["input_tokens"].group(1))
            if hits["prompt_tokens"]:
                syn["prompt_tokens"] = _to_token_int(hits["prompt_tokens"].group(1))
            if hits["write"]:
                syn["cache_creation_input_tokens"] = _to_token_int(hits["write"].group(1))
            if hits["read"]:
                syn["cache_read_input_tokens"] = _to_token_int(hits["read"].group(1))
            if hits["cached"]:
                syn["cached_tokens"] = _to_token_int(hits["cached"].group(1))
            if hits["uncached"] and "input_tokens" not in syn:
                syn["input_tokens"] = _to_token_int(hits["uncached"].group(1))
            if hits["idle"]:
                syn["idle_seconds"] = _to_token_int(hits["idle"].group(1))
            iso_m = re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})", line)
            if iso_m:
                syn["timestamp"] = iso_m.group(0)
            extracted = _extract_cache_turn(syn)
            if extracted and (extracted["uncached"] + extracted["write_5m"] + extracted["write_1h"] + extracted["read"] > 0):
                turns.append(extracted)
    if turns:
        return turns

    agg = {}
    m_in = re.search(r"(?:input[_\s-]tokens|uncached[_\s-]input)\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", text, re.I)
    m_pr = re.search(r"prompt[_\s-]tokens\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", text, re.I)
    m_wr = re.search(r"(?:cache_creation_input_tokens|cache[_\s-]write(?:[_\s-]tokens)?)\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", text, re.I)
    m_rd = re.search(r"(?:cache_read_input_tokens|cache[_\s-]read(?:[_\s-]tokens)?)\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", text, re.I)
    m_cd = re.search(r"cached[_\s-]tokens\s*[:=]\s*([\d,]+(?:\.\d+)?[kKmM]?)", text, re.I)
    if m_in:
        agg["input_tokens"] = _to_token_int(m_in.group(1))
    if m_pr:
        agg["prompt_tokens"] = _to_token_int(m_pr.group(1))
    if m_wr:
        agg["cache_creation_input_tokens"] = _to_token_int(m_wr.group(1))
    if m_rd:
        agg["cache_read_input_tokens"] = _to_token_int(m_rd.group(1))
    if m_cd:
        agg["cached_tokens"] = _to_token_int(m_cd.group(1))
    single = _extract_cache_turn(agg)
    if single and (single["uncached"] + single["write_5m"] + single["write_1h"] + single["read"] > 0):
        return [single]
    return []


def analyze_cache_trace(trace_text: str):
    trimmed = (trace_text or "").strip()
    candidates = []
    if trimmed:
        try:
            doc = json.loads(trimmed)
            if isinstance(doc, list):
                for el in doc:
                    c = _extract_cache_turn(el)
                    if c:
                        candidates.append(c)
            elif isinstance(doc, dict):
                seq = None
                for k in ("turns", "requests", "events", "data", "items"):
                    if isinstance(doc.get(k), list):
                        seq = doc[k]
                        break
                if seq is not None:
                    for el in seq:
                        c = _extract_cache_turn(el)
                        if c:
                            candidates.append(c)
                else:
                    c = _extract_cache_turn(doc)
                    if c:
                        candidates.append(c)
        except json.JSONDecodeError:
            for raw_line in trimmed.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or line.startswith("//"):
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if not line.startswith("{"):
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                c = _extract_cache_turn(obj)
                if c:
                    candidates.append(c)

        if not candidates:
            candidates = _parse_free_text_cache_turns(trimmed)

    parsed_turns = []
    prev_ts = None
    for c in candidates:
        tot = c["uncached"] + c["write_5m"] + c["write_1h"] + c["read"]
        if tot <= 0:
            continue
        idle_sec = c["idle_sec"]
        if idle_sec is None and c["ts_sec"] is not None and prev_ts is not None and c["ts_sec"] >= prev_ts:
            idle_sec = int(round(c["ts_sec"] - prev_ts))
        if c["ts_sec"] is not None:
            prev_ts = c["ts_sec"]
        eff_units = c["uncached"] * 1.0 + c["write_5m"] * 1.25 + c["write_1h"] * 2.0 + c["read"] * 0.1
        parsed_turns.append(
            {
                "idle_sec": idle_sec,
                "uncached": c["uncached"],
                "write_5m": c["write_5m"],
                "write_1h": c["write_1h"],
                "read": c["read"],
                "total": tot,
                "eff_units": eff_units,
            }
        )

    if not parsed_turns:
        return {
            "turns": 0,
            "total_input_tokens": 0,
            "uncached_input_tokens": 0,
            "cache_write_tokens": 0,
            "cache_read_tokens": 0,
            "hit_ratio": 0.0,
            "effective_input_multiplier": 1.0,
            "projected_healthy_multiplier": 1.0,
            "detected_issues": ["unparseable_trace"],
            "recommended_fixes": [
                "Provide JSON array, JSONL lines, single usage JSON, or console text containing input_tokens / prompt_tokens / cache_read_input_tokens / cached_tokens."
            ],
            "web_tool": "https://docs.byesu.com/en/tools/prompt-cache-analyzer",
        }

    total_uncached = sum(t["uncached"] for t in parsed_turns)
    total_write_5m = sum(t["write_5m"] for t in parsed_turns)
    total_write_1h = sum(t["write_1h"] for t in parsed_turns)
    total_write = total_write_5m + total_write_1h
    total_read = sum(t["read"] for t in parsed_turns)
    total_input = total_uncached + total_write + total_read
    effective_units = sum(t["eff_units"] for t in parsed_turns)
    max_turn_input = max(t["total"] for t in parsed_turns)
    write_turns = sum(1 for t in parsed_turns if (t["write_5m"] + t["write_1h"]) > 0)
    over_5m_write_gaps = sum(
        1 for t in parsed_turns if (t["write_5m"] + t["write_1h"]) > 0 and t["idle_sec"] is not None and t["idle_sec"] > 300
    )

    hit_ratio = total_read / total_input if total_input > 0 else 0.0
    eff_mult = effective_units / total_input if total_input > 0 else 1.0

    # Projected healthy 0.1x cache multiplier across the same turn sequence
    proj_units = 0.0
    if len(parsed_turns) >= 2:
        cached_prefix = 0
        for idx, tr in enumerate(parsed_turns):
            explicit_block = tr["write_5m"] + tr["write_1h"] + tr["read"]
            cand_prefix = explicit_block if explicit_block >= 1024 else (int(tr["total"] * 0.93) if tr["total"] >= 1024 else 0)
            if cand_prefix < 1024:
                proj_units += tr["total"] * 1.0
                continue
            if idx == 0 or cached_prefix == 0:
                cached_prefix = cand_prefix
                tail = max(0, tr["total"] - cached_prefix)
                proj_units += cached_prefix * 1.25 + tail * 1.0
            else:
                read_block = min(cached_prefix, cand_prefix)
                delta_write = (cand_prefix - cached_prefix) if cand_prefix > cached_prefix + 512 else 0
                cached_prefix = read_block + delta_write
                tail = max(0, tr["total"] - read_block - delta_write)
                proj_units += read_block * 0.1 + delta_write * 1.25 + tail * 1.0
    else:
        t0 = parsed_turns[0]
        if t0["total"] >= 1024:
            pref = int(t0["total"] * 0.92)
            tail = t0["total"] - pref
            proj_units = (pref * 1.25 + pref * 9 * 0.1 + tail * 10 * 1.0) / 10.0
        else:
            proj_units = float(t0["total"])

    proj_units = min(proj_units, effective_units)
    proj_mult = proj_units / total_input if total_input > 0 else 1.0

    detected_issues = []
    recommended_fixes = []

    is_ttl_thrashing = total_write > 0 and (
        over_5m_write_gaps > 0
        or (write_turns >= 2 and (eff_mult > 1.02 or total_read < total_write * 0.5))
        or (len(parsed_turns) == 1 and total_read == 0 and eff_mult > 1.15)
    )
    if is_ttl_thrashing:
        detected_issues.append(
            {
                "code": "ttl_thrashing",
                "severity": "critical",
                "summary": f"Repeated cache writes across {write_turns} turn(s) ({over_5m_write_gaps} idle gap(s) > 5m), raising effective multiplier to {eff_mult:.2f}x.",
            }
        )
        recommended_fixes.append(
            "Batch turns within <5m so sliding ephemeral TTL refreshes free; enable 1h TTL (2.0x write) only when >=9 reads/hr; or route pause-heavy code reviews to GPT-6.2 (30m-1h automatic cache) or DeepSeek V4 (0 write surcharge)."
        )

    if max_turn_input >= 4096 and total_read == 0 and (over_5m_write_gaps == 0 or total_write == 0):
        detected_issues.append(
            {
                "code": "zero_hits_large_context",
                "severity": "critical",
                "summary": f"Zero cached reads across prompts up to {max_turn_input} tokens (prefix byte mutation or stripped cache_control).",
            }
        )
        recommended_fixes.append(
            "Remove dynamic timestamps/UUIDs from system prompt before cache_control, sort MCP tool schemas deterministically, and set ANTHROPIC_BASE_URL=https://byesu.com (without /v1) for native /v1/messages passthrough."
        )

    if 0 < max_turn_input < 4096 and total_read == 0:
        detected_issues.append(
            {
                "code": "sub_threshold_prefix",
                "severity": "warning",
                "summary": f"Max turn input ({max_turn_input} tokens) is below model minimum cacheable prefix floor (1,024 tokens on Opus/Sonnet 5.5 & GPT-6.2; 2,048-4,096 on Haiku 5.5).",
            }
        )
        recommended_fixes.append(
            "Ensure static system + tools prefix exceeds 1,024 tokens (Opus 5.5 / Sonnet 5.5 / GPT-6.2) or 2,048-4,096 tokens (Haiku 5.5) before expecting cache hits."
        )

    if len(parsed_turns) >= 3 and max_turn_input >= 4096 and total_read > 0 and hit_ratio < 0.5 and not is_ttl_thrashing:
        detected_issues.append(
            {
                "code": "partial_prefix_leak",
                "severity": "warning",
                "summary": f"Low cache read coverage ({hit_ratio:.2f} ratio); growing tool schemas or conversation history sit outside cache breakpoints.",
            }
        )
        recommended_fixes.append(
            "Advance a rolling cache_control breakpoint onto the latest stable conversation turn (Anthropic /v1/messages supports up to 4 breakpoints)."
        )

    return {
        "turns": len(parsed_turns),
        "total_input_tokens": total_input,
        "uncached_input_tokens": total_uncached,
        "cache_write_tokens": total_write,
        "cache_read_tokens": total_read,
        "hit_ratio": round(hit_ratio, 4),
        "effective_input_multiplier": round(eff_mult, 4),
        "projected_healthy_multiplier": round(proj_mult, 4),
        "detected_issues": detected_issues,
        "recommended_fixes": recommended_fixes,
        "native_config": {
            "anthropic_base_url": "https://byesu.com",
            "openai_base_url": "https://byesu.com/v1",
        },
        "web_tool": "https://docs.byesu.com/en/tools/prompt-cache-analyzer",
    }


_SECRET_SK_RE = re.compile(r"sk-(?!\*\*\*)[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")

VALID_DIAGNOSE_CLIENTS = ("auto", "claude-code", "cursor", "codex", "cline", "openai-sdk")

PURE_IMAGE_GENERATION_MODELS = (
    "gpt-image-2.6-sunburst",
    "gpt-image-2.6",
    "gpt-image-2.5",
    "gpt-image-2",
    "gpt-image-1.5-2025-12-16",
    "gpt-image-1.5",
    "gpt-image-1-mini",
    "gpt-image-1",
    "chatgpt-image-latest",
    "dall-e-3",
    "dall-e-2",
    "gemini-nano-banana-3-ultra",
    "gemini-3.0-pro-image-ultra",
    "gemini-nano-banana-2.1-ultra",
    "gemini-3.1-flash-image-ultra",
)

_PURE_IMAGE_MODEL_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])("
    + "|".join(re.escape(m) for m in sorted(PURE_IMAGE_GENERATION_MODELS, key=lambda s: (-len(s), s)))
    + r")(?![A-Za-z0-9_.-])",
    re.IGNORECASE,
)

_EXTRA_RETIRED_OR_INVALID_MODELS = [
    {
        "vendor": "Google",
        "legacy_ids": ["gemini-3-flash", "gemini-3.0-flash", "gemini-3-flash-preview"],
        "action": "invalid_or_retired_404",
        "effective_date": "2026-12-01",
        "official_replacement": "gemini-3.8-flash",
        "byesu_model": "gemini-3.8-flash",
        "breaking_changes": [
            "gemini-3-flash is not an active production model ID; use gemini-3.8-flash for low-latency Flash workloads.",
        ],
    },
    {
        "vendor": "Google",
        "legacy_ids": ["gemini-3-pro", "gemini-3.0-pro", "gemini-3-pro-preview"],
        "action": "invalid_or_retired_404",
        "effective_date": "2026-12-01",
        "official_replacement": "gemini-4-neon",
        "byesu_model": "gemini-4-neon",
        "breaking_changes": [
            "Migrate legacy Gemini 3 Pro identifiers to gemini-4-neon (low TTFT) or gemini-4-carbon (frontier reasoning).",
        ],
    },
    {
        "vendor": "Anthropic",
        "legacy_ids": [
            "claude-3-5-sonnet",
            "claude-3-5-sonnet-20241022",
            "claude-3-5-sonnet-latest",
            "claude-3-7-sonnet",
            "claude-3-7-sonnet-20250219",
            "claude-3-7-sonnet-latest",
            "claude-sonnet-4-0",
        ],
        "action": "retired_404",
        "effective_date": "2026-11-30",
        "official_replacement": "claude-sonnet-5-5",
        "byesu_model": "claude-sonnet-5-5",
        "breaking_changes": [
            "Retired Claude Sonnet generation returning HTTP 404 not_found_error; upgrade to claude-sonnet-5-5.",
        ],
    },
    {
        "vendor": "Anthropic",
        "legacy_ids": ["claude-3-opus", "claude-3-opus-20240229", "claude-opus-4-0"],
        "action": "retired_404",
        "effective_date": "2026-11-30",
        "official_replacement": "claude-opus-5-5",
        "byesu_model": "claude-opus-5-5",
        "breaking_changes": [
            "Retired Claude Opus generation returning HTTP 404 not_found_error; upgrade to claude-opus-5-5.",
        ],
    },
    {
        "vendor": "OpenAI",
        "legacy_ids": ["o1", "o1-preview", "o1-pro"],
        "action": "hard_shutdown_404",
        "effective_date": "2026-12-11",
        "official_replacement": "gpt-6.2-sol",
        "byesu_model": "gpt-6.2-sol",
        "breaking_changes": [
            "Retired OpenAI o1 series; migrate to gpt-6.2-sol with max_completion_tokens or max_output_tokens.",
        ],
    },
    {
        "vendor": "OpenAI",
        "legacy_ids": ["o1-mini", "o3-mini", "o4-mini"],
        "action": "hard_shutdown_404",
        "effective_date": "2026-12-11",
        "official_replacement": "gpt-6.1-sol",
        "byesu_model": "gpt-6.1-sol",
        "breaking_changes": [
            "Retired OpenAI mini reasoning series; migrate to gpt-6.1-sol.",
        ],
    },
]


def _mask_secrets(text):
    return _SECRET_SK_RE.sub("sk-***", str(text or ""))


def _mask_secrets_obj(obj):
    if isinstance(obj, str):
        return _mask_secrets(obj)
    if isinstance(obj, list):
        return [_mask_secrets_obj(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _mask_secrets_obj(v) for k, v in obj.items()}
    return obj


def _extract_nonempty_var_values(var_name, text):
    vals = []
    pattern = rf"""(?i)(?<![A-Za-z0-9_]){re.escape(var_name)}(?![A-Za-z0-9_])\s*[:=]\s*("[^"]*"|'[^']*'|[^\s"',;}}\]]+)"""
    for m in re.finditer(pattern, text):
        val = m.group(1).strip().strip("\"'").strip()
        if val and val.lower() not in ("null", "none", "false", "unset"):
            vals.append(val)
    return vals


def diagnose_agent_env(config_text, client="auto", region="global"):
    raw_text = str(config_text or "")
    client_key = (client or "auto").strip().lower()
    if client_key not in VALID_DIAGNOSE_CLIENTS:
        raise ValueError(
            f"Invalid client '{client}': choose from {', '.join(VALID_DIAGNOSE_CLIENTS)}."
        )
    reg = (region or "global").strip().lower()
    if reg not in REGION_ORIGINS:
        raise ValueError(f"Invalid region '{region}': choose from 'global', 'cn', or 'ru'.")

    origin = REGION_ORIGINS[reg]
    openai_base = f"{origin}/v1"

    secrets_masked_count = len(_SECRET_SK_RE.findall(raw_text))
    active_lines = [
        ln for ln in raw_text.splitlines() if not re.match(r"^\s*(?:#|//)", ln)
    ]
    active_text = "\n".join(active_lines)

    if client_key == "auto":
        if re.search(r"\[model_providers|\bwire_api\b|\bcodex\b", active_text, re.IGNORECASE):
            detected_client = "codex"
        elif re.search(
            r"\bANTHROPIC_(?:BASE_URL|AUTH_TOKEN|API_KEY|MODEL|DEFAULT_HAIKU_MODEL)\b|/v1/(?:v1/)?messages\b|Anthropic\s*\(",
            active_text,
        ):
            detected_client = "claude-code"
        elif re.search(r"\bopenAiBaseUrl\b|\bcline\b", active_text, re.IGNORECASE):
            detected_client = "cline"
        elif re.search(r"\boverrideOpenAIBaseUrl\b|\bcursor\b", active_text, re.IGNORECASE):
            detected_client = "cursor"
        else:
            detected_client = "openai-sdk"
    else:
        detected_client = client_key

    issues = []

    # 1) ANTHROPIC_BASE_URL trailing /v1 (causes /v1/v1/messages HTTP 404)
    bad_anthropic_urls = []
    for var_n in ("ANTHROPIC_BASE_URL", "anthropicBaseUrl"):
        for val in _extract_nonempty_var_values(var_n, active_text):
            if val.startswith(("http://", "https://")):
                norm = val.rstrip("/")
                if norm.endswith("/v1") or norm.endswith("/v1/messages"):
                    bad_anthropic_urls.append(val)
    for m_sdk in re.finditer(r"""Anthropic\s*\([^)]*base_url\s*=\s*["'](https?://[^"']+)["']""", active_text):
        val = m_sdk.group(1)
        if val.rstrip("/").endswith("/v1"):
            bad_anthropic_urls.append(val)
    doubled_v1_match = re.search(r"""https?://[^\s"']+/v1/v1/messages\b""", active_text)
    if bad_anthropic_urls or doubled_v1_match:
        sample = bad_anthropic_urls[0] if bad_anthropic_urls else doubled_v1_match.group(0)
        issues.append(
            {
                "severity": "error",
                "code": "anthropic_base_url_trailing_v1",
                "explanation": (
                    f"ANTHROPIC_BASE_URL ('{sample}') includes a trailing '/v1', causing Claude Code and "
                    "Anthropic SDKs to send POST /v1/v1/messages and fail with HTTP 404."
                ),
                "fix": f"Set ANTHROPIC_BASE_URL to '{origin}' (root origin WITHOUT '/v1').",
            }
        )

    # 2) OPENAI_BASE_URL missing /v1
    bad_openai_urls = []
    for var_n in ("OPENAI_BASE_URL", "OPENAI_API_BASE", "openAiBaseUrl", "openaiBaseUrl", "overrideOpenAIBaseUrl"):
        for val in _extract_nonempty_var_values(var_n, active_text):
            if val.startswith(("http://", "https://")):
                p = urllib.parse.urlparse(val.rstrip("/")).path
                if not p or (not p.endswith("/v1") and "/v1/" not in p):
                    bad_openai_urls.append(val)
    for m_oai in re.finditer(r"""(?:Async)?OpenAI\s*\([^)]*base_url\s*=\s*["'](https?://[^"']+)["']""", active_text):
        val = m_oai.group(1)
        p = urllib.parse.urlparse(val.rstrip("/")).path
        if not p or (not p.endswith("/v1") and "/v1/" not in p):
            bad_openai_urls.append(val)
    if detected_client in ("codex", "cursor", "cline", "openai-sdk"):
        for ln in active_lines:
            if "Anthropic(" in ln or re.search(r"ANTHROPIC_BASE_URL", ln, re.IGNORECASE):
                continue
            for m_bu in re.finditer(r"""(?i)(?<![A-Za-z0-9_])base_url\s*[:=]\s*["'](https?://[^"']+)["']""", ln):
                val = m_bu.group(1)
                p = urllib.parse.urlparse(val.rstrip("/")).path
                if not p or (not p.endswith("/v1") and "/v1/" not in p):
                    bad_openai_urls.append(val)
    for m_ep in re.finditer(
        r"""(https?://(?:byesu\.com|byesu\.si|ru\.byesu\.com))/(?:chat/completions|responses|images/generations|images/edits)\b""",
        active_text,
        re.IGNORECASE,
    ):
        bad_openai_urls.append(m_ep.group(0))
    if bad_openai_urls:
        issues.append(
            {
                "severity": "error",
                "code": "openai_base_url_missing_v1",
                "explanation": (
                    f"OpenAI-compatible base URL ('{bad_openai_urls[0]}') is missing the '/v1' suffix, causing "
                    "'/chat/completions' or '/responses' calls to hit non-existent root paths (HTTP 404)."
                ),
                "fix": f"Set OPENAI_BASE_URL / base_url to '{openai_base}' (include '/v1').",
            }
        )

    # 3) Dual Anthropic auth conflict (ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN both present)
    has_anth_key = bool(_extract_nonempty_var_values("ANTHROPIC_API_KEY", active_text))
    has_anth_tok = bool(_extract_nonempty_var_values("ANTHROPIC_AUTH_TOKEN", active_text))
    has_dual_curl_headers = bool(
        re.search(r"(?i)\bx-api-key\s*:", active_text)
        and re.search(r"(?i)\bAuthorization\s*:\s*Bearer\b", active_text)
    )
    if (has_anth_key and has_anth_tok) or has_dual_curl_headers:
        issues.append(
            {
                "severity": "error",
                "code": "dual_anthropic_auth_conflict",
                "explanation": (
                    "Both ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN (or simultaneous x-api-key and Bearer headers) "
                    "are present, triggering Claude Code CLI auth conflicts and HTTP 401 mismatches."
                ),
                "fix": (
                    "Keep only ANTHROPIC_AUTH_TOKEN in ~/.claude/settings.json and unset ANTHROPIC_API_KEY "
                    "in ~/.zshrc / ~/.bashrc (or send a single auth header)."
                ),
            }
        )

    # 4) Proxy hijack (HTTP_PROXY / HTTPS_PROXY / ALL_PROXY set without byesu.com in NO_PROXY)
    active_proxies = []
    for pvar in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        if _extract_nonempty_var_values(pvar, active_text):
            active_proxies.append(pvar)
    if re.search(r"""(?:^|\s)(?:--proxy|-x)\s+["']?(?:https?|socks5h?)://""", active_text):
        active_proxies.append("--proxy")
    if active_proxies:
        no_proxy_raw = _extract_nonempty_var_values("NO_PROXY", active_text)
        for m_np in re.finditer(r"""--noproxy\s+("[^"]*"|'[^']*'|[^\s"']+)""", active_text):
            no_proxy_raw.append(m_np.group(1).strip("\"'"))
        no_proxy_hosts = {
            tok.strip().lower().lstrip(".")
            for chunk in no_proxy_raw
            for tok in re.split(r"[,\s]+", chunk)
            if tok.strip()
        }
        if "*" not in no_proxy_hosts and "byesu.com" not in no_proxy_hosts:
            issues.append(
                {
                    "severity": "warning",
                    "code": "proxy_hijack_missing_no_proxy",
                    "explanation": (
                        f"Proxy variable(s) ({', '.join(active_proxies)}) are set without 'byesu.com' in NO_PROXY, "
                        "which routes SSE streams through local HTTP/TUN proxies and causes TLS errors, 502/524 drops, "
                        "or buffered fake-streaming latency spikes."
                    ),
                    "fix": (
                        'Set NO_PROXY="localhost,127.0.0.1,byesu.com,.byesu.com,byesu.si" '
                        "(and lowercase no_proxy) so gateway requests connect directly."
                    ),
                }
            )

    # 5) Pure image generation model set as chat/code model instead of /v1/images/generations
    is_dedicated_images_call = bool(
        re.search(r"/images/(?:generations|edits)\b|\bimages\.(?:generate|edit)\b", active_text, re.IGNORECASE)
        and not re.search(
            r"/v1/(?:v1/)?messages\b|/chat/completions\b|/responses\b|\bANTHROPIC_(?:MODEL|DEFAULT_)|\[model_providers",
            active_text,
            re.IGNORECASE,
        )
    )
    image_chat_hits = []
    if not is_dedicated_images_call:
        for ln in active_lines:
            if re.match(r"""^\s*(?:export\s+)?["']?(?:IMAGE_MODEL|MEDIA_MODEL|IMG_MODEL)["']?\s*[:=]""", ln, re.IGNORECASE):
                continue
            for m_img in _PURE_IMAGE_MODEL_RE.finditer(ln):
                canon_img = m_img.group(1).lower()
                if canon_img not in image_chat_hits:
                    image_chat_hits.append(canon_img)
    if image_chat_hits:
        joined_imgs = ", ".join(image_chat_hits)
        issues.append(
            {
                "severity": "error",
                "code": "image_model_as_chat_model",
                "explanation": (
                    f"Pure image generation model(s) ({joined_imgs}) are configured as a chat/coding model. "
                    "Image models cannot serve /v1/messages, /v1/chat/completions, or /v1/responses and require "
                    "a dedicated 'media' ('media-gen') group token on POST /v1/images/generations."
                ),
                "fix": (
                    f"Replace {joined_imgs} in your chat/coding config with 'claude-opus-5-5', 'claude-sonnet-5-5', "
                    f"or 'gpt-6.2-sol' (on the 'auto' token group), and call POST {openai_base}/images/generations "
                    "with a 'media' group token for image generation."
                ),
            }
        )

    # 6) Retired or invalid model IDs with exact replacement mapping
    feed, _ = _get_deprecations_feed()
    combined_entries = list(feed.get("entries") or []) + _EXTRA_RETIRED_OR_INVALID_MODELS
    ret_re, ret_lookup, ret_canon = _build_strict_model_matcher(combined_entries)
    seen_retired = set()
    if ret_re is not None:
        for ln in active_lines:
            for m_ret in ret_re.finditer(ln):
                low_id = m_ret.group(1).lower()
                canon_id = ret_canon.get(low_id, m_ret.group(1))
                if canon_id in seen_retired:
                    continue
                if low_id in image_chat_hits:
                    continue
                seen_retired.add(canon_id)
                entry = ret_lookup[low_id]
                replacement = entry.get("byesu_model") or entry.get("official_replacement") or "gpt-6.2-sol"
                action = entry.get("action") or "retired_404"
                sev = "warning" if action == "silent_reroute" else "error"
                eff_date = entry.get("effective_date") or "2026-12"
                extra_notes = entry.get("breaking_changes") or []
                note_suffix = f" ({extra_notes[0]})" if extra_notes else ""
                issues.append(
                    {
                        "severity": sev,
                        "code": "retired_or_invalid_model_id",
                        "model": canon_id,
                        "replacement_model": replacement,
                        "explanation": (
                            f"Model ID '{canon_id}' ({entry.get('vendor', 'Vendor')}, {action} effective {eff_date}) "
                            f"is retired, invalid, or silently rerouted.{note_suffix}"
                        ),
                        "fix": f"Replace '{canon_id}' with '{replacement}'.",
                    }
                )

    # 7) Missing max_tokens or Claude 5.5 deprecated temperature / top_p in /v1/messages payloads
    has_messages_url = bool(re.search(r"/v1/(?:v1/)?messages(?!\s*/count_tokens)\b", active_text, re.IGNORECASE))
    has_messages_sdk = bool(re.search(r"\bmessages\.create\s*\(", active_text))
    has_messages_array = bool(re.search(r"""["']?messages["']?\s*[:=]\s*\[""", active_text))
    has_claude_model = bool(re.search(r"\bclaude-[a-z0-9.-]+", active_text, re.IGNORECASE))
    is_openai_endpoint = bool(
        re.search(r"/chat/completions\b|/responses\b|\bchat\.completions\.create\b|\bresponses\.create\b", active_text)
    )
    has_body_flag = bool(re.search(r"(?:^|\s)(?:-d|--data|--data-raw|--data-binary|--json)\b", active_text))
    is_messages_payload = (
        (has_messages_url and (has_messages_array or has_body_flag))
        or has_messages_sdk
        or (
            has_messages_array
            and has_claude_model
            and not is_openai_endpoint
            and "max_completion_tokens" not in active_text
        )
    )

    if is_messages_payload:
        has_max_tokens = bool(
            re.search(r"""(?<![A-Za-z0-9_])["']?max_tokens["']?(?![A-Za-z0-9_])\s*[:=]""", active_text)
        )
        if not has_max_tokens:
            issues.append(
                {
                    "severity": "error",
                    "code": "messages_missing_max_tokens",
                    "explanation": (
                        "Anthropic POST /v1/messages payload omits the required 'max_tokens' field, which "
                        "immediately fails with HTTP 400 invalid_request_error."
                    ),
                    "fix": 'Add "max_tokens": 4096 (or >= 16384 when thinking is enabled) to the /v1/messages request body.',
                }
            )

    has_temp = bool(re.search(r"""(?<![A-Za-z0-9_])["']?temperature["']?(?![A-Za-z0-9_])\s*[:=]""", active_text))
    has_top_p = bool(re.search(r"""(?<![A-Za-z0-9_])["']?top_p["']?(?![A-Za-z0-9_])\s*[:=]""", active_text))
    has_claude_5_5 = bool(
        re.search(r"\bclaude-(?:opus|sonnet|haiku)-5[-.]5\b|\bclaude-fable-5[-.]2\b", active_text, re.IGNORECASE)
    )
    if (has_temp or has_top_p) and (is_messages_payload or has_claude_5_5):
        bad_sampling = [p for p, present in (("temperature", has_temp), ("top_p", has_top_p)) if present]
        joined_sampling = ", ".join(bad_sampling)
        issues.append(
            {
                "severity": "error",
                "code": "claude_5_5_deprecated_temperature_top_p",
                "explanation": (
                    f"Deprecated sampling parameter(s) ({joined_sampling}) found in Claude 5.5 / /v1/messages payload; "
                    "Anthropic API 2026-10-21 and adaptive/extended thinking reject custom temperature/top_p overrides with HTTP 400."
                ),
                "fix": f"Remove {joined_sampling} from the /v1/messages request body.",
            }
        )

    claude_settings_obj = {
        "env": {
            "ANTHROPIC_BASE_URL": origin,
            "ANTHROPIC_AUTH_TOKEN": "sk-***",
            "ANTHROPIC_MODEL": "claude-opus-5-5",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-5-5",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-5-5",
            "NO_PROXY": "localhost,127.0.0.1,byesu.com,.byesu.com,byesu.si",
        }
    }
    dotenv_clean = "\n".join(
        [
            f"# Anthropic Native (/v1/messages — omit /v1)",
            f"ANTHROPIC_BASE_URL={origin}",
            "ANTHROPIC_AUTH_TOKEN=sk-***",
            "ANTHROPIC_MODEL=claude-opus-5-5",
            "",
            f"# OpenAI-Compatible (/v1/responses & /v1/chat/completions — include /v1)",
            f"OPENAI_BASE_URL={openai_base}",
            "OPENAI_API_KEY=sk-***",
            "OPENAI_MODEL=gpt-6.2-sol",
            "",
            "# Bypass local proxies for direct SSE streaming",
            "NO_PROXY=localhost,127.0.0.1,byesu.com,.byesu.com,byesu.si",
        ]
    )
    codex_toml_clean = "\n".join(
        [
            'model = "gpt-6.2-sol"',
            'model_provider = "byesu"',
            "",
            "[model_providers.byesu]",
            'name = "Byesu API"',
            f'base_url = "{openai_base}"',
            'env_key = "BYESU_API_KEY"',
            'wire_api = "responses"',
        ]
    )

    payload = {
        "healthy": len(issues) == 0,
        "status": (
            "healthy"
            if not issues
            else ("error" if any(i["severity"] == "error" for i in issues) else "warning")
        ),
        "detected_client": detected_client,
        "region": reg,
        "origin": origin,
        "secrets_masked": secrets_masked_count,
        "masked_config_preview": _mask_secrets(raw_text),
        "issue_count": len(issues),
        "issues": issues,
        "clean_configs": {
            "claude_settings_json": json.dumps(claude_settings_obj, indent=2),
            "dotenv": dotenv_clean,
            "codex_toml": codex_toml_clean,
        },
        "doctor_cli": AGENT_ENV_DOCTOR_CLI,
        "cli_one_liner": AGENT_ENV_DOCTOR_CLI,
    }
    return _mask_secrets_obj(payload)


BATCH_VS_CACHE_MODES = {
    "anthropic_5m": {
        "write_multiplier": 1.25,
        "read_multiplier": 0.10,
        "ttl_window": "5m sliding",
        "label": "Anthropic 5m Ephemeral TTL (write 1.25x / read 0.1x)",
    },
    "anthropic_1h": {
        "write_multiplier": 2.00,
        "read_multiplier": 0.10,
        "ttl_window": "1h extended",
        "label": "Anthropic 1h Extended TTL (write 2.0x / read 0.1x)",
    },
    "openai_30m": {
        "write_multiplier": 1.25,
        "read_multiplier": 0.10,
        "ttl_window": "30m-1h standard",
        "label": "OpenAI GPT-5.6+/6.2 30m Prefix Cache (write 1.25x / read 0.1x)",
    },
}

_CACHE_MODE_ALIASES = {
    "anthropic_5m": "anthropic_5m",
    "5m": "anthropic_5m",
    "claude_5m": "anthropic_5m",
    "anthropic_1h": "anthropic_1h",
    "1h": "anthropic_1h",
    "claude_1h": "anthropic_1h",
    "openai_30m": "openai_30m",
    "30m": "openai_30m",
    "openai": "openai_30m",
    "gpt_30m": "openai_30m",
}


def simulate_batch_vs_cache_roi(
    shared_prefix_ratio: float = 0.75,
    request_count: int = 100,
    cache_hit_rate: float = 0.88,
    cache_mode: str = "anthropic_5m",
    output_to_input_ratio: float = 0.2,
) -> dict:
    """Compare Async 24h Batch (0.50x flat) vs Real-Time Sync 0.1x Prompt Caching using pure relative multipliers."""
    raw_mode = str(cache_mode or "anthropic_5m").strip().lower()
    mode_key = _CACHE_MODE_ALIASES.get(raw_mode)
    if not mode_key:
        raise ValueError(
            f"Unsupported cache_mode '{cache_mode}'. Expected one of: anthropic_5m, anthropic_1h, openai_30m."
        )
    spec = BATCH_VS_CACHE_MODES[mode_key]
    w = float(spec["write_multiplier"])
    r = float(spec["read_multiplier"])

    p_val = float(0.75 if shared_prefix_ratio is None else shared_prefix_ratio)
    if p_val > 1.0:
        p_val = p_val / 100.0
    p = min(0.98, max(0.05, p_val))

    n_val = int(100 if request_count is None else request_count)
    n = min(100000, max(1, n_val))

    h_val = float(0.88 if cache_hit_rate is None else cache_hit_rate)
    if h_val > 1.0:
        h_val = h_val / 100.0
    h = min(0.99, max(0.0, h_val))

    o_val = float(0.2 if output_to_input_ratio is None else output_to_input_ratio)
    o = min(5.0, max(0.01, o_val))

    # Request 1 writes cold prefix at w; (n - 1) follow-up requests hit at r (0.10x) with rate h or rewrite at w on miss
    if n == 1:
        prefix_unit_mult = w
    else:
        prefix_unit_mult = (w + (n - 1) * (h * r + (1.0 - h) * w)) / n

    effective_input_mult = p * prefix_unit_mult + (1.0 - p) * 1.0
    batch_input_mult = 0.50

    output_weight = 5.0
    uncached_total_units = 1.0 + output_weight * o
    batch_total_units = 0.50 * uncached_total_units
    cache_total_units = effective_input_mult + output_weight * o
    total_cache_mult = cache_total_units / uncached_total_units
    batch_total_mult = batch_total_units / uncached_total_units  # 0.500x

    # Exact input break-even shared prefix ratio where effective_input_mult == 0.50:
    # p * prefix_unit_mult + (1 - p) = 0.50 => p = 0.50 / (1 - prefix_unit_mult)
    denom = 1.0 - prefix_unit_mult
    input_be_ratio = None
    if denom > 1e-6:
        cand_in_be = 0.50 / denom
        if 0.0 < cand_in_be <= 0.99:
            input_be_ratio = cand_in_be

    # Exact total blended (input + 5x output) break-even shared prefix ratio where total_cache_mult == 0.50:
    # 1 - p * (1 - prefix_unit_mult) + 5*o = 0.50 + 2.5*o => p = (0.50 + 2.5*o) / (1 - prefix_unit_mult)
    total_be_ratio = None
    if denom > 1e-6:
        cand_tot_be = (0.50 + 2.5 * o) / denom
        if 0.0 < cand_tot_be <= 0.99:
            total_be_ratio = cand_tot_be

    beats_batch_input = effective_input_mult <= 0.50
    beats_batch_total = total_cache_mult <= 0.50

    if beats_batch_total:
        zone = "realtime_cache_wins_total_and_latency"
        recommended = "realtime_sync_0_1x_cache"
        be_str = f"{input_be_ratio * 100.0:.1f}%" if input_be_ratio is not None else "threshold"
        summary = (
            f"Real-Time Sync 0.1x Prompt Caching wins on BOTH cost and latency: effective input drops to "
            f"{effective_input_mult:.3f}x (above the {be_str} input break-even) and total blended spend drops to "
            f"{total_cache_mult:.3f}x (beating Async Batch 0.500x) with ~1-2s streaming TTFT instead of up to 24h queue wait."
        )
    elif beats_batch_input:
        zone = "realtime_cache_wins_input_output_tradeoff"
        recommended = "realtime_sync_0_1x_cache_for_interactive_or_batch_for_offline_long_output"
        be_str = f"{input_be_ratio * 100.0:.1f}%" if input_be_ratio is not None else "threshold"
        summary = (
            f"Input win with output trade-off: Real-Time Sync 0.1x Cache beats Async Batch on input tokens "
            f"({effective_input_mult:.3f}x vs 0.500x; input break-even is {be_str} shared prefix) and delivers ~1-2s TTFT. "
            f"Because Async Batch also discounts 5x-weighted output tokens by 50% (output_to_input_ratio={o:.2f}), "
            f"total blended multiplier is {total_cache_mult:.3f}x (Sync Cache) vs 0.500x (24h Batch). "
            f"Choose Sync 0.1x Cache for real-time pipelines or compact JSON outputs (output_to_input_ratio < 0.16); "
            f"choose Async Batch only for non-urgent overnight generation-heavy jobs."
        )
    else:
        zone = "async_batch_wins_cost"
        recommended = "async_24h_batch_or_disable_cache_on_low_hit_sync"
        be_req = (
            f"shared_prefix_ratio >= {input_be_ratio * 100.0:.1f}%"
            if input_be_ratio is not None
            else "higher cache_hit_rate / larger request_count to amortize cold cache writes"
        )
        summary = (
            f"Honest boundary: Async 24h Batch (0.500x flat) is cheaper here. Cold {w:.2f}x cache-write surcharges "
            f"and uncached input tails keep Real-Time Cache at {effective_input_mult:.3f}x input and "
            f"{total_cache_mult:.3f}x total blended units (beating Batch on input requires {be_req}). "
            f"Use Async 24h Batch if 24h offline turnaround is acceptable, or omit cache_control on low-hit sync traffic."
        )

    cache_ctrl_obj = (
        '{"type": "ephemeral", "ttl": "1h"}' if mode_key == "anthropic_1h" else '{"type": "ephemeral"}'
    )
    curl_snippet = "\n".join(
        [
            "curl -sS https://byesu.com/v1/messages \\",
            '  -H "x-api-key: $BYESU_API_KEY" \\',
            '  -H "anthropic-version: 2023-06-01" \\',
            '  -H "content-type: application/json" \\',
            "  -d '{",
            '    "model": "claude-sonnet-5-5",',
            '    "max_tokens": 1024,',
            '    "system": [{"type": "text", "text": "<STATIC_SHARED_PREFIX_1024_PLUS_TOKENS>", '
            f'"cache_control": {cache_ctrl_obj}}}],',
            '    "messages": [{"role": "user", "content": "Evaluate item #1 against the cached rubric."}]',
            "  }' | jq '.usage | {input_tokens, cache_creation_input_tokens, cache_read_input_tokens, output_tokens}'",
        ]
    )
    python_snippet = "\n".join(
        [
            "import anthropic, os",
            '# Omit /v1 so the SDK targets native https://byesu.com/v1/messages directly',
            'client = anthropic.Anthropic(base_url="https://byesu.com", api_key=os.environ["BYESU_API_KEY"])',
            f'SHARED_SYSTEM = [{{"type": "text", "text": "<STATIC_SHARED_PREFIX_1024_PLUS_TOKENS>", "cache_control": {cache_ctrl_obj}}}]',
            "msg = client.messages.create(",
            '    model="claude-sonnet-5-5",',
            "    max_tokens=1024,",
            "    system=SHARED_SYSTEM,",
            '    messages=[{"role": "user", "content": "Triage item #1 in real time (<2s TTFT)."}],',
            ")",
            "print(msg.usage.cache_creation_input_tokens, msg.usage.cache_read_input_tokens)",
        ]
    )

    return {
        "inputs": {
            "cache_mode": mode_key,
            "cache_mechanics_label": spec["label"],
            "shared_prefix_ratio": round(p, 4),
            "request_count": n,
            "cache_hit_rate": round(h, 4),
            "output_to_input_ratio": round(o, 4),
            "output_token_weight_vs_input": output_weight,
        },
        "multipliers": {
            "uncached_sync_input_multiplier": 1.0,
            "cache_write_multiplier": w,
            "cache_read_multiplier": r,
            "async_batch_input_multiplier": batch_input_mult,
            "async_batch_total_blended_multiplier": batch_total_mult,
            "shared_prefix_unit_multiplier": round(prefix_unit_mult, 4),
            "realtime_cache_effective_input_multiplier": round(effective_input_mult, 4),
            "realtime_cache_total_blended_multiplier": round(total_cache_mult, 4),
            "input_savings_vs_uncached_pct": round((1.0 - effective_input_mult) * 100.0, 2),
            "input_delta_vs_batch_multiplier": round(effective_input_mult - batch_input_mult, 4),
            "total_delta_vs_batch_multiplier": round(total_cache_mult - batch_total_mult, 4),
        },
        "breakeven": {
            "input_breakeven_shared_prefix_ratio": round(input_be_ratio, 4) if input_be_ratio is not None else None,
            "input_breakeven_shared_prefix_pct": round(input_be_ratio * 100.0, 2) if input_be_ratio is not None else None,
            "total_blended_breakeven_shared_prefix_ratio": round(total_be_ratio, 4) if total_be_ratio is not None else None,
            "total_blended_breakeven_shared_prefix_pct": round(total_be_ratio * 100.0, 2) if total_be_ratio is not None else None,
            "realtime_beats_batch_on_input": beats_batch_input,
            "realtime_beats_batch_on_total_blended": beats_batch_total,
            "max_output_ratio_for_total_cache_win": 0.16,
        },
        "latency_sla": {
            "realtime_sync_cache": {
                "ttft": "~1-2s streaming TTFT",
                "completion_mode": "Immediate synchronous streaming",
                "ttl_behavior": f"Deterministic {spec['ttl_window']} TTL window when requests fire inside window",
            },
            "async_24h_batch": {
                "turnaround_sla": "Up to 24h asynchronous offline batch queue",
                "ttl_behavior": "No deterministic 5m TTL cache reuse across distributed offline batch workers",
            },
        },
        "verdict": {
            "zone": zone,
            "recommended_strategy": recommended,
            "summary": summary,
            "when_realtime_0_1x_cache_wins": (
                "High shared static prefix (>=66.5% at 88% hit rate / 100 requests on 1.25x write), "
                "interactive or sub-minute pipeline SLAs (<2s TTFT), and structured classification/extraction/triage "
                "(output_to_input_ratio < 0.16 beats 24h Batch on total blended cost as well as input)."
            ),
            "when_async_batch_0_5x_wins": (
                "Low shared prefix (<66.5%), low follow-up cache hit rate, tiny request counts with 2.0x 1h cache writes, "
                "or non-urgent overnight generation sweeps with high output_to_input_ratio (>=0.20) where Batch's 50% "
                "discount on 5x-weighted output tokens outweighs input cache savings."
            ),
        },
        "verification_snippets": {
            "anthropic_messages_curl": curl_snippet,
            "anthropic_messages_python": python_snippet,
        },
        "interactive_calculator_url": "https://docs.byesu.com/en/tools/prompt-cache-analyzer",
        "conversion_cta_url": "https://byesu.com/register?utm_source=docs&utm_medium=batch_vs_cache_calc",
        "pricing_model_note": (
            "Pure relative multipliers (1x input, 5x output, 0.1x cached read, 1.25x 5m/30m or 2.0x 1h cache write "
            "vs 0.5x async batch); live pay-as-you-go group multipliers are visible after sign-in at https://byesu.com/pricing."
        ),
    }


def call_tool(name, args):
    if name == "get_llm_benchmarks":
        data, _ = _get_benchmarks_feed()
        filt = (args.get("model") or "").strip().lower()
        if filt and isinstance(data, dict):
            models = data.get("models") or data.get("text") or []
            if isinstance(models, list):
                matched = [m for m in models if filt in str(m.get("model", "")).lower()]
                return json.dumps(
                    {"period": data.get("period") or data.get("week"), "source": "https://byesu.com/benchmarks", "license": "CC BY 4.0", "matches": matched},
                    ensure_ascii=False,
                    indent=2,
                )
        return json.dumps(data, ensure_ascii=False, indent=2)

    if name == "audit_model_deprecations":
        feed, _ = _get_deprecations_feed()
        snippet = args.get("snippet") or ""
        return json.dumps(scan_deprecations(snippet, feed), ensure_ascii=False, indent=2)

    if name == "scan_codebase_deprecations":
        feed, feed_source = _get_deprecations_feed()
        res = scan_codebase_deprecations(
            files=args.get("files"),
            snippet=args.get("snippet"),
            strict=bool(args.get("strict", False)),
            feed=feed,
            feed_source=feed_source,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    if name == "generate_upstream_peering_config":
        res = generate_upstream_peering_config(
            platform=args.get("platform", "all"),
            families=args.get("families"),
            region=args.get("region", "global"),
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    if name == "estimate_multimodal_4k_batch":
        res = estimate_multimodal_4k_batch(
            width=args.get("width", 2048),
            height=args.get("height", 2048),
            image_count=args.get("image_count", 1000),
            vision_turns=args.get("vision_turns", 1),
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    if name == "generate_failover_router_config":
        res = generate_failover_router_config(
            preset=args.get("preset", "coding_agent_ha"),
            primary_model=args.get("primary_model"),
            fallback_models=args.get("fallback_models"),
            ttft_timeout_ms=args.get("ttft_timeout_ms", 6000),
            max_retries=args.get("max_retries", 2),
            preserve_prompt_cache=args.get("preserve_prompt_cache", True),
            region=args.get("region", "global"),
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    if name == "validate_strict_json_schema":
        raw_schema = args.get("schema")
        if isinstance(raw_schema, dict):
            parsed = raw_schema
        else:
            parsed = json.loads(str(raw_schema or "{}"))
        return json.dumps(lint_and_fix_strict_schema(parsed), ensure_ascii=False, indent=2)

    if name == "generate_verification_suite":
        base_url = (args.get("base_url") or "https://byesu.com").strip()
        model = (args.get("model") or "claude-opus-5-5").strip()
        runner = (args.get("runner") or "python").strip().lower()
        return build_verification_suite(base_url=base_url, model=model, runner=runner)

    if name in ("lookup_api_error", "diagnose_api_error"):
        query = (args.get("query") or "").strip()
        lang = args.get("lang") or "en"
        slug = match_error_slug(query)
        if not slug:
            return "No matching error guide found. Browse all 34 guides at https://docs.byesu.com/en/errors"
        url = f"https://docs.byesu.com{_lang_prefix(lang)}/errors/{slug}"
        try:
            md = _http_get(url, accept="text/markdown")
        except urllib.error.HTTPError:
            url = f"https://docs.byesu.com/en/errors/{slug}"
            md = _http_get(url, accept="text/markdown")
        return f"Source: {url}\n\n{md}"

    if name == "compare_models":
        query = (args.get("query") or "").strip()
        lang = args.get("lang") or "en"
        slug = match_compare_slug(query) or "claude-opus-5-5-vs-gpt-6-2"
        url = f"https://docs.byesu.com{_lang_prefix(lang)}/compare/{slug}"
        try:
            md = _http_get(url, accept="text/markdown")
        except urllib.error.HTTPError:
            url = f"https://docs.byesu.com/en/compare/{slug}"
            md = _http_get(url, accept="text/markdown")
        return f"Source: {url}\n\n{md}"

    if name == "get_client_setup":
        client_key = (args.get("client") or "").strip().lower()
        lang = args.get("lang") or "en"
        slug = CLIENT_SLUGS.get(client_key, client_key)
        url = f"https://docs.byesu.com{_lang_prefix(lang)}/clients/{slug}"
        try:
            md = _http_get(url, accept="text/markdown")
        except urllib.error.HTTPError:
            url = f"https://docs.byesu.com/en/clients/{slug}"
            md = _http_get(url, accept="text/markdown")
        return f"Source: {url}\n\n{md}"

    if name == "get_gateway_overview":
        return _http_get("https://byesu.com/llms.txt", accept="text/plain")

    if name == "analyze_cache_trace":
        trace_text = args.get("trace_text") or ""
        if not isinstance(trace_text, str):
            trace_text = json.dumps(trace_text, ensure_ascii=False)
        return json.dumps(analyze_cache_trace(trace_text), ensure_ascii=False, indent=2)

    if name == "diagnose_agent_env":
        raw_cfg = args.get("config_text")
        if raw_cfg is None:
            raw_cfg = ""
        elif not isinstance(raw_cfg, str):
            raw_cfg = json.dumps(raw_cfg, ensure_ascii=False)
        res = diagnose_agent_env(
            config_text=raw_cfg,
            client=args.get("client", "auto"),
            region=args.get("region", "global"),
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    if name == "simulate_batch_vs_cache_roi":
        res = simulate_batch_vs_cache_roi(
            shared_prefix_ratio=args.get("shared_prefix_ratio", 0.75),
            request_count=args.get("request_count", 100),
            cache_hit_rate=args.get("cache_hit_rate", 0.88),
            cache_mode=args.get("cache_mode", "anthropic_5m"),
            output_to_input_ratio=args.get("output_to_input_ratio", 0.2),
        )
        return json.dumps(res, ensure_ascii=False, indent=2)

    raise ValueError(f"Unknown tool: {name}")


def handle_request(req):
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {},
                    "resources": {},
                    "prompts": {},
                },
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            text = call_tool(params.get("name"), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": text}]}}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
            }
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": RESOURCES}}
    if method == "resources/read":
        try:
            content_obj = read_resource_uri(params.get("uri"))
            return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [content_obj]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        try:
            payload = get_prompt_payload(params.get("name"), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": req_id, "result": payload}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


_CI_SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    ".venv",
    "venv",
    "__pycache__",
}
_CI_SKIP_FILES = {"deprecations-2026.json"}
_CI_ALLOWED_EXTS = {
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".go",
    ".rs",
    ".sh",
}
_CI_MAX_FILE_BYTES = 2 * 1024 * 1024


def _is_ci_scannable_filename(fname: str) -> bool:
    if fname in _CI_SKIP_FILES:
        return False
    if fname.startswith(".env"):
        return True
    _, ext = os.path.splitext(fname)
    return ext.lower() in _CI_ALLOWED_EXTS


def _gha_escape(msg: str) -> str:
    return str(msg).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def collect_ci_scan_files(scan_path: str):
    abs_target = os.path.abspath(scan_path)
    if not os.path.exists(abs_target):
        raise FileNotFoundError(f"Scan path does not exist: {scan_path}")

    cwd = os.path.abspath(os.getcwd())
    if abs_target == cwd or abs_target.startswith(cwd + os.sep):
        rel_base = cwd
    else:
        rel_base = abs_target if os.path.isdir(abs_target) else os.path.dirname(abs_target)

    collected = []

    def _read_candidate(full_path: str):
        try:
            if os.path.getsize(full_path) > _CI_MAX_FILE_BYTES:
                return
            with open(full_path, "rb") as fh:
                raw = fh.read()
            if b"\x00" in raw[:4096]:
                return
            text = raw.decode("utf-8", errors="replace")
        except OSError:
            return
        rel = os.path.relpath(full_path, rel_base).replace(os.sep, "/")
        collected.append({"path": rel, "content": text})

    if os.path.isfile(abs_target):
        if os.path.basename(abs_target) not in _CI_SKIP_FILES:
            _read_candidate(abs_target)
        return collected

    for root, dirs, files in os.walk(abs_target):
        dirs[:] = sorted(d for d in dirs if d not in _CI_SKIP_DIRS)
        for fname in sorted(files):
            if _is_ci_scannable_filename(fname):
                _read_candidate(os.path.join(root, fname))
    return collected


def _matches_schema_glob(rel_path: str, pattern: str) -> bool:
    norm_pat = pattern.strip().replace("\\", "/")
    if not norm_pat:
        return False
    base = os.path.basename(rel_path)
    if fnmatch.fnmatch(rel_path, norm_pat) or fnmatch.fnmatch(base, norm_pat):
        return True
    if "**/" in norm_pat:
        collapsed = norm_pat.replace("**/", "")
        if fnmatch.fnmatch(rel_path, collapsed) or fnmatch.fnmatch(base, collapsed):
            return True
    return False


def run_ci_scan(
    scan_path: str,
    strict: bool = False,
    json_output: bool = False,
    schema_glob: str = None,
    out=None,
    err=None,
    github_actions: bool = None,
) -> int:
    out_stream = out if out is not None else sys.stdout
    err_stream = err if err is not None else sys.stderr
    is_gha = (
        github_actions
        if github_actions is not None
        else (os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true")
    )

    files = collect_ci_scan_files(scan_path)
    report = scan_codebase_deprecations(files=files, strict=strict)

    schema_findings = []
    if schema_glob and str(schema_glob).strip():
        pat = str(schema_glob).strip()
        for f_obj in files:
            rel_path = f_obj["path"]
            if not _matches_schema_glob(rel_path, pat):
                continue
            try:
                parsed = json.loads(f_obj["content"])
            except json.JSONDecodeError as exc:
                schema_findings.append(
                    {
                        "file": rel_path,
                        "line": exc.lineno or 1,
                        "valid": False,
                        "issue_count": 1,
                        "issues": [{"path": "$", "rule": "invalid_json", "message": str(exc)}],
                    }
                )
                continue
            lint_res = lint_and_fix_strict_schema(parsed)
            if not lint_res["valid"]:
                schema_findings.append(
                    {
                        "file": rel_path,
                        "line": 1,
                        "valid": False,
                        "issue_count": lint_res["issue_count"],
                        "issues": lint_res["issues"],
                    }
                )

    report["schema_glob"] = schema_glob
    report["schema_findings"] = schema_findings
    report["summary"]["schema_issues"] = len(schema_findings)
    if strict and schema_findings:
        report["strict_passed"] = False
        report["exit_code"] = 1

    if is_gha:
        ann_stream = err_stream if json_output else out_stream
        for f in report["findings"]:
            lvl = "error" if (strict or f.get("action") in ("hard_shutdown_404", "retired_404")) else "warning"
            repl = f.get("byesu_model") or f.get("official_replacement") or "supported replacement"
            msg = (
                f"[{f.get('action')}] {f.get('model')} ({f.get('vendor')}, effective {f.get('effective_date')}) "
                f"-> migrate to {repl}"
            )
            ann_stream.write(f"::{lvl} file={f['file']},line={f['line']}::{_gha_escape(msg)}\n")
        for w in report["parameter_warnings"]:
            lvl = "error" if strict else "warning"
            msg = f"[{w.get('trap')}] {w.get('message')}"
            ann_stream.write(f"::{lvl} file={w['file']},line={w['line']}::{_gha_escape(msg)}\n")
        for sf in schema_findings:
            lvl = "error" if strict else "warning"
            msg = f"[invalid_strict_json_schema] {sf['issue_count']} strict JSON Schema issue(s) in {sf['file']}"
            ann_stream.write(f"::{lvl} file={sf['file']},line={sf['line']}::{_gha_escape(msg)}\n")
        ann_stream.flush()

    if json_output:
        out_stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        out_stream.flush()
    else:
        s = report["summary"]
        status_word = "FAIL" if report["exit_code"] != 0 else "PASS"
        out_stream.write(
            f"[byesu-mcp v{SERVER_INFO['version']} CI Audit] {status_word} | "
            f"scanned={report['scanned_files']} files | "
            f"retired_404={s['hard_shutdown_or_retired_404']} | "
            f"silent_reroute={s['silent_reroute']} | "
            f"param_traps={s['parameter_warnings']} | "
            f"schema_issues={s['schema_issues']}\n"
        )
        for f in report["findings"]:
            repl = f.get("byesu_model") or f.get("official_replacement") or "see docs"
            out_stream.write(
                f"  - {f['file']}:{f['line']} [{f['action']} {f['effective_date']}] "
                f"{f['model']} -> {repl}\n"
            )
        for w in report["parameter_warnings"]:
            out_stream.write(f"  - {w['file']}:{w['line']} [{w['trap']}] {w['message']}\n")
        for sf in schema_findings:
            out_stream.write(
                f"  - {sf['file']}:{sf['line']} [invalid_strict_json_schema] "
                f"{sf['issue_count']} strict schema issue(s)\n"
            )
        out_stream.flush()

    return int(report["exit_code"])


def serve_stdio():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


def main(argv=None):
    args_list = sys.argv[1:] if argv is None else list(argv)
    if not args_list or args_list == ["--stdio"]:
        return serve_stdio()

    parser = argparse.ArgumentParser(
        prog="byesu-mcp",
        description="Zero-dependency MCP server (stdio) and CI repository deprecation & strict schema auditor.",
    )
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="Run Model Context Protocol JSON-RPC 2.0 server over stdin/stdout (default when no flags given).",
    )
    parser.add_argument(
        "--ci-scan",
        metavar="PATH",
        help="Recursively scan directory or file for 2026-2027 retired/rerouted LLM model IDs and parameter traps.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 when retired/rerouted models, parameter traps, or strict schema violations are found.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON audit report on stdout.",
    )
    parser.add_argument(
        "--schema-glob",
        metavar="PATTERN",
        default=None,
        help="Optional glob pattern (e.g. '*schema*.json') to lint matched JSON files for OpenAI/Claude strict mode.",
    )
    parser.add_argument("--version", action="version", version=SERVER_INFO["version"])
    parsed = parser.parse_args(args_list)

    if parsed.ci_scan:
        return run_ci_scan(
            scan_path=parsed.ci_scan,
            strict=parsed.strict,
            json_output=parsed.json,
            schema_glob=parsed.schema_glob,
        )
    return serve_stdio()


if __name__ == "__main__":
    sys.exit(main())
