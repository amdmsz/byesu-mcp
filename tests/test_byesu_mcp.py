import unittest
import byesu_mcp


class TestByesuMcp(unittest.TestCase):
    def test_initialize(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "byesu-mcp")
        self.assertEqual(resp["result"]["serverInfo"]["version"], "0.2.2")

    def test_tools_list(self):
        resp = byesu_mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(
            names,
            ["get_llm_benchmarks", "lookup_api_error", "compare_models", "get_client_setup", "get_gateway_overview"],
        )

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
