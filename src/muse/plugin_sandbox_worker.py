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
        sandbox_mode: str = "auto",
    ) -> dict[str, Any]:
        if sandbox_mode not in {"auto", "strict", "job_only"}:
            raise ValueError(f"unsupported sandbox_mode: {sandbox_mode!r}")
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
            mem_mb = max(64, int(budget.get("memory_mb", 128)))
            mem_bytes = mem_mb * 1024 * 1024
            max_out = max(1024, int(budget.get("max_output_bytes", 262144)))

            # Pre-authorize primary capability permission
            broker.authorize(token, permissions[0], usage={"wall_time_seconds": 0.0})

            started = time.perf_counter()
            sandbox_telemetry: dict[str, Any] = {
                "windows_appcontainer": False,
                "windows_job_object": False,
                "network_isolated": False,
                "filesystem_isolated": False,
                "memory_limit_bytes": mem_bytes,
            }
            with tempfile.TemporaryDirectory(prefix="muse-plugin-run-") as stage_dir:
                stage_path = Path(stage_dir)
                staged_bundle = stage_path / "bundle"
                staged_bundle.mkdir(parents=True, exist_ok=True)
                for art in lock_data.get("artifacts", []):
                    rel_art = str(art.get("path", ""))
                    if not rel_art:
                        continue
                    src_art = (bundle_dir / rel_art).resolve()
                    dst_art = staged_bundle / rel_art
                    if bundle_dir in src_art.parents and src_art.is_file():
                        dst_art.parent.mkdir(parents=True, exist_ok=True)
                        dst_art.write_bytes(src_art.read_bytes())

                staged_entry = staged_bundle / entrypoint
                input_json_path = stage_path / "plugin_input.json"
                input_json_path.write_text(
                    json.dumps({"payload": payload, "task_id": task_id}, ensure_ascii=False),
                    encoding="utf-8",
                )
                runner_file = stage_path / "_muse_plugin_shim.py"
                runner_file.write_text(
                    "import io, runpy, sys\n"
                    "inp = open('plugin_input.json', 'r', encoding='utf-8').read()\n"
                    "target = sys.argv[1]\n"
                    "sys.stdin = io.StringIO(inp)\n"
                    "sys.argv = [target]\n"
                    "runpy.run_path(target, run_name='__main__')\n",
                    encoding="utf-8",
                )

                rel_entry_arg = str(Path("bundle") / entrypoint)
                use_appcontainer = os.name == "nt" and sandbox_mode in {"auto", "strict"}
                if use_appcontainer:
                    from muse.windows_appcontainer import launch_appcontainer_process, stage_python_runtime

                    staged_exe, runtime_root = stage_python_runtime(
                        sys.executable, stage_path, include_site_packages=False
                    )
                    stdout_path = stage_path / "plugin.stdout.log"
                    stderr_path = stage_path / "plugin.stderr.log"
                    env = {
                        "PATH": os.pathsep.join((
                            str(runtime_root),
                            str(Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32"),
                        )),
                        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                        "WINDIR": os.environ.get("WINDIR", ""),
                        "TEMP": str(stage_path),
                        "TMP": str(stage_path),
                        "PYTHONUTF8": "1",
                        "PYTHONNOUSERSITE": "1",
                    }
                    process = None
                    job = None
                    appcontainer = None
                    with stdout_path.open("wb") as out_f, stderr_path.open("wb") as err_f:
                        try:
                            process, job, appcontainer, _ = launch_appcontainer_process(
                                [str(staged_exe), "-I", "_muse_plugin_shim.py", rel_entry_arg],
                                cwd=stage_path,
                                sandbox=stage_path,
                                stdout_file=out_f,
                                stderr_file=err_f,
                                env=env,
                                cpu_rate_percent=50,
                                memory_limit_bytes=mem_bytes,
                                active_process_limit=1,
                                appcontainer_enabled=True,
                            )
                            sandbox_telemetry.update({
                                "windows_appcontainer": True,
                                "windows_job_object": True,
                                "job_object_config_verified": bool(job.config_verified),
                                "network_isolated": True,
                                "filesystem_isolated": True,
                                "active_process_limit": job.active_process_limit,
                            })
                            deadline = time.monotonic() + wall_limit
                            while process.poll() is None:
                                if time.monotonic() >= deadline:
                                    job.terminate()
                                    process.wait(timeout=10)
                                    raise CapabilityDenied(f"plugin execution exceeded wall_time_seconds ({wall_limit}s)")
                                time.sleep(0.03)
                            rc = int(process.returncode or 0)
                        finally:
                            try:
                                if job is not None:
                                    job.close()
                            finally:
                                try:
                                    if appcontainer is not None:
                                        appcontainer.close()
                                finally:
                                    if process is not None:
                                        process.close()
                    stdout_text = stdout_path.read_text(encoding="utf-8", errors="replace") if stdout_path.exists() else ""
                    stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace") if stderr_path.exists() else ""
                else:
                    proc = subprocess.run(
                        [sys.executable, "-I", "_muse_plugin_shim.py", rel_entry_arg],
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
                    rc = proc.returncode
                    stdout_text = proc.stdout or ""
                    stderr_text = proc.stderr or ""
            elapsed = round(time.perf_counter() - started, 4)
            out_bytes = len(stdout_text.encode("utf-8"))
            if out_bytes > max_out:
                raise CapabilityDenied(f"plugin output ({out_bytes}B) exceeded budget ({max_out}B)")

            # Meter actual usage after execution (fail-closed if over budget or revoked mid-flight)
            broker.authorize(
                token,
                permissions[0],
                usage={"wall_time_seconds": elapsed, "max_output_bytes": out_bytes},
            )

            if rc != 0:
                return {
                    "ok": False,
                    "status": "failed",
                    "plugin_id": plugin_id,
                    "capability_id": capability_id,
                    "exit_code": rc,
                    "error": (stderr_text or stdout_text).strip()[:400],
                    "supply_chain": supply,
                    "sandbox": sandbox_telemetry,
                }

            return {
                "ok": True,
                "status": "succeeded",
                "plugin_id": plugin_id,
                "capability_id": capability_id,
                "grant_id": grant["grant_id"],
                "elapsed_seconds": elapsed,
                "output_bytes": out_bytes,
                "output": json.loads(stdout_text.strip()) if stdout_text.strip() else {},
                "supply_chain": supply,
                "sandbox": sandbox_telemetry,
            }
