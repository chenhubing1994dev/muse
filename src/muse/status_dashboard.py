"""Read-only system dashboard, MemPalace, overview, and capability snapshot builders (extracted from status_api)."""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import subprocess
import sys
import time
import tomllib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from muse.capabilities import CapabilityRegistry
from muse.progress import ProgressEventStore
from muse.task_queue import TaskQueue


def build_mempalace_status(workspace_root: str | Path, memory_db: str | Path | None = None) -> dict[str, Any]:
    """Read-only, privacy-minimal MemPalace and projection-outbox health snapshot."""
    root = Path(workspace_root)
    config_path = root / "config" / "muse.toml"
    config: dict[str, Any] = {}
    config_state = "not_configured"
    if config_path.is_file():
        try:
            parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
            section = parsed.get("mempalace", {})
            if not isinstance(section, dict):
                raise ValueError("mempalace section must be a table")
            config = section
            config_state = "configured"
        except (OSError, tomllib.TOMLDecodeError, ValueError):
            config_state = "invalid_config"

    raw_enabled = os.environ.get("MUSE_MEMPALACE_ENABLED")
    enabled = config.get("enabled", False) is True
    if raw_enabled is not None:
        normalized_enabled = raw_enabled.strip().casefold()
        if normalized_enabled not in {"1", "true", "yes", "on", "0", "false", "no", "off"}:
            config_state = "invalid_config"
        else:
            enabled = normalized_enabled in {"1", "true", "yes", "on"}
    palace_present = False
    vector_index_present = False
    model = config.get("embedding_model", "embeddinggemma")
    device = config.get("embedding_device", "cpu")
    raw_palace = os.environ.get("MUSE_MEMPALACE_PALACE") or config.get("palace_path")
    if enabled and isinstance(raw_palace, str) and raw_palace.strip():
        candidate = Path(raw_palace).expanduser()
        if candidate.is_absolute() and not candidate.is_symlink():
            palace_present = candidate.is_dir()
            vector_index_present = palace_present and (candidate / "chroma.sqlite3").is_file()
    if config_state == "invalid_config":
        connection_state = "invalid_config"
    elif not enabled:
        connection_state = "disabled" if config_state == "configured" else "not_configured"
    elif palace_present:
        connection_state = "local_store_present"
    else:
        connection_state = "configured_store_missing"

    database = Path(memory_db) if memory_db is not None else root / "data" / "memory" / "muse.sqlite3"
    outbox = {
        "initialized": False, "status": "not_initialized", "total": 0,
        "pending": 0, "failed": 0, "delivered": 0,
        "oldest_pending_at": None, "latest_delivered_at": None,
        "latest_created_at": None, "content_included": False,
    }
    memory_store_state = "not_initialized"
    if database.is_file():
        try:
            uri = database.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as connection:
                connection.execute("PRAGMA query_only=ON")
                exists = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='mempalace_projection_outbox'"
                ).fetchone()
                memory_store_state = "ready"
                if exists:
                    outbox["initialized"] = True
                    rows = connection.execute(
                        "SELECT status, COUNT(*) AS amount, MAX(created_at) AS latest "
                        "FROM mempalace_projection_outbox GROUP BY status"
                    ).fetchall()
                    for status, amount, latest in rows:
                        if status in {"pending", "failed", "delivered"}:
                            outbox[status] = int(amount)
                        if isinstance(latest, str) and (outbox["latest_created_at"] is None or latest > outbox["latest_created_at"]):
                            outbox["latest_created_at"] = latest
                    outbox["oldest_pending_at"] = connection.execute(
                        "SELECT MIN(created_at) FROM mempalace_projection_outbox WHERE status='pending'"
                    ).fetchone()[0]
                    outbox["latest_delivered_at"] = connection.execute(
                        "SELECT MAX(delivered_at) FROM mempalace_projection_outbox WHERE status='delivered'"
                    ).fetchone()[0]
                    outbox["total"] = outbox["pending"] + outbox["failed"] + outbox["delivered"]
                    outbox["status"] = (
                        "attention_required" if outbox["failed"] else
                        "pending" if outbox["pending"] else "healthy"
                    )
        except (OSError, sqlite3.Error, ValueError):
            memory_store_state = "unavailable"

    return {
        "api_version": 1,
        "config_state": config_state,
        "enabled": enabled,
        "connection_state": connection_state,
        "palace_directory_present": palace_present,
        "vector_index_present": vector_index_present,
        "index_freshness": "not_measured",
        "embedding_model": model if model in {"embeddinggemma", "minilm"} else "unknown",
        "embedding_device": device if device in {"cpu", "dml", "auto"} else "unknown",
        "memory_store_state": memory_store_state,
        "projection_outbox": outbox,
        "remote_process_started": False,
        "private_content_exposed": False,
    }


