import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import byesu_mcp


class TestByesuMcp(unittest.TestCase):
    def setUp(self):
        byesu_mcp._FEED_CACHE.clear()

    def test_initialize_and_manifest_versions(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "byesu-mcp")
        self.assertEqual(resp["result"]["serverInfo"]["version"], "0.3.0")
        caps = resp["result"]["capabilities"]
        self.assertIn("tools", caps)
        self.assertIn("resources", caps)
        self.assertIn("prompts", caps)

        # Verify server.json schema & OCI tag constraints
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root_dir, "server.json"), "r", encoding="utf-8") as fh:
            srv = json.load(fh)
        self.assertEqual(srv["version"], "0.3.0")
        self.assertEqual(srv["packages"][0]["identifier"], "ghcr.io/amdmsz/byesu-mcp:0.3.0")
        self.assertLessEqual(len(srv["description"]), 100)

        with open(os.path.join(root_dir, "pyproject.toml"), "r", encoding="utf-8") as fh:
            pyproject_txt = fh.read()
        self.assertIn('version = "0.3.0"', pyproject_txt)

    def test_tools_list_exposes_all_11_tools(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(len(names), 11)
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
                "analyze_cache_trace",
                "scan_codebase_deprecations",
                "generate_upstream_peering_config",
            ],
        )

    def test_fallback_deprecations_feed_has_15_entries(self):
        entries = byesu_mcp.FALLBACK_DEPRECATIONS_FEED["entries"]
        self.assertEqual(len(entries), 15)
        all_ids = {mid for e in entries for mid in e["legacy_ids"]}
        for required_id in ("gpt-5", "gpt-5-mini", "gpt-5-nano", "gpt-5-pro", "o3", "o3-pro", "gemini-4-argon"):
            self.assertIn(required_id, all_ids)

    def test_scan_deprecations_and_get_llm_benchmarks_offline(self):
        with patch.object(byesu_mcp, "_http_get", side_effect=OSError("offline")):
            bench_raw = json.loads(byesu_mcp.call_tool("get_llm_benchmarks", {"model": "claude-opus"}))
            self.assertGreaterEqual(len(bench_raw["matches"]), 1)
            self.assertEqual(bench_raw["matches"][0]["model"], "claude-opus-5-5")

            audit_res = json.loads(
                byesu_mcp.call_tool(
                    "audit_model_deprecations",
                    {"snippet": 'OPENAI_MODEL="gpt-5"\nGEMINI_MODEL="gemini-4-argon"'},
                )
            )
            self.assertEqual(audit_res["matched_count"], 2)

    def test_scan_codebase_deprecations_boundaries_traps_and_strict(self):
        with patch.object(byesu_mcp, "_http_get", side_effect=OSError("offline")):
            # 1) Ensure zero false positives on active models like gpt-5.6-sol & gpt-image-2.5
            clean_resp = byesu_mcp.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "scan_codebase_deprecations",
                        "arguments": {
                            "files": [
                                {
                                    "path": ".env.production",
                                    "content": "PRIMARY_MODEL=gpt-5.6-sol\nBACKUP_MODEL=gpt-5.6-terra\nIMAGE_MODEL=gpt-image-2.5\n",
                                }
                            ],
                            "strict": True,
                        },
                    },
                }
            )
            clean_data = json.loads(clean_resp["result"]["content"][0]["text"])
            self.assertEqual(clean_data["summary"]["total_model_findings"], 0)
            self.assertEqual(clean_data["summary"]["parameter_warnings"], 0)
            self.assertTrue(clean_data["strict_passed"])
            self.assertEqual(clean_data["exit_code"], 0)

            # 2) Multi-file scan catching Dec 11 shutdowns, Dec 15 gemini-4-argon reroute, and both parameter traps
            dirty_data = json.loads(
                byesu_mcp.call_tool(
                    "scan_codebase_deprecations",
                    {
                        "files": [
                            {
                                "path": ".env",
                                "content": (
                                    "OPENAI_DEFAULT=gpt-5\n"
                                    "MINI_MODEL=gpt-5-mini\n"
                                    "NANO_MODEL=gpt-5-nano\n"
                                    "REASON_PRO=o3-pro\n"
                                    "GEMINI_ROUTE=gemini-4-argon\n"
                                ),
                            },
                            {
                                "path": "src/openai_client.py",
                                "content": (
                                    '# Uses /v1/responses\n'
                                    'payload = {"model": "gpt-6.2-sol", "max_tokens": 2048}\n'
                                ),
                            },
                            {
                                "path": "src/claude_fast.py",
                                "content": (
                                    'req = {"model": "claude-opus-4-8", "speed": "fast", "max_tokens": 1024}\n'
                                ),
                            },
                        ],
                        "strict": True,
                    },
                )
            )
            self.assertFalse(dirty_data["strict_passed"])
            self.assertEqual(dirty_data["exit_code"], 1)
            self.assertEqual(dirty_data["scanned_files"], 3)
            self.assertEqual(dirty_data["summary"]["total_model_findings"], 5)
            self.assertEqual(dirty_data["summary"]["hard_shutdown_or_retired_404"], 4)
            self.assertEqual(dirty_data["summary"]["silent_reroute"], 1)
            self.assertEqual(dirty_data["summary"]["parameter_warnings"], 2)

            found_models = {(f["file"], f["line"], f["model"]): f for f in dirty_data["findings"]}
            self.assertEqual(found_models[(".env", 1, "gpt-5")]["byesu_model"], "gpt-6.2-sol")
            self.assertEqual(found_models[(".env", 2, "gpt-5-mini")]["byesu_model"], "gpt-6.1-sol")
            self.assertEqual(found_models[(".env", 3, "gpt-5-nano")]["byesu_model"], "gpt-6-luna")
            self.assertEqual(found_models[(".env", 4, "o3-pro")]["byesu_model"], "gpt-6.2-sol")
            self.assertEqual(found_models[(".env", 5, "gemini-4-argon")]["official_replacement"], "gemini-4-carbon")

            traps = {w["trap"]: w for w in dirty_data["parameter_warnings"]}
            self.assertIn("max_tokens_on_gpt6_or_reasoning", traps)
            self.assertEqual(traps["max_tokens_on_gpt6_or_reasoning"]["replacement_parameter"], "max_output_tokens")
            self.assertIn("opus_4_8_speed_fast_removed", traps)
            self.assertGreaterEqual(len(dirty_data["replacement_diffs"]), 2)
            self.assertEqual(
                dirty_data["cli_one_liner"],
                "curl -fsSL https://docs.byesu.com/setup/check-deprecations.py | python3 - .",
            )

    def test_generate_upstream_peering_config_platforms_and_regions(self):
        # Default ('all', all 6 families, 'global')
        all_cfg = json.loads(byesu_mcp.call_tool("generate_upstream_peering_config", {}))
        self.assertEqual(all_cfg["origin"], "https://byesu.com")
        self.assertEqual(all_cfg["anthropic_native_base_url"], "https://byesu.com")
        self.assertEqual(all_cfg["openai_compatible_base_url"], "https://byesu.com/v1")
        self.assertIn("new_api_channels", all_cfg)
        self.assertIn("litellm_config_yaml", all_cfg)
        self.assertIn("smoke_test_curl", all_cfg)
        self.assertEqual(all_cfg["wholesale_contact"]["docs_url"], "https://docs.byesu.com/en/wholesale")
        self.assertEqual(all_cfg["wholesale_contact"]["telegram"], "@byesu_support_bot")
        self.assertEqual(all_cfg["wholesale_contact"]["email"], "business@byesu.com")

        ch_by_group = {}
        for ch in all_cfg["new_api_channels"]:
            ch_by_group.setdefault((ch["type_id"], ch["byesu_token_group"]), []).append(ch)
        # Type 14 native Anthropic channel uses root origin without /v1
        anthropic_ch = ch_by_group[(14, "auto")][0]
        self.assertEqual(anthropic_ch["base_url"], "https://byesu.com")
        self.assertIn("claude-opus-5-5", anthropic_ch["models"])
        self.assertIn("claude-fable-5-2", anthropic_ch["models"])
        # Type 1 OpenAI text channel uses /v1
        openai_ch = ch_by_group[(1, "auto")][0]
        self.assertEqual(openai_ch["base_url"], "https://byesu.com/v1")
        self.assertIn("gpt-6.2-sol", openai_ch["models"])
        self.assertIn("gemini-4-carbon", openai_ch["models"])
        self.assertIn("grok-4.7", openai_ch["models"])
        self.assertIn("deepseek-v4-pro", openai_ch["models"])
        # Isolated media, Glm, and Kimi channels
        media_ch = ch_by_group[(1, "media")][0]
        for img_m in (
            "gpt-image-2",
            "gpt-image-2.5",
            "gemini-nano-banana-3-ultra",
            "gemini-3.0-pro-image-ultra",
            "gemini-nano-banana-2.1-ultra",
            "gemini-3.1-flash-image-ultra",
        ):
            self.assertIn(img_m, media_ch["models"])
        self.assertIn("glm-5.3", ch_by_group[(1, "Glm")][0]["models"])
        self.assertIn("kimi-k3", ch_by_group[(1, "Kimi")][0]["models"])

        # LiteLLM YAML checks across CN & RU regions
        cn_litellm = json.loads(
            byesu_mcp.call_tool(
                "generate_upstream_peering_config",
                {"platform": "litellm", "families": ["claude", "openai"], "region": "cn"},
            )
        )
        self.assertNotIn("new_api_channels", cn_litellm)
        self.assertIn("api_base: https://byesu.si\n", cn_litellm["litellm_config_yaml"])
        self.assertIn("api_base: https://byesu.si/v1\n", cn_litellm["litellm_config_yaml"])
        self.assertIn("router_settings:", cn_litellm["litellm_config_yaml"])

        ru_oneapi = json.loads(
            byesu_mcp.call_tool(
                "generate_upstream_peering_config",
                {"platform": "one-api", "families": ["claude"], "region": "ru"},
            )
        )
        self.assertEqual(ru_oneapi["origin"], "https://ru.byesu.com")
        self.assertNotIn("litellm_config_yaml", ru_oneapi)
        self.assertEqual(ru_oneapi["new_api_channels"][0]["base_url"], "https://ru.byesu.com")

    def test_mcp_resources_list_and_read(self):
        list_resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 20, "method": "resources/list"})
        uris = [r["uri"] for r in list_resp["result"]["resources"]]
        self.assertEqual(
            uris,
            [
                "byesu://gateway/endpoints",
                "byesu://deprecations/2026",
                "byesu://benchmarks/latest",
            ],
        )

        with patch.object(byesu_mcp, "_http_get", side_effect=OSError("offline")):
            for idx, uri in enumerate(uris, start=21):
                read_resp = byesu_mcp.handle_request(
                    {"jsonrpc": "2.0", "id": idx, "method": "resources/read", "params": {"uri": uri}}
                )
                contents = read_resp["result"]["contents"]
                self.assertEqual(len(contents), 1)
                self.assertEqual(contents[0]["uri"], uri)
                self.assertEqual(contents[0]["mimeType"], "application/json")
                parsed = json.loads(contents[0]["text"])
                self.assertIsInstance(parsed, dict)

        bad_resp = byesu_mcp.handle_request(
            {"jsonrpc": "2.0", "id": 29, "method": "resources/read", "params": {"uri": "byesu://unknown/item"}}
        )
        self.assertEqual(bad_resp["error"]["code"], -32602)

    def test_mcp_prompts_list_and_get(self):
        list_resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 30, "method": "prompts/list"})
        names = [p["name"] for p in list_resp["result"]["prompts"]]
        self.assertEqual(
            names,
            [
                "audit-repo-deprecations",
                "diagnose-gateway-error",
                "configure-b2b-upstream",
            ],
        )

        p1 = byesu_mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 31,
                "method": "prompts/get",
                "params": {"name": "audit-repo-deprecations", "arguments": {"strict": "true"}},
            }
        )
        self.assertIn("scan_codebase_deprecations", p1["result"]["messages"][0]["content"]["text"])

        p2 = byesu_mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 32,
                "method": "prompts/get",
                "params": {
                    "name": "diagnose-gateway-error",
                    "arguments": {"status_code": "400", "error_message": "max_tokens not supported"},
                },
            }
        )
        self.assertIn("400", p2["result"]["messages"][0]["content"]["text"])
        self.assertIn("lookup_api_error", p2["result"]["messages"][0]["content"]["text"])

        p3 = byesu_mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 33,
                "method": "prompts/get",
                "params": {"name": "configure-b2b-upstream", "arguments": {"platform": "litellm", "region": "cn"}},
            }
        )
        self.assertIn("generate_upstream_peering_config", p3["result"]["messages"][0]["content"]["text"])

        bad_p = byesu_mcp.handle_request(
            {"jsonrpc": "2.0", "id": 34, "method": "prompts/get", "params": {"name": "nonexistent"}}
        )
        self.assertEqual(bad_p["error"]["code"], -32602)

    def test_markdown_and_overview_tools_offline(self):
        with patch.object(byesu_mcp, "_http_get", return_value="# Mock Doc Content\nOK") as mock_get:
            err_md = byesu_mcp.call_tool("lookup_api_error", {"query": "529 overloaded", "lang": "en"})
            self.assertIn("anthropic-api-error-529-overloaded", err_md)
            cmp_md = byesu_mcp.call_tool("compare_models", {"query": "opus 5.5 vs gpt 6.2", "lang": "en"})
            self.assertIn("claude-opus-5-5-vs-gpt-6-2", cmp_md)
            cli_md = byesu_mcp.call_tool("get_client_setup", {"client": "claude-code", "lang": "en"})
            self.assertIn("/clients/claude-cli", cli_md)
            ov_txt = byesu_mcp.call_tool("get_gateway_overview", {})
            self.assertIn("Mock Doc Content", ov_txt)
            self.assertEqual(mock_get.call_count, 4)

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

    def test_analyze_cache_trace_ttl_thrashing(self):
        jsonl_trace = "\n".join(
            [
                '{"turn":1,"timestamp":"2026-12-08T09:00:00Z","usage":{"input_tokens":55,"cache_creation_input_tokens":48000,"cache_read_input_tokens":0}}',
                '{"turn":2,"timestamp":"2026-12-08T09:06:45Z","usage":{"input_tokens":62,"cache_creation_input_tokens":48000,"cache_read_input_tokens":0}}',
                '{"turn":3,"timestamp":"2026-12-08T09:14:20Z","usage":{"input_tokens":48,"cache_creation_input_tokens":48000,"cache_read_input_tokens":0}}',
                '{"turn":4,"timestamp":"2026-12-08T09:21:10Z","usage":{"input_tokens":70,"cache_creation_input_tokens":48000,"cache_read_input_tokens":0}}',
            ]
        )
        res = json.loads(byesu_mcp.call_tool("analyze_cache_trace", {"trace_text": jsonl_trace}))
        self.assertEqual(res["turns"], 4)
        self.assertEqual(res["cache_write_tokens"], 192000)
        self.assertEqual(res["cache_read_tokens"], 0)
        self.assertEqual(res["hit_ratio"], 0.0)
        self.assertGreater(res["effective_input_multiplier"], 1.24)
        self.assertLess(res["projected_healthy_multiplier"], 0.45)
        codes = [i["code"] for i in res["detected_issues"]]
        self.assertIn("ttl_thrashing", codes)
        self.assertGreaterEqual(len(res["recommended_fixes"]), 1)

    def test_analyze_cache_trace_zero_cache_prefix_mutation(self):
        arr_trace = json.dumps(
            [
                {
                    "timestamp": "2026-12-08T10:00:00Z",
                    "usage": {"prompt_tokens": 35000, "prompt_tokens_details": {"cached_tokens": 0}},
                },
                {
                    "timestamp": "2026-12-08T10:00:24Z",
                    "usage": {"prompt_tokens": 35500, "prompt_tokens_details": {"cached_tokens": 0}},
                },
                {
                    "timestamp": "2026-12-08T10:00:50Z",
                    "usage": {"prompt_tokens": 36000, "prompt_tokens_details": {"cached_tokens": 0}},
                },
            ]
        )
        res = json.loads(byesu_mcp.call_tool("analyze_cache_trace", {"trace_text": arr_trace}))
        self.assertEqual(res["turns"], 3)
        self.assertEqual(res["total_input_tokens"], 106500)
        self.assertEqual(res["cache_read_tokens"], 0)
        self.assertEqual(res["effective_input_multiplier"], 1.0)
        self.assertLess(res["projected_healthy_multiplier"], 0.55)
        codes = [i["code"] for i in res["detected_issues"]]
        self.assertIn("zero_hits_large_context", codes)

    def test_analyze_cache_trace_healthy_session_and_console_text(self):
        healthy_lines = [
            '{"timestamp":"2026-12-08T11:00:00Z","usage":{"input_tokens":300,"cache_creation_input_tokens":42000,"cache_read_input_tokens":0}}',
        ]
        for idx in range(1, 11):
            healthy_lines.append(
                json.dumps(
                    {
                        "timestamp": f"2026-12-08T11:0{idx // 2}:{(idx % 2) * 25:02d}Z",
                        "usage": {
                            "input_tokens": 280,
                            "cache_creation_input_tokens": 2000,
                            "cache_read_input_tokens": 42000 + (idx - 1) * 2000,
                        },
                    }
                )
            )
        res = json.loads(byesu_mcp.call_tool("analyze_cache_trace", {"trace_text": "\n".join(healthy_lines)}))
        self.assertEqual(res["turns"], 11)
        self.assertGreater(res["hit_ratio"], 0.85)
        self.assertLess(res["effective_input_multiplier"], 0.25)
        self.assertEqual(res["detected_issues"], [])

        # Verify console text & sub-threshold detection
        console_txt = "turn=1 input_tokens=620 cache_creation_input_tokens=0 cache_read_input_tokens=0"
        sub = byesu_mcp.analyze_cache_trace(console_txt)
        self.assertEqual(sub["turns"], 1)
        self.assertEqual(sub["total_input_tokens"], 620)
        self.assertIn("sub_threshold_prefix", [i["code"] for i in sub["detected_issues"]])


if __name__ == "__main__":
    unittest.main()
