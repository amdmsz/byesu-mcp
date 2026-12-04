#!/usr/bin/env python3
"""byesu-mcp: Lightweight, zero-dependency read-only MCP server for byesu.com & docs.byesu.com.

Speaks Model Context Protocol (JSON-RPC 2.0 over stdio) using Python's standard library only.
Exposes six read-only developer tools:
  - get_llm_benchmarks: live weekly production TTFT p50/p95, uptime & output speed (CC BY 4.0)
  - audit_model_deprecations: scans code/.env/YAML or model IDs for 2026-2027 shutdowns & silent reroutes
  - lookup_api_error: fetches code-level troubleshooting guides via Accept: text/markdown
  - compare_models: fetches side-by-side LLM & gateway comparison guides via Accept: text/markdown
  - get_client_setup: fetches client integration guides (Claude Code, Cursor, Cline, Dify, n8n, etc.)
  - get_gateway_overview: fetches byesu.com/llms.txt
"""
import json
import re
import sys
import urllib.error
import urllib.request

SERVER_INFO = {"name": "byesu-mcp", "version": "0.2.3"}
PROTOCOL_VERSION = "2024-11-05"
USER_AGENT = "byesu-mcp/0.2.3 (+https://byesu.com)"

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
