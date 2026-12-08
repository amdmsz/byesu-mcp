#!/usr/bin/env python3
"""byesu-mcp: Lightweight, zero-dependency read-only MCP server for byesu.com & docs.byesu.com.

Speaks Model Context Protocol (JSON-RPC 2.0 over stdio) using Python's standard library only.
Exposes nine read-only developer tools:
  - get_llm_benchmarks: live weekly production TTFT p50/p95, uptime & output speed (CC BY 4.0)
  - audit_model_deprecations: scans code/.env/YAML or model IDs for 2026-2027 shutdowns & silent reroutes
  - validate_strict_json_schema: validates & auto-patches OpenAI/Claude strict JSON schemas (400 invalid_json_schema)
  - analyze_cache_trace: diagnoses 5m TTL thrashing, stripped cache_control, prefix mutations & 0.1x cache savings
  - generate_verification_suite: generates a 5-probe Python/curl LLM API gateway authenticity & protocol verifier
  - lookup_api_error: fetches code-level troubleshooting guides via Accept: text/markdown
  - compare_models: fetches side-by-side LLM & gateway comparison guides via Accept: text/markdown
  - get_client_setup: fetches client integration guides (Claude Code, Cursor, Cline, Dify, n8n, etc.)
  - get_gateway_overview: fetches byesu.com/llms.txt
"""
import copy
from datetime import datetime
import json
import re
import sys
import urllib.error
import urllib.request

SERVER_INFO = {"name": "byesu-mcp", "version": "0.2.5"}
PROTOCOL_VERSION = "2024-11-05"
USER_AGENT = "byesu-mcp/0.2.5 (+https://byesu.com)"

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
]


def _http_get(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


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


def call_tool(name, args):
    if name == "get_llm_benchmarks":
        raw = _http_get("https://byesu.com/benchmarks/latest.json", accept="application/json")
        data = json.loads(raw)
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
        return raw

    if name == "audit_model_deprecations":
        raw = _http_get("https://docs.byesu.com/data/deprecations-2026.json", accept="application/json")
        feed = json.loads(raw)
        snippet = args.get("snippet") or ""
        return json.dumps(scan_deprecations(snippet, feed), ensure_ascii=False, indent=2)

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

    if name == "lookup_api_error":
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
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "notifications/initialized":
        return None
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
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main():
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


if __name__ == "__main__":
    main()
