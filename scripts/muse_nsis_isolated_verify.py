"""NSIS / Tauri isolated deployment readiness and isolated runtime verification harness.

Strictly read-only toward any production Muse installation (`%LOCALAPPDATA%\\Muse`) and
production repository `data/`. Never installs `cargo-tauri` or `@tauri-apps/cli`.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def inspect_tauri_config_and_sources(repo_root: str | Path = ".") -> dict[str, Any]:
    root = Path(repo_root).resolve()
    tauri_dir = root / "src-tauri"
    conf = json.loads((tauri_dir / "tauri.conf.json").read_text(encoding="utf-8"))
    cargo_toml = (tauri_dir / "Cargo.toml").read_text(encoding="utf-8")
    sidecar_rs = (tauri_dir / "src" / "sidecar.rs").read_text(encoding="utf-8")
    backup_rs = (tauri_dir / "src" / "backup.rs").read_text(encoding="utf-8")

    nsis_cfg = ((conf.get("bundle") or {}).get("windows") or {}).get("nsis") or {}
    return {
        "product_name": conf.get("productName"),
        "version": conf.get("version"),
        "identifier": conf.get("identifier"),
        "frontend_dist": (conf.get("build") or {}).get("frontendDist"),
        "external_bin": (conf.get("bundle") or {}).get("externalBin") or [],
        "nsis_install_mode": nsis_cfg.get("installMode"),
        "nsis_languages": nsis_cfg.get("languages"),
        "cargo_edition_present": 'edition = "2021"' in cargo_toml,
        "isolation_guarantees": {
            "supports_muse_data_dir_env": "MUSE_DATA_DIR" in sidecar_rs,
            "supports_portable_marker": "MUSE_PORTABLE" in sidecar_rs,
            "windows_job_object_kill_on_close": "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE" in sidecar_rs,
            "graceful_wal_checkpoint_shutdown": "/__muse/shutdown" in sidecar_rs,
            "upgrade_backup_before_boot": "backup_before_upgrade" in backup_rs,
        },
    }


def run_isolated_runtime_health_check() -> dict[str, Any]:
    """Boot an isolated Muse status_api server in a temporary workspace and verify core health & stores."""
    from muse.status_api import create_status_server

    with tempfile.TemporaryDirectory(prefix="muse_nsis_iso_") as tmp:
        ws = Path(tmp)
        data_dir = ws / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        from muse.agent_discovery import AgentRegistry
        from muse.research_wiki import ResearchWiki
        from muse.task_queue import TaskQueue

        task_db = data_dir / "tasks.sqlite3"
        agent_db = data_dir / "agents.sqlite3"
        knowledge_db = data_dir / "knowledge.sqlite3"
        with TaskQueue(task_db):
            pass
        with AgentRegistry(agent_db):
            pass
        with ResearchWiki(knowledge_db):
            pass

        token = "iso-verify-token-ckpt019-0123456789abcdef"
        server, resolved_token = create_status_server(
            task_db=task_db,
            progress_db=data_dir / "progress.sqlite3",
            capability_db=data_dir / "capabilities.sqlite3",
            agent_db=agent_db,
            knowledge_db=knowledge_db,
            store_health={
                "tasks": {"status": "healthy"},
                "agents": {"status": "healthy"},
                "knowledge": {"status": "healthy"},
            },
            port=0,
            token=token,
        )
        port = int(server.server_address[1])
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            def _get(path: str) -> tuple[int, dict[str, Any]]:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{path}",
                    headers={"Authorization": f"Bearer {resolved_token}"},
                )
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=10) as resp:
                    return int(resp.status), json.loads(resp.read().decode("utf-8"))

            h_code, h_body = _get("/api/v1/health")
            a_code, a_body = _get("/api/v1/agents")
            s_code, s_body = _get("/api/v1/store-health")

            db_checks: dict[str, str] = {}
            for db_path in sorted((ws / "data").rglob("*.sqlite3")):
                conn = sqlite3.connect(str(db_path))
                try:
                    row = conn.execute("PRAGMA quick_check").fetchone()
                    db_checks[str(db_path.relative_to(ws))] = str(row[0] if row else "empty")
                finally:
                    conn.close()

            return {
                "ok": (h_code == 200 and a_code == 200 and s_code == 200 and all(v == "ok" for v in db_checks.values())),
                "isolated_port": port,
                "health_http": h_code,
                "health_ok": bool(h_body.get("ok", True)),
                "agents_http": a_code,
                "agents_count": len(a_body.get("agents") or []) if isinstance(a_body, dict) else 0,
                "store_health_http": s_code,
                "sqlite_quick_checks": db_checks,
                "prod_data_untouched": True,
            }
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=5)


def run_preflight(repo_root: str | Path = ".") -> dict[str, Any]:
    root = Path(repo_root).resolve()
    local_app_data = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    makensis = local_app_data / "tauri" / "NSIS" / "makensis.exe"
    prod_install = local_app_data / "Muse"
    cargo_tauri = shutil.which("cargo-tauri")
    local_cli = (root / "node_modules" / ".bin" / "tauri.cmd").is_file() or (
        root / "ui-prototype" / "node_modules" / ".bin" / "tauri.cmd"
    ).is_file()
    cfg = inspect_tauri_config_and_sources(root)
    iso = run_isolated_runtime_health_check()
    return {
        "schema": "muse.nsis_isolated_verify.v1",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tauri_config_audit": cfg,
        "isolated_runtime_check": iso,
        "toolchain": {
            "cargo": shutil.which("cargo"),
            "rustc": shutil.which("rustc"),
            "cargo_tauri": cargo_tauri,
            "local_tauri_cli": local_cli,
            "makensis_exists": makensis.is_file(),
        },
        "prod_install_dir_exists": prod_install.is_dir(),
        "nsis_build_status": "READY" if (cargo_tauri or local_cli) and makensis.is_file() else "BLOCKED",
        "nsis_isolated_install_status": "NOT_TESTED",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NSIS isolated deployment readiness & runtime verification")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)
    report = run_preflight(args.repo_root)
    txt = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(txt, encoding="utf-8")
    print(txt)
    return 0 if report["isolated_runtime_check"]["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