def build_overview(task_db: str | Path, progress_db: str | Path) -> dict[str, Any]:
    """Return bounded operational data only; never expose task payloads or chat text."""
    with TaskQueue(task_db) as queue:
        queue_snapshot = queue.snapshot(limit=50)
        workflows = []
        for task in queue_snapshot.get("active", [])[:20]:
            if queue.workflow_revision(task["id"]) == 0:
                continue
            events_for_task = queue.workflow_events(task["id"])
            bound = next((event for event in events_for_task if event["event_type"] == "workflow.bound"), None)
            if bound is None:
                continue
            stage_event = next(
                (event for event in reversed(events_for_task) if event["event_type"] == "workflow.stage_changed"),
                None,
            )
            stage_payload = stage_event["payload"] if stage_event else {}
            profile = bound["payload"].get("profile", {})
            workflows.append({
                "ticket_id": task["id"], "title": task["title"],
                "workflow_id": bound["payload"].get("workflow_id"),
                "profile_name": profile.get("name"),
                "profile_version": profile.get("schema_version"),
                "status": queue.workflow_status(task["id"]),
                "stage": stage_payload.get("stage", "plan"),
                "attempt": stage_payload.get("attempt", task.get("attempts", 0)),
                "step_id": stage_payload.get("step_id"),
                "next_action": stage_payload.get("next_action"),
            })
    with ProgressEventStore(progress_db) as progress:
        workers = progress.list_workers(limit=50)
        events = progress.list_events(limit=20)
    return {"queue": queue_snapshot, "workers": workers, "recent_events": events, "workflow_runs": workflows}

def _build_video_commander_planner(memory_database: Path):
    """Build a strict, loopback-only Commander planner for one-time video approval."""
    from muse.commander_planner import CommanderPlanner
    from muse.local_planner import LocalModelCommanderPlanner

    base_url = (
        os.environ.get("MUSE_COMMANDER_LLM_BASE_URL")
        or os.environ.get("MUSE_LOCAL_LLM_BASE_URL")
        or "http://127.0.0.1:1235/v1"
    )
    model = os.environ.get("MUSE_COMMANDER_LLM_MODEL") or None
    local_planner = LocalModelCommanderPlanner(
        base_url=base_url,
        model=model,
        memory_database=memory_database,
        project="muse",
    )
    return CommanderPlanner(local_planner, strict_model=True)
def _commander_planner_readiness() -> dict[str, Any]:
    """Probe only the configured loopback model-list endpoint; never run a prompt here."""
    base_url = (
        os.environ.get("MUSE_COMMANDER_LLM_BASE_URL")
        or os.environ.get("MUSE_LOCAL_LLM_BASE_URL")
        or "http://127.0.0.1:1235/v1"
    )
    model = os.environ.get("MUSE_COMMANDER_LLM_MODEL") or None
    try:
        from muse.local_planner import _require_loopback
        from muse.model_client import LMStudioClient

        safe_base_url = _require_loopback(base_url)
        client = LMStudioClient(
            base_url=safe_base_url, model=model, timeout=0.5, bypass_proxies=True,
        )
        models = client.list_models()
        model_ids = [
            item.get("id") for item in models
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item.get("id")
        ]
        if not model_ids:
            return {"status": "no_model", "model_count": 0}
        if model and model not in model_ids:
            return {"status": "model_not_loaded", "model_count": len(model_ids)}
        return {
            "status": "ready", "model_count": len(model_ids),
            "model": model or model_ids[0],
        }
    except Exception as exc:
        return {"status": "unavailable", "reason": type(exc).__name__}




_DASHBOARD_FILE_CACHE: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
_DASHBOARD_FILE_CACHE_LOCK = Lock()

