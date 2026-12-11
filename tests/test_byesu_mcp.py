import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import byesu_mcp


class TestByesuMcp(unittest.TestCase):
    def setUp(self):
        byesu_mcp._FEED_CACHE.clear()

    def test_initialize_and_manifest_versions(self):
        self.assertEqual(byesu_mcp.SERVER_VERSION, "0.6.1")
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "byesu-mcp")
        self.assertEqual(resp["result"]["serverInfo"]["version"], "0.6.1")
        caps = resp["result"]["capabilities"]
        self.assertIn("tools", caps)
        self.assertIn("resources", caps)
        self.assertIn("prompts", caps)

        # Verify server.json schema & OCI tag constraints
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root_dir, "server.json"), "r", encoding="utf-8") as fh:
            srv = json.load(fh)
        self.assertEqual(srv["version"], "0.6.1")
        self.assertEqual(srv["packages"][0]["identifier"], "ghcr.io/amdmsz/byesu-mcp:0.6.1")
        self.assertLessEqual(len(srv["title"]), 100)
        self.assertLessEqual(len(srv["description"]), 100)

        for doc_rel in (
            "docs/openai-strict-json-schema-fixer.md",
            "docs/claude-code-anthropic-base-url-doctor.md",
            "docs/december-2026-llm-deprecation-ci-gate.md",
        ):
            self.assertTrue(os.path.isfile(os.path.join(root_dir, doc_rel)), f"Missing {doc_rel}")

        with open(os.path.join(root_dir, "pyproject.toml"), "r", encoding="utf-8") as fh:
            pyproject_txt = fh.read()
        self.assertIn('name = "byesu-mcp"', pyproject_txt)
        self.assertIn('version = "0.6.1"', pyproject_txt)
        self.assertIn('requires-python = ">=3.9"', pyproject_txt)
        self.assertIn('byesu-mcp = "byesu_mcp:main"', pyproject_txt)
        self.assertIn('py-modules = ["byesu_mcp"]', pyproject_txt)

        pypi_wf_path = os.path.join(root_dir, ".github", "workflows", "publish-pypi.yml")
        self.assertTrue(os.path.isfile(pypi_wf_path))
        with open(pypi_wf_path, "r", encoding="utf-8") as fh:
            pypi_wf_txt = fh.read()
        self.assertIn("id-token: write", pypi_wf_txt)
        self.assertIn("pypa/gh-action-pypi-publish@release/v1", pypi_wf_txt)
        self.assertIn("twine check dist/*", pypi_wf_txt)

    def test_tools_list_exposes_all_15_tools(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(len(names), 15)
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
                "estimate_multimodal_4k_batch",
                "generate_failover_router_config",
                "diagnose_agent_env",
                "simulate_batch_vs_cache_roi",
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

    def test_estimate_multimodal_4k_batch_vision_tiles_and_media_tco(self):
        # 1) Default 2048x2048, 1000 images, 1 turn
        res = json.loads(byesu_mcp.call_tool("estimate_multimodal_4k_batch", {}))
        self.assertEqual(res["inputs"]["width"], 2048)
        self.assertEqual(res["inputs"]["height"], 2048)
        self.assertEqual(res["inputs"]["image_count"], 1000)
        self.assertEqual(res["inputs"]["vision_turns"], 1)

        vb = res["vision_input_breakdown"]
        # Claude 5.5: 2048x2048 -> 1072x1072 (<=1,150,000 px), ceil(1149184/750) = 1533 tokens
        claude = vb["anthropic_claude_5_5"]
        self.assertLessEqual(max(claude["scaled_width"], claude["scaled_height"]), 1568)
        self.assertLessEqual(claude["scaled_width"] * claude["scaled_height"], 1_150_000)
        self.assertEqual(claude["tokens_per_image"], 1533)
        self.assertFalse(claude["cache_control_recommended"])

        # GPT-6.2: low=85, high -> 768x768 -> 2x2=4 tiles -> 85 + 170*4 = 765 tokens
        gpt = vb["openai_gpt_6_2"]
        self.assertEqual(gpt["tokens_per_image_low_detail"], 85)
        self.assertEqual(gpt["tiles"], 4)
        self.assertEqual(gpt["tokens_per_image_high_detail"], 765)

        # Gemini 4: 2048x2048 -> ceil(2048/768)^2 = 9 tiles -> 9 * 258 = 2322 tokens
        gem = vb["google_gemini_4"]
        self.assertEqual(gem["tiles"], 9)
        self.assertEqual(gem["tokens_per_image"], 2322)
        self.assertEqual(vb["most_token_efficient_high_detail_family"], "gpt_6_2_high")

        # 4K / 8K media batch TCO
        tco = res["image_generation_4k_batch_tco"]
        self.assertEqual(tco["endpoint"], "POST https://byesu.com/v1/images/generations")
        self.assertEqual(tco["required_token_group"], "media")
        self.assertEqual(tco["official_4k_reference"]["batch_total_low_usd"], 160.0)
        self.assertEqual(tco["official_4k_reference"]["batch_total_high_usd"], 240.0)
        by_model = {m["model"]: m for m in tco["byesu_flat_rate_models"]}
        self.assertEqual(by_model["gemini-3.1-flash-image-ultra"]["batch_total_usd"], 7.0)
        self.assertEqual(by_model["gemini-nano-banana-2.1-ultra"]["batch_total_usd"], 8.0)
        self.assertEqual(by_model["gpt-image-2"]["batch_total_usd"], 9.0)
        self.assertEqual(by_model["gpt-image-2.5"]["batch_total_usd"], 9.0)
        self.assertEqual(by_model["gemini-3.0-pro-image-ultra"]["batch_total_usd"], 9.0)
        self.assertEqual(by_model["gemini-nano-banana-3-ultra"]["batch_total_usd"], 10.0)
        self.assertEqual(by_model["gemini-nano-banana-3-ultra"]["max_resolution"], "8K")

        # 2) Small <=384x384 image across 10 multi-turn vision turns
        small = json.loads(
            byesu_mcp.call_tool(
                "estimate_multimodal_4k_batch",
                {"width": 320, "height": 240, "image_count": 10, "vision_turns": 10},
            )
        )
        self.assertEqual(small["vision_input_breakdown"]["google_gemini_4"]["tiles"], 1)
        self.assertEqual(small["vision_input_breakdown"]["google_gemini_4"]["tokens_per_image"], 258)
        cl_multi = small["vision_input_breakdown"]["anthropic_claude_5_5"]
        self.assertTrue(cl_multi["cache_control_recommended"])
        # 1.25 + 9 * 0.1 = 2.15 across 10 turns -> 0.215x per turn (78.5% savings)
        self.assertAlmostEqual(cl_multi["cache_control_per_turn_multiplier"], 0.215, places=3)
        self.assertAlmostEqual(cl_multi["cache_control_token_unit_savings_pct"], 78.5, places=1)

    def test_generate_failover_router_config_presets_and_artifacts(self):
        for preset in ("coding_agent_ha", "deep_reasoning", "high_throughput", "dec_2026_migration_shield"):
            cfg = json.loads(byesu_mcp.call_tool("generate_failover_router_config", {"preset": preset}))
            self.assertEqual(cfg["preset"], preset)
            self.assertEqual(cfg["retryable_http_statuses"], [429, 502, 503, 524, 529])
            self.assertIn("model_list:", cfg["litellm_yaml"])
            self.assertIn("router_settings:", cfg["litellm_yaml"])
            self.assertIn("fallbacks:", cfg["litellm_yaml"])
            self.assertIn("allowed_fails: 2", cfg["litellm_yaml"])
            self.assertIn("cooldown_time: 30", cfg["litellm_yaml"])
            self.assertIn("/v1/messages", cfg["python_client"])
            self.assertIn("cache_control", cfg["python_client"])
            self.assertIn("/v1/chat/completions", cfg["python_client"])
            self.assertIn("AsyncOpenAI", cfg["python_client"])
            self.assertIn("AbortController", cfg["typescript_fetch"])
            self.assertIn("TTFT_TIMEOUT_MS", cfg["typescript_fetch"])

        # Custom override + CN mirror
        custom = json.loads(
            byesu_mcp.call_tool(
                "generate_failover_router_config",
                {
                    "preset": "coding_agent_ha",
                    "primary_model": "claude-opus-5-5",
                    "fallback_models": ["gpt-6.2-sol", "gemini-4-neon"],
                    "ttft_timeout_ms": 4500,
                    "max_retries": 3,
                    "preserve_prompt_cache": True,
                    "region": "cn",
                },
            )
        )
        self.assertEqual(custom["origin"], "https://byesu.si")
        self.assertEqual(custom["primary_model"], "claude-opus-5-5")
        self.assertEqual(custom["fallback_models"], ["gpt-6.2-sol", "gemini-4-neon"])
        self.assertIn("api_base: https://byesu.si\n", custom["litellm_yaml"])
        self.assertIn("api_base: https://byesu.si/v1\n", custom["litellm_yaml"])
        self.assertIn("num_retries: 3", custom["litellm_yaml"])
        self.assertIn("const TTFT_TIMEOUT_MS = 4500;", custom["typescript_fetch"])

    def test_ci_scan_cli_directory_mode_annotations_and_schema_glob(self):
        with patch.object(byesu_mcp, "_http_get", side_effect=OSError("offline")):
            with tempfile.TemporaryDirectory() as tmpdir:
                # Ignored directories and files must be skipped even if they contain retired model IDs
                for ignored_dir in ("node_modules", ".git", "venv", "dist"):
                    os.makedirs(os.path.join(tmpdir, ignored_dir), exist_ok=True)
                    with open(os.path.join(tmpdir, ignored_dir, "legacy.py"), "w", encoding="utf-8") as fh:
                        fh.write('MODEL = "gpt-5"\n')
                with open(os.path.join(tmpdir, "deprecations-2026.json"), "w", encoding="utf-8") as fh:
                    fh.write('{"legacy_ids": ["gpt-5", "o3-pro"]}\n')

                # Clean repo scan passes --strict with exit code 0
                os.makedirs(os.path.join(tmpdir, "src"), exist_ok=True)
                with open(os.path.join(tmpdir, ".env.example"), "w", encoding="utf-8") as fh:
                    fh.write("PRIMARY_MODEL=claude-sonnet-5-5\nSECONDARY_MODEL=gpt-6.2-sol\n")
                with open(os.path.join(tmpdir, "src", "clean.ts"), "w", encoding="utf-8") as fh:
                    fh.write('export const MODEL = "gemini-4-neon";\n')

                clean_out = io.StringIO()
                with redirect_stdout(clean_out):
                    rc_clean = byesu_mcp.main(["--ci-scan", tmpdir, "--strict"])
                self.assertEqual(rc_clean, 0)
                self.assertIn("PASS", clean_out.getvalue())

                # Add deprecated model, parameter trap, and non-strict JSON schema
                with open(os.path.join(tmpdir, ".env"), "w", encoding="utf-8") as fh:
                    fh.write("LEGACY_OPENAI=gpt-5\nLEGACY_GEMINI=gemini-4-argon\n")
                with open(os.path.join(tmpdir, "src", "trap.py"), "w", encoding="utf-8") as fh:
                    fh.write('req = {"model": "gpt-6.2-sol", "max_tokens": 1024}\n')
                with open(os.path.join(tmpdir, "src", "tool.schema.json"), "w", encoding="utf-8") as fh:
                    json.dump(
                        {
                            "type": "object",
                            "properties": {"name": {"type": "string"}, "tag": {"type": "string"}},
                            "required": ["name"],
                        },
                        fh,
                    )

                # Non-strict mode returns exit code 0
                warn_out = io.StringIO()
                with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
                    with redirect_stdout(warn_out):
                        rc_warn = byesu_mcp.main(["--ci-scan", tmpdir])
                self.assertEqual(rc_warn, 0)
                self.assertIn("::error file=.env,line=1::", warn_out.getvalue())
                self.assertIn("::warning file=.env,line=2::", warn_out.getvalue())

                # Strict + JSON + schema-glob mode returns exit code 1, valid JSON on stdout, annotations on stderr
                json_out = io.StringIO()
                ann_err = io.StringIO()
                with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
                    with redirect_stdout(json_out), redirect_stderr(ann_err):
                        rc_strict = byesu_mcp.main(
                            ["--ci-scan", tmpdir, "--strict", "--json", "--schema-glob", "*schema*.json"]
                        )
                self.assertEqual(rc_strict, 1)
                parsed_report = json.loads(json_out.getvalue())
                self.assertFalse(parsed_report["strict_passed"])
                self.assertEqual(parsed_report["summary"]["total_model_findings"], 2)
                self.assertEqual(parsed_report["summary"]["parameter_warnings"], 1)
                self.assertEqual(parsed_report["summary"]["schema_issues"], 1)
                self.assertIn("::error file=src/trap.py,line=1::", ann_err.getvalue())
                self.assertIn("::error file=src/tool.schema.json,line=1::", ann_err.getvalue())

        # Verify default stdio mode still handles JSON-RPC frames when invoked with no CLI args
        stdio_in = io.StringIO('{"jsonrpc":"2.0","id":99,"method":"ping"}\n')
        stdio_out = io.StringIO()
        with patch.object(sys, "stdin", stdio_in), redirect_stdout(stdio_out):
            rc_stdio = byesu_mcp.main([])
        self.assertEqual(rc_stdio, 0)
        self.assertEqual(json.loads(stdio_out.getvalue())["id"], 99)

    def test_github_action_yml_and_skill_md_manifests(self):
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        action_path = os.path.join(root_dir, "action.yml")
        self.assertTrue(os.path.isfile(action_path))
        with open(action_path, "r", encoding="utf-8") as fh:
            action_txt = fh.read()
        self.assertIn('name: "LLM Model Deprecation & Strict Schema Gate (byesu)"', action_txt)
        self.assertIn('icon: "shield"', action_txt)
        self.assertIn('color: "blue"', action_txt)
        self.assertIn('using: "composite"', action_txt)
        self.assertIn('default: "."', action_txt)
        self.assertIn('default: "true"', action_txt)
        self.assertIn('default: "false"', action_txt)
        self.assertIn('python3 "${{ github.action_path }}/byesu_mcp.py" --ci-scan "${{ inputs.path }}"', action_txt)

        skill_path = os.path.join(root_dir, "skills", "byesu-llm-gateway", "SKILL.md")
        self.assertTrue(os.path.isfile(skill_path))
        with open(skill_path, "r", encoding="utf-8") as fh:
            skill_txt = fh.read()
        self.assertTrue(skill_txt.startswith("---\n"), "SKILL.md must begin with YAML frontmatter")
        parts = skill_txt.split("---\n", 2)
        self.assertEqual(len(parts), 3)
        frontmatter = parts[1]
        body = parts[2]
        self.assertIn("name: byesu-llm-gateway\n", frontmatter)
        self.assertIn("description: Configure, verify, benchmark, and troubleshoot", frontmatter)
        self.assertIn("npx skills add amdmsz/byesu-mcp", body)
        for agent_name in ("Claude Code", "Cursor", "Codex", "Cline", "Antigravity"):
            self.assertIn(agent_name, body)

    def test_diagnose_agent_env_all_7_traps_secret_masking_and_clean_configs(self):
        with patch.object(byesu_mcp, "_http_get", side_effect=OSError("offline")):
            # 1) Combined broken config exercising secret masking + traps 1..6
            broken_env = "\n".join(
                [
                    'ANTHROPIC_BASE_URL="https://byesu.com/v1"',
                    'ANTHROPIC_AUTH_TOKEN="sk-ant-api03-LiveSecret987654321"',
                    'ANTHROPIC_API_KEY="sk-byesu-DuplicateKey112233"',
                    'OPENAI_BASE_URL="https://byesu.com"',
                    'OPENAI_API_KEY="sk-proj-OpenAISecret556677"',
                    'HTTPS_PROXY="http://127.0.0.1:7890"',
                    'NO_PROXY="localhost,127.0.0.1"',
                    'ANTHROPIC_MODEL="gpt-image-2.5"',
                    'FALLBACK_1="gpt-5"',
                    'FALLBACK_2="o3"',
                    'FALLBACK_3="o3-pro"',
                    'FALLBACK_4="gemini-2.5-pro"',
                    'FALLBACK_5="gemini-2.5-flash"',
                    'FALLBACK_6="gemini-3-flash"',
                    'FALLBACK_7="claude-sonnet-4-5"',
                ]
            )
            raw_json = byesu_mcp.call_tool(
                "diagnose_agent_env",
                {"config_text": broken_env, "client": "auto", "region": "global"},
            )
            # Zero secret leakage anywhere in output
            self.assertNotIn("LiveSecret987654321", raw_json)
            self.assertNotIn("DuplicateKey112233", raw_json)
            self.assertNotIn("OpenAISecret556677", raw_json)
            self.assertIn("sk-***", raw_json)

            res = json.loads(raw_json)
            self.assertFalse(res["healthy"])
            self.assertEqual(res["secrets_masked"], 3)
            self.assertEqual(
                res["doctor_cli"],
                "curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3",
            )
            codes = {i["code"] for i in res["issues"]}
            self.assertIn("anthropic_base_url_trailing_v1", codes)
            self.assertIn("openai_base_url_missing_v1", codes)
            self.assertIn("dual_anthropic_auth_conflict", codes)
            self.assertIn("proxy_hijack_missing_no_proxy", codes)
            self.assertIn("image_model_as_chat_model", codes)
            self.assertIn("retired_or_invalid_model_id", codes)

            retired_map = {
                i["model"]: i["replacement_model"]
                for i in res["issues"]
                if i["code"] == "retired_or_invalid_model_id"
            }
            self.assertEqual(retired_map["gpt-5"], "gpt-6.2-sol")
            self.assertEqual(retired_map["o3"], "gpt-6.2-sol")
            self.assertEqual(retired_map["o3-pro"], "gpt-6.2-sol")
            self.assertEqual(retired_map["gemini-2.5-pro"], "gemini-4-neon")
            self.assertEqual(retired_map["gemini-2.5-flash"], "gemini-3.8-flash")
            self.assertEqual(retired_map["gemini-3-flash"], "gemini-3.8-flash")
            self.assertEqual(retired_map["claude-sonnet-4-5"], "claude-sonnet-5-5")

            # 2) Pure image models (gpt-image-2.6, gpt-image-2, dall-e-3) in Cursor/Codex chat config vs valid /v1/images/generations
            for img_id in ("gpt-image-2.6", "gpt-image-2", "dall-e-3"):
                img_res = json.loads(
                    byesu_mcp.call_tool(
                        "diagnose_agent_env",
                        {"config_text": f'{{"model": "{img_id}", "openAiBaseUrl": "https://byesu.com/v1"}}', "client": "cline"},
                    )
                )
                self.assertIn("image_model_as_chat_model", {i["code"] for i in img_res["issues"]})

            valid_img_curl = (
                'curl https://byesu.com/v1/images/generations '
                '-H "Authorization: Bearer sk-mediaSecret999" '
                '-d \'{"model":"gpt-image-2.5","prompt":"isometric server rack"}\''
            )
            valid_img_res = json.loads(byesu_mcp.call_tool("diagnose_agent_env", {"config_text": valid_img_curl}))
            self.assertNotIn("image_model_as_chat_model", {i["code"] for i in valid_img_res["issues"]})

            # 3) Trap 7: /v1/messages missing max_tokens AND Claude 5.5 deprecated temperature / top_p
            bad_messages_curl = (
                'curl https://byesu.com/v1/messages '
                '-H "x-api-key: sk-msgSecret123" -H "anthropic-version: 2023-06-01" '
                '-d \'{"model":"claude-opus-5-5","temperature":0.7,"top_p":0.9,"messages":[{"role":"user","content":"Hi"}]}\''
            )
            msg_res = json.loads(byesu_mcp.call_tool("diagnose_agent_env", {"config_text": bad_messages_curl}))
            msg_codes = {i["code"] for i in msg_res["issues"]}
            self.assertIn("messages_missing_max_tokens", msg_codes)
            self.assertIn("claude_5_5_deprecated_temperature_top_p", msg_codes)

            # 4) Regional clean_configs (global, cn, ru) and round-trip idempotency check
            for reg, expected_origin in (
                ("global", "https://byesu.com"),
                ("cn", "https://byesu.si"),
                ("ru", "https://ru.byesu.com"),
            ):
                reg_res = json.loads(
                    byesu_mcp.call_tool(
                        "diagnose_agent_env",
                        {"config_text": "OPENAI_BASE_URL=https://byesu.com", "region": reg},
                    )
                )
                self.assertEqual(reg_res["origin"], expected_origin)
                clean = reg_res["clean_configs"]
                parsed_claude = json.loads(clean["claude_settings_json"])
                self.assertEqual(parsed_claude["env"]["ANTHROPIC_BASE_URL"], expected_origin)
                self.assertIn(f"OPENAI_BASE_URL={expected_origin}/v1", clean["dotenv"])
                self.assertIn(f'base_url = "{expected_origin}/v1"', clean["codex_toml"])

                # Round-trip each generated clean config back into diagnose_agent_env -> 0 issues!
                for cfg_key in ("claude_settings_json", "dotenv", "codex_toml"):
                    rt = json.loads(
                        byesu_mcp.call_tool(
                            "diagnose_agent_env",
                            {"config_text": clean[cfg_key], "region": reg},
                        )
                    )
                    self.assertTrue(rt["healthy"], f"{cfg_key} ({reg}) had unexpected issues: {rt['issues']}")
                    self.assertEqual(rt["issues"], [])

    def test_simulate_batch_vs_cache_roi_zones_breakeven_and_redlines(self):
        # 1) Default workload (75% prefix, 100 requests, 88% hit rate, anthropic_5m, 0.20 out_ratio)
        # -> Input beats Batch (0.4361x vs 0.500x, break-even 66.50%), output trade-off zone
        default_raw = byesu_mcp.call_tool("simulate_batch_vs_cache_roi", {})
        default_res = json.loads(default_raw)
        self.assertEqual(default_res["inputs"]["cache_mode"], "anthropic_5m")
        self.assertAlmostEqual(
            default_res["multipliers"]["realtime_cache_effective_input_multiplier"], 0.4361, places=3
        )
        self.assertEqual(default_res["multipliers"]["async_batch_input_multiplier"], 0.5)
        self.assertAlmostEqual(
            default_res["breakeven"]["input_breakeven_shared_prefix_pct"], 66.5, places=1
        )
        self.assertTrue(default_res["breakeven"]["realtime_beats_batch_on_input"])
        self.assertFalse(default_res["breakeven"]["realtime_beats_batch_on_total_blended"])
        self.assertEqual(
            default_res["verdict"]["zone"], "realtime_cache_wins_input_output_tradeoff"
        )
        self.assertIn("https://byesu.com/v1/messages", default_res["verification_snippets"]["anthropic_messages_curl"])
        self.assertIn('"type": "ephemeral"', default_res["verification_snippets"]["anthropic_messages_curl"])

        # 2) Zone A: Structured extraction / JSON triage (88% prefix, 250 requests, 94% hit rate, 0.06 out_ratio)
        # -> Beats Async 24h Batch on BOTH input AND total blended (input + 5x output) while delivering ~1-2s TTFT
        triage_resp = byesu_mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {
                    "name": "simulate_batch_vs_cache_roi",
                    "arguments": {
                        "shared_prefix_ratio": 0.88,
                        "request_count": 250,
                        "cache_hit_rate": 0.94,
                        "cache_mode": "openai_30m",
                        "output_to_input_ratio": 0.06,
                    },
                },
            }
        )
        triage_res = json.loads(triage_resp["result"]["content"][0]["text"])
        self.assertEqual(triage_res["inputs"]["cache_mode"], "openai_30m")
        self.assertTrue(triage_res["breakeven"]["realtime_beats_batch_on_input"])
        self.assertTrue(triage_res["breakeven"]["realtime_beats_batch_on_total_blended"])
        self.assertLess(triage_res["multipliers"]["realtime_cache_total_blended_multiplier"], 0.5)
        self.assertEqual(triage_res["verdict"]["zone"], "realtime_cache_wins_total_and_latency")

        # 3) Zone C: Honest boundary where Async 24h Batch (0.50x) is cheaper (low prefix 30%, 1h 2.0x write, 40 reqs)
        batch_win_raw = byesu_mcp.call_tool(
            "simulate_batch_vs_cache_roi",
            {
                "shared_prefix_ratio": 30,  # percentage normalization check
                "request_count": 40,
                "cache_hit_rate": 65,
                "cache_mode": "anthropic_1h",
                "output_to_input_ratio": 0.45,
            },
        )
        batch_win_res = json.loads(batch_win_raw)
        self.assertAlmostEqual(batch_win_res["inputs"]["shared_prefix_ratio"], 0.30, places=3)
        self.assertAlmostEqual(batch_win_res["inputs"]["cache_hit_rate"], 0.65, places=3)
        self.assertFalse(batch_win_res["breakeven"]["realtime_beats_batch_on_input"])
        self.assertGreater(batch_win_res["multipliers"]["realtime_cache_effective_input_multiplier"], 0.5)
        self.assertEqual(batch_win_res["verdict"]["zone"], "async_batch_wins_cost")
        self.assertIn('"ttl": "1h"', batch_win_res["verification_snippets"]["anthropic_messages_curl"])

        # 4) Redline check: zero absolute text-model dollar prices ($/1M, $/token) and zero banned words
        for payload_txt in (default_raw, json.dumps(triage_res), batch_win_raw):
            self.assertNotRegex(payload_txt, r"\$\s*\d")
            for banned in ("100%", "guaranteed", "risk-free", "always cheaper", "never fails", "account pool", "resell"):
                self.assertNotIn(banned, payload_txt.lower())


if __name__ == "__main__":
    unittest.main()
