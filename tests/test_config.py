from pathlib import Path
import unittest

from muse.config import load_config


class ConfigTests(unittest.TestCase):
    def test_example_config_loads(self) -> None:
        root = Path(__file__).resolve().parents[1]
        config = load_config(root / "config" / "muse.example.toml")
        self.assertEqual(config["app"]["name"], "Muse")
        self.assertFalse(config["scheduler"]["enabled"])

    def test_linux_example_config_loads(self) -> None:
        root = Path(__file__).resolve().parents[1]
        config = load_config(root / "config" / "muse.linux.example.toml")
        self.assertEqual(config["app"]["name"], "Muse")
        self.assertEqual(config["models"]["provider"], "llama_cpp")

    def test_resolve_config_profile_precedence(self) -> None:
        import tempfile
        from muse.config import resolve_model_runtime_config_path, resolve_muse_config_path

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            cfg = ws / "config"
            cfg.mkdir()
            default_toml = cfg / "muse.toml"
            linux_toml = cfg / "muse.linux.toml"
            custom_toml = cfg / "custom.toml"
            default_toml.write_text("", encoding="utf-8")
            self.assertEqual(
                resolve_muse_config_path(ws, environ={}, platform_name="linux"),
                default_toml,
            )
            linux_toml.write_text("", encoding="utf-8")
            self.assertEqual(
                resolve_muse_config_path(ws, environ={}, platform_name="linux"),
                linux_toml,
            )
            self.assertEqual(
                resolve_muse_config_path(ws, environ={}, platform_name="win32"),
                default_toml,
            )
            self.assertEqual(
                resolve_muse_config_path(ws, environ={"MUSE_CONFIG_PATH": "config/custom.toml"}, platform_name="linux"),
                custom_toml,
            )
            default_rt = cfg / "model-runtime.json"
            linux_rt = cfg / "model-runtime.linux.json"
            linux_rt.write_text("{}", encoding="utf-8")
            self.assertEqual(
                resolve_model_runtime_config_path(ws, environ={}, platform_name="linux"),
                linux_rt,
            )
            self.assertEqual(
                resolve_model_runtime_config_path(ws, environ={}, platform_name="win32"),
                default_rt,
            )


if __name__ == "__main__":
    unittest.main()
