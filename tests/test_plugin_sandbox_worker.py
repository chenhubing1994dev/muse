"""Tests for PluginSandboxWorker + CapabilityBroker + supply-chain lock (P2-1)."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from muse.plugin_capability_broker import CapabilityDenied
from muse.plugin_platform import PluginRegistry, plugin_signature_payload
from muse.plugin_sandbox_worker import PluginSandboxWorker
from muse.reviewer_attestation import public_key_from_seed, sign_bytes


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PluginSandboxWorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)
        self.plugin_db = self.ws / "data" / "plugins" / "registry.sqlite3"
        self.broker_db = self.ws / "data" / "plugins" / "broker.sqlite3"
        self.bundle = self.ws / "bundle"
        self.bundle.mkdir(parents=True, exist_ok=True)

        self.entry = self.bundle / "run.py"
        entry_bytes = b'import json, sys\nreq = json.loads(sys.stdin.read())\nprint(json.dumps({"echo": req["payload"]["msg"]}))\n'
        self.entry.write_bytes(entry_bytes)
        lock = {
            "schema": "muse.plugin.lock.v1",
            "artifacts": [
                {"path": "run.py", "sha256": _sha256_bytes(entry_bytes), "size": len(entry_bytes)}
            ],
        }
        (self.bundle / "plugin.lock.json").write_text(json.dumps(lock), encoding="utf-8")

        self.manifest = {
            "schema_version": 1,
            "id": "demo.echo-plugin",
            "name": "Demo Echo Plugin",
            "version": "1.0.0",
            "description": "Read-only echo test plugin",
            "publisher": "muse-test-pub",
            "dependencies": {},
            "capabilities": [
                {
                    "id": "echo.run",
                    "description": "Echo input payload",
                    "risk": "read_only",
                    "permissions": ["commander.enqueue", "research.read"],
                }
            ],
        }
        seed = os.urandom(32)
        pub = public_key_from_seed(seed)
        sig = sign_bytes(seed, plugin_signature_payload(self.manifest, _sha256_bytes(entry_bytes)))

        with PluginRegistry(self.plugin_db) as reg:
            reg.trust_publisher_key("pub-key-1", "muse-test-pub", pub, trusted_by="user:owner")
            reg.discover_signed(self.manifest, self.entry, key_id="pub-key-1", signature=sig)
            reg.approve("demo.echo-plugin", approved_by="user:owner")
            reg.enable("demo.echo-plugin", enabled_by="user:owner")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_disabled_by_default_and_rejects_non_human_approval(self) -> None:
        worker_default = PluginSandboxWorker(self.ws)
        with self.assertRaises(CapabilityDenied):
            worker_default.execute_capability(
                plugin_id="demo.echo-plugin",
                capability_id="echo.run",
                permissions=["research.read"],
                bundle_root=self.bundle,
                entrypoint="run.py",
                payload={"msg": "hi"},
                approved_by="user:owner",
            )

        worker_enabled = PluginSandboxWorker(self.ws, explicit_enable=True)
        with self.assertRaises(CapabilityDenied):
            worker_enabled.execute_capability(
                plugin_id="demo.echo-plugin",
                capability_id="echo.run",
                permissions=["research.read"],
                bundle_root=self.bundle,
                entrypoint="run.py",
                payload={"msg": "hi"},
                approved_by="agent:auto",
            )

    def test_signed_supply_chain_verified_plugin_executes_and_tamper_fails_closed(self) -> None:
        worker = PluginSandboxWorker(self.ws, explicit_enable=True)
        res = worker.execute_capability(
            plugin_id="demo.echo-plugin",
            capability_id="echo.run",
            permissions=["research.read"],
            bundle_root=self.bundle,
            entrypoint="run.py",
            payload={"msg": "hello-sandbox"},
            approved_by="user:owner",
        )
        self.assertTrue(res["ok"], f"Sandbox run failed: {res}")
        self.assertEqual(res["output"]["echo"], "hello-sandbox")
        self.assertEqual(res["supply_chain"]["artifacts"], 1)
        if os.name == "nt":
            self.assertTrue(res["sandbox"]["windows_appcontainer"])
            self.assertTrue(res["sandbox"]["windows_job_object"])
            self.assertTrue(res["sandbox"]["network_isolated"])
            self.assertTrue(res["sandbox"]["filesystem_isolated"])

        # Tamper with entrypoint after signing -> verify_supply_chain must fail closed
        self.entry.write_text("print('tampered')\n", encoding="utf-8")
        with self.assertRaises(Exception):
            worker.execute_capability(
                plugin_id="demo.echo-plugin",
                capability_id="echo.run",
                permissions=["research.read"],
                bundle_root=self.bundle,
                entrypoint="run.py",
                payload={"msg": "hello-sandbox"},
                approved_by="user:owner",
            )


if __name__ == "__main__":
    unittest.main()
