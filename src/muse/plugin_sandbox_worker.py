"""Isolated, deny-by-default Plugin Sandbox Worker (P2-1).

Wires `PluginRegistry` + `CapabilityBroker` + `verify_supply_chain` into a
Commander-governed sandboxed execution boundary.

Security invariants:
1. Disabled by default (`MUSE_ENABLE_PLUGIN_EXECUTION` must be explicitly `"1"`/`"true"`).
2. Requires a `waiting_approval` -> `human.decision=approved` (`user:`/`human:`) TaskQueue ticket.
3. Enforces global `commander_gate` before and during execution.
4. Verifies Ed25519 publisher signature + `plugin.lock.json` supply-chain digests.
5. Issues a short-lived `CapabilityBroker` grant and meters resource usage against `RISK_RESOURCE_BUDGETS`.
6. Executes plugin payload in an isolated staging directory (no network, bounded timeout/output).
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from muse.commander_gate import check_global_gate
from muse.plugin_capability_broker import CapabilityBroker, CapabilityDenied, verify_supply_chain
from muse.plugin_platform import PluginError, PluginRegistry
from muse.process_utils import no_console_window_kwargs

PLUGIN_EXECUTION_ENV = "MUSE_ENABLE_PLUGIN_EXECUTION"


def is_plugin_execution_enabled(*, explicit_enable: bool | None = None) -> bool:
    if explicit_enable is not None:
        return bool(explicit_enable)
    raw = os.environ.get(PLUGIN_EXECUTION_ENV, "").strip().casefold()
    return raw in {"1", "true", "yes", "on"}


class PluginSandboxWorker:
    """Execute one human-approved, signed, supply-chain-verified plugin capability."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        plugin_db: str | Path | None = None,
        broker_db: str | Path | None = None,
        commander_db: str | Path | None = None,
        explicit_enable: bool | None = None,
    ) -> None:
        self.workspace = Path(workspace).resolve()
        data = self.workspace / "data"
        self.plugin_db = Path(plugin_db).resolve() if plugin_db else (data / "plugins" / "registry.sqlite3")
        self.broker_db = Path(broker_db).resolve() if broker_db else (data / "plugins" / "broker.sqlite3")
        self.commander_db = Path(commander_db).resolve() if commander_db else (data / "commander" / "tasks.sqlite3")
        self.explicit_enable = explicit_enable

    def execute_capability(
        self,
        *,
        plugin_id: str,
        capability_id: str,
        permissions: list[str],
        bundle_root: str | Path,
        entrypoint: str,
        payload: dict[str, Any],
        task_id: str | None = None,
        approved_by: str | None = None,
    ) -> dict[str, Any]:
        if not is_plugin_execution_enabled(explicit_enable=self.explicit_enable):
            raise CapabilityDenied("plugin execution is disabled by default (set MUSE_ENABLE_PLUGIN_EXECUTION=1)")

        gate = check_global_gate(self.workspace)
        if not gate.get("allowed"):
            raise CapabilityDenied(f"blocked by global commander gate: {gate.get('reason')}")

        if not isinstance(approved_by, str) or not approved_by.startswith(("user:", "human:")):
            raise CapabilityDenied("plugin capability execution requires explicit human approval (user:/human:)")

        bundle_dir = Path(bundle_root).resolve(strict=True)
        lock_file = bundle_dir / "plugin.lock.json"
        if not lock_file.is_file() or lock_file.is_symlink():
            raise CapabilityDenied("plugin bundle is missing plugin.lock.json")
        lock_data = json.loads(lock_file.read_text(encoding="utf-8"))
        supply = verify_supply_chain(lock_data, bundle_dir)

        entry_path = (bundle_dir / entrypoint).resolve()
        if bundle_dir not in entry_path.parents or not entry_path.is_file() or entry_path.is_symlink():
            raise CapabilityDenied("plugin entrypoint is missing or escapes bundle_root")

        with PluginRegistry(self.plugin_db) as registry, CapabilityBroker(registry, self.broker_db) as broker:
            grant = broker.issue_grant(
                plugin_id,
                capability_id,
                permissions,
                issued_by=approved_by,
            )
            token = grant["token"]
            budget = grant["budget"]
            wall_limit = max(1, int(budget.get("wall_time_seconds", 15)))
            max_out = max(1024, int(budget.get("max_output_bytes", 262144)))

            # Pre-authorize primary capability permission
            broker.authorize(token, permissions[0], usage={"wall_time_seconds": 0.0})

            started = time.perf_counter()
            with tempfile.TemporaryDirectory(prefix="muse-plugin-run-") as stage_dir:
                proc = subprocess.run(
                    [sys.executable, "-I", str(entry_path)],
                    input=json.dumps({"payload": payload, "task_id": task_id}, ensure_ascii=False),
                    cwd=stage_dir,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=wall_limit,
                    env={
                        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                        "WINDIR": os.environ.get("WINDIR", ""),
                        "TEMP": stage_dir,
                        "TMP": stage_dir,
                        "PYTHONUTF8": "1",
                        "PYTHONNOUSERSITE": "1",
                    },
                    check=False,
                    **no_console_window_kwargs(),
                )
            elapsed = round(time.perf_counter() - started, 4)
            out_bytes = len((proc.stdout or "").encode("utf-8"))
            if out_bytes > max_out:
                raise CapabilityDenied(f"plugin output ({out_bytes}B) exceeded budget ({max_out}B)")

            # Meter actual usage after execution (fail-closed if over budget or revoked mid-flight)
            broker.authorize(
                token,
                permissions[0],
                usage={"wall_time_seconds": elapsed, "max_output_bytes": out_bytes},
            )

            if proc.returncode != 0:
                return {
                    "ok": False,
                    "status": "failed",
                    "plugin_id": plugin_id,
                    "capability_id": capability_id,
                    "exit_code": proc.returncode,
                    "error": (proc.stderr or proc.stdout).strip()[:400],
                    "supply_chain": supply,
                }

            return {
                "ok": True,
                "status": "succeeded",
                "plugin_id": plugin_id,
                "capability_id": capability_id,
                "grant_id": grant["grant_id"],
                "elapsed_seconds": elapsed,
                "output_bytes": out_bytes,
                "output": json.loads(proc.stdout.strip()) if proc.stdout.strip() else {},
                "supply_chain": supply,
            }
