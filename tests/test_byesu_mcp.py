import json
import os
import unittest
import byesu_mcp


class TestByesuMcp(unittest.TestCase):
    def test_initialize(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "byesu-mcp")
        self.assertEqual(resp["result"]["serverInfo"]["version"], "0.2.4")

    def test_tools_list(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(
            names,
            [
                "get_llm_benchmarks",
                "audit_model_deprecations",
                "validate_strict_json_schema",
                "generate_verification_suite",
                "lookup_api_error",
                "compare_models",
                "get_client_setup",
                "get_gateway_overview",
            ],
        )

    def test_scan_deprecations(self):
        sample_feed = {
            "verified_at": "2026-12-05",
            "license": "CC BY 4.0",
            "entries": [
                {
                    "vendor": "OpenAI",
                    "legacy_ids": ["gpt-5", "gpt-5-2025-08-07"],
                    "action": "hard_shutdown_404",
                    "effective_date": "2026-12-11",
                    "official_replacement": "gpt-6.2-sol",
                    "byesu_model": "gpt-6.2-sol",
                    "breaking_changes": ["Use max_completion_tokens"],
                    "official_source": "https://developers.openai.com/api/docs/deprecations",
                },
                {
                    "vendor": "Google",
                    "legacy_ids": ["gemini-2.5-pro"],
                    "action": "silent_reroute",
                    "effective_date": "2026-12-01",
                    "official_replacement": "gemini-3.8-flash",
                    "byesu_model": "gemini-4-argon",
                    "breaking_changes": ["Silently rerouted"],
                    "official_source": "https://ai.google.dev/gemini-api/docs/deprecations",
                },
            ],
        }
        snippet = 'OPENAI_MODEL="gpt-5"\nFALLBACK_MODEL=gemini-2.5-pro\nSAFE_MODEL=gpt-6.2-sol'
        res = byesu_mcp.scan_deprecations(snippet, sample_feed)
        self.assertEqual(res["matched_count"], 2)
        self.assertEqual(res["matches"][0]["matched_ids"], ["gpt-5"])
        self.assertEqual(res["matches"][1]["action"], "silent_reroute")
        # Ensure gpt-5 does not false-positive on gpt-5-mini when only gpt-5-mini is in snippet
        res_no_fp = byesu_mcp.scan_deprecations("model: gpt-5-mini", sample_feed)
        self.assertEqual(res_no_fp["matched_count"], 0)
        # Verify server.json schema constraints
        server_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "server.json")
        with open(server_path, "r", encoding="utf-8") as fh:
            srv = json.load(fh)
        self.assertEqual(srv["version"], "0.2.4")
        self.assertLessEqual(len(srv["description"]), 100)

    def test_validate_strict_json_schema(self):
        broken = {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 3},
                "note": {"type": "string"},
                "choice": {"oneOf": [{"type": "string"}, {"type": "integer"}]},
            },
            "required": ["title"],
        }
        res = json.loads(byesu_mcp.call_tool("validate_strict_json_schema", {"schema": json.dumps(broken)}))
        self.assertFalse(res["valid"])
        self.assertGreaterEqual(res["issue_count"], 3)
        fixed = res["fixed_schema"]
        self.assertIs(fixed["additionalProperties"], False)
        self.assertEqual(fixed["required"], ["title", "note", "choice"])
        self.assertEqual(fixed["properties"]["note"]["type"], ["string", "null"])
        self.assertIn("anyOf", fixed["properties"]["choice"])
        recheck = byesu_mcp.lint_and_fix_strict_schema(fixed)
        self.assertTrue(recheck["valid"])

    def test_generate_verification_suite(self):
        py_script = byesu_mcp.call_tool(
            "generate_verification_suite",
            {"base_url": "https://byesu.com/v1/", "model": "claude-opus-5-5", "runner": "python"},
        )
        self.assertIn('ROOT = "https://byesu.com"', py_script)
        self.assertIn("/v1/messages", py_script)
        self.assertIn("signature", py_script)
        curl_script = byesu_mcp.call_tool(
            "generate_verification_suite",
            {"base_url": "https://byesu.com", "model": "gpt-6.2-sol", "runner": "curl"},
        )
        self.assertIn("curl -sS", curl_script)
        self.assertIn("gpt-6.2-sol", curl_script)

    def test_error_matching(self):
        self.assertEqual(
            byesu_mcp.match_error_slug("temperature 400 extra inputs"),
            "claude-api-400-temperature-top-p-not-supported",
        )
        self.assertEqual(
            byesu_mcp.match_error_slug("openai 429 rate_limit_exceeded"),
            "openai-api-429-rate-limit-vs-quota",
        )
        self.assertEqual(
            byesu_mcp.match_error_slug("anthropic 529 overloaded"),
            "anthropic-api-error-529-overloaded",
        )
        self.assertEqual(
            byesu_mcp.match_error_slug("openai 400 invalid_json_schema additionalProperties"),
            "openai-400-invalid-json-schema",
        )
        self.assertEqual(
            byesu_mcp.match_error_slug("openai 404 model_not_found gpt-5"),
            "openai-api-404-model-not-found",
        )
        self.assertEqual(
            byesu_mcp.match_error_slug("cursor override openai base url verify"),
            "cursor-custom-base-url-errors",
        )

    def test_compare_matching(self):
        self.assertEqual(
            byesu_mcp.match_compare_slug("claude opus 5.5 vs gpt 6.2"),
            "claude-opus-5-5-vs-gpt-6-2",
        )
        self.assertEqual(
            byesu_mcp.match_compare_slug("sonnet 5.5 vs deepseek v4"),
            "claude-sonnet-5-5-vs-deepseek-v4",
        )
        self.assertEqual(
            byesu_mcp.match_compare_slug("image pricing 4k"),
            "image-video-api-pricing",
        )
        self.assertEqual(
            byesu_mcp.match_compare_slug("gpt 6.2 vs deepseek v4"),
            "gpt-6-2-vs-deepseek-v4",
        )
        self.assertEqual(
            byesu_mcp.match_compare_slug("cursor vs claude code vs cline"),
            "cursor-vs-claude-code-vs-cline",
        )

    def test_client_slugs(self):
        for key, expected in [
            ("claude-code", "claude-cli"),
            ("kilocode", "kilo-code"),
            ("immersive-translate", "immersive-translate"),
            ("dify", "dify"),
            ("n8n", "n8n"),
            ("lobe-chat", "lobechat"),
            ("openwebui", "open-webui"),
            ("chatgpt-next-web", "nextchat"),
            ("silly-tavern", "sillytavern"),
            ("windsurf", "windsurf"),
            ("zed", "zed"),
            ("trae", "trae"),
            ("crewai", "crewai"),
            ("ag2", "autogen"),
            ("openhands", "openhands"),
            ("goose", "goose"),
            ("langgraph", "langgraph"),
            ("avante.nvim", "neovim"),
        ]:
            self.assertEqual(byesu_mcp.CLIENT_SLUGS[key], expected)


if __name__ == "__main__":
    unittest.main()