def _dashboard_file_inventory(workspace_root: Path, *, limit: int = 160) -> dict[str, Any]:
    """Return a bounded, allowlisted project file inventory; never read file contents."""
    ws_resolved = workspace_root.resolve()
    cache_key = (str(ws_resolved), limit)
    with _DASHBOARD_FILE_CACHE_LOCK:
        cached = _DASHBOARD_FILE_CACHE.get(cache_key)
        if cached is not None and cached[0] > time.monotonic():
            return dict(cached[1])
    allowed_roots = ("docs", "scripts", "tests", "src/muse", "ui-prototype", "workflows")
    root_files = ("README.md", "AGENTS.md", "pyproject.toml")
    excluded_parts = {
        ".git", ".venv", "node_modules", "__pycache__", "data", "models",
        "third_party", "vault", "logs", "tmp", ".muse-backups",
    }
    excluded_suffixes = (
        ".sqlite", ".sqlite3", ".db", ".log", ".pem", ".p12", ".pfx",
        ".key", ".env", ".bak",
    )
    sensitive_markers = ("secret", "credential", "password", "token")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _is_reparse(st: os.stat_result) -> bool:
        return bool(getattr(st, "st_file_attributes", 0) & 0x0400)

    def _record(relative: str, st: os.stat_result) -> None:
        if relative in seen:
            return
        seen.add(relative)
        rows.append({
            "path": relative,
            "size_bytes": st.st_size,
            "modified_at": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
        })

    for name in root_files:
        candidate = workspace_root / name
        try:
            if candidate.is_symlink() or not candidate.is_file():
                continue
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(ws_resolved)
            st = candidate.stat()
        except (OSError, ValueError):
            continue
        _record(name, st)

    for relative_root in allowed_roots:
        directory = workspace_root / relative_root
        try:
            if directory.is_symlink() or not directory.is_dir():
                continue
            dir_resolved = directory.resolve(strict=True)
            dir_resolved.relative_to(ws_resolved)
        except (OSError, ValueError):
            continue
        if any(part in excluded_parts or part.startswith(".") for part in relative_root.split("/")):
            continue

        # Pruned os.scandir DFS avoids descending into excluded subtrees (e.g. node_modules, __pycache__)
        # and reuses DirEntry stat metadata without redundant per-file resolve/stat syscalls.
        stack: list[tuple[str, str]] = [(str(directory), relative_root)]
        while stack:
            cur_path, cur_rel = stack.pop()
            try:
                with os.scandir(cur_path) as it:
                    for entry in it:
                        name = entry.name
                        if name in excluded_parts or name.startswith("."):
                            continue
                        try:
                            if entry.is_symlink():
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                st = entry.stat(follow_symlinks=False)
                                if _is_reparse(st):
                                    Path(entry.path).resolve(strict=True).relative_to(ws_resolved)
                                stack.append((entry.path, f"{cur_rel}/{name}"))
                                continue
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            lowered = name.casefold()
                            if lowered.endswith(excluded_suffixes) or any(
                                marker in lowered for marker in sensitive_markers
                            ):
                                continue
                            st = entry.stat(follow_symlinks=False)
                            if _is_reparse(st):
                                Path(entry.path).resolve(strict=True).relative_to(ws_resolved)
                            _record(f"{cur_rel}/{name}", st)
                        except (OSError, ValueError):
                            continue
            except OSError:
                continue

    rows.sort(key=lambda item: item["path"].casefold())
    result = {
        "status": "available",
        "count": len(rows),
        "items": rows[:limit],
        "truncated": len(rows) > limit,
        "content_included": False,
    }
    with _DASHBOARD_FILE_CACHE_LOCK:
        _DASHBOARD_FILE_CACHE[cache_key] = (time.monotonic() + 60.0, result)
    return result


_DASHBOARD_TASK_STATUS_CACHE: tuple[float, dict[str, Any]] | None = None
_DASHBOARD_TASK_STATUS_LOCK = Lock()


def _dashboard_scheduled_tasks(*, platform_name: str | None = None, command_runner=None) -> dict[str, Any]:
    global _DASHBOARD_TASK_STATUS_CACHE
    cacheable = platform_name is None and command_runner is None
    if cacheable:
        with _DASHBOARD_TASK_STATUS_LOCK:
            cached = _DASHBOARD_TASK_STATUS_CACHE
            if cached is not None and cached[0] > time.monotonic():
                return dict(cached[1])
    result = _query_dashboard_scheduled_tasks(platform_name=platform_name, command_runner=command_runner)
    if cacheable:
        with _DASHBOARD_TASK_STATUS_LOCK:
            _DASHBOARD_TASK_STATUS_CACHE = (time.monotonic() + 30.0, result)
    return result


