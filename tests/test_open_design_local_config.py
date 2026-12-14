from __future__ import annotations

import json
import tomllib
import unittest
from pathlib import Path
from pathlib import PureWindowsPath
from urllib.parse import urlsplit


class OpenDesignLocalConfigTests(unittest.TestCase):
    def test_open_design_uses_project_local_loopback_provider_only(self) -> None:
        root = Path(__file__).resolve().parents[1]
        muse_config = tomllib.loads((root / "config" / "muse.toml").read_text(encoding="utf-8"))
        open_code_path = PureWindowsPath(muse_config["open_design"]["opencode_config_path"])
        self.assertEqual(open_code_path.name, "opencode.local.jsonc")
        self.assertEqual(muse_config["open_design"]["allowed_agents"], [])

        local_config_path = root / "config" / "opencode.local.jsonc"
        if not local_config_path.is_file():
            self.skipTest("gitignored local config/opencode.local.jsonc not present in clean CI checkout")
        local_config = json.loads(local_config_path.read_text(encoding="utf-8"))
        self.assertEqual(local_config["model"], "muse-local/Qwen4-35B-A3B")
        provider = local_config["provider"]["muse-local"]
        base_url = provider["options"]["baseURL"]
        self.assertEqual(base_url, "http://127.0.0.1:8080/v1")
        self.assertIn(urlsplit(base_url).hostname, {"127.0.0.1", "localhost", "::1"})
        self.assertIn("Qwen4-35B-A3B", provider["models"])
        self.assertTrue(provider["models"]["Qwen4-35B-A3B"]["tool_call"])
        self.assertFalse(any(key.lower() in {"apikey", "api_key", "token", "secret"} for key in local_config))
        self.assertEqual(muse_config["models"]["base_url"], base_url)
        self.assertEqual(muse_config["models"]["model"], "Qwen4-35B-A3B")


if __name__ == "__main__":
    unittest.main()