def _query_dashboard_scheduled_tasks(*, platform_name: str | None = None, command_runner=None) -> dict[str, Any]:
    """Read only the two documented Muse Task Scheduler entries using fixed argv."""
    from muse.process_utils import decode_subprocess_bytes

    platform_value = platform_name if platform_name is not None else sys.platform
    if platform_value != "win32":
        return {"status": "unsupported", "items": [], "note": "Windows Task Scheduler is unavailable on this platform."}
    runner = command_runner or subprocess.run
    names = ("MuseAutonomousRuntime", "MuseDesktopDashboard")
    items = []
    any_ok = False
    for name in names:
        try:
            completed = runner(
                ["schtasks.exe", "/Query", "/TN", name, "/FO", "CSV"],
                capture_output=True, text=False, timeout=4, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            items.append({"name": name, "state": "unknown", "next_run_time": None})
            continue
        stdout_text = decode_subprocess_bytes(completed.stdout)
        if completed.returncode != 0 or not stdout_text.strip():
            items.append({"name": name, "state": "unknown", "next_run_time": None})
            continue
        try:
            records = [
                row for row in csv.reader(io.StringIO(stdout_text))
                if any(str(cell).strip() for cell in row)
            ]
        except (csv.Error, TypeError):
            items.append({"name": name, "state": "unknown", "next_run_time": None})
            continue
        if len(records) < 2:
            items.append({"name": name, "state": "unknown", "next_run_time": None})
            continue
        record = next((
            row for row in records[1:]
            if row and str(row[0]).strip().lstrip("\\").rstrip("\\") == name
        ), None)
        if record is None:
            items.append({"name": name, "state": "unknown", "next_run_time": None})
            continue
        raw_state = str(record[2] if len(record) > 2 else "").strip().casefold()
        state = {
            "running": "running", "ready": "ready", "disabled": "disabled",
            "正在运行": "running", "就绪": "ready", "已禁用": "disabled", "禁用": "disabled",
        }.get(raw_state, "unknown")
        items.append({
            "name": name,
            "state": state,
            "next_run_time": str(record[1] if len(record) > 1 else "").strip() or None,
        })
        any_ok = True
    return {
        "status": "available" if any_ok else "degraded",
        "items": items,
        "note": "Ready/就绪 means registered and idle; Running/正在运行 means currently executing.",
    }


def _read_runner_snapshot(workspace_root: Path) -> dict[str, Any]:
    """Read a redacted, timestamped WebCodex observation snapshot, never credentials."""
    path = workspace_root / "data" / "dashboard" / "runner_snapshot.json"

    def empty(status: str) -> dict[str, Any]:
        return {
            "status": status, "captured_at": None, "age_seconds": None,
            "runner_status": "unknown", "connected": False,
            "projects": [], "skills": [], "project_count": None,
            "skill_count": None, "invalid_skill_count": None,
            "active_job_count": None, "running_job_count": None,
            "queued_job_count": None, "concurrency_limit": None,
            "active_jobs": [], "skill_sources": [],
            "mcp_servers": [], "plugins": [],
        }

    if path.is_symlink() or not path.is_file():
        return empty("not_synced")
    try:
        path.resolve(strict=True).relative_to(workspace_root.resolve())
    except (OSError, ValueError):
        return empty("invalid")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("schema_version") != 1:
            raise ValueError("unsupported snapshot")
        captured = datetime.fromisoformat(str(raw["captured_at"]))
        if captured.tzinfo is None:
            captured = captured.replace(tzinfo=timezone.utc)
        captured = captured.astimezone(timezone.utc)
        age = max(0, int((datetime.now(timezone.utc) - captured).total_seconds()))

        def safe_count(key: str) -> int | None:
            value = raw.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

        projects = [
            {"name": str(item["name"])[:80], "connected": item.get("connected") is True}
            for item in raw.get("projects", [])
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ][:100]
        skills = [
            {"name": str(item["name"])[:100]}
            for item in raw.get("skills", [])
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ][:100]
        mcp_servers = [str(item)[:100] for item in raw.get("mcp_servers", []) if isinstance(item, str)][:50]
        plugins = [str(item)[:100] for item in raw.get("plugins", []) if isinstance(item, str)][:50]
        invalid_count = safe_count("invalid_skill_count") or 0
        active_jobs = []
        for item in raw.get("active_jobs", []):
            if not isinstance(item, dict):
                continue
            kind = item.get("kind")
            status = item.get("status")
            elapsed = item.get("elapsed_secs")
            if not isinstance(kind, str) or not isinstance(status, str):
                continue
            active_jobs.append({
                "kind": kind[:60], "status": status[:24],
                "elapsed_secs": elapsed if isinstance(elapsed, int) and not isinstance(elapsed, bool) and elapsed >= 0 else None,
                "project": str(item.get("project", ""))[:80],
            })
        active_jobs = active_jobs[:30]
        skill_sources = []
        for item in raw.get("skill_sources", []):
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            count = item.get("count")
            invalid = item.get("invalid_count", 0)
            skill_sources.append({
                "name": item["name"][:80],
                "count": count if isinstance(count, int) and not isinstance(count, bool) and count >= 0 else 0,
                "invalid_count": invalid if isinstance(invalid, int) and not isinstance(invalid, bool) and invalid >= 0 else 0,
            })
        runner_status = raw.get("runner_status")
        if runner_status not in {"online", "offline"}:
            runner_status = "unknown"
        return {
            "status": "stale" if age > 900 else "fresh",
            "captured_at": captured.isoformat(), "age_seconds": age,
            "runner_status": runner_status, "connected": runner_status == "online",
            "projects": projects, "skills": skills,
            "project_count": len(projects), "skill_count": len(skills),
            "invalid_skill_count": min(invalid_count, len(skills)),
            "active_job_count": safe_count("active_job_count"),
            "running_job_count": safe_count("running_job_count"),
            "queued_job_count": safe_count("queued_job_count"),
            "concurrency_limit": safe_count("concurrency_limit"),
            "active_jobs": active_jobs, "skill_sources": skill_sources,
            "mcp_servers": mcp_servers, "plugins": plugins,
        }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return empty("invalid")



def build_system_dashboard(
    workspace_root: str | Path, capability_db: str | Path | None = None,
    *, platform_name: str | None = None, command_runner=None,
) -> dict[str, Any]:
    """Build the unified read-only system dashboard from local sources and a timestamped Runner snapshot."""
    root = Path(workspace_root).resolve()
    runner = _read_runner_snapshot(root)
    capabilities = []
    capability_state = "not_configured"
    capability_lifecycle: dict[str, Any] | None = None
    if capability_db is not None:
        database = Path(capability_db)
        if database.is_file() and not database.is_symlink():
            try:
                capabilities = build_capabilities(database)
                with CapabilityRegistry(database) as reg:
                    capability_lifecycle = reg.lifecycle_summary()
                capability_state = "available"
            except (OSError, sqlite3.Error, ValueError):
                capability_state = "unavailable"
    spaces = {
        "status": "not_configured",
        "count": 0,
        "items": [],
        "note": "Muse 当前没有独立 Space 注册表；本项目根目录是已确认的本地工作区。",
    }
    integrations = [
        {"id": "webcodex_runner", "label": "WebCodex Runner", "status": "snapshot_only" if runner["status"] in {"fresh", "stale"} else "not_bridged", "detail": f"{runner['runner_status']} · {runner['active_job_count'] if runner['active_job_count'] is not None else 0} 个活跃任务；本地 API 仍未建立实时桥接。"},
        {"id": "mcp", "label": "MCP 服务", "status": ("not_bridged" if runner["status"] not in {"fresh", "stale"} else "available" if runner["mcp_servers"] else "empty"), "detail": f"{len(runner['mcp_servers'])} 个已登记服务（快照）。"},
        {"id": "plugins", "label": "Runner 插件", "status": ("not_bridged" if runner["status"] not in {"fresh", "stale"} else "available" if runner["plugins"] else "empty"), "detail": f"{len(runner['plugins'])} 个已登记插件（快照）。"},
        {"id": "email", "label": "邮件", "status": "not_connected", "detail": "当前没有可验证的邮件连接器。"},
    ]
    return {
        "api_version": 1,
        "workspace": {"name": root.name, "status": "available"},
        "files": _dashboard_file_inventory(root),
        "spaces": spaces,
        "runner": runner,
        "projects": runner["projects"],
        "skills": runner["skills"],
        "local_capabilities": {
            "status": capability_state,
            "count": len(capabilities),
            "items": capabilities,
            **({"lifecycle_summary": capability_lifecycle} if capability_lifecycle is not None else {}),
        },
        "scheduled_tasks": _dashboard_scheduled_tasks(platform_name=platform_name, command_runner=command_runner),
        "integrations": integrations,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
    }



def build_capabilities(capability_db: str | Path) -> list[dict[str, Any]]:
    """Expose display-safe capability metadata, excluding executable paths and opaque metadata."""
    with CapabilityRegistry(capability_db) as registry:
        items = registry.list_all()
    fields = ("capability_id", "domain", "name", "description", "capabilities", "requirements", "trust", "license", "status", "version")
    rows: list[dict[str, Any]] = []
    for item in items:
        row = {key: item.get(key) for key in fields}
        contract = (item.get("metadata") or {}).get("contract")
        if isinstance(contract, dict):
            row["lifecycle_stage"] = contract.get("lifecycle_stage")
            row["health_status"] = contract.get("health_status")
            row["risk_level"] = contract.get("risk_level")
            row["execution_mode"] = contract.get("execution_mode")
            row["last_health_check_at"] = contract.get("last_health_check_at")
            last_test = contract.get("last_test_result")
            if isinstance(last_test, dict):
                row["last_test_passed"] = bool(last_test.get("passed"))
        rows.append(row)
    return rows

