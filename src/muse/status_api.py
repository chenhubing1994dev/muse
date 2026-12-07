"""Loopback-only status API with narrow authenticated Muse write routes."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import math
import mimetypes
import json
import uuid
import csv
import io
import subprocess
import sys
import os
import tomllib
from contextlib import closing
import secrets
import sqlite3
import re
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore, Lock, Thread
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit
from muse.agent_registry import AgentRegistry
from muse.capabilities import CapabilityRegistry
from muse.progress import ProgressEventStore
from muse.task_queue import TaskQueue
from muse.improvement import ImprovementStore
from muse.capability_radar import scan_capabilities
from muse.workflow_profiles import WorkflowController
from muse.research_knowledge import ResearchKnowledgeStore
from muse.product_builder import LocalProductBuilder, ProductBuildError
from muse.media import discover_media_tools
from muse.video_engines import inspect_video_engines
from muse.cyber_cosmos import (
    build_agent_galaxy,
    build_celestial_catalog,
    build_knowledge_graph,
    build_knowledge_node_enriched,
    build_prometheus_core,
    preview_specialist_route,
    run_yijing_inquiry,
)
from datetime import datetime, timezone
from muse.error_journal import record_suppressed_error


class VideoProductBuilder:
    """Lazy compatibility facade: keep unrelated dashboard APIs importable if video extras are broken."""

    def __init__(self, workspace):
        self.workspace = Path(workspace)

    def _implementation(self):
        from muse.video_product_builder import VideoProductBuilder as Implementation
        return Implementation(self.workspace)

    def build_from_prompt(self, *args, **kwargs):
        return self._implementation().build_from_prompt(*args, **kwargs)

    def package_approved_subtitle_revision(self, *args, **kwargs):
        return self._implementation().package_approved_subtitle_revision(*args, **kwargs)

    def _source(self, *args, **kwargs):
        return self._implementation()._source(*args, **kwargs)

    @staticmethod
    def verify_path(*args, **kwargs):
        from muse.video_product_builder import VideoProductBuilder as Implementation
        return Implementation.verify_path(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._implementation(), name)


def _validate_json_nesting(raw: bytes, *, max_depth: int = 64) -> None:
    """Reject deeply nested JSON before schema validation can mask the depth error."""
    text = raw.decode("utf-8")
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > max_depth:
                raise RecursionError("request nesting exceeds the supported limit")
        elif char in "]}":
            depth = max(0, depth - 1)


def _allowed_origin(origin: str | None) -> bool:
    if origin is None:
        return True
    if origin in {"tauri://localhost", "http://tauri.localhost"}:
        return True
    parsed = urlsplit(origin)
    return (
        parsed.scheme in {"http", "https"}
        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        and parsed.username is None
        and parsed.password is None
    )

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
    cache_key = (str(workspace_root.resolve()), limit)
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
    excluded_suffixes = {
        ".sqlite", ".sqlite3", ".db", ".log", ".pem", ".p12", ".pfx",
        ".key", ".env", ".bak",
    }
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_file(candidate: Path) -> None:
        try:
            if candidate.is_symlink() or not candidate.is_file():
                return
            relative = candidate.relative_to(workspace_root).as_posix()
            parts = Path(relative).parts
            if any(part in excluded_parts or part.startswith(".") for part in parts):
                return
            lowered = candidate.name.casefold()
            if lowered.endswith(tuple(excluded_suffixes)) or any(
                marker in lowered for marker in ("secret", "credential", "password", "token")
            ):
                return
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(workspace_root)
            stat = candidate.stat()
        except (OSError, ValueError):
            return
        if relative in seen:
            return
        seen.add(relative)
        rows.append({
            "path": relative,
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        })

    for name in root_files:
        add_file(workspace_root / name)
    for relative_root in allowed_roots:
        directory = workspace_root / relative_root
        if directory.is_symlink() or not directory.is_dir():
            continue
        try:
            candidates = directory.rglob("*")
            for candidate in candidates:
                add_file(candidate)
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


def build_agent_org_chart(agent_db: str | Path, *, limit: int = 500) -> dict[str, object]:
    """Return the bounded, display-safe reporting tree without exposing runtime secrets."""
    with AgentRegistry(agent_db) as registry:
        return registry.org_chart(limit=limit)


def build_agents(agent_db: str | Path, *, limit: int = 100) -> list[dict[str, Any]]:
    """Return display-safe Agent state and aggregate outcome metrics."""
    with AgentRegistry(agent_db) as registry:
        agents = registry.list_agents(limit=limit)
        return [{
            "agent_id": agent["agent_id"], "role": agent["role"],
            "title": agent["title"], "reports_to": agent["reports_to"],
            "display_name": agent["display_name"], "capabilities": agent["capabilities"],
            "source": agent["source"], "enabled": agent["enabled"],
            "status": agent["status"], "last_seen_at": agent["last_seen_at"],
            "stale_after_seconds": agent["stale_after_seconds"],
            "reported_state": agent.get("reported_state"),
            "reported_at": agent.get("reported_at"),
            "reported_source": agent.get("reported_source"),
            "current_task_id": agent["current_task_id"],
            "effectiveness": registry.effectiveness(str(agent["agent_id"])),
        } for agent in agents]

def build_feedback(improvement_db: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    """Return only allowlisted feedback fields; no free-text or identifiers."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with ImprovementStore(improvement_db) as store:
        rows = store.list_feedback(limit=limit)
    return [
        {key: row[key] for key in ("category", "tag", "severity", "created_at")}
        for row in rows
    ]


def build_improvements(improvement_db: str | Path, *, limit: int = 25) -> list[dict[str, Any]]:
    """Return bounded proposal summaries, excluding arbitrary metadata and audit notes."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with ImprovementStore(improvement_db) as store:
        rows = store.list_proposals()
    return [
        {
            key: row[key]
            for key in ("id", "title", "status", "priority", "created_at", "updated_at")
        }
        for row in rows[:limit]
    ]


def build_self_improvement_status(
    improvement_db: str | Path, progress_db: str | Path,
) -> dict[str, Any]:
    """Expose aggregate improvement blockers and safe cycle state, never private checkpoint IDs."""
    with ImprovementStore(improvement_db) as improvements:
        rows = improvements.connection.execute(
            "SELECT status, COUNT(*) AS count FROM improvement_proposals GROUP BY status"
        ).fetchall()
    counts = {str(row["status"]): int(row["count"]) for row in rows}
    for state in ("proposed", "researching", "ready_for_review", "approved",
                  "implemented", "rejected", "rolled_back"):
        counts.setdefault(state, 0)
    with ProgressEventStore(progress_db) as progress:
        events = progress.list_events(category="evolution", limit=200)
    latest_cycle = next((event for event in events if isinstance(event.get("subject_id"), str)
                         and re.fullmatch(r"cycle_[0-9a-f]{32}", event["subject_id"])), None)
    cycle_state = latest_cycle.get("event") if latest_cycle else "not_started"
    cycle_resumable = cycle_state in {"started", "progress"}
    review_blockers = counts["ready_for_review"]
    execution_blockers = counts["approved"]
    research_backlog = counts["proposed"] + counts["researching"]
    return {
        "status": "available", "proposal_counts": counts,
        "pending_research": research_backlog,
        "pending_human_review": review_blockers,
        "approved_waiting_execution": execution_blockers,
        "next_action": (
            "human_review_required" if review_blockers else
            "approved_ticket_required" if execution_blockers else
            "continue_research" if research_backlog else
            "discover_new_improvements"
        ),
        "cycle_state": cycle_state,
        "cycle_resumable": cycle_resumable,
        "cycle_updated_at": latest_cycle.get("created_at") if latest_cycle else None,
        "topic_checkpoint_saved": bool(
            latest_cycle and any(
                event.get("subject_id") == latest_cycle.get("subject_id")
                and isinstance(event.get("summary"), str)
                and event["summary"].startswith("topic_key:")
                for event in events
            )
        ),
        "approval_required": True,
        "automatic_code_changes": False,
    }


def build_improvement_detail(improvement_db: str | Path, proposal_id: str) -> dict[str, Any] | None:
    """Return a bounded, allowlisted proposal detail without arbitrary metadata or audit notes."""
    if not isinstance(proposal_id, str) or len(proposal_id) != 32 or any(c not in "0123456789abcdef" for c in proposal_id):
        raise ValueError("invalid proposal id")
    with ImprovementStore(improvement_db) as store:
        row = store.get(proposal_id)
    if row is None:
        return None
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    evidence = metadata.get("evidence") if isinstance(metadata.get("evidence"), dict) else {}
    safe_evidence = {
        key: evidence[key] for key in (
            "lookback_hours", "signal_count", "failed_tasks", "recent_task_failure_events",
            "test_failures", "retry_attempts", "retried_tasks", "observed_at",
        ) if key in evidence and isinstance(evidence[key], (str, int, float, bool, type(None)))
    }
    criteria = metadata.get("acceptance_criteria", [])
    if not isinstance(criteria, list):
        criteria = []
    sources = [{
        key: source.get(key) for key in (
            "id", "title", "url", "license_status", "security_status", "created_at"
        )
    } for source in row.get("sources", [])[:30]]
    events = [{
        key: event.get(key) for key in ("from_status", "to_status", "actor", "created_at")
    } for event in row.get("events", [])[-30:]]
    return {
        key: row.get(key) for key in (
            "id", "title", "problem", "hypothesis", "status", "priority", "created_at", "updated_at"
        )
    } | {
        "confidence": metadata.get("confidence") if isinstance(metadata.get("confidence"), (int, float)) else None,
        "impact": metadata.get("impact") if isinstance(metadata.get("impact"), str) else "",
        "evidence": safe_evidence,
        "acceptance_criteria": [item[:500] for item in criteria[:20] if isinstance(item, str)],
        "rollback_plan": (metadata.get("rollback_plan")[:2000]
                          if isinstance(metadata.get("rollback_plan"), str) else ""),
        "sources": sources,
        "events": events,
        "approval_required": True,
    }


def build_knowledge_node(knowledge_db: str | Path, node_id: str) -> dict[str, Any] | None:
    """Return one safe, bounded Research Wiki node for local timeline traversal."""
    if not isinstance(node_id, str) or not re.fullmatch(r"[0-9a-f]{32}", node_id):
        raise ValueError("invalid knowledge node id")
    with ResearchKnowledgeStore(knowledge_db) as store:
        node = store.get_node(node_id)
    if node is None:
        return None
    metadata = node.get("metadata", {}) if isinstance(node.get("metadata"), dict) else {}
    metadata_fields = (
        "origin", "epistemic_status", "review_state", "decision_kind",
        "independent_review_state", "improvement_proposal_id", "source_feedback_id",
        "evolution_cycle_id", "review_id", "reviewer_id", "approved",
        "creator_initiative_id", "candidate_fingerprint",
    )
    safe_metadata = {
        key: metadata[key] for key in metadata_fields
        if key in metadata and isinstance(metadata[key], (str, int, float, bool, type(None)))
    }
    return {
        "id": node["id"], "node_type": node["node_type"], "title": node["title"],
        "summary": str(node.get("summary", ""))[:2000], "status": node["status"],
        "provenance": [str(item)[:300] for item in node.get("provenance", [])[:30]],
        "created_at": node["created_at"], "updated_at": node["updated_at"],
        "metadata": safe_metadata,
    }


def build_claim_dossier(knowledge_db: str | Path, claim_id: str, *, evidence_limit: int = 12) -> dict[str, Any] | None:
    """Expose a bounded claim dossier; retrieval metadata never becomes a verdict."""
    if not isinstance(claim_id, str) or not re.fullmatch(r"[0-9a-f]{32}", claim_id):
        raise ValueError("invalid claim id")
    if isinstance(evidence_limit, bool) or not isinstance(evidence_limit, int) or not 1 <= evidence_limit <= 100:
        raise ValueError("evidence_limit must be between 1 and 100")
    with ResearchKnowledgeStore(knowledge_db) as store:
        try:
            return store.claim_dossier(claim_id, evidence_limit=evidence_limit)
        except ValueError as exc:
            if "active claim node" in str(exc):
                return None
            raise


def build_inspirations(knowledge_db: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with ResearchKnowledgeStore(knowledge_db) as store:
        nodes = store.list_nodes(node_type="claim", limit=500)
    rows = [node for node in nodes if node.get("metadata", {}).get("origin") == "creator_inspiration_inbox"]
    results = []
    for node in rows[:limit]:
        meta = node.get("metadata") if isinstance(node.get("metadata"), dict) else {}
        results.append({
            "id": node["id"], "title": node["title"], "content": node["summary"],
            "created_at": node["created_at"], "updated_at": node["updated_at"],
            "status": meta.get("review_state", "not_researched"),
            "allow_external_research": meta.get("allow_external_research") is True,
            "tags": list(meta.get("tags", [])),
            "research_domains": list(meta.get("research_domains", [])),
            "source": meta.get("source_kind", "muse_local_dashboard"),
            "evolution_stage": str(meta.get("evolution_stage") or "not_evolved"),
            "blueprint_path": str(meta.get("blueprint_path") or ""),
            "research_report_path": str(meta.get("research_report_path") or ""),
            "improvement_proposal_ids": list(meta.get("improvement_proposal_ids") or [])[:12],
        })
    return results


def build_artifacts(report_dir: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = Path(report_dir).resolve()
    if not root.is_dir():
        return []
    rows = []
    for path in root.iterdir():
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".md":
            continue
        resolved = path.resolve()
        if resolved.parent != root:
            continue
        stat = resolved.stat()
        rows.append({
            "id": resolved.name, "name": resolved.name, "kind": "research_report",
            "size_bytes": stat.st_size, "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            "download_path": "/api/v1/artifacts/" + resolved.name,
        })
    return sorted(rows, key=lambda item: item["modified_at"], reverse=True)[:limit]

def parse_byte_range(header: str | None, size: int) -> tuple[int, int] | str | None:
    """Parse a single ``bytes=`` range (RFC 9110 §14).

    Returns ``(start, end)`` inclusive, ``"unsatisfiable"`` for a syntactically valid range that cannot
    be served (→ 416), or ``None`` when the header is absent or not a single byte range (→ full 200).
    """
    if not header or not isinstance(size, int) or size < 0:
        return None
    match = re.fullmatch(r"\s*bytes\s*=\s*([0-9]{0,19})\s*-\s*([0-9]{0,19})\s*", header)
    if not match or (match.group(1) == "" and match.group(2) == ""):
        return None
    first, last = match.group(1), match.group(2)
    if first == "":
        suffix = int(last)
        if suffix == 0 or size == 0:
            return "unsatisfiable"
        return max(0, size - suffix), size - 1
    start = int(first)
    end = int(last) if last != "" else size - 1
    if start >= size or (last != "" and end < start):
        return "unsatisfiable"
    return start, min(end, size - 1)


def _verified_product_files(products_dir: str | Path, initiative_id: str, version: str):
    if not re.fullmatch(r"[0-9a-f]{32}", initiative_id) or not re.fullmatch(r"[0-9a-f]{20}", version):
        raise ValueError("invalid product identity")
    root = Path(products_dir)
    if root.is_symlink() or root.parent.is_symlink():
        raise ValueError("product root and parent must not be symlinks")
    root = root.resolve()
    initiative_root = root / initiative_id
    product_dir = initiative_root / version
    if initiative_root.is_symlink() or product_dir.is_symlink():
        raise ValueError("product path must not contain symlinks")
    if not product_dir.is_dir() or product_dir.resolve().parent != initiative_root.resolve():
        raise FileNotFoundError("product not found")
    manifest_path = product_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise FileNotFoundError("product manifest not found")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files")
    if manifest.get("product_kind") == "video_talking_head":
        expected = {"README.md", "video.mp4", "subtitles.srt", "review.json", "qa-report.json", "product.zip"}
        if (manifest.get("initiative_id") != initiative_id or manifest.get("version_id") != version
                or not isinstance(files, dict) or set(files) != expected):
            raise ValueError("talking-head product manifest is invalid")
        resolved = {}
        for name, digest in files.items():
            path = product_dir / name
            if (path.is_symlink() or not path.is_file() or path.resolve().parent != product_dir.resolve()
                    or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                raise ValueError("talking-head product file is missing or unsafe")
            if path.stat().st_size > 2 * 1024 * 1024 * 1024:
                raise ValueError("talking-head product file exceeds the 2 GiB limit")
            checksum = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != digest:
                raise ValueError("talking-head product file integrity check failed")
            resolved[name] = (path, None if name in {"video.mp4", "product.zip"} else path.read_bytes())
        with zipfile.ZipFile(resolved["product.zip"][0]) as archive:
            if set(archive.namelist()) != expected - {"product.zip"} or archive.testzip() is not None:
                raise ValueError("talking-head product ZIP structure or CRC is invalid")
            for name in expected - {"product.zip"}:
                member_hash = hashlib.sha256()
                with archive.open(name) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        member_hash.update(chunk)
                if member_hash.hexdigest() != files[name]:
                    raise ValueError("talking-head product ZIP member does not match its manifest")
        return product_dir, manifest, resolved
    if manifest.get("product_kind") == "video_creator":
        VideoProductBuilder.verify_path(root, initiative_id, version)
        resolved = {}
        for name in ("README.md", "storyboard.json", "video.mp4", "product.zip", "qa-report.json"):
            path = product_dir / name
            if name == "qa-report.json" and not path.is_file():
                continue
            resolved[name] = (path, None if name in {"video.mp4", "product.zip"} else path.read_bytes())
        return product_dir, manifest, resolved
    expected = {"index.html", "README.md", "product.zip"}
    if manifest.get("initiative_id") != initiative_id or not isinstance(files, dict) or set(files) != expected:
        raise ValueError("product manifest is invalid")
    resolved_files = {}
    for name, digest in files.items():
        path = product_dir / name
        if path.is_symlink() or not path.is_file() or path.resolve().parent != product_dir.resolve():
            raise FileNotFoundError("product file missing or unsafe")
        body = path.read_bytes()
        if len(body) > 20 * 1024 * 1024 or hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("product file integrity check failed")
        resolved_files[name] = (path, body)
    try:
        LocalProductBuilder._validate_html(resolved_files["index.html"][1].decode("utf-8"))
    except (UnicodeDecodeError, ProductBuildError) as exc:
        raise ValueError("product HTML does not match the trusted offline template") from exc
    with zipfile.ZipFile(resolved_files["product.zip"][0]) as archive:
        if set(archive.namelist()) != {"index.html", "README.md"} or archive.testzip() is not None:
            raise ValueError("product package structure is invalid")
        if archive.read("index.html") != resolved_files["index.html"][1]:
            raise ValueError("product package HTML mismatch")
        if archive.read("README.md") != resolved_files["README.md"][1]:
            raise ValueError("product package README mismatch")
    return product_dir, manifest, resolved_files

def _creator_initiative_map(products_root: Path) -> dict[str, str]:
    """Resolve product-directory identities to their owning Creator Initiatives."""
    database = products_root.parent / "initiatives" / "muse.sqlite3"
    if database.is_symlink() or database.parent.is_symlink() or not database.is_file():
        return {}
    uri = "file:" + quote(database.resolve().as_posix(), safe="/:") + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=3)
        try:
            rows = connection.execute(
                "SELECT initiative_id,details_json FROM initiative_events "
                "WHERE event_type='product_built' ORDER BY sequence DESC LIMIT 10000"
            ).fetchall()
        finally:
            connection.close()
    except (OSError, sqlite3.Error):
        return {}
    mapping: dict[str, str] = {}
    for initiative_id, encoded in rows:
        if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
            continue
        try:
            details = json.loads(encoded)
        except (TypeError, json.JSONDecodeError):
            continue
        relative_path = details.get("relative_path") if isinstance(details, dict) else None
        if isinstance(relative_path, str) and relative_path.startswith("data/products/"):
            mapping.setdefault(relative_path, initiative_id)
    return mapping


def _safe_storyboard_warning_mapping(mapping: object, warning: dict[str, Any]) -> dict[str, Any] | None:
    """Return a bounded, path-safe storyboard mapping for one verified QA warning."""
    if not isinstance(mapping, dict):
        return None
    if (mapping.get("code") != warning.get("code")
            or mapping.get("start_seconds") != warning.get("start_seconds")
            or mapping.get("duration_seconds") != warning.get("duration_seconds")):
        return None
    status = mapping.get("mapping_status")
    if status not in {"mapped", "outside_storyboard", "not_time_based"}:
        return None
    matches = []
    raw_matches = mapping.get("storyboard_matches")
    if isinstance(raw_matches, list):
        for match in raw_matches[:12]:
            if not isinstance(match, dict):
                continue
            scene_id = match.get("scene_id")
            source_file = match.get("source_file")
            if (not isinstance(scene_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", scene_id)
                    or not isinstance(source_file, str)
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,179}", source_file)
                    or source_file in {".", ".."}):
                continue
            numeric_keys = (
                "scene_start_seconds", "scene_end_seconds", "overlap_start_seconds",
                "overlap_end_seconds", "overlap_seconds",
            )
            values = [match.get(key) for key in numeric_keys]
            if any(isinstance(value, bool) or not isinstance(value, (int, float))
                   or not math.isfinite(value) or value < 0 for value in values):
                continue
            scene_start, scene_end, overlap_start, overlap_end, overlap_seconds = map(float, values)
            warning_start = float(warning["start_seconds"])
            warning_end = warning_start + float(warning["duration_seconds"])
            if (scene_end <= scene_start or overlap_end <= overlap_start
                    or overlap_start < scene_start - 1e-5 or overlap_end > scene_end + 1e-5
                    or overlap_start < warning_start - 1e-5 or overlap_end > warning_end + 1e-5
                    or abs((overlap_end - overlap_start) - overlap_seconds) > 1e-4):
                continue
            matches.append({
                "scene_id": scene_id, "source_file": source_file,
                "scene_start_seconds": scene_start, "scene_end_seconds": scene_end,
                "overlap_start_seconds": overlap_start, "overlap_end_seconds": overlap_end,
                "overlap_seconds": overlap_seconds,
            })
    if status == "mapped" and not matches:
        return None
    return {"mapping_status": status, "storyboard_matches": matches}


def build_products(products_dir: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = Path(products_dir)
    if root.is_symlink() or not root.is_dir():
        return []
    rows = []
    creator_initiatives = _creator_initiative_map(root)
    for initiative_root in sorted(root.iterdir(), key=lambda item: item.name):
        if initiative_root.is_symlink() or not initiative_root.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", initiative_root.name):
            continue
        for product_dir in sorted(initiative_root.iterdir(), key=lambda item: item.name):
            if product_dir.is_symlink() or not product_dir.is_dir() or not re.fullmatch(r"[0-9a-f]{20}", product_dir.name):
                continue
            try:
                _, manifest, files = _verified_product_files(root, initiative_root.name, product_dir.name)
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, json.JSONDecodeError):
                continue
            modified = max(path.stat().st_mtime for path, _ in files.values())
            product_kind = manifest.get("product_kind", "offline_product")
            row = {
                "id": initiative_root.name + "-" + product_dir.name,
                "initiative_id": initiative_root.name,
                "creator_initiative_id": creator_initiatives.get(
                    f"data/products/{initiative_root.name}/{product_dir.name}"
                ),
                "creator_feedback_enabled": (
                    f"data/products/{initiative_root.name}/{product_dir.name}" in creator_initiatives
                ),
                "version_id": product_dir.name,
                "name": manifest.get("title") if isinstance(manifest.get("title"), str) else "Muse 本地产品 " + initiative_root.name[:8],
                "kind": product_kind,
                "status": manifest.get("status", "testing"),
                "version": "v" + str(manifest.get("builder_version", 1)),
                "size_bytes": files["product.zip"][0].stat().st_size,
                "modified_at": datetime.fromtimestamp(modified, timezone.utc).isoformat(),
                "download_path": f"/api/v1/products/{initiative_root.name}/{product_dir.name}/download",
                "preview_path": f"/api/v1/products/{initiative_root.name}/{product_dir.name}/preview",
            }
            if product_kind in {"video_creator", "video_talking_head"}:
                row["video_path"] = f"/api/v1/products/{initiative_root.name}/{product_dir.name}/video"
                row["video_bytes"] = files["video.mp4"][0].stat().st_size
            if product_kind == "video_creator":
                storyboard_entry = files.get("storyboard.json")
                if storyboard_entry and isinstance(storyboard_entry[1], bytes):
                    try:
                        storyboard_data = json.loads(storyboard_entry[1].decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        storyboard_data = {}
                    if isinstance(storyboard_data, dict):
                        narration_data = storyboard_data.get("narration")
                        synthesis = narration_data.get("synthesis") if isinstance(narration_data, dict) else None
                        if isinstance(synthesis, dict):
                            engine = synthesis.get("engine")
                            model_repo = synthesis.get("model_repo")
                            model_revision = synthesis.get("model_revision")
                            license_name = synthesis.get("license")
                            audio_sha256 = synthesis.get("audio_sha256")
                            non_commercial = synthesis.get("non_commercial")
                            reference_sources = synthesis.get("reference_audio_sources")
                            if (isinstance(engine, str) and re.fullmatch(r"[a-z0-9_-]{1,80}", engine)
                                    and isinstance(license_name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", license_name)
                                    and isinstance(audio_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", audio_sha256)
                                    and isinstance(non_commercial, bool)):
                                narration_summary = {
                                    "engine": engine, "license": license_name,
                                    "non_commercial": non_commercial, "audio_sha256": audio_sha256,
                                }
                                if isinstance(model_repo, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", model_repo):
                                    narration_summary["model_repo"] = model_repo
                                if isinstance(model_revision, str) and re.fullmatch(r"[0-9a-f]{40,64}", model_revision):
                                    narration_summary["model_revision"] = model_revision
                                if isinstance(reference_sources, list):
                                    narration_summary["reference_source_count"] = min(len(reference_sources), 32)
                                row["narration"] = narration_summary
                    raw_scenes = storyboard_data.get("scenes", []) if isinstance(storyboard_data, dict) else []
                    safe_scenes = []
                    if isinstance(raw_scenes, list):
                        for scene in raw_scenes[:100]:
                            if not isinstance(scene, dict):
                                continue
                            scene_id = scene.get("id")
                            source_asset = scene.get("source_asset")
                            if not isinstance(scene_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", scene_id):
                                continue
                            if not isinstance(source_asset, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,179}", source_asset) or source_asset in {".", ".."}:
                                continue
                            summary = {"scene_id": scene_id, "source_asset": source_asset}
                            camera_move = scene.get("camera_move")
                            if camera_move in {"push_in", "drift_left", "pull_out", "rise", "drift_right"}:
                                summary["camera_move"] = camera_move
                            for key in ("timeline_start_seconds", "timeline_end_seconds", "duration_seconds", "transition_in_seconds", "transition_out_seconds"):
                                value = scene.get(key)
                                if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
                                    summary[key] = value
                            if ("timeline_start_seconds" in summary and "timeline_end_seconds" in summary
                                    and summary["timeline_end_seconds"] < summary["timeline_start_seconds"]):
                                summary.pop("timeline_start_seconds", None)
                                summary.pop("timeline_end_seconds", None)
                            safe_scenes.append(summary)
                    if safe_scenes:
                        row["scene_timeline"] = safe_scenes
                metadata = manifest.get("video_metadata", {})
                if isinstance(metadata, dict):
                    motion = metadata.get("motion")
                    if isinstance(motion, dict):
                        motion_summary = {
                            key: value[:80] for key in ("profile", "renderer", "remotion_version", "composition_id", "transition", "audio_mode")
                            if isinstance((value := motion.get(key)), str) and value and len(value) <= 80
                        }
                        for key in ("transition_seconds", "scene_transition_seconds", "scene_count", "intro_seconds", "outro_seconds"):
                            value = motion.get(key)
                            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):                                motion_summary[key] = value
                        if motion_summary:
                            row["motion"] = motion_summary
                    metric_keys = (
                        "duration_seconds", "fps", "frames", "width", "height",
                        "encoder", "model", "seed", "steps", "aspect_ratio",
                    )
                    row["video_metrics"] = {
                        key: value for key in metric_keys
                        if isinstance((value := metadata.get(key)), (str, int, float))
                        and not isinstance(value, bool)
                        and (not isinstance(value, float) or math.isfinite(value))
                    }
                    motion_duration = motion.get("duration_seconds") if isinstance(motion, dict) else None
                    if (isinstance(motion_duration, (int, float)) and not isinstance(motion_duration, bool)
                            and math.isfinite(motion_duration)):
                        row["video_metrics"]["duration_seconds"] = motion_duration
                        fps_value = row["video_metrics"].get("fps")
                        if isinstance(fps_value, (int, float)) and not isinstance(fps_value, bool) and math.isfinite(fps_value):
                            row["video_metrics"]["frames"] = max(0, int(round(float(fps_value) * float(motion_duration))))
                manifest_files = manifest.get("files", {})
                quality_gate = manifest.get("quality_gate")
                human_review_raw = manifest.get("human_review")
                human_review_safe: dict[str, Any] | None = None
                if isinstance(human_review_raw, dict):
                    hr_status = human_review_raw.get("status")
                    hr_decision = human_review_raw.get("decision")
                    hr_reviewer = human_review_raw.get("reviewer")
                    hr_reviewed_at = human_review_raw.get("reviewed_at")
                    hr_notes = human_review_raw.get("notes")
                    hr_test_fixture = human_review_raw.get("test_fixture") is True
                    hr_passphrase_verified = human_review_raw.get("passphrase_verified") is True
                    hr_bound_video = human_review_raw.get("bound_video_sha256")
                    hr_bound_subtitles = human_review_raw.get("bound_subtitles_sha256")
                    hr_bound_voiceover = human_review_raw.get("bound_voiceover_sha256")

                    def _live_sha(p: Path) -> str | None:
                        if not p.is_file() or p.is_symlink():
                            return None
                        h = hashlib.sha256()
                        with p.open("rb") as fh:
                            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                                h.update(chunk)
                        return h.hexdigest()

                    live_video_sha = _live_sha(product_dir / "video.mp4")
                    live_srt_sha = _live_sha(product_dir / "subtitles.srt")
                    live_wav_sha = _live_sha(product_dir / "review_package" / "voiceover.wav")
                    video_hash_matches = (
                        isinstance(hr_bound_video, str)
                        and isinstance(live_video_sha, str)
                        and hmac.compare_digest(hr_bound_video, live_video_sha)
                    )
                    srt_hash_matches = (
                        live_srt_sha is None
                        or (isinstance(hr_bound_subtitles, str) and hmac.compare_digest(hr_bound_subtitles, live_srt_sha))
                    )
                    wav_hash_matches = (
                        live_wav_sha is None
                        or (isinstance(hr_bound_voiceover, str) and hmac.compare_digest(hr_bound_voiceover, live_wav_sha))
                    )
                    hash_binding_valid = video_hash_matches and srt_hash_matches and wav_hash_matches
                    hr_hmac_algo = human_review_raw.get("hmac_algorithm")
                    hr_hmac_tag = human_review_raw.get("hmac_tag")
                    hr_bound_fp = human_review_raw.get("passphrase_file_fingerprint")
                    hmac_present = (
                        hr_hmac_algo == "hmac-sha256-scrypt"
                        and isinstance(hr_hmac_tag, str)
                        and len(hr_hmac_tag) == 64
                        and all(ch in "0123456789abcdef" for ch in hr_hmac_tag)
                    )
                    live_pass_fp = _live_sha(root.parent / "security" / "human_review_passphrase.json")
                    passphrase_fingerprint_valid = (
                        isinstance(hr_bound_fp, str)
                        and isinstance(live_pass_fp, str)
                        and hmac.compare_digest(hr_bound_fp, live_pass_fp)
                    )
                    hr_approved = (
                        human_review_raw.get("approved") is True
                        and not hr_test_fixture
                        and hr_passphrase_verified
                        and hmac_present
                        and passphrase_fingerprint_valid
                        and hr_decision == "approved"
                        and isinstance(hr_reviewer, str)
                        and (hr_reviewer.startswith("user:") or hr_reviewer.startswith("human:"))
                        and hash_binding_valid
                    )
                    review_pkg_exists = (product_dir / "review_package" / "review-package.json").is_file()
                    if hr_decision == "approved" and not hash_binding_valid:
                        safe_status = "invalidated_hash_mismatch"
                    elif hr_decision == "approved" and not passphrase_fingerprint_valid:
                        safe_status = "invalidated_fingerprint_mismatch"
                    elif hr_decision == "approved" and not hmac_present:
                        safe_status = "invalidated_hmac_missing"
                    else:
                        safe_status = (
                            hr_status
                            if hr_status in {"pending", "approved", "approved_test_fixture", "rejected", "changes_requested"}
                            else "unknown"
                        )
                    cli_approve_cmd = (
                        f"python -m muse.one_click_video approve-review "
                        f"--initiative-id {initiative_root.name} --version-id {product_dir.name}"
                    )
                    cli_verify_cmd = (
                        f"python -m muse.one_click_video verify-publish-auth "
                        f"--initiative-id {initiative_root.name} --version-id {product_dir.name}"
                    )
                    human_review_safe = {
                        "status": safe_status,
                        "approved": hr_approved,
                        "real_human_approved": hr_approved,
                        "test_fixture": hr_test_fixture,
                        "passphrase_verified": hr_passphrase_verified,
                        "hmac_present": hmac_present,
                        "passphrase_fingerprint_valid": passphrase_fingerprint_valid,
                        "hash_binding_valid": hash_binding_valid,
                        "publish_requires_passphrase_reverify": True,
                        "http_approve_enabled": False,
                        "cli_approve_command": cli_approve_cmd,
                        "cli_verify_command": cli_verify_cmd,
                        "decision": hr_decision if hr_decision in {"pending", "approved", "rejected", "changes_requested"} else None,
                        "reviewer": hr_reviewer[:120] if isinstance(hr_reviewer, str) and hr_reviewer else None,
                        "reviewed_at": hr_reviewed_at[:64] if isinstance(hr_reviewed_at, str) and hr_reviewed_at else None,
                        "notes": hr_notes[:300] if isinstance(hr_notes, str) else "",
                        "review_package_ready": review_pkg_exists,
                    }
                    if review_pkg_exists:
                        human_review_safe["review_package_path"] = (
                            f"/api/v1/products/{initiative_root.name}/{product_dir.name}/human-review"
                        )
                    row["human_review"] = human_review_safe
                if isinstance(quality_gate, dict):
                    technical_status = quality_gate.get("status") if quality_gate.get("status") in {"passed", "failed", "blocked"} else "unknown"
                    human_gate_ok = True if human_review_safe is None else bool(human_review_safe["approved"])
                    ready_to_publish = (
                        technical_status == "passed"
                        and quality_gate.get("ready_to_publish") is True
                        and quality_gate.get("warning_review_required") is not True
                        and human_gate_ok
                    )
                    row["quality_gate"] = {
                        "status": technical_status,
                        "status_semantics": quality_gate.get("status_semantics", "technical_mp4_qa_only"),
                        "technical_qa_status": quality_gate.get("technical_qa_status", technical_status),
                        "publication_status": quality_gate.get(
                            "publication_status", "ready" if ready_to_publish else "not_ready"
                        ) if ready_to_publish else (
                            "pending_human_review" if (human_review_safe is not None and not human_review_safe["approved"]) else quality_gate.get("publication_status", "not_ready")
                        ),
                        "publication_blocking_reason": (
                            None if ready_to_publish else (
                                quality_gate.get("publication_blocking_reason", quality_gate.get("blocking_reason"))
                                or ("human_review_required" if human_review_safe is not None else None)
                            )
                        ),
                        "review_warning_count": quality_gate.get("review_warning_count", 0) if isinstance(quality_gate.get("review_warning_count"), int) else 0,
                        "review_warning_codes": [code for code in quality_gate.get("review_warning_codes", []) if isinstance(code, str)][:20] if isinstance(quality_gate.get("review_warning_codes"), list) else [],
                        "warning_review_required": quality_gate.get("warning_review_required") is True,
                        "ready_to_publish": ready_to_publish,
                    }
                noise_floor = manifest.get("noise_floor")
                if isinstance(noise_floor, dict):
                    noise_status = noise_floor.get("status")
                    noise_value = noise_floor.get("value_dbfs")
                    row["noise_floor"] = {
                        "status": noise_status if noise_status in {"measured", "unmeasurable", "unavailable", "not_applicable"} else "unavailable",
                        "value_dbfs": noise_value if isinstance(noise_value, (int, float)) and not isinstance(noise_value, bool) and math.isfinite(noise_value) else None,
                        "detail": noise_floor.get("detail")[:160] if isinstance(noise_floor.get("detail"), str) else "未取得噪声底测量值",
                        "measurement_scope": noise_floor.get("measurement_scope") if isinstance(noise_floor.get("measurement_scope"), str) else "unknown",
                        "window_count": noise_floor.get("window_count") if isinstance(noise_floor.get("window_count"), int) and not isinstance(noise_floor.get("window_count"), bool) and noise_floor.get("window_count") >= 0 else 0,
                        "measured_duration_seconds": noise_floor.get("measured_duration_seconds") if isinstance(noise_floor.get("measured_duration_seconds"), (int, float)) and not isinstance(noise_floor.get("measured_duration_seconds"), bool) and math.isfinite(noise_floor.get("measured_duration_seconds")) and noise_floor.get("measured_duration_seconds") >= 0 else None,
                    }
                subtitle_review = manifest.get("subtitle_review")
                if isinstance(manifest.get("subtitles"), dict):
                    if isinstance(subtitle_review, dict) and subtitle_review.get("human_approved") is True:
                        review_status = "approved"
                        review_available = True
                    else:
                        try:
                            review_document = _find_product_subtitle_review(root.parent.parent, manifest)
                        except FileNotFoundError:
                            review_status = "unavailable"
                            review_available = False
                        except ValueError:
                            review_status = "ambiguous"
                            review_available = False
                        else:
                            review_available = True
                            review_status = "approved" if review_document.get("human_approved") is True else "pending_human_review"
                    row["subtitle_review"] = {
                        "status": review_status,
                        "human_approved": review_status == "approved",
                        "review_available": review_available,
                        **({
                            "approved_by": subtitle_review["approved_by"],
                            "approval_timestamp": subtitle_review["approval_timestamp"],
                            "language": subtitle_review.get("language", "yue"),
                            "muxed_subtitle_codec": subtitle_review.get("muxed_subtitle_codec", "mov_text"),
                        } if review_status == "approved" and isinstance(subtitle_review, dict)
                           and isinstance(subtitle_review.get("approved_by"), str)
                           and isinstance(subtitle_review.get("approval_timestamp"), str) else {}),
                    }
                qa_entry = files.get("qa-report.json")
                if qa_entry and qa_entry[0].is_file():
                    try:
                        qa_report = json.loads(qa_entry[0].read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        qa_report = {}
                    raw_warnings = qa_report.get("warnings", []) if isinstance(qa_report, dict) else []
                    raw_mappings = qa_report.get("storyboard_mapping", []) if isinstance(qa_report, dict) else []
                    safe_warnings = []
                    if isinstance(raw_warnings, list):
                        for warning_index, warning in enumerate(raw_warnings[:50]):
                            if not isinstance(warning, dict) or not isinstance(warning.get("code"), str):
                                continue
                            summary = {
                                "code": warning["code"],
                                "message": warning.get("message", "")[:500] if isinstance(warning.get("message"), str) else "",
                            }
                            start, duration = warning.get("start_seconds"), warning.get("duration_seconds")
                            valid_timing = (
                                isinstance(start, (int, float)) and not isinstance(start, bool)
                                and math.isfinite(start) and start >= 0
                                and isinstance(duration, (int, float)) and not isinstance(duration, bool)
                                and math.isfinite(duration) and duration > 0
                            )
                            if valid_timing:
                                summary["start_seconds"] = start
                                summary["duration_seconds"] = duration
                            threshold = warning.get("review_threshold_seconds")
                            if isinstance(threshold, (int, float)) and not isinstance(threshold, bool) and math.isfinite(threshold):
                                summary["review_threshold_seconds"] = threshold
                            value, unit = warning.get("value"), warning.get("unit")
                            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                                summary["value"] = value
                            if isinstance(unit, str) and unit in {"LUFS", "dBFS", "dB", "seconds"}:
                                summary["unit"] = unit
                            if isinstance(raw_mappings, list) and warning_index < len(raw_mappings):
                                mapping_summary = _safe_storyboard_warning_mapping(raw_mappings[warning_index], warning)
                                if mapping_summary is not None:
                                    summary.update(mapping_summary)
                            safe_warnings.append(summary)
                    row["quality_warnings"] = safe_warnings

                if isinstance(manifest_files, dict):
                    row["video_mp4_sha256"] = manifest_files.get("video.mp4")
                    row["video_package_sha256"] = manifest_files.get("product.zip")
            rows.append(row)
    return sorted(rows, key=lambda item: item["modified_at"], reverse=True)[:limit]



def _find_product_subtitle_review(workspace: str | Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Find the exact run-side subtitle review bound to a verified product's audio/script/SRT."""
    run_root = Path(workspace) / "data" / "prometheus" / "runs"
    if run_root.is_symlink() or not run_root.is_dir():
        raise FileNotFoundError("subtitle review run store is not configured")
    initiative_id = manifest.get("initiative_id")
    version_id = manifest.get("version_id")
    if (not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id)
            or not isinstance(version_id, str) or not re.fullmatch(r"[0-9a-f]{20}", version_id)):
        raise FileNotFoundError("product identity is missing for subtitle review provenance")
    expected_product_path = f"data/products/{initiative_id}/{version_id}"
    narration = manifest.get("narration")
    asr_fact = manifest.get("narration_asr")
    subtitle_fact = manifest.get("subtitles")
    if not isinstance(narration, dict) or not isinstance(asr_fact, dict) or not isinstance(subtitle_fact, dict):
        raise FileNotFoundError("product has no narration subtitle review source")
    expected = {
        "audio_sha256": asr_fact.get("audio_sha256"),
        "model_repo": asr_fact.get("model_repo"),
        "model_revision": asr_fact.get("model_revision"),
        "reference_script": narration.get("script"),
        "raw_asr_transcript": asr_fact.get("transcript"),
        "subtitle_sha256": subtitle_fact.get("sha256"),
    }
    if any(not isinstance(value, str) or not value for value in expected.values()):
        raise FileNotFoundError("product subtitle review binding metadata is incomplete")
    root = run_root.resolve()
    matches: list[dict[str, Any]] = []
    inspected = 0
    for path in root.glob("*/*/subtitle-review.json"):
        inspected += 1
        if inspected > 2000:
            raise ValueError("subtitle review lookup exceeded its bounded run limit")
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            continue
        resolved = path.resolve()
        if resolved.parent.parent.parent != root or resolved.stat().st_size > 512 * 1024:
            continue
        generation_path = resolved.parent / "generation.json"
        if generation_path.is_symlink() or not generation_path.is_file() or generation_path.stat().st_size > 512 * 1024:
            continue
        try:
            generation = json.loads(generation_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        product_source = generation.get("product") if isinstance(generation, dict) else None
        if not isinstance(product_source, dict):
            continue
        relative_product_path = product_source.get("relative_path")
        if (product_source.get("initiative_id") != initiative_id
                or product_source.get("version_id") != version_id
                or not isinstance(relative_product_path, str)
                or relative_product_path.replace("\\", "/") != expected_product_path):
            continue
        try:
            review = json.loads(resolved.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        asr = review.get("asr") if isinstance(review, dict) else None
        if not isinstance(asr, dict):
            continue
        subtitle_file = review.get("subtitle_file")
        if (not isinstance(subtitle_file, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}\.srt", subtitle_file)):
            continue
        if any((
            asr.get("audio_sha256") != expected["audio_sha256"],
            asr.get("model_repo") != expected["model_repo"],
            asr.get("model_revision") != expected["model_revision"],
            review.get("reference_script") != expected["reference_script"],
            review.get("raw_asr_transcript") != expected["raw_asr_transcript"],
        )):
            continue
        srt_path = resolved.parent / subtitle_file
        if srt_path.is_symlink() or not srt_path.is_file() or srt_path.stat().st_size > 4 * 1024 * 1024:
            continue
        if hashlib.sha256(srt_path.read_bytes()).hexdigest() != expected["subtitle_sha256"]:
            continue
        segments = review.get("segments")
        if (review.get("schema_version") != 1 or not isinstance(segments, list)
                or not 1 <= len(segments) <= 500 or review.get("subtitle_cue_count") != len(segments)):
            continue
        matches.append(review)
        if len(matches) > 1:
            raise ValueError("multiple subtitle review documents match this product; manual reconciliation is required")
    if not matches:
        raise FileNotFoundError("matching subtitle review document not found")
    return matches[0]

def build_initiative_timeline(
    initiative_db: str | Path, initiative_id: str, *, limit: int = 100,
) -> dict[str, Any] | None:
    """Read a bounded, allowlisted initiative timeline without creating or mutating its database."""
    if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
        raise ValueError("invalid initiative id")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    path = Path(initiative_db)
    if not path.is_file():
        raise FileNotFoundError("initiative store is not configured")
    uri = "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=3)
    connection.row_factory = sqlite3.Row
    try:
        try:
            initiative = connection.execute(
                """SELECT id,title,kind,status,created_at,updated_at
                FROM creator_initiatives WHERE id=?""",
                (initiative_id,),
            ).fetchone()
        except sqlite3.OperationalError:
            return None
        if initiative is None:
            return None
        history_complete = False
        try:
            rows = connection.execute(
                """SELECT id,event_type,from_status,to_status,actor,source,
                    details_json,created_at,sequence
                FROM (
                    SELECT * FROM initiative_events WHERE initiative_id=?
                    ORDER BY sequence DESC LIMIT ?
                ) ORDER BY sequence ASC""",
                (initiative_id, limit),
            ).fetchall()
            history_complete = connection.execute(
                """SELECT 1 FROM initiative_events
                WHERE initiative_id=? AND event_type='created' LIMIT 1""",
                (initiative_id,),
            ).fetchone() is not None
        except sqlite3.OperationalError:
            rows = []
            history_complete = False
        events = []
        event_order: dict[str, int] = {}
        for row in rows:
            try:
                details = json.loads(row["details_json"])
            except (TypeError, json.JSONDecodeError):
                details = {}
            if not isinstance(details, dict):
                details = {}
            event_type = row["event_type"]
            if event_type == "feedback_recorded":
                details = {
                    "feedback_id": details.get("feedback_id")
                    if isinstance(details.get("feedback_id"), str)
                    and re.fullmatch(r"[0-9a-f]{32}", details["feedback_id"]) else "",
                    "decision": details.get("decision")
                    if details.get("decision") in {"accept", "revise", "reject"} else "",
                    "evolution_cycle_id": details.get("evolution_cycle_id")
                    if isinstance(details.get("evolution_cycle_id"), str)
                    and re.fullmatch(r"cycle_[0-9a-f]{32}", details["evolution_cycle_id"]) else None,
                }
            elif event_type == "product_built":
                relative_path = details.get("relative_path")
                if (
                    not isinstance(relative_path, str)
                    or not relative_path.startswith("data/products/")
                    or chr(92) in relative_path
                    or ".." in relative_path.split("/")
                ):
                    relative_path = ""
                artifact = details.get("artifact_metadata")
                if not isinstance(artifact, dict):
                    artifact = {}
                artifact_allowlist = {
                    key: artifact[key] for key in (
                        "mp4_sha256", "manifest_sha256", "storyboard_sha256", "readme_sha256",
                        "source_asset_hashes", "generation_metadata", "validation",
                        "evolution_cycle_id", "product_id", "version_id",
                    ) if key in artifact
                }
                details = {
                    "relative_path": relative_path,
                    "package_sha256": details.get("package_sha256")
                    if isinstance(details.get("package_sha256"), str)
                    and re.fullmatch(r"[0-9a-f]{64}", details["package_sha256"]) else "",
                    "validated": details.get("validated") is True,
                    "artifact_metadata": artifact_allowlist,
                }
            elif event_type == "status_changed":
                details = {"outcome_recorded": details.get("outcome_recorded") is True}
            else:
                details = {}
            events.append({
                "id": row["id"],
                "event_type": event_type,
                "from_status": row["from_status"],
                "to_status": row["to_status"],
                "actor": row["actor"],
                "source": row["source"],
                "created_at": row["created_at"],
                "details": details,
            })
            event_order[row["id"]] = row["sequence"]
        try:
            links = connection.execute(
                "SELECT id,knowledge_node_id,node_type,relationship,evolution_cycle_id,created_at "
                "FROM initiative_knowledge_links WHERE initiative_id=? ORDER BY created_at,id LIMIT ?",
                (initiative_id, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            links = []
        for link in links:
            events.append({
                "id": link["id"], "event_type": "knowledge_linked",
                "from_status": None, "to_status": None, "actor": "system",
                "source": "research_knowledge", "created_at": link["created_at"],
                "details": {
                    "knowledge_node_id": link["knowledge_node_id"],
                    "node_type": link["node_type"], "relationship": link["relationship"],
                    "evolution_cycle_id": link["evolution_cycle_id"],
                },
            })
            event_order[link["id"]] = 2**63 - 1
        try:
            failures = connection.execute(
                "SELECT id,failure_code,error_type,evolution_cycle_id,created_at "
                "FROM initiative_failures WHERE initiative_id=? ORDER BY created_at,id LIMIT ?",
                (initiative_id, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            failures = []
        for failure in failures:
            events.append({
                "id": failure["id"], "event_type": "product_failed",
                "from_status": None, "to_status": None, "actor": "system",
                "source": "video_product_job", "created_at": failure["created_at"],
                "details": {
                    "failure_code": failure["failure_code"],
                    "error_type": failure["error_type"],
                    "evolution_cycle_id": failure["evolution_cycle_id"] or None,
                },
            })
            event_order[failure["id"]] = 2**63 - 1
        events.sort(key=lambda item: (
            item["created_at"], event_order.get(item["id"], 2**63 - 1), item["id"]
        ))
        return {
            "initiative": dict(initiative),
            "events": events,
            "history_complete": history_complete,
        }
    finally:
        connection.close()


def build_gpu_resource_status(database: str | Path) -> dict[str, Any]:
    """Return a redacted GPU lease/supervisor snapshot for the local dashboard."""
    try:
        from muse.gpu_resources import GpuResourceCoordinator
        return GpuResourceCoordinator(database).status_snapshot()
    except Exception:
        return {
            "status": "unknown", "lease": None,
            "model_supervisor": {
                "status": "unknown", "action": "state_unavailable",
                "heartbeat_age_seconds": None, "restore_pending": False,
                "managed_child": False,
            },
            "comfyui_memory_release": {"status": "not_observed", "updated_age_seconds": None},
            "policy": "exclusive_gpu_lease; unknown_vram_is_not_guessed; external_processes_are_never_stopped",
        }


class BoundedStatusServer(ThreadingHTTPServer):
    """Bound request concurrency and socket lifetime for the local control plane."""
    request_queue_size = 16

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> None:
        self._request_slots = BoundedSemaphore(8)
        super().__init__(address, handler)
        self.daemon_threads = True

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._request_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._request_slots.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._request_slots.release()

    def get_request(self) -> tuple[Any, Any]:
        request, client_address = super().get_request()
        request.settimeout(5.0)
        return request, client_address

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Treat normal client disconnects/timeouts as quiet, not as server failures."""
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def create_status_server(
    *, task_db: str | Path, progress_db: str | Path, capability_db: str | Path,
    agent_db: str | Path | None = None, improvement_db: str | Path | None = None,
    port: int = 0, token: str | None = None,
    knowledge_db: str | Path | None = None, report_dir: str | Path | None = None,
    products_dir: str | Path | None = None, gpu_resource_db: str | Path | None = None,
    memory_db: str | Path | None = None, plugin_db: str | Path | None = None,
    store_health: dict[str, dict[str, str]] | None = None,
    enable_http_human_review_approve: bool = False,
) -> tuple[BoundedStatusServer, str]:
    """Create a loopback API with bounded reads and narrow, authenticated feedback writes."""
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be between 0 and 65535")
    bearer = token or secrets.token_urlsafe(32)
    gemini_task_token = os.environ.get("MUSE_GEMINI_TASK_TOKEN", "").strip()
    gemini_csrf_token = secrets.token_urlsafe(32)
    if not isinstance(bearer, str) or len(bearer) < 32:
        raise ValueError("token must contain at least 32 characters")
    if gemini_task_token and hmac.compare_digest(gemini_task_token, bearer):
        raise ValueError("Gemini task token must be independent from the Dashboard session token")
    if gemini_task_token and len(gemini_task_token) < 32:
        raise ValueError("Gemini task token must contain at least 32 characters")
    task_path, progress_path, capability_path = Path(task_db), Path(progress_db), Path(capability_db)
    resolved_task_path = task_path.resolve()
    default_gpu_db = (resolved_task_path.parent.parent / "gpu-resources.sqlite3"
                      if resolved_task_path.parent.name == "tasks"
                      else resolved_task_path.parent / "gpu-resources.sqlite3")
    gpu_resource_path = Path(gpu_resource_db) if gpu_resource_db is not None else default_gpu_db
    agent_path = Path(agent_db) if agent_db is not None else None
    improvement_path = Path(improvement_db) if improvement_db is not None else None
    knowledge_path = Path(knowledge_db) if knowledge_db is not None else None
    reports_path = Path(report_dir) if report_dir is not None else None
    products_path = Path(products_dir) if products_dir is not None else None
    initiatives_path = (
        products_path.parent / "initiatives" / "muse.sqlite3"
        if products_path is not None else None
    )
    # Control-plane helpers for the long-running local runtime and the
    # reproducible short-video pipeline. Workspace is derived from the task DB
    # (data/tasks/muse.sqlite3 -> project root).
    if products_path is not None and products_path.parent.name == "data":
        workspace_root = products_path.parent.parent.resolve()
    elif resolved_task_path.parent.name == "tasks" and resolved_task_path.parent.parent.name == "data":
        workspace_root = resolved_task_path.parent.parent.parent.resolve()
    elif resolved_task_path.parent.name == "tasks":
        workspace_root = resolved_task_path.parent.parent.resolve()
    else:
        workspace_root = resolved_task_path.parent.resolve()
    products_workspace = products_path.parent.parent if products_path is not None else workspace_root
    memory_path = Path(memory_db) if memory_db is not None else workspace_root / "data" / "memory" / "muse.sqlite3"
    companion_db_path = workspace_root / "data" / "companion" / "devices.sqlite3"
    plugin_path = Path(plugin_db) if plugin_db is not None else workspace_root / "data" / "plugins" / "registry.sqlite3"
    studio_db = workspace_root / "data" / "studio" / "render-jobs.sqlite3"
    studio_db.parent.mkdir(parents=True, exist_ok=True)
    from muse.daemon_control import MuseDaemonController, DaemonError
    from muse.pipeline_control import PipelineController, PipelineError
    DAEMON_SAFETY_ROUTES = frozenset({"/api/v1/daemon/stop", "/api/v1/daemon/pause"})
    DAEMON_START_ROUTES = frozenset({"/api/v1/daemon/start", "/api/v1/daemon/resume", "/api/v1/daemon/once"})
    DAEMON_CONTROL_ROUTES = DAEMON_SAFETY_ROUTES | DAEMON_START_ROUTES
    daemon = MuseDaemonController(
        workspace=workspace_root,
        state_db=workspace_root / "data" / "autonomy" / "runtime.sqlite3",
        control_log=workspace_root / "data" / "autonomy" / "control-log.jsonl",
    )
    pipeline = PipelineController(workspace_root, task_db=resolved_task_path)
    video_jobs: dict[str, dict[str, Any]] = {}
    video_jobs_lock = Lock()
    video_job_slot = BoundedSemaphore(1)
    # B391 P1: interactive control-plane (task center, approvals, dual-track memory,
    # telemetry, creation readiness, Xuanshu hypotheses). Same auth as every route.
    from muse.control_center_api import ControlContext

    def _control_products() -> list[dict[str, Any]]:
        return build_products(products_path, limit=100) if products_path is not None else []

    def _control_gpu() -> dict[str, Any]:
        return build_gpu_resource_status(gpu_resource_path)

    def _control_video_engines() -> dict[str, Any]:
        engines = inspect_video_engines(timeout_seconds=0.5)
        return {"comfyui": engines.get("comfyui"), "commander_planner": _commander_planner_readiness()}

    def _control_video_resolver(initiative_id: str, version: str) -> dict[str, Any]:
        """B391-P2-10: hash-verified Product Vault lookup; the video SHA-256 is computed here."""
        if products_path is None:
            raise FileNotFoundError("product store is not configured")
        try:
            _, manifest, files = _verified_product_files(products_path, initiative_id, version)
        except FileNotFoundError:
            raise
        except Exception as exc:  # integrity / manifest failures must not be recorded as feedback
            raise ValueError(f"video product failed integrity verification ({type(exc).__name__})") from None
        if manifest.get("product_kind") != "video_creator" or "video.mp4" not in files:
            raise FileNotFoundError("video product not found")
        digest = hashlib.sha256()
        with files["video.mp4"][0].open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        title = manifest.get("title") if isinstance(manifest.get("title"), str) else None
        return {"initiative_id": initiative_id, "version_id": version, "video_sha256": digest.hexdigest(),
                "title": title}

    def _control_feedback_writer(creator_initiative_id: str, *, feedback: str, decision: str,
                                 idempotency_key: str) -> dict[str, Any]:
        from muse.initiative_engine import FeedbackIdempotencyConflict, InitiativeStore
        if initiatives_path is None or not initiatives_path.is_file():
            raise RuntimeError("creator ledger (initiative store) is not configured")
        with InitiativeStore(initiatives_path) as initiatives:
            try:
                saved = initiatives.record_feedback(
                    creator_initiative_id, feedback, decision=decision, reviewer="creator",
                    source="muse_os_claim_feedback", idempotency_key=idempotency_key,
                )
            except FeedbackIdempotencyConflict as exc:
                raise PermissionError(str(exc)[:300]) from None
        return {"id": saved["id"], "decision": saved["decision"], "created_at": saved.get("created_at"),
                "deduplicated": bool(saved.get("deduplicated", False))}

    control_context = ControlContext(
        workspace_root=workspace_root, task_path=resolved_task_path, memory_path=memory_path,
        knowledge_path=knowledge_path, improvement_path=improvement_path,
        gpu_resource_path=gpu_resource_path,
        vault_path=(workspace_root / "vault") if (workspace_root / "vault").is_dir() else None,
        products_provider=_control_products, gpu_status_provider=_control_gpu,
        video_engines_provider=_control_video_engines,
        video_product_resolver=_control_video_resolver, feedback_ledger_writer=_control_feedback_writer,
    )

    def _run_video_job(job_id: str, payload: dict[str, Any]) -> None:
        from muse.initiative_engine import InitiativeStore
        with video_jobs_lock:
            video_jobs[job_id]["status"] = "running"
        try:
            if initiatives_path is not None:
                with InitiativeStore(initiatives_path) as attempts:
                    attempts.mark_video_attempt_running(job_id)
            workspace = products_path.parent.parent if products_path is not None else Path.cwd()
            builder = VideoProductBuilder(workspace)
            if payload.get("mode", "local_assets") == "prompt_to_video":
                raise RuntimeError(
                    "AI video generation must use Commander VideoTaskWorker after persisted approval and admission"
                )
            result = builder.build_from_source(
                payload["source"], payload["title"], audio_name=payload.get("audio"),
                audio_mode=payload.get("audio_mode", "music"),
                narration_script=payload.get("narration_script"),
                aspect_ratio=payload.get("aspect_ratio", "16:9"), fps=payload.get("fps", 30),
                image_seconds=payload.get("image_seconds", 4.0), encoder=payload.get("encoder", "auto"),
                creator_initiative_id=payload.get("creator_initiative_id"),
                evolution_cycle_id=payload.get("evolution_cycle_id"),
                motion_profile=payload.get("motion_profile", "none"),
            )
            if result.get("recipe_sha256") != payload.get("recipe_sha256"):
                raise RuntimeError("video product recipe fingerprint does not match the submitted attempt")
            visual_review_evidence = {"status": "unavailable", "reason": "product_store_not_configured", "can_publish": False}
            if products_path is not None:
                try:
                    from muse.video_visual_evidence import create_visual_review_evidence_pack
                    inventory = discover_media_tools()
                    media_tools = {item.tool_id: item.executable for item in inventory.tools}
                    visual_review_evidence = create_visual_review_evidence_pack(
                        products_path, result["initiative_id"], result["version_id"],
                        ffmpeg_path=media_tools.get("ffmpeg"), ffprobe_path=media_tools.get("ffprobe"),
                    )
                except Exception as evidence_error:
                    visual_review_evidence = {
                        "status": "unavailable", "reason": str(evidence_error)[:240],
                        "can_publish": False, "human_review_required": True,
                    }
            if initiatives_path is not None:
                with InitiativeStore(initiatives_path) as attempts:
                    attempts.complete_video_attempt(
                        job_id, initiative_id=result["creator_initiative_id"],
                        product_id=result["initiative_id"], version_id=result["version_id"],
                        mp4_sha256=result["mp4_sha256"], package_sha256=result["package_sha256"],
                        manifest_sha256=result.get("manifest_sha256"),
                    )
            outcome = {"status": "succeeded", "visual_review_evidence": visual_review_evidence, "product": {
                "initiative_id": result["initiative_id"], "version_id": result["version_id"],
                "title": result["title"], "kind": "video_creator",
                "creator_initiative_id": result["creator_initiative_id"],
                "ledger_event_id": result["ledger_event_id"],
                "mp4_sha256": result["mp4_sha256"], "package_sha256": result["package_sha256"],
            }}
        except Exception as exc:
            initiative_id = payload.get("creator_initiative_id")
            if initiatives_path is not None:
                try:
                    with InitiativeStore(initiatives_path) as attempts:
                        attempts.fail_video_attempt(
                            job_id, failure_code="video.product_job_failed",
                            error_type=type(exc).__name__,
                        )
                        if isinstance(initiative_id, str):
                            attempts.record_product_failure(
                                initiative_id, failure_code="video.product_job_failed",
                                error_type=type(exc).__name__,
                                evolution_cycle_id=payload.get("evolution_cycle_id"),
                            )
                except Exception as _muse_suppressed:
                    record_suppressed_error("status_api.py:1673", _muse_suppressed)
            outcome = {"status": "failed", "error": str(exc)[:500]}
        finally:
            video_job_slot.release()
        with video_jobs_lock:
            video_jobs[job_id].update(outcome, updated_at=datetime.now(timezone.utc).isoformat())

    review_receipts_path = workspace_root / "data" / "reviews" / "attestation-receipts.sqlite3"
    review_vault_holder: dict[str, Any] = {}

    def _review_vault():
        from muse.review_desk import ReviewerVault
        if "vault" not in review_vault_holder:
            review_vault_holder["vault"] = ReviewerVault(workspace=workspace_root)
        return review_vault_holder["vault"]

    class StatusHandler(BaseHTTPRequestHandler):
        server_version = "MuseStatus/1"
        sys_version = ""
        def log_message(self, _format: str, *_args: object) -> None:
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            if 200 <= status < 300:
                # B391: every metaphysical response carries 「玄学推演／待验证假设」.
                from muse.metaphysics_label import label_payload, needs_label
                if needs_label(urlsplit(self.path).path):
                    payload = label_payload(payload)
            # T5: every JSON response carries an epistemic tag from the shared 8-value enum.
            from muse.api_epistemics import attach_epistemic
            payload = attach_epistemic(payload, urlsplit(self.path).path)
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            origin = self.headers.get("Origin")
            if origin and _allowed_origin(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.end_headers()
            self.wfile.write(body)
        def _loopback_host_ok(self) -> bool:
            """DNS rebinding protection: Host header must match local loopback address."""
            raw_host = (self.headers.get("Host") or "").strip().lower()
            if not raw_host:
                return False
            port = self.server.server_address[1]
            allowed = {
                f"127.0.0.1:{port}",
                f"localhost:{port}",
                f"[::1]:{port}",
                "127.0.0.1",
                "localhost",
                "[::1]",
            }
            return any(hmac.compare_digest(raw_host, item) for item in allowed)

        def _gemini_host_ok(self) -> bool:
            expected = f"127.0.0.1:{self.server.server_address[1]}"
            return hmac.compare_digest((self.headers.get("Host") or "").strip().lower(), expected)

        def _gemini_origin_ok(self) -> bool:
            expected = f"http://127.0.0.1:{self.server.server_address[1]}"
            supplied = (self.headers.get("Origin") or "").strip().rstrip("/")
            return bool(supplied) and hmac.compare_digest(supplied.lower(), expected.lower())

        def _gemini_task_authorized(self) -> bool:
            return bool(gemini_task_token) and hmac.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + gemini_task_token,
            )

        def _gemini_json_body(self, limit: int = 64 * 1024) -> dict[str, Any] | None:
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                self._send(415, {"error": "application/json required"})
                return None
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 1 <= length <= limit:
                self._send(413 if length > 0 else 400, {"error": "request body size not allowed"})
                return None
            raw = self.rfile.read(length)
            if len(raw) != length:
                self._send(400, {"error": "incomplete request body"})
                return None
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, {"error": "invalid JSON"})
                return None
            if not isinstance(body, dict):
                self._send(400, {"error": "JSON object required"})
                return None
            return body

        def _gemini_service(self):
            from muse.gemini_sidecar_api import GeminiSidecarService
            return GeminiSidecarService(workspace_root, capability_path)

        def _send_gemini_artifact(self, ticket_id: str, artifact_index: int) -> None:
            if not self._gemini_host_ok() or not self._gemini_origin_ok():
                self._send(403, {"error": "verified artifact access requires the local Dashboard origin"})
                return
            try:
                service = self._gemini_service()
                detail = service.task_detail(ticket_id)
                artifacts = detail.get("artifacts") if detail.get("status") == "verified_artifact" else None
                if not isinstance(artifacts, list) or not 0 <= artifact_index < len(artifacts):
                    self._send(409, {"error": "Gemini artifact is not verified or is unavailable"})
                    return
                from muse.gemini_api_cli import GeminiApiCliAdapter
                from muse.philosophy import PhilosophyStore
                candidate = Path(artifacts[artifact_index])
                GeminiApiCliAdapter._reject_reparse_components(candidate)
                path = candidate.resolve(strict=True)
                workspace = Path(workspace_root).resolve(strict=True)
                workspace_key = os.path.normcase(str(workspace))
                artifact_key = os.path.normcase(str(path))
                if os.path.commonpath([workspace_key, artifact_key]) != workspace_key:
                    self._send(403, {"error": "Gemini artifact is outside the Muse workspace"})
                    return
                if not path.is_file() or path.is_symlink():
                    self._send(404, {"error": "Gemini artifact is unavailable"})
                    return
                with PhilosophyStore(workspace / "data" / "philosophy" / "muse.sqlite3") as philosophy:
                    row = philosophy.connection.execute(
                        "SELECT metadata_json FROM philosophy_experiences "
                        "WHERE source_ref=? AND kind='success' ORDER BY created_at DESC LIMIT 1",
                        (f"gemini:ticket:{ticket_id}",),
                    ).fetchone()
                metadata = json.loads(row["metadata_json"]) if row else {}
                manifest = metadata.get("artifact_manifest") if isinstance(metadata, dict) else None
                expected = next((
                    item for item in manifest if isinstance(item, dict)
                    and item.get("path") == str(path)
                ), None) if isinstance(manifest, list) else None
                if (
                    not isinstance(expected, dict)
                    or not isinstance(expected.get("sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", expected["sha256"])
                    or isinstance(expected.get("size_bytes"), bool)
                    or not isinstance(expected.get("size_bytes"), int)
                ):
                    self._send(409, {"error": "Gemini artifact integrity manifest is unavailable"})
                    return
                with path.open("rb") as stream:
                    digest = hashlib.sha256()
                    size = 0
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        size += len(chunk)
                        digest.update(chunk)
                    if size != expected["size_bytes"] or not hmac.compare_digest(digest.hexdigest(), expected["sha256"]):
                        self._send(409, {"error": "Gemini artifact integrity check failed"})
                        return
                    stream.seek(0)
                    filename = re.sub(r"[^A-Za-z0-9._-]", "_", path.name) or "artifact"
                    download = parse_qs(urlsplit(self.path).query).get("download") == ["1"]
                    disposition = "attachment" if download else "inline"
                    self.send_response(200)
                    self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
                    self.send_header("Content-Length", str(size))
                    self.send_header("Content-Disposition", f'{disposition}; filename="{filename}"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except FileNotFoundError:
                self._send(404, {"error": "Gemini artifact is unavailable"})
            except PermissionError:
                self._send(403, {"error": "Gemini artifact access denied"})
            except (OSError, ValueError, KeyError, TypeError):
                self._send(409, {"error": "Gemini artifact could not be verified"})

        def _dispatch_gemini_get(self, parsed_path: str) -> bool:
            if parsed_path.startswith("/api/v1/approvals/") and not self._gemini_origin_ok():
                self._send(403, {"error": "approval Origin is required and must exactly match the local Sidecar host"})
                return True
            if parsed_path == "/api/v1/approvals/pending":
                if not self._gemini_host_ok():
                    self._send(421, {"error": "host not allowed"})
                else:
                    self._send(200, {"api_version": 1, "approvals": self._gemini_service().pending_approvals()})
                return True
            if parsed_path == "/api/v1/approvals/csrf":
                if not self._gemini_host_ok():
                    self._send(421, {"error": "host not allowed"})
                else:
                    self._send(200, {"api_version": 1, "csrf_token": gemini_csrf_token})
                return True
            if parsed_path.startswith("/v1/gemini/tasks/"):
                if not self._gemini_host_ok() or not self._gemini_task_authorized():
                    self._send(403, {"error": "task scope required"})
                    return True
                if self.headers.get("Origin") and not self._gemini_origin_ok():
                    self._send(403, {"error": "origin not allowed"})
                    return True
                match = re.fullmatch(r"/v1/gemini/tasks/([0-9a-f]{32})", parsed_path)
                if not match:
                    self._send(404, {"error": "Gemini task not found"})
                    return True
                try:
                    self._send(200, self._gemini_service().task_detail(match.group(1)))
                except KeyError:
                    self._send(404, {"error": "Gemini task not found"})
                except (PermissionError, ValueError):
                    self._send(403, {"error": "Gemini task access denied"})
                return True
            artifact_match = re.fullmatch(
                r"/api/v1/gemini/tasks/([0-9a-f]{32})/artifacts/([0-9]{1,2})", parsed_path,
            )
            if artifact_match:
                self._send_gemini_artifact(artifact_match.group(1), int(artifact_match.group(2)))
                return True
            match = re.fullmatch(r"/api/v1/gemini/tasks/([0-9a-f]{32})", parsed_path)
            if match:
                if not self._gemini_host_ok():
                    self._send(421, {"error": "host not allowed"})
                    return True
                try:
                    self._send(200, self._gemini_service().task_detail(match.group(1)))
                except KeyError:
                    self._send(404, {"error": "Gemini task not found"})
                return True
            return False

        def do_GET(self) -> None:
            if not self.client_address or self.client_address[0] not in {"127.0.0.1", "::1"}:
                self._send(403, {"error": "loopback clients only"})
                return
            if not self._loopback_host_ok():
                self._send(421, {"error": "host not allowed"})
                return
            if not _allowed_origin(self.headers.get("Origin")):
                self._send(403, {"error": "origin not allowed"})
                return
            if self.path.startswith("/v1/gemini/tasks/"):
                if not self._gemini_host_ok() or not self._gemini_task_authorized():
                    self._send(403, {"error": "task scope required"})
                    return
                if self.headers.get("Origin") and not self._gemini_origin_ok():
                    self._send(403, {"error": "origin not allowed"})
                    return
                match = re.fullmatch(r"/v1/gemini/tasks/([0-9a-f]{32})", urlsplit(self.path).path)
                if not match:
                    self._send(404, {"error": "Gemini task not found"})
                    return
                try:
                    self._send(200, self._gemini_service().task_detail(match.group(1)))
                except KeyError:
                    self._send(404, {"error": "Gemini task not found"})
                except (PermissionError, ValueError):
                    self._send(403, {"error": "Gemini task access denied"})
                return
            if self.path.startswith("/api/v1/approvals/") and self._gemini_task_authorized():
                self._send(403, {"error": "task scope cannot access the approval domain"})
                return
            if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + bearer):
                self._send(401, {"error": "unauthorized"})
                return
            parsed = urlsplit(self.path)
            if self._dispatch_gemini_get(parsed.path):
                return
            try:
                if parsed.path == "/api/v1/commander/video-media":
                    import re as _re
                    qs = parse_qs(parsed.query)
                    plan_id = (qs.get("plan_id") or [""])[0].strip()
                    scene_id = (qs.get("scene_id") or [""])[0].strip()
                    artifact_kind = (qs.get("artifact") or [""])[0].strip().lower()
                    ver_raw = (qs.get("version") or ["0"])[0].strip()
                    as_download = (qs.get("download") or ["0"])[0].strip() in {"1", "true", "yes"}
                    if not _re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", plan_id):
                        self._send(400, {"error": "invalid plan_id"})
                        return
                    videos_root = (Path(workspace_root).resolve() / "data" / "one_click_video").resolve()
                    run_dir = (videos_root / plan_id).resolve()
                    if not run_dir.is_relative_to(videos_root) or not run_dir.is_dir():
                        self._send(404, {"error": "video plan not found"})
                        return
                    media_path: Path | None = None
                    download_name = f"{plan_id}.mp4"
                    content_type = "video/mp4"
                    delivery_headers: dict[str, str] = {}
                    if artifact_kind == "package":
                        from muse.video_production_templates import compute_video_delivery_status

                        d_status = compute_video_delivery_status(run_dir)
                        if (
                            d_status["overall_status"] in {"QA_FAILED", "HUMAN_REVIEW_REJECTED", "BLOCKED"}
                            or d_status.get("stale_human_review")
                            or d_status.get("stale_package_zip")
                        ):
                            self._send(409, {
                                "error": (
                                    f"product package download blocked ({d_status['overall_status']}"
                                    f"{', stale=' + str(d_status.get('human_review_stale_reason') or 'package_zip_mismatch') if (d_status.get('stale_human_review') or d_status.get('stale_package_zip')) else ''})"
                                ),
                                "overall_status": d_status["overall_status"],
                                "stale_human_review": bool(d_status.get("stale_human_review")),
                                "stale_package_zip": bool(d_status.get("stale_package_zip")),
                                "blocking_reasons": d_status["blocking_reasons"],
                            })
                            return
                        media_path = (run_dir / "product_package.zip").resolve()
                        download_name = f"{plan_id}_product_package.zip"
                        content_type = "application/zip"
                        as_download = True
                        delivery_headers["X-Muse-Delivery-Status"] = str(d_status["overall_status"])
                        delivery_headers["X-Muse-Final-Qualified"] = (
                            "true" if d_status["final_qualified_product"] else "false"
                        )
                    elif scene_id:
                        if not _re.fullmatch(r"[a-zA-Z0-9_-]{2,64}", scene_id):
                            self._send(400, {"error": "invalid scene_id"})
                            return
                        plan_json = run_dir / "plan_script.json"
                        if plan_json.is_file():
                            plan_obj = json.loads(plan_json.read_text(encoding="utf-8"))
                            for idx, sc in enumerate(plan_obj.get("scenes") or [], start=1):
                                if isinstance(sc, dict) and str(sc.get("id")) == scene_id:
                                    media_path = (run_dir / "render" / f"scene_{idx:02d}.mp4").resolve()
                                    download_name = f"{plan_id}_{scene_id}.mp4"
                                    break
                    else:
                        try:
                            ver = int(ver_raw)
                        except ValueError:
                            self._send(400, {"error": "invalid version"})
                            return
                        if ver < 0 or ver > 999:
                            self._send(400, {"error": "invalid version"})
                            return
                        if ver == 0:
                            media_path = (run_dir / "final.mp4").resolve()
                            download_name = f"{plan_id}_v0.mp4"
                        else:
                            media_path = (run_dir / f"rework_v{ver}" / f"final_v{ver}.mp4").resolve()
                            download_name = f"{plan_id}_v{ver}.mp4"
                    if media_path is None or not media_path.is_relative_to(run_dir) or not media_path.is_file():
                        self._send(404, {"error": "video media file not found"})
                        return
                    size = media_path.stat().st_size
                    if size > 2 * 1024 * 1024 * 1024:
                        self._send(413, {"error": "video media exceeds 2 GiB"})
                        return
                    byte_range = parse_byte_range(self.headers.get("Range"), size)
                    if byte_range == "unsatisfiable":
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.send_header("Content-Length", "0")
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        return
                    start, end = (byte_range if isinstance(byte_range, tuple) else (0, max(0, size - 1)))
                    self.send_response(206 if isinstance(byte_range, tuple) else 200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(max(0, end - start + 1) if size else 0))
                    self.send_header("Accept-Ranges", "bytes")
                    if isinstance(byte_range, tuple):
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    disp = "attachment" if as_download else "inline"
                    self.send_header("Content-Disposition", f'{disp}; filename="{download_name}"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    for hk, hv in delivery_headers.items():
                        self.send_header(hk, hv)
                    self.end_headers()
                    if size > 0:
                        with media_path.open("rb") as fh:
                            fh.seek(start)
                            remaining = end - start + 1
                            while remaining > 0:
                                chunk = fh.read(min(65536, remaining))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                remaining -= len(chunk)
                elif parsed.path.startswith("/api/v1/commander/"):
                    from muse.commander_api import handle_commander  # Muse Commander control plane
                    commander_status, commander_body = handle_commander("GET", parsed.path, b"", workspace_root)
                    self._send(commander_status, commander_body)
                elif parsed.path.startswith("/api/v1/omega/"):
                    from muse.omega_api import handle_omega  # B394-B398 Omega routes
                    omega_status, omega_body = handle_omega("GET", parsed.path, parsed.query, b"", workspace_root)
                    self._send(omega_status, omega_body)
                elif parsed.path.startswith("/api/v1/control/"):
                    from muse.control_center_api import handle_control  # B391 P1 control plane
                    control_status, control_body = handle_control("GET", parsed.path, parsed.query, b"", control_context)
                    self._send(control_status, control_body)
                elif parsed.path == "/api/v1/health/deep":
                    # J-1: read-only deep health (tickets, audit chain, ledgers, disk, kill switch, last diag).
                    from muse.deep_health import build_deep_health
                    deep = build_deep_health(workspace_root)
                    self._send(503 if deep["status"] == "unhealthy" else 200, deep)
                elif parsed.path in {"/api/v1/health", "/api/v1/store-health"}:
                    # B391-R1: an unconfigured store registry is "not monitored", not "unhealthy".
                    # Only an explicitly supplied registry with a non-healthy store degrades health.
                    stores_configured = store_health is not None
                    store_snapshot = {key: dict(value) for key, value in (store_health or {}).items()}
                    stores_healthy = (
                        bool(store_snapshot) and all(
                            value.get("status") == "healthy" for value in store_snapshot.values()
                        )
                    ) if stores_configured else None
                    degraded = stores_configured and stores_healthy is not True
                    payload = {
                        "service": "muse-status-api", "status": "degraded" if degraded else "ok",
                        "api_version": 1, "agent_registry_configured": agent_path is not None,
                        "stores": store_snapshot, "stores_healthy": stores_healthy,
                        "stores_configured": stores_configured,
                    }
                    if parsed.path == "/api/v1/store-health" and not stores_configured:
                        self._send(503, {**payload, "status": "not_configured"})
                    else:
                        self._send(503 if degraded else 200, payload)
                elif parsed.path == "/api/v1/companion/pairings":
                    from muse.companion_security import CompanionDeviceStore
                    limit = int(parse_qs(parsed.query).get("limit", ["20"])[0])
                    with CompanionDeviceStore(companion_db_path) as companion:
                        self._send(200, {"api_version": 1, "pairings": companion.list_pending_pairings(limit=limit)})
                elif parsed.path == "/api/v1/companion/devices":
                    from muse.companion_security import CompanionDeviceStore
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    with CompanionDeviceStore(companion_db_path) as companion:
                        self._send(200, {"api_version": 1, "devices": companion.list_devices(limit=limit)})
                elif parsed.path == "/api/v1/companion/audit":
                    from muse.companion_security import CompanionDeviceStore
                    limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
                    with CompanionDeviceStore(companion_db_path) as companion:
                        self._send(200, {"api_version": 1, "events": companion.list_audit_events(limit=limit)})
                elif parsed.path == "/api/v1/plugins":
                    from muse.plugin_platform import PluginRegistry
                    limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
                    with PluginRegistry(plugin_path) as plugins:
                        self._send(200, {"api_version": 1, "plugins": plugins.list_plugins(limit=limit)})
                elif parsed.path == "/api/v1/plugins/audit":
                    from muse.plugin_platform import PluginRegistry
                    limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
                    with PluginRegistry(plugin_path) as plugins:
                        self._send(200, {"api_version": 1, "events": plugins.list_audit_events(limit=limit)})
                elif parsed.path == "/api/v1/mind/state":
                    # Read-only: inner state, recent mind cycles and pending mind_step approvals.
                    from muse.consciousness_loop import read_mind_status
                    self._send(200, {"api_version": 1, **read_mind_status(workspace_root)})
                elif parsed.path == "/api/v1/system-dashboard":
                    self._send(200, build_system_dashboard(workspace_root, capability_path))
                elif parsed.path == "/api/v1/mempalace/status":
                    self._send(200, build_mempalace_status(workspace_root, memory_path))
                elif parsed.path == "/api/v1/studio/styles":
                    from muse.creative_studio_api import list_styles
                    self._send(200, list_styles())
                elif parsed.path == "/api/v1/studio/render":
                    from muse.creative_studio_api import CreativeStudioStore
                    with CreativeStudioStore(studio_db) as studio:
                        limit = int(parse_qs(parsed.query).get("limit", ["30"])[0])
                        self._send(200, {"api_version": 1, "jobs": studio.list_jobs(limit=limit)})
                elif re.fullmatch(r"/api/v1/studio/render/[0-9a-f]{32}", parsed.path):
                    from muse.creative_studio_api import CreativeStudioStore
                    job_id = parsed.path.rsplit("/", 1)[-1]
                    with CreativeStudioStore(studio_db) as studio:
                        job = studio.get_job(job_id)
                    self._send(200 if job else 404, {"api_version": 1, "job": job} if job else {"error": "render job not found"})
                elif parsed.path == "/api/v1/signed-reviews":
                    from muse.commander_gate import commander_root as _cmd_root_sr
                    from muse.review_desk import list_pending
                    merged = list_pending(task_path)
                    seen_ids = {r.get("task_id") for r in merged}
                    cmd_sr_db = (_cmd_root_sr(workspace_root) / "tasks.sqlite3").resolve()
                    if cmd_sr_db.is_file() and cmd_sr_db != Path(task_path).resolve():
                        for extra in list_pending(cmd_sr_db):
                            if extra.get("task_id") not in seen_ids:
                                merged.append(extra)
                                seen_ids.add(extra.get("task_id"))
                    self._send(200, {"api_version": 1, "reviews": merged,
                                     "key": _review_vault().status()})
                elif re.fullmatch(r"/api/v1/signed-reviews/[0-9a-f]{32}", parsed.path):
                    from muse.commander_gate import commander_root as _cmd_root_sr
                    from muse.review_desk import detail
                    target_id = parsed.path.rsplit("/", 1)[-1]
                    item = detail(task_path, target_id)
                    if item is None:
                        cmd_sr_db = (_cmd_root_sr(workspace_root) / "tasks.sqlite3").resolve()
                        if cmd_sr_db.is_file() and cmd_sr_db != Path(task_path).resolve():
                            item = detail(cmd_sr_db, target_id)
                    self._send(200 if item else 404, {"api_version": 1, "review": item} if item else {"error": "review not found"})
                elif parsed.path == "/api/v1/reviewer-key/status":
                    self._send(200, {"api_version": 1, "key": _review_vault().status()})
                elif parsed.path == "/api/v1/gpu-resources":
                    self._send(200, {"api_version": 1, **build_gpu_resource_status(gpu_resource_path)})
                elif parsed.path == "/api/v1/overview":
                    runtime = daemon.status()
                    safe_runtime = {
                        key: runtime.get(key)
                        for key in ("state", "running", "heartbeat_age_seconds", "stale")
                    }
                    self._send(200, {
                        "api_version": 1, **build_overview(task_path, progress_path),
                        "autonomous_runtime": safe_runtime,
                    })
                elif parsed.path == "/api/v1/contextual-inquiry-reviews":
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    if not 1 <= limit <= 100:
                        raise ValueError("limit must be between 1 and 100")
                    from muse.task_queue import TaskQueue
                    with TaskQueue(task_path) as queue:
                        tasks = queue.list_tasks(kind="contextual_inquiry_review", limit=limit)
                    reviews = []
                    for task in tasks:
                        payload = task.get("payload")
                        if (
                            task.get("status") == "waiting_approval"
                            and isinstance(payload, dict)
                            and payload.get("case_context_envelope_stored") is True
                            and payload.get("case_context_attached") is True
                            and payload.get("requires_context_reentry") is False
                            and payload.get("context_status") == "validated_attached"
                            and payload.get("long_term_storage_performed") is False
                            and isinstance(payload.get("review_result_envelope"), dict)
                            and "_approved" not in payload and "_result" not in payload
                            and task.get("lease_owner") is None
                            and task.get("lease_expires_at") is None
                            and isinstance(task.get("id"), str)
                            and re.fullmatch(r"[0-9a-f]{32}", task["id"])
                        ):
                            reviews.append({
                                "task_id": task["id"],
                                "created_at": task.get("created_at"),
                                "updated_at": task.get("updated_at"),
                            })
                    self._send(200, {"api_version": 1, "count": len(reviews), "reviews": reviews})
                elif re.fullmatch(r"/api/v1/contextual-inquiry-reviews/[0-9a-f]{32}", parsed.path):
                    from muse.task_queue import TaskQueue
                    task_id = parsed.path.rsplit("/", 1)[-1]
                    try:
                        with TaskQueue(task_path) as queue:
                            review = queue.load_contextual_inquiry_review_result(task_id)
                    except KeyError:
                        self._send(404, {"error": "contextual inquiry review not found"})
                    except PermissionError:
                        self._send(409, {"error": "contextual inquiry review is not ready for human review"})
                    except Exception:
                        self._send(503, {"error": "contextual inquiry review result is unavailable"})
                    else:
                        self._send(200, {"api_version": 1, "task_id": task_id, "review": review})
                elif parsed.path == "/api/v1/events/stream":
                    # Finite SSE batches keep each connection below the 5s socket budget.
                    cursor = self.headers.get("Last-Event-ID", "")
                    if cursor and not re.fullmatch(r"[a-f0-9-]{16,64}", cursor):
                        raise ValueError("invalid event cursor")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    origin = self.headers.get("Origin")
                    if origin and _allowed_origin(origin):
                        self.send_header("Access-Control-Allow-Origin", origin)
                        self.send_header("Vary", "Origin")
                    self.end_headers()
                    self.close_connection = True
                    deadline = time.monotonic() + 3.5
                    last_id = cursor
                    while time.monotonic() < deadline:
                        with ProgressEventStore(progress_path) as store:
                            batch = list(reversed(store.list_events(limit=100)))
                        if last_id and not any(event["id"] == last_id for event in batch):
                            self.wfile.write(b"event: muse-reset\ndata: {}\n\n")
                            self.wfile.flush()
                            return
                        fresh = []
                        passed_cursor = not last_id
                        for event in batch:
                            if event["id"] == last_id:
                                passed_cursor = True
                                continue
                            if passed_cursor:
                                fresh.append(event)
                        for event in fresh:
                            # Public stream excludes subject identifiers and free-text summaries.
                            payload = {key: event[key] for key in ("category", "event", "created_at")}
                            frame = (f"id: {event['id']}\nevent: muse-progress\ndata: "
                                     + json.dumps(payload, separators=(",", ":")) + "\n\n")
                            self.wfile.write(frame.encode("utf-8"))
                            self.wfile.flush()
                            last_id = event["id"]
                        if not fresh:
                            self.wfile.write(b": keep-alive\n\n")
                            self.wfile.flush()
                        time.sleep(0.25)
                    return
                elif parsed.path == "/api/v1/events":
                    limit = int(parse_qs(parsed.query).get("limit", ["30"])[0])
                    if not 1 <= limit <= 100:
                        raise ValueError("limit must be between 1 and 100")
                    with ProgressEventStore(progress_path) as store:
                        events = store.list_events(limit=limit)
                    self._send(200, {"api_version": 1, "events": events})
                elif re.fullmatch(r"/api/v1/initiatives/[0-9a-f]{32}/performance", parsed.path):
                    if initiatives_path is None or not initiatives_path.is_file():
                        self._send(503, {"error": "initiative store is not configured"})
                        return
                    initiative_id = parsed.path.split("/")[4]
                    from muse.initiative_engine import InitiativeStore
                    with InitiativeStore(initiatives_path) as initiatives:
                        try:
                            snapshots = initiatives.list_performance(initiative_id=initiative_id, limit=100)
                            summary = initiatives.aggregate_performance(initiative_id=initiative_id)
                            analysis = initiatives.analyze_performance(initiative_id=initiative_id)
                        except KeyError:
                            self._send(404, {"error": "initiative not found"})
                            return
                    self._send(200, {"api_version": 1, "snapshots": snapshots, "summary_by_currency": summary, "analysis": analysis})
                elif parsed.path == "/api/v1/video-attempts":
                    if initiatives_path is None or not initiatives_path.is_file():
                        self._send(200, {"api_version": 1, "metrics": {
                            "total": 0, "succeeded": 0, "failed": 0, "queued": 0,
                            "running": 0, "leased": 0, "pending": 0,
                            "terminal": 0, "success_rate": None,
                            "success_rate_numerator": 0, "success_rate_denominator": 0,
                            "scope": "persisted_video_attempts",
                        }, "attempts": [], "attempts_truncated": False})
                        return
                    from muse.initiative_engine import InitiativeStore
                    with InitiativeStore(initiatives_path) as attempts_store:
                        metrics = attempts_store.aggregate_video_attempt_metrics()
                        # Product library returns up to 100 versions; expose the ledger maximum so older products can still resolve exact attempts.
                        attempts = attempts_store.list_video_attempts(limit=200, prioritize_active=True)
                    metrics["success_rate_numerator"] = metrics["succeeded"]
                    metrics["success_rate_denominator"] = metrics["terminal"]
                    public_attempts = [{
                        "attempt_id": item["attempt_id"], "mode": item["mode"],
                        "status": item["status"], "created_at": item["created_at"],
                        "started_at": item["started_at"], "finished_at": item["finished_at"],
                        "initiative_id": item["initiative_id"], "evolution_cycle_id": item["evolution_cycle_id"] or None,
                        "product_id": item["product_id"], "version_id": item["version_id"],
                        "failure_code": item["failure_code"], "error_type": item["error_type"],
                        "worker_id": item.get("worker_id"), "lease_expires_at": item.get("lease_expires_at"),
                        "attempt_count": item.get("attempt_count", 0),
                        "cancel_requested": bool(item.get("cancel_requested", 0)),
                    } for item in attempts]
                    self._send(200, {
                        "api_version": 1, "metrics": metrics, "attempts": public_attempts,
                        "attempts_truncated": metrics["total"] > len(attempts),
                    })
                elif parsed.path == "/api/v1/daemon/status":
                    self._send(200, {"api_version": 1, **daemon.status()})
                elif parsed.path == "/api/v1/pipelines/recipes":
                    self._send(200, {"api_version": 1, "recipes": pipeline.recipes()})
                elif parsed.path == "/api/v1/pipelines/jobs":
                    limit = int(parse_qs(parsed.query).get("limit", ["30"])[0])
                    self._send(200, {"api_version": 1, "count": len(pipeline.list_jobs(limit=limit)),
                                     "jobs": pipeline.list_jobs(limit=limit)})
                elif re.fullmatch(r"/api/v1/pipelines/jobs/[0-9a-f]{32}", parsed.path):
                    job_id = parsed.path.rsplit("/", 1)[-1]
                    job = pipeline.get_job(job_id)
                    if job is None:
                        self._send(404, {"error": "pipeline job not found"})
                    else:
                        self._send(200, {"api_version": 1, "job": job})
                elif parsed.path == "/api/v1/video-engines":
                    inventory = discover_media_tools()
                    tools = {item.tool_id: item.executable for item in inventory.tools}
                    engines = inspect_video_engines(timeout_seconds=0.5)
                    self._send(200, {
                        "api_version": 1,
                        "ffmpeg_available": bool(tools.get("ffmpeg")),
                        "ffprobe_available": bool(tools.get("ffprobe")),
                        "ffmpeg_version": inventory.ffmpeg_version,
                        "hardware_encoders": list(inventory.hardware_encoders),
                        "comfyui": engines["comfyui"],
                        "velorn": engines["velorn"],
                        "commander_planner": _commander_planner_readiness(),
                    })
                elif parsed.path == "/api/v1/fusion/jobs":
                    from muse.skill_fusion import SkillFusionService
                    limit = int(parse_qs(parsed.query).get("limit", ["20"])[0])
                    service = SkillFusionService(workspace_root, capability_path)
                    self._send(200, {"api_version": 1, "jobs": service.list_recent(limit=limit)})
                elif re.fullmatch(r"/api/v1/fusion/jobs/[a-f0-9]{32}", parsed.path):
                    from muse.skill_fusion import SkillFusionService
                    fusion_id = parsed.path.rsplit("/", 1)[-1]
                    result = SkillFusionService(workspace_root, capability_path).get(fusion_id)
                    if result is None:
                        self._send(404, {"error": "fusion submission not found"})
                    else:
                        self._send(200, {"api_version": 1, "fusion": result})
                elif parsed.path == "/api/v1/capabilities":
                    self._send(200, {"api_version": 1, "capabilities": build_capabilities(capability_path)})
                elif parsed.path == "/api/v1/feedback":
                    if improvement_path is None:
                        self._send(503, {"error": "feedback store is not configured"})
                        return
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    feedback = build_feedback(improvement_path, limit=limit)
                    self._send(200, {"api_version": 1, "count": len(feedback), "feedback": feedback})
                elif parsed.path == "/api/v1/self-improvement":
                    if improvement_path is None:
                        self._send(503, {"error": "improvement store is not configured"})
                        return
                    self._send(200, {"api_version": 1, **build_self_improvement_status(improvement_path, progress_path)})
                elif parsed.path == "/api/v1/improvements":
                    if improvement_path is None:
                        self._send(503, {"error": "improvement store is not configured"})
                        return
                    proposals = build_improvements(improvement_path)
                    self._send(200, {"api_version": 1, "count": len(proposals), "proposals": proposals})
                elif parsed.path.startswith("/api/v1/improvements/"):
                    if improvement_path is None:
                        self._send(503, {"error": "improvement store is not configured"})
                        return
                    proposal_id = parsed.path.rsplit("/", 1)[-1]
                    detail = build_improvement_detail(improvement_path, proposal_id)
                    if detail is None:
                        self._send(404, {"error": "proposal not found"})
                    else:
                        self._send(200, {"api_version": 1, "proposal": detail})
                elif parsed.path == "/api/v1/prometheus/core":
                    self._send(200, {
                        "api_version": 1,
                        **build_prometheus_core(
                            task_db=task_path,
                            progress_db=progress_path,
                            capability_db=capability_path,
                            improvement_db=improvement_path,
                            knowledge_db=knowledge_path,
                            report_dir=reports_path,
                            products_dir=products_path,
                        ),
                    })
                elif parsed.path == "/api/v1/galaxy":
                    self._send(200, {
                        "api_version": 1,
                        **build_agent_galaxy(
                            task_path,
                            agent_db=agent_path,
                            capability_db=capability_path,
                        ),
                    })
                elif parsed.path == "/api/v1/metaphysics/celestial":
                    self._send(200, {"api_version": 1, **build_celestial_catalog()})
                elif re.fullmatch(r"/api/v1/knowledge/claims/[0-9a-f]{32}/dossier", parsed.path):
                    if knowledge_path is None or not knowledge_path.is_file():
                        self._send(503, {"error": "knowledge store is not configured"})
                        return
                    claim_id = parsed.path.split("/")[-2]
                    evidence_limit = int(parse_qs(parsed.query).get("evidence_limit", ["12"])[0])
                    dossier = build_claim_dossier(knowledge_path, claim_id, evidence_limit=evidence_limit)
                    if dossier is None:
                        self._send(404, {"error": "claim not found"})
                    else:
                        self._send(200, {"api_version": 1, "dossier": dossier})
                elif parsed.path == "/api/v1/knowledge/graph":
                    qs = parse_qs(parsed.query)
                    limit = int(qs.get("limit", ["160"])[0])
                    raw_type = qs.get("node_type", [None])[0]
                    node_type = raw_type if raw_type else None
                    raw_query = qs.get("q", [None])[0]
                    query_text = raw_query if raw_query else None
                    self._send(200, {
                        "api_version": 1,
                        **build_knowledge_graph(
                            knowledge_path,
                            limit=limit,
                            node_type=node_type,
                            query=query_text,
                        ),
                    })
                elif re.fullmatch(r"/api/v1/knowledge/nodes/[0-9a-f]{32}", parsed.path):
                    if knowledge_path is None or not knowledge_path.is_file():
                        self._send(503, {"error": "knowledge store is not configured"})
                        return
                    node_id = parsed.path.rsplit("/", 1)[-1]
                    detail = build_knowledge_node_enriched(knowledge_path, node_id)
                    if detail is None:
                        self._send(404, {"error": "knowledge node not found"})
                    else:
                        self._send(200, {"api_version": 1, **detail})
                elif parsed.path == "/api/v1/agents":
                    if agent_path is None:
                        agents = []
                        org_chart = {"nodes": [], "edges": [], "total": 0, "truncated": False, "unresolved_parent_count": 0}
                    else:
                        limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
                        if not 1 <= limit <= 200:
                            raise ValueError("limit must be between 1 and 200")
                        agents = build_agents(agent_path, limit=limit)
                        org_chart = build_agent_org_chart(agent_path, limit=500)
                    self._send(200, {
                        "api_version": 1, "registry_configured": agent_path is not None,
                        "count": len(agents), "agents": agents, "org_chart": org_chart,
                    })
                elif parsed.path == "/api/v1/inspirations":
                    if knowledge_path is None:
                        self._send(503, {"error": "inspiration store is not configured"})
                        return
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    inspirations = build_inspirations(knowledge_path, limit=limit)
                    self._send(200, {"api_version": 1, "count": len(inspirations), "inspirations": inspirations})
                elif parsed.path == "/api/v1/video-approval-requests":
                    try:
                        limit = int(parse_qs(parsed.query).get("limit", ["30"])[0])
                        if not 1 <= limit <= 100:
                            raise ValueError("limit must be between 1 and 100")
                        from muse.task_queue import TaskQueue
                        with TaskQueue(task_path) as queue:
                            tickets = []
                            for kind in ("business_opportunity_video_approval", "creator_initiative_video_approval"):
                                tickets.extend(queue.list_tasks(kind=kind, limit=limit))
                            ticket_by_id = {
                                item["id"]: item for item in tickets
                                if isinstance(item, dict) and isinstance(item.get("id"), str)
                            }
                            execution_by_approval = {}
                            for execution_ticket in queue.list_tasks(kind="video_pipeline", limit=200):
                                execution_payload = execution_ticket.get("payload") if isinstance(execution_ticket.get("payload"), dict) else {}
                                approval_id = execution_payload.get("approval_task_id")
                                if isinstance(approval_id, str) and approval_id not in execution_by_approval:
                                    execution_by_approval[approval_id] = {"execution_ticket_id": execution_ticket.get("id")}
                            business_path = workspace_root / "data" / "business" / "opportunities.sqlite3"
                            if business_path.is_file():
                                from muse.business_opportunities import BusinessOpportunityStore
                                with BusinessOpportunityStore(business_path) as business:
                                    rows = business.connection.execute(
                                        "SELECT details_json FROM business_opportunity_events "
                                        "WHERE event_type='video_attempt_queued' ORDER BY sequence DESC LIMIT 500"
                                    ).fetchall()
                                for row in rows:
                                    try:
                                        details = json.loads(row["details_json"])
                                    except (TypeError, json.JSONDecodeError):
                                        continue
                                    approval_id = details.get("approval_task_id") if isinstance(details, dict) else None
                                    if isinstance(approval_id, str) and approval_id not in execution_by_approval:
                                        execution_by_approval[approval_id] = details
                            approval_requests = []
                            for ticket in ticket_by_id.values():
                                payload = ticket.get("payload") if isinstance(ticket.get("payload"), dict) else {}
                                approval_kind = payload.get("kind")
                                if approval_kind not in {"business_opportunity_video_approval", "creator_initiative_video_approval"}:
                                    continue
                                approval = payload.get("_approval") if isinstance(payload.get("_approval"), dict) else {}
                                queued = execution_by_approval.get(ticket["id"], {})
                                execution_ticket_id = queued.get("execution_ticket_id")
                                execution_ticket = queue.get(execution_ticket_id) if isinstance(execution_ticket_id, str) else None
                                approval_requests.append({
                                    "id": ticket["id"],
                                    "title": str(ticket.get("title") or "")[:160],
                                    "kind": approval_kind,
                                    "status": ticket.get("status"),
                                    "created_at": ticket.get("created_at"),
                                    "updated_at": ticket.get("updated_at"),
                                    "opportunity_id": payload.get("opportunity_id"),
                                    "initiative_id": payload.get("initiative_id"),
                                    "attempt_id": payload.get("attempt_id"),
                                    "approval_scope": payload.get("approval_scope"),
                                    "approved_by": approval.get("approved_by"),
                                    "execution_ticket_id": execution_ticket_id,
                                    "execution_status": execution_ticket.get("status") if isinstance(execution_ticket, dict) else None,
                                    "can_approve": ticket.get("status") == "waiting_approval",
                                })
                            approval_requests.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
                            approval_requests = approval_requests[:limit]
                        self._send(200, {
                            "api_version": 1, "count": len(approval_requests),
                            "approval_requests": approval_requests,
                        })
                    except (ValueError, OSError, sqlite3.Error) as exc:
                        self._send(400, {"error": str(exc)[:300]})
                    except Exception:
                        self._send(503, {"error": "video approval request list unavailable"})
                elif re.fullmatch(r"/api/v1/video-jobs/(?:[0-9a-f]{32}|biz-[0-9a-f]{32})", parsed.path):
                    job_id = parsed.path.rsplit("/", 1)[-1]
                    with video_jobs_lock:
                        job = video_jobs.get(job_id)
                    if job is not None:
                        self._send(200, {"api_version": 1, "job": {**dict(job), "worker_available": True}})
                        return
                    if initiatives_path is None or not initiatives_path.is_file():
                        self._send(404, {"error": "video job not found"})
                        return
                    from muse.initiative_engine import InitiativeStore
                    with InitiativeStore(initiatives_path) as attempts_store:
                        attempt = attempts_store.get_video_attempt(job_id)
                    if attempt is None:
                        self._send(404, {"error": "video job not found"})
                        return
                    worker_available = False
                    execution_ticket_id = None
                    if attempt["status"] in {"queued", "running"}:
                        try:
                            from muse.task_queue import TaskQueue
                            with TaskQueue(task_path) as queue:
                                for execution in queue.list_tasks(kind="video_pipeline", limit=200):
                                    execution_payload = execution.get("payload") if isinstance(execution.get("payload"), dict) else {}
                                    if execution_payload.get("attempt_id") == job_id:
                                        execution_ticket_id = execution.get("id")
                                        worker_available = execution.get("status") in {"queued", "running"}
                                        break
                        except Exception as _muse_suppressed:
                            record_suppressed_error("status_api.py:2215", _muse_suppressed)
                            worker_available = False
                    recovered = {
                        "id": job_id,
                        "status": attempt["status"],
                        "worker_available": worker_available,
                        "worker_mode": "commander_background" if execution_ticket_id else "none",
                        "execution_ticket_id": execution_ticket_id,
                    }
                    if attempt["status"] == "failed":
                        recovered["error"] = (
                            "视频任务已失败 · " + str(attempt.get("failure_code") or "video.product_job_failed")
                            + " · " + str(attempt.get("error_type") or "UnknownError")
                        )
                    elif attempt["status"] == "succeeded":
                        recovered["product"] = {
                            "initiative_id": attempt.get("product_id"),
                            "version_id": attempt.get("version_id"),
                            "kind": "video_creator",
                        }
                    self._send(200, {"api_version": 1, "job": recovered})
                elif re.fullmatch(r"/api/v1/video-recipe-traces/[A-Za-z0-9_-]{1,64}", parsed.path):
                    if initiatives_path is None or not initiatives_path.is_file():
                        self._send(503, {"error": "initiative store is not configured"})
                        return
                    attempt_id = parsed.path.rsplit("/", 1)[-1]
                    from muse.video_recipe_trace import build_video_recipe_trace
                    trace = build_video_recipe_trace(
                        workspace_root, attempt_id,
                        initiative_db=initiatives_path, task_db=task_path,
                    )
                    if trace is None:
                        self._send(404, {"error": "video recipe trace not found"})
                    else:
                        self._send(200, {"api_version": 1, "trace": trace})
                elif re.fullmatch(r"/api/v1/initiatives/[0-9a-f]{32}/timeline", parsed.path):
                    if initiatives_path is None or not initiatives_path.is_file():
                        self._send(503, {"error": "initiative store is not configured"})
                        return
                    initiative_id = parsed.path.split("/")[-2]
                    limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
                    timeline = build_initiative_timeline(
                        initiatives_path, initiative_id, limit=limit,
                    )
                    if timeline is None:
                        self._send(404, {"error": "initiative not found"})
                    else:
                        self._send(200, {"api_version": 1, **timeline})
                elif parsed.path == "/api/v1/products":
                    if products_path is None:
                        self._send(503, {"error": "product store is not configured"})
                        return
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    products = build_products(products_path, limit=limit)
                    self._send(200, {"api_version": 1, "count": len(products), "products": products})
                elif parsed.path.startswith("/api/v1/products/"):
                    if products_path is None:
                        self._send(503, {"error": "product store is not configured"})
                        return
                    match = re.fullmatch(r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/(download|preview|video|subtitle-review|contact-sheet|visual-review|revision-brief|human-review)", parsed.path)
                    if not match:
                        self._send(400, {"error": "invalid product path"})
                        return
                    initiative_id, version, action = match.groups()
                    try:
                        product_dir, manifest, files = _verified_product_files(products_path, initiative_id, version)
                    except FileNotFoundError:
                        self._send(404, {"error": "product not found"})
                        return
                    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, json.JSONDecodeError):
                        self._send(409, {"error": "product integrity check failed"})
                        return
                    is_video = manifest.get("product_kind") == "video_creator"
                    is_video_asset = manifest.get("product_kind") in {"video_creator", "video_talking_head"}
                    if action == "human-review":
                        if not is_video:
                            self._send(404, {"error": "video product not found"})
                            return
                        pkg_path = product_dir / "review_package" / "review-package.json"
                        if pkg_path.is_symlink() or not pkg_path.is_file():
                            self._send(404, {"error": "human review package not found"})
                            return
                        try:
                            pkg_doc = json.loads(pkg_path.read_text(encoding="utf-8"))
                        except (OSError, json.JSONDecodeError):
                            self._send(409, {"error": "human review package is unreadable"})
                            return
                        hr = manifest.get("human_review") if isinstance(manifest.get("human_review"), dict) else {}
                        qg = manifest.get("quality_gate") if isinstance(manifest.get("quality_gate"), dict) else {}
                        safe_artifacts = {}
                        raw_artifacts = pkg_doc.get("artifacts") if isinstance(pkg_doc.get("artifacts"), dict) else {}
                        for k in ("video", "subtitles", "voiceover", "checklist"):
                            entry = raw_artifacts.get(k)
                            if isinstance(entry, dict):
                                safe_artifacts[k] = {
                                    field: entry[field]
                                    for field in ("relative_path", "bytes", "sha256")
                                    if field in entry
                                }
                        raw_checklist = pkg_doc.get("checklist") if isinstance(pkg_doc.get("checklist"), list) else []
                        safe_checklist = [
                            {"id": str(c.get("id", ""))[:80], "label": str(c.get("label", ""))[:200], "status": str(c.get("status", "pending"))[:32]}
                            for c in raw_checklist[:20] if isinstance(c, dict)
                        ]
                        from muse.one_click_video import build_human_review_cli_command, verify_human_review_binding
                        binding = verify_human_review_binding(products_path, initiative_id, version, allow_test_fixture=False)
                        hr_approved = bool(binding.get("valid"))
                        hr_hmac_tag = hr.get("hmac_tag")
                        hmac_present = (
                            hr.get("hmac_algorithm") == "hmac-sha256-scrypt"
                            and isinstance(hr_hmac_tag, str)
                            and len(hr_hmac_tag) == 64
                        )
                        self._send(200, {
                            "api_version": 1,
                            "initiative_id": initiative_id,
                            "version_id": version,
                            "artifacts": safe_artifacts,
                            "checklist": safe_checklist,
                            "human_review": {
                                "status": hr.get("status", "pending"),
                                "approved": hr_approved,
                                "real_human_approved": hr_approved,
                                "test_fixture": hr.get("test_fixture") is True,
                                "passphrase_verified": hr.get("passphrase_verified") is True,
                                "hmac_present": hmac_present,
                                "passphrase_fingerprint_valid": binding.get("reason") not in {
                                    "passphrase_fingerprint_missing",
                                    "passphrase_store_missing",
                                    "passphrase_fingerprint_mismatch",
                                    "expected_passphrase_fingerprint_mismatch",
                                },
                                "hash_binding_valid": binding.get("reason") != "artifact_hash_mismatch",
                                "binding_reason": binding.get("reason"),
                                "publish_requires_passphrase_reverify": True,
                                "http_approve_enabled": bool(enable_http_human_review_approve),
                                "cli_approve_command": build_human_review_cli_command(initiative_id, version, action="approve-review"),
                                "cli_verify_command": build_human_review_cli_command(initiative_id, version, action="verify-publish-auth"),
                                "decision": hr.get("decision"),
                                "reviewer": hr.get("reviewer"),
                                "reviewed_at": hr.get("reviewed_at"),
                                "notes": hr.get("notes", ""),
                            },
                            "ready_to_publish": qg.get("ready_to_publish") is True and hr_approved,
                        })
                        return
                    if action == "revision-brief":
                        if not is_video:
                            self._send(404, {"error": "video product not found"})
                            return
                        try:
                            from muse.video_human_review import VisualReviewLedger, verify_visual_review_evidence, build_visual_revision_brief
                            evidence = verify_visual_review_evidence(product_dir, initiative_id, version, files["video.mp4"][0])
                            with VisualReviewLedger("data/reviews/visual-content-reviews.sqlite3", workspace_root=workspace_root) as ledger:
                                records = ledger.list_reviews(initiative_id, version)
                            latest = records[-1] if records else None
                            status = None
                            if latest is not None:
                                from muse.video_publish_package import _review_record_status
                                status = _review_record_status(
                                    latest, category="visual_content", initiative_id=initiative_id,
                                    version_id=version, video_sha256=evidence["video_sha256"],
                                    required_artifacts=evidence["artifact_sha256"],
                                    release_manifest_sha256=evidence["release_manifest_sha256"],
                                )
                                if status == "evidence_mismatch_or_incomplete":
                                    self._send(409, {"error": "revision brief source evidence is no longer valid"})
                                    return
                            brief = build_visual_revision_brief(latest) if latest else None
                            if brief is not None:
                                brief["evidence_status"] = status
                            self._send(200, {"api_version": 1, "active": brief is not None, "brief": brief,
                                             "can_auto_modify_source": False, "new_version_created": False})
                        except FileNotFoundError:
                            self._send(404, {"error": "verified contact sheet is required"})
                        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                            self._send(409, {"error": "revision brief evidence or review history is invalid"})
                        return
                    if action == "visual-review":
                        if not is_video:
                            self._send(404, {"error": "video product not found"})
                            return
                        from muse.video_human_review import VisualReviewLedger, verify_visual_review_evidence
                        try:
                            evidence = verify_visual_review_evidence(
                                product_dir, initiative_id, version, files["video.mp4"][0],
                            )
                            ledger_path = "data/reviews/visual-content-reviews.sqlite3"
                            with VisualReviewLedger(ledger_path, workspace_root=workspace_root) as ledger:
                                records = ledger.list_reviews(initiative_id, version)
                            from muse.video_publish_package import _review_record_status
                            for record in records:
                                record["evidence_status"] = _review_record_status(
                                    record, category="visual_content", initiative_id=initiative_id,
                                    version_id=version, video_sha256=evidence["video_sha256"],
                                    required_artifacts=evidence["artifact_sha256"],
                                    release_manifest_sha256=evidence["release_manifest_sha256"],
                                )
                            self._send(200, {
                                "api_version": 1, "identity_assurance": "self_asserted_local_session",
                                "evidence": {
                                    "video_sha256": evidence["video_sha256"],
                                    "artifact_sha256": evidence["artifact_sha256"],
                                    "release_manifest_sha256": evidence["release_manifest_sha256"],
                                    "visual_quality_report_sha256": evidence.get("visual_quality_report_sha256"),
                                },
                                "visual_quality": evidence.get("visual_quality"),
                                "count": len(records), "reviews": records,
                            })
                        except FileNotFoundError:
                            self._send(404, {"error": "verified contact sheet is required before visual review"})
                        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                            self._send(409, {"error": "visual review evidence is unavailable or mismatched"})
                        return
                    if action == "contact-sheet":
                        if not is_video:
                            self._send(404, {"error": "video contact sheet not found"})
                            return
                        try:
                            from muse.video_human_review import verify_visual_review_evidence
                            evidence = verify_visual_review_evidence(
                                product_dir, initiative_id, version, files["video.mp4"][0],
                            )
                            sheet_path = Path(evidence["contact_sheet_path"])
                            if sheet_path.is_symlink() or not sheet_path.is_file():
                                raise FileNotFoundError("verified contact sheet not found")
                            sheet_bytes = sheet_path.read_bytes()
                            if len(sheet_bytes) > 10 * 1024 * 1024:
                                self._send(413, {"error": "contact sheet evidence exceeds the read limit"})
                                return
                        except FileNotFoundError:
                            self._send(404, {"error": "verified contact sheet not found"})
                            return
                        except (OSError, ValueError, KeyError, TypeError):
                            self._send(409, {"error": "contact sheet evidence is missing or mismatched"})
                            return
                        self.send_response(200)
                        self.send_header("Content-Type", "image/png")
                        self.send_header("Content-Length", str(len(sheet_bytes)))
                        self.send_header("Content-Disposition", 'inline; filename="contact-sheet.png"')
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.end_headers()
                        self.wfile.write(sheet_bytes)
                        return
                    if action == "subtitle-review":
                        if not is_video:
                            self._send(404, {"error": "video product not found"})
                            return
                        try:
                            review = _find_product_subtitle_review(products_workspace, manifest)
                        except FileNotFoundError:
                            self._send(404, {"error": "matching subtitle review not found"})
                            return
                        except ValueError as exc:
                            self._send(409, {"error": str(exc)})
                            return
                        self._send(200, {"api_version": 1, "review": review})
                        return
                    if is_video_asset:
                        if action == "preview":
                            name, content_type, disposition = "video.mp4", "video/mp4", "inline"
                        elif action == "video":
                            name, content_type, disposition = "video.mp4", "video/mp4", "attachment"
                        else:
                            name, content_type, disposition = "product.zip", "application/zip", "attachment"
                        file_path = files[name][0]
                        size = file_path.stat().st_size
                        if size > 2 * 1024 * 1024 * 1024:
                            self._send(413, {"error": "video product exceeds 2 GiB"})
                            return
                        body = None
                    else:
                        if action == "video":
                            self._send(404, {"error": "video file not found"})
                            return
                        name = "product.zip" if action == "download" else "index.html"
                        body = files[name][1]
                        file_path = files[name][0]
                        size = len(body)
                        content_type = "application/zip" if action == "download" else "text/html; charset=utf-8"
                        disposition = "attachment" if action == "download" else "inline"
                        if size > 20 * 1024 * 1024:
                            self._send(413, {"error": "product exceeds 20 MiB"})
                            return
                    # B391-P2-11: single-range requests for vault media (seeking in <video>).
                    byte_range = None
                    if body is None and name == "video.mp4":
                        byte_range = parse_byte_range(self.headers.get("Range"), size)
                        if byte_range == "unsatisfiable":
                            self.send_response(416)
                            self.send_header("Content-Range", f"bytes */{size}")
                            self.send_header("Content-Length", "0")
                            self.send_header("Accept-Ranges", "bytes")
                            self.send_header("Cache-Control", "no-store")
                            self.end_headers()
                            return
                    start, end = (byte_range if isinstance(byte_range, tuple) else (0, size - 1))
                    self.send_response(206 if isinstance(byte_range, tuple) else 200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(max(0, end - start + 1)))
                    if body is None and name == "video.mp4":
                        self.send_header("Accept-Ranges", "bytes")
                    if isinstance(byte_range, tuple):
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    filename = (f"muse-video-{initiative_id[:8]}.mp4" if is_video_asset and name == "video.mp4"
                                else f"muse-product-{initiative_id[:8]}.zip" if name == "product.zip" else "index.html")
                    self.send_header("Content-Disposition", disposition + '; filename="' + filename + '"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    if body is not None:
                        self.wfile.write(body)
                    elif size > 0:
                        with file_path.open("rb") as stream:
                            stream.seek(start)
                            remaining = end - start + 1
                            while remaining > 0:
                                chunk = stream.read(min(1024 * 1024, remaining))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                remaining -= len(chunk)
                elif parsed.path == "/api/v1/artifacts":
                    if reports_path is None:
                        self._send(503, {"error": "artifact store is not configured"})
                        return
                    limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
                    artifacts = build_artifacts(reports_path, limit=limit)
                    self._send(200, {"api_version": 1, "count": len(artifacts), "artifacts": artifacts})
                elif parsed.path.startswith("/api/v1/artifacts/"):
                    if reports_path is None:
                        self._send(503, {"error": "artifact store is not configured"})
                        return
                    name = parsed.path.rsplit("/", 1)[-1]
                    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}\.md", name):
                        self._send(400, {"error": "invalid artifact name"})
                        return
                    root = reports_path.resolve()
                    target = (root / name).resolve()
                    if target.parent != root or not target.is_file() or target.is_symlink():
                        self._send(404, {"error": "artifact not found"})
                        return
                    if target.stat().st_size > 10 * 1024 * 1024:
                        self._send(413, {"error": "artifact exceeds 10 MiB"})
                        return
                    body = target.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Content-Disposition", 'attachment; filename="' + name + '"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._send(404, {"error": "not found"})
            except (ValueError, OSError) as exc:
                self._send(400, {"error": str(exc)})
            except Exception:
                self._send(503, {"error": "status source unavailable"})
        def do_OPTIONS(self) -> None:
            if not self.client_address or self.client_address[0] not in {"127.0.0.1", "::1"}:
                self._send(403, {"error": "loopback clients only"})
                return
            origin = self.headers.get("Origin")
            if not origin or not _allowed_origin(origin):
                self._send(403, {"error": "origin not allowed"})
                return
            requested_method = self.headers.get("Access-Control-Request-Method", "").upper()
            requested_headers = {
                value.strip().lower()
                for value in self.headers.get("Access-Control-Request-Headers", "").split(",")
                if value.strip()
            }
            if requested_method not in {"GET", "POST"} or not requested_headers.issubset({"authorization", "accept", "content-type", "x-muse-human-review"}):
                self._send(403, {"error": "preflight request not allowed"})
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Accept, Content-Type, X-Muse-Human-Review")
            self.send_header("Access-Control-Max-Age", "300")
            self.send_header("Vary", "Origin")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:
            if not self.client_address or self.client_address[0] not in {"127.0.0.1", "::1"}:
                self._send(403, {"error": "loopback clients only"})
                return
            if not self._loopback_host_ok():
                self._send(421, {"error": "host not allowed"})
                return
            if not _allowed_origin(self.headers.get("Origin")):
                self._send(403, {"error": "origin not allowed"})
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/v1/gemini/tasks":
                if not self._gemini_host_ok() or not self._gemini_task_authorized():
                    self._send(403, {"error": "task scope required"})
                    return
                if self.headers.get("Origin") and not self._gemini_origin_ok():
                    self._send(403, {"error": "origin not allowed"})
                    return
                body = self._gemini_json_body()
                if body is None:
                    return
                try:
                    # Enqueues a waiting_approval Commander ticket (HTTP 202); never executes unapproved work.
                    self._send(202, self._gemini_service().enqueue(body))
                except PermissionError:
                    self._send(403, {"error": "Gemini task rejected by security policy"})
                except (ValueError, KeyError) as exc:
                    self._send(400, {"error": str(exc)[:200]})
                except Exception:
                    self._send(503, {"error": "Gemini task submission unavailable"})
                return
            if parsed.path.startswith("/api/v1/approvals/") and self._gemini_task_authorized():
                self._send(403, {"error": "task scope cannot access the approval domain"})
                return
            if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + bearer):
                self._send(401, {"error": "unauthorized"})
                return
            parsed = urlsplit(self.path)
            if re.fullmatch(r"/api/v1/approvals/[0-9a-f]{32}/decision", parsed.path):
                if not self._gemini_host_ok():
                    self._send(421, {"error": "host not allowed"})
                    return
                if not self._gemini_origin_ok():
                    self._send(403, {"error": "approval Origin is required and must exactly match the local Sidecar host"})
                    return
                supplied_csrf = self.headers.get("X-Muse-CSRF", "")
                if not supplied_csrf or not hmac.compare_digest(supplied_csrf, gemini_csrf_token):
                    self._send(403, {"error": "CSRF validation failed"})
                    return
                body = self._gemini_json_body()
                if body is None:
                    return
                try:
                    result = self._gemini_service().decide(
                        parsed.path.split("/")[-2], body, approver="human:local-dashboard",
                    )
                    self._send(200, {"api_version": 1, **result})
                except PermissionError:
                    self._send(403, {"error": "approval rejected by security policy"})
                except (ValueError, KeyError) as exc:
                    self._send(409, {"error": str(exc)[:200]})
                except Exception:
                    self._send(503, {"error": "Gemini approval operation unavailable"})
                return
            if parsed.path.startswith("/api/v1/omega/"):
                from muse.omega_api import handle_omega, max_body_bytes
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                if not 1 <= length <= max_body_bytes(parsed.path):
                    self._send(413 if length > 0 else 400, {"error": "request body size not allowed"})
                    return
                raw = self.rfile.read(length)
                if len(raw) != length:
                    self._send(400, {"error": "incomplete request body"})
                    return
                omega_status, omega_body = handle_omega("POST", parsed.path, parsed.query, raw, workspace_root)
                self._send(omega_status, omega_body)
                return
            if parsed.path.startswith("/api/v1/commander/"):
                from muse.commander_api import MAX_BODY as commander_max_body, handle_commander
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                if not 1 <= length <= commander_max_body:
                    self._send(413 if length > 0 else 400, {"error": "request body size not allowed"})
                    return
                raw = self.rfile.read(length)
                if len(raw) != length:
                    self._send(400, {"error": "incomplete request body"})
                    return
                commander_status, commander_body = handle_commander("POST", parsed.path, raw, workspace_root)
                self._send(commander_status, commander_body)
                return
            if parsed.path.startswith("/api/v1/control/"):
                # C7: every CONTROL_POST_ROUTES entry is individually audited by L4.12 (confirmation / waiting_approval / submit_and_wait).
                from muse.control_center_api import handle_control, max_body_bytes as control_max_body
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                if not 1 <= length <= control_max_body(parsed.path):
                    self._send(413 if length > 0 else 400, {"error": "request body size not allowed"})
                    return
                raw = self.rfile.read(length)
                if len(raw) != length:
                    self._send(400, {"error": "incomplete request body"})
                    return
                control_status, control_body = handle_control("POST", parsed.path, parsed.query, raw, control_context)
                self._send(control_status, control_body)
                return
            decide_match = re.fullmatch(r"/api/v1/signed-reviews/([0-9a-f]{32})/decide", parsed.path)
            if decide_match or parsed.path == "/api/v1/reviewer-key/initialize":
                from muse.review_desk import ReviewDeskError, decide
                from muse.reviewer_attestation import ReviewAttestationError
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 8 * 1024:
                        raise ValueError("request body must contain 1-8192 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("request body must be a JSON object")
                    if decide_match:
                        if set(payload) - {"verdict", "passphrase", "note", "confirmation"} \
                                or payload.get("confirmation") != "SIGN-REVIEW":
                            raise ValueError("explicit SIGN-REVIEW confirmation required")
                        from muse.commander_gate import commander_root as _cmd_root_sr
                        from muse.review_desk import detail as _sr_detail
                        target_id = decide_match.group(1)
                        target_db = Path(task_path)
                        if _sr_detail(target_db, target_id) is None:
                            cmd_sr_db = (_cmd_root_sr(workspace_root) / "tasks.sqlite3").resolve()
                            if cmd_sr_db.is_file() and cmd_sr_db != target_db.resolve() and _sr_detail(cmd_sr_db, target_id) is not None:
                                target_db = cmd_sr_db
                        result = decide(target_db, target_id, verdict=payload.get("verdict"),
                                        passphrase=payload.get("passphrase"), vault=_review_vault(),
                                        receipts_db=review_receipts_path, note=payload.get("note") or "")
                        self._send(200, {"api_version": 1, "result": result})
                    else:
                        if set(payload) != {"passphrase", "confirm_passphrase", "confirmation"} \
                                or payload.get("confirmation") != "INIT-REVIEWER-KEY":
                            raise ValueError("explicit INIT-REVIEWER-KEY confirmation required")
                        key = _review_vault().initialize(payload["passphrase"],
                                                         confirm_passphrase=payload["confirm_passphrase"])
                        self._send(201, {"api_version": 1, "key": key})
                except (ReviewDeskError, ReviewAttestationError, PermissionError) as exc:
                    self._send(409, {"error": str(exc)[:300]})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)[:300]})
                except Exception:
                    self._send(503, {"error": "signed review operation unavailable"})
                return
            if parsed.path == "/api/v1/plugins/discover" or parsed.path.startswith("/api/v1/plugins/"):
                from muse.plugin_platform import PluginError, PluginRegistry, commander_task_queue_adapter
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 64 * 1024:
                        raise ValueError("plugin request body must contain 1-65536 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("plugin request body must be a JSON object")
                    with PluginRegistry(plugin_path) as plugins:
                        if parsed.path == "/api/v1/plugins/discover":
                            result = plugins.discover(payload)
                            self._send(201, {"api_version": 1, "plugin": result})
                        else:
                            approve_match = re.fullmatch(r"/api/v1/plugins/([a-z0-9.-]{1,96})/approve", parsed.path)
                            enable_match = re.fullmatch(r"/api/v1/plugins/([a-z0-9.-]{1,96})/enable", parsed.path)
                            disable_match = re.fullmatch(r"/api/v1/plugins/([a-z0-9.-]{1,96})/disable", parsed.path)
                            request_match = re.fullmatch(
                                r"/api/v1/plugins/([a-z0-9.-]{1,96})/capabilities/([a-z0-9._-]{1,96})/request",
                                parsed.path,
                            )
                            if approve_match:
                                if payload != {"confirmation": "APPROVE-PLUGIN"}:
                                    raise ValueError("explicit APPROVE-PLUGIN confirmation required")
                                result = plugins.approve(approve_match.group(1), approved_by="local-host")
                                self._send(200, {"api_version": 1, "plugin": result})
                            elif enable_match:
                                if payload != {"confirmation": "ENABLE-PLUGIN"}:
                                    raise ValueError("explicit ENABLE-PLUGIN confirmation required")
                                result = plugins.enable(enable_match.group(1), enabled_by="local-host")
                                self._send(200, {"api_version": 1, "plugin": result})
                            elif disable_match:
                                if payload != {"confirmation": "DISABLE-PLUGIN"}:
                                    raise ValueError("explicit DISABLE-PLUGIN confirmation required")
                                result = plugins.disable(disable_match.group(1), disabled_by="local-host")
                                self._send(200, {"api_version": 1, "plugin": result})
                            elif request_match:
                                if set(payload) != {"payload"} or not isinstance(payload["payload"], dict):
                                    raise ValueError("capability request requires one JSON object field: payload")
                                result = plugins.commander_request(
                                    request_match.group(1), request_match.group(2), payload["payload"],
                                    enqueue=commander_task_queue_adapter(task_path), requested_by="local-host",
                                )
                                self._send(202, {"api_version": 1, **result})
                            else:
                                self._send(404, {"error": "plugin operation not found"})
                except PluginError as exc:
                    self._send(409, {"error": str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except Exception:
                    self._send(503, {"error": "plugin management operation unavailable"})
                return
            if parsed.path.startswith("/api/v1/companion/"):
                from muse.companion_security import CompanionDeviceStore, CompanionSecurityError
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 8192:
                        raise ValueError("request body must contain 1-8192 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("request body must be a JSON object")
                    with CompanionDeviceStore(companion_db_path) as companion:
                        if parsed.path == "/api/v1/companion/pairing/start":
                            if set(payload) - {"expires_in_seconds"}:
                                raise ValueError("unsupported pairing start fields")
                            challenge = companion.create_pairing_challenge(
                                expires_in_seconds=payload.get("expires_in_seconds", 180),
                            )
                            self._send(201, {"api_version": 1, "challenge": challenge})
                        else:
                            approve_match = re.fullmatch(r"/api/v1/companion/pairings/([a-f0-9]{32})/approve", parsed.path)
                            deny_match = re.fullmatch(r"/api/v1/companion/pairings/([a-f0-9]{32})/deny", parsed.path)
                            revoke_match = re.fullmatch(r"/api/v1/companion/devices/([a-f0-9]{32})/revoke", parsed.path)
                            if payload:
                                raise ValueError("this operation does not accept request fields")
                            if approve_match:
                                result = companion.approve_pairing(approve_match.group(1), approved_by="local-host")
                                self._send(200, {"api_version": 1, "pairing": result})
                            elif deny_match:
                                changed = companion.deny_pairing(deny_match.group(1), denied_by="local-host")
                                self._send(200 if changed else 404, {"api_version": 1, "denied": changed})
                            elif revoke_match:
                                changed = companion.revoke_device(revoke_match.group(1), revoked_by="local-host")
                                self._send(200 if changed else 404, {"api_version": 1, "revoked": changed})
                            else:
                                self._send(404, {"error": "companion operation not found"})
                except CompanionSecurityError as exc:
                    self._send(409, {"error": str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except Exception:
                    self._send(503, {"error": "companion management operation unavailable"})
                return
            if parsed.path == "/api/v1/fusion/submit" or re.fullmatch(r"/api/v1/fusion/jobs/[a-f0-9]{32}/(?:approve|rollback)", parsed.path):
                from muse.skill_fusion import FusionError, SkillFusionService
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 12 * 1024 * 1024:
                        raise ValueError("request body must contain 1-12582912 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("request body must be a JSON object")
                    service = SkillFusionService(workspace_root, capability_path)
                    if parsed.path == "/api/v1/fusion/submit":
                        if set(payload) - {"source_url", "archive_base64", "file_name"}:
                            raise ValueError("unsupported fusion submission fields")
                        result = service.submit(
                            source_url=payload.get("source_url"),
                            archive_base64=payload.get("archive_base64"),
                            file_name=payload.get("file_name"),
                        )
                        self._send(201, result)
                    else:
                        operation = parsed.path.rsplit("/", 1)[-1]
                        expected_confirmation = "FUSE-CAPABILITIES" if operation == "approve" else "ROLLBACK-FUSION"
                        if set(payload) != {"confirmation"} or payload.get("confirmation") != expected_confirmation:
                            raise ValueError("explicit fusion operation confirmation is required")
                        fusion_id = parsed.path.split("/")[-2]
                        if operation == "approve":
                            result = service.approve(fusion_id, approved_by="local-user")
                        else:
                            result = service.rollback(fusion_id, rolled_back_by="local-user")
                        self._send(200, result)
                except FusionError as exc:
                    self._send(409, {"error": str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "fusion storage is unavailable"})
                except Exception:
                    self._send(503, {"error": "fusion operation unavailable"})
                return
            # ── Creative Studio: local style-driven video studio ──
            if parsed.path in {
                "/api/v1/studio/search-media", "/api/v1/studio/generate-script",
                "/api/v1/studio/render", "/api/v1/studio/philosophy-inject",
            }:
                from muse.creative_studio_api import (
                    CreativeStudioStore, generate_script, philosophy_inject,
                    search_media, submit_render, validate_render_request,
                )
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 65536:
                        raise ValueError("request body must contain 1-65536 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    request = validate_render_request(payload)
                    if parsed.path == "/api/v1/studio/generate-script":
                        self._send(200, generate_script(request))
                    elif parsed.path == "/api/v1/studio/search-media":
                        self._send(200, search_media(request))
                    elif parsed.path == "/api/v1/studio/philosophy-inject":
                        self._send(200, philosophy_inject(
                            request, philosophy_db=studio_db.parent.parent / "philosophy" / "muse.sqlite3",
                        ))
                    else:
                        if len(request["topic"]) > 160:
                            raise ValueError("topic must contain 1-160 characters for the video factory")
                        if request["narration_style"] == "none":
                            raise ValueError("一键成片需要粤语旁白；请选择御姐、可爱或新闻粤语风格")
                        def execute_studio_video_factory(_job_id: str, render_request: dict[str, Any]) -> dict[str, Any]:
                            from muse.video_factory_intake import create_video_task
                            created = create_video_task(
                                workspace_root,
                                commander_planner=_build_video_commander_planner(memory_path),
                                topic=render_request["topic"],
                                research_text=render_request["research_text"],
                                inspiration=render_request["inspiration"],
                                visual_style=render_request["style"],
                                narration_style=render_request["narration_style"],
                                aspect_ratio=render_request["aspect_ratio"],
                                duration_seconds=render_request["duration_seconds"],
                                background_music_path=render_request.get("background_music_path"),
                                background_music_metadata=render_request.get("background_music_metadata"),
                            )
                            return {
                                "status": "waiting_approval",
                                "progress": 5,
                                "stage": "commander_approval",
                                "approval_task_id": created["approval_task_id"],
                                "attempt_id": created["attempt_id"],
                                "initiative_id": created["initiative_id"],
                                "dispatch_authority": created["dispatch_authority"],
                                "gpu_execution": "not_started",
                                "auto_publish": False,
                                "duration_seconds": created["duration_seconds"],
                                "scene_count": created["scene_count"],
                                "narration_segment_count": created["narration_segment_count"],
                                "artifact_paths": created["artifact_paths"],
                                "video_brief_sha256": created["video_brief_sha256"],
                            }
                        with CreativeStudioStore(studio_db) as studio:
                            self._send(201, submit_render(request, store=studio, execute=execute_studio_video_factory))
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except Exception:
                    self._send(503, {"error": "creative studio operation unavailable"})
                return
            visual_review_match = re.fullmatch(
                r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/visual-review",
                parsed.path,
            )
            if visual_review_match:
                if products_path is None:
                    self._send(503, {"error": "product store is not configured"})
                    return
                from muse.video_human_review import (
                    VisualReviewEvidenceError, VisualReviewLedger,
                    validate_visual_review_payload, verify_visual_review_evidence,
                )
                try:
                    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                        self._send(415, {"error": "application/json required"})
                        return
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 64 * 1024:
                        raise ValueError("request body must contain 1-65536 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    # C6: explicit human visual review requires payload["confirmation"] == "RECORD-VISUAL-REVIEW"
                    payload = validate_visual_review_payload(json.loads(raw.decode("utf-8")))
                    initiative_id, version = visual_review_match.groups()
                    product_dir, manifest, files = _verified_product_files(products_path, initiative_id, version)
                    if manifest.get("product_kind") != "video_creator":
                        self._send(404, {"error": "video product not found"})
                        return
                    evidence = verify_visual_review_evidence(
                        product_dir, initiative_id, version, files["video.mp4"][0],
                    )
                    ledger_path = "data/reviews/visual-content-reviews.sqlite3"
                    with VisualReviewLedger(ledger_path, workspace_root=workspace_root) as ledger:
                        record = ledger.append(initiative_id, version, payload, evidence)
                    from muse.video_publish_package import _review_record_status
                    record["evidence_status"] = _review_record_status(
                        record, category="visual_content", initiative_id=initiative_id,
                        version_id=version, video_sha256=evidence["video_sha256"],
                        required_artifacts=evidence["artifact_sha256"],
                        release_manifest_sha256=evidence["release_manifest_sha256"],
                    )
                    self._send(201, {
                        "api_version": 1, "identity_assurance": "self_asserted_local_session",
                        "record": record, "append_only": True, "digital_signature": False,
                    })
                except VisualReviewEvidenceError as exc:
                    self._send(409, {"error": str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except FileNotFoundError:
                    self._send(404, {"error": "verified contact sheet is required before visual review"})
                except (KeyError, TypeError):
                    self._send(409, {"error": "visual review product evidence is incomplete"})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "visual review ledger unavailable"})
                return
            human_review_approval_match = re.fullmatch(
                r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/human-review/approve",
                parsed.path,
            )
            if human_review_approval_match:
                initiative_id, version = human_review_approval_match.groups()
                if not enable_http_human_review_approve:
                    from muse.one_click_video import build_human_review_cli_command
                    self._send(403, {
                        "error": "HTTP human-review approve endpoint is disabled by default; use the interactive CLI",
                        "cli_command": build_human_review_cli_command(initiative_id, version, action="approve-review"),
                    })
                    return
                if products_path is None:
                    self._send(503, {"error": "product store is not configured"})
                    return
                try:
                    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                        self._send(415, {"error": "application/json required"})
                        return
                    if not (self.headers.get("X-Muse-Human-Review") or "").strip():
                        self._send(403, {"error": "missing required custom header X-Muse-Human-Review"})
                        return
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 64 * 1024:
                        raise ValueError("request body must contain 1-65536 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("request body must be a JSON object")
                    allowed_keys = {
                        "reviewer",
                        "decision",
                        "notes",
                        "confirmation",
                        "passphrase",
                        "expected_passphrase_fingerprint",
                        "test_fixture",
                        "checklist_checked",
                    }
                    if not set(payload).issubset(allowed_keys) or "reviewer" not in payload or "decision" not in payload:
                        raise ValueError(
                            "body requires reviewer and decision (optional notes, confirmation, passphrase, expected_passphrase_fingerprint, test_fixture, checklist_checked)"
                        )
                    test_fixture_flag = payload.get("test_fixture", False)
                    if not isinstance(test_fixture_flag, bool):
                        raise ValueError("test_fixture must be a boolean")
                    from muse.one_click_video import submit_human_review
                    outcome = submit_human_review(
                        products_path,
                        initiative_id,
                        version,
                        reviewer=str(payload["reviewer"]),
                        decision=str(payload["decision"]),
                        notes=str(payload.get("notes", "")),
                        confirmation=str(payload.get("confirmation", "")),
                        passphrase=payload.get("passphrase") if isinstance(payload.get("passphrase"), str) else None,
                        expected_passphrase_fingerprint=(
                            payload.get("expected_passphrase_fingerprint")
                            if isinstance(payload.get("expected_passphrase_fingerprint"), str)
                            else None
                        ),
                        test_fixture=test_fixture_flag,
                        checklist_checked=payload.get("checklist_checked") if isinstance(payload.get("checklist_checked"), list) else None,
                    )
                    hr = outcome["human_review"]
                    self._send(200, {
                        "api_version": 1,
                        "initiative_id": initiative_id,
                        "version_id": version,
                        "ready_to_publish": outcome["ready_to_publish"],
                        "test_fixture": hr.get("test_fixture") is True,
                        "human_review": {
                            "status": hr["status"],
                            "approved": hr["approved"],
                            "real_human_approved": hr.get("real_human_approved") is True,
                            "test_fixture": hr.get("test_fixture") is True,
                            "passphrase_verified": hr.get("passphrase_verified") is True,
                            "decision": hr["decision"],
                            "reviewer": hr["reviewer"],
                            "reviewed_at": hr["reviewed_at"],
                            "notes": hr["notes"],
                        },
                    })
                except PermissionError as exc:
                    self._send(403, {"error": str(exc)})
                except FileNotFoundError:
                    self._send(404, {"error": "product not found"})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                    self._send(409, {"error": str(exc)})
                return
            subtitle_approval_match = re.fullmatch(
                r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/subtitle-review/approve",
                parsed.path,
            )
            if subtitle_approval_match:
                if products_path is None:
                    self._send(503, {"error": "product store is not configured"})
                    return
                try:
                    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                        self._send(415, {"error": "application/json required"})
                        return
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 64 * 1024:
                        raise ValueError("request body must contain 1-65536 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    required = {
                        "reviewed_segment_indexes", "corrections", "reviewer", "reviewer_id",
                        "reviewer_role", "rationale", "evidence_refs", "confirmation",
                    }
                    if not isinstance(payload, dict) or set(payload) != required:
                        raise ValueError("body requires reviewed segments, corrections, reviewer identity, role, rationale, evidence references and confirmation only")
                    if payload["confirmation"] != "APPROVE-HUMAN-REVIEW":
                        raise ValueError("explicit human approval confirmation is required")
                    initiative_id, version = subtitle_approval_match.groups()
                    _, manifest, _ = _verified_product_files(products_path, initiative_id, version)
                    if manifest.get("product_kind") != "video_creator":
                        self._send(404, {"error": "video product not found"})
                        return
                    review_document = _find_product_subtitle_review(products_workspace, manifest)
                    from muse.subtitle_review import apply_human_subtitle_review
                    approved_review = apply_human_subtitle_review(
                        review_document,
                        reviewed_segment_indexes=payload["reviewed_segment_indexes"],
                        corrections=payload["corrections"],
                        reviewer=payload["reviewer"],
                        approve=True,
                        reviewer_id=payload["reviewer_id"],
                        reviewer_role=payload["reviewer_role"],
                        rationale=payload["rationale"],
                        evidence_refs=payload["evidence_refs"],
                    )
                    result = VideoProductBuilder(products_workspace).package_approved_subtitle_revision(
                        initiative_id, version, approved_review,
                    )
                    self._send(201, {
                        "api_version": 1,
                        "product": {
                            "initiative_id": result["initiative_id"],
                            "version_id": result["version_id"],
                            "creator_initiative_id": result.get("creator_initiative_id"),
                            "validated": result["validated"],
                            "status": result["status"],
                            "subtitle_review": result.get("subtitle_review"),
                            "quality_gate": result.get("quality_gate"),
                            "relative_path": result["relative_path"],
                        },
                    })
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except FileNotFoundError:
                    self._send(404, {"error": "matching subtitle review or product not found"})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "subtitle review approval unavailable"})
                except Exception as exc:
                    if type(exc).__name__ == "VideoProductError":
                        self._send(409, {"error": str(exc)})
                    else:
                        self._send(503, {"error": "subtitle review approval unavailable"})
                return
            # ── Bounded local runtime lifecycle + reproducible pipeline control ──
            if parsed.path in DAEMON_CONTROL_ROUTES:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length < 0:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length > 1024:
                    self._send(413, {"error": "runtime control accepts no meaningful body"})
                    return
                if length:
                    self.rfile.read(length)
            if parsed.path in DAEMON_SAFETY_ROUTES:
                # Safety-down actions (stop/pause) only reduce activity: always allowed, even while the
                # Commander kill switch is engaged, and written to the Commander audit trail.
                from muse.commander_routes import audit_safety_action
                action = parsed.path.rsplit("/", 1)[-1]
                try:
                    result = daemon.stop() if action == "stop" else daemon.pause()
                    audit_safety_action(workspace_root, action=f"daemon.{action}", outcome="ok")
                    self._send(200, {"api_version": 1, "result": result})
                except DaemonError as exc:
                    audit_safety_action(workspace_root, action=f"daemon.{action}", outcome=f"refused: {exc}")
                    self._send(409, {"error": str(exc)})
                except (ValueError, OSError):
                    self._send(503, {"error": "runtime control unavailable"})
                return
            if parsed.path in DAEMON_START_ROUTES:
                # Starting / resuming / one-shot runs create autonomous activity: a Commander ticket each time
                # (global gate, receipt, cost ledger). A closed gate refuses instead of starting work.
                from muse.commander_routes import HANDLER_DAEMON, submit_and_wait
                action = parsed.path.rsplit("/", 1)[-1]
                try:
                    routed = submit_and_wait(
                        workspace_root, handler=HANDLER_DAEMON,
                        route_args={"action": action, "workspace": str(workspace_root),
                                    "state_db": str(workspace_root / "data" / "autonomy" / "runtime.sqlite3"),
                                    "control_log": str(workspace_root / "data" / "autonomy" / "control-log.jsonl")},
                        title=f"Runtime control: {action}", objective=f"自治运行时控制：{action}",
                        request_key=f"{action}:{uuid.uuid4().hex}")
                except (ValueError, OSError):
                    self._send(503, {"error": "runtime control unavailable"})
                    return
                commander_info = {key: routed.get(key) for key in ("ticket_id", "status", "risk", "receipt_sha256", "gate")}
                if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                    self._send(200, {"api_version": 1, "result": routed["output"], "commander": commander_info})
                elif routed["status"] == "queued":
                    self._send(409, {"error": "blocked by the Muse Commander global gate", "commander": commander_info})
                else:
                    self._send(409, {"error": str(routed.get("detail") or routed.get("error_code") or "runtime control refused"),
                                     "commander": commander_info})
                return
            if parsed.path == "/api/v1/pipelines/submit":
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 2048:
                        raise ValueError("request body must be 1-2048 bytes")
                    raw = self.rfile.read(length)
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict) or set(payload) - {"recipe_id", "title", "inspiration_id", "blueprint_path"}:
                        raise ValueError("body accepts recipe_id and optional title/inspiration_id/blueprint_path")
                    recipe_id = payload.get("recipe_id")
                    if not isinstance(recipe_id, str) or not recipe_id:
                        raise ValueError("recipe_id is required")
                    title = payload.get("title")
                    if title is not None and (not isinstance(title, str) or len(title) > 200):
                        raise ValueError("title must be at most 200 characters")
                    insp_id = payload.get("inspiration_id")
                    if insp_id is not None and (not isinstance(insp_id, str) or len(insp_id) > 64):
                        raise ValueError("inspiration_id is invalid")
                    bp_path = payload.get("blueprint_path")
                    if bp_path is not None and (not isinstance(bp_path, str) or len(bp_path) > 300):
                        raise ValueError("blueprint_path is invalid")
                    from muse.commander_routes import HANDLER_PIPELINE_SUBMIT, submit_and_wait
                    routed = submit_and_wait(
                        workspace_root,
                        handler=HANDLER_PIPELINE_SUBMIT,
                        route_args={
                            "task_db": str(resolved_task_path),
                            "recipe_id": recipe_id,
                            "title": title,
                            "inspiration_id": insp_id,
                            "blueprint_path": bp_path,
                        },
                        title="Submit pipeline request",
                        objective="通过 MuseCommander 审计流水线提交请求",
                        request_key=uuid.uuid4().hex,
                    )
                    out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
                    cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}
                    if routed["status"] == "succeeded" and out.get("ok"):
                        self._send(202, {"api_version": 1, "job": out["job"], "commander": cmd_meta})
                    elif routed["status"] == "succeeded" and out.get("error"):
                        self._send(int(out.get("http_status", 409)), {"error": out["error"], "commander": cmd_meta})
                    else:
                        self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                   {"error": f"commander ticket {routed['status']}", "commander": cmd_meta})
                except PipelineError as exc:
                    self._send(409, {"error": str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                return
            initiative_performance_match = re.fullmatch(r"/api/v1/initiatives/([0-9a-f]{32})/performance", parsed.path)
            if initiative_performance_match:
                if initiatives_path is None or not initiatives_path.is_file():
                    self._send(503, {"error": "initiative store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 8192:
                        raise ValueError("request body must contain 1-8192 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    allowed = {"idempotency_key", "platform", "source", "currency", "published_at", "source_reference", "notes", "metrics", "content_profile"}
                    required = {"idempotency_key", "platform", "source", "metrics"}
                    if not isinstance(payload, dict) or not required.issubset(payload) or set(payload) - allowed:
                        raise ValueError("body requires idempotency_key, platform, source and metrics; only documented optional fields are accepted")
                    from muse.commander_routes import HANDLER_INITIATIVE_PERFORMANCE, submit_and_wait
                    routed = submit_and_wait(
                        workspace_root,
                        handler=HANDLER_INITIATIVE_PERFORMANCE,
                        route_args={
                            "initiatives_path": str(initiatives_path),
                            "initiative_id": initiative_performance_match.group(1),
                            "payload": payload,
                        },
                        title="Record initiative performance",
                        objective="通过 MuseCommander 记录创作者项目表现快照",
                        request_key=uuid.uuid4().hex,
                    )
                    out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
                    if routed["status"] == "succeeded" and out.get("ok"):
                        self._send(int(out.get("http_status", 201)), {
                            "api_version": 1,
                            "snapshot": out["snapshot"],
                            "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")},
                        })
                    elif routed["status"] == "succeeded" and out.get("error"):
                        self._send(int(out.get("http_status", 400)), {"error": out["error"]})
                    else:
                        self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                   {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "initiative performance store unavailable"})
                return
            initiative_feedback_match = re.fullmatch(r"/api/v1/initiatives/([0-9a-f]{32})/feedback", parsed.path)
            if initiative_feedback_match:
                if initiatives_path is None or not initiatives_path.is_file():
                    self._send(503, {"error": "initiative store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 8192:
                        raise ValueError("request body must contain 1-8192 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    allowed = {
                        "feedback", "decision", "reviewer", "source", "evolution_cycle_id",
                        "idempotency_key", "product_version", "feedback_kind",
                    }
                    required = {"feedback", "decision"}
                    if not isinstance(payload, dict) or not required.issubset(payload) or set(payload) - allowed:
                        raise ValueError("body requires feedback and decision with only documented optional fields")
                    initiative_id = initiative_feedback_match.group(1)
                    idempotency_key = payload.get("idempotency_key")
                    product_version = payload.get("product_version")
                    feedback_kind = payload.get("feedback_kind")
                    feedback_kinds = {"usability", "support", "counter_evidence", "experiment_result", "other"}
                    if idempotency_key is not None and (
                        not isinstance(idempotency_key, str)
                        or not re.fullmatch(r"[0-9a-f]{32}", idempotency_key)
                    ):
                        raise ValueError("idempotency_key must be a 32-character lowercase hexadecimal request ID")
                    if product_version is not None:
                        if not isinstance(product_version, str) or not re.fullmatch(r"[0-9a-f]{20}", product_version):
                            raise ValueError("product_version must be a valid 20-character product version ID")
                        if idempotency_key is None:
                            raise ValueError("product feedback requires an idempotency_key")
                        if feedback_kind not in feedback_kinds:
                            raise ValueError("product feedback requires a supported feedback_kind")
                        if (not isinstance(payload["feedback"], str) or not payload["feedback"].strip()
                                or len(payload["feedback"].strip()) > 2000 or "\x00" in payload["feedback"]):
                            raise ValueError("product feedback must contain 1-2000 characters")
                        if products_path is None or knowledge_path is None or not knowledge_path.is_file():
                            self._send(503, {"error": "product feedback stores are not configured"})
                            return
                        try:
                            _, product_manifest, _ = _verified_product_files(products_path, initiative_id, product_version)
                        except FileNotFoundError:
                            self._send(404, {"error": "product version not found"})
                            return
                        except (ValueError, ProductBuildError):
                            self._send(409, {"error": "product version failed integrity verification"})
                            return
                        if product_manifest.get("product_kind", "offline_product") != "offline_product":
                            self._send(404, {"error": "feedback is only supported for offline product prototypes"})
                            return
                        if (product_manifest.get("initiative_id") not in (None, initiative_id)
                                or product_manifest.get("version_id") not in (None, product_version)):
                            self._send(409, {"error": "product version does not match the requested initiative"})
                            return
                    elif feedback_kind is not None:
                        raise ValueError("feedback_kind requires a product_version")
                    from muse.commander_routes import HANDLER_INITIATIVE_FEEDBACK, submit_and_wait
                    routed = submit_and_wait(
                        workspace_root,
                        handler=HANDLER_INITIATIVE_FEEDBACK,
                        route_args={
                            "initiatives_path": str(initiatives_path),
                            "initiative_id": initiative_id,
                            "payload": payload,
                            "knowledge_path": str(knowledge_path) if knowledge_path is not None else None,
                        },
                        title="Record initiative feedback",
                        objective="通过 MuseCommander 记录创作者项目反馈",
                        request_key=uuid.uuid4().hex,
                    )
                    out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
                    if routed["status"] == "succeeded" and out.get("ok"):
                        self._send(int(out.get("http_status", 201)), {
                            "api_version": 1,
                            "feedback": out["feedback"],
                            "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")},
                        })
                    elif routed["status"] == "succeeded" and out.get("error"):
                        self._send(int(out.get("http_status", 400)), {"error": out["error"]})
                    else:
                        self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                   {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "initiative feedback store unavailable"})
                return
            if parsed.path == "/api/v1/video-approval-requests":
                if initiatives_path is None:
                    self._send(503, {"error": "Creator Initiative store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                opportunity_id = None
                initiative_id = None
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 16384:
                        raise ValueError("request body must contain 1-16384 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("body must be a JSON object")
                    allowed = {
                        "request_id", "title", "prompt", "negative_prompt", "aspect_ratio",
                        "duration_seconds", "steps", "narration_script", "customer_segment",
                        "customer_problem", "proposed_offer", "validation_test", "success_signal",
                    }
                    if set(payload) - allowed:
                        raise ValueError("video approval request contains unsupported fields")
                    request_id = payload.get("request_id")
                    if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
                        raise ValueError("request_id must be a 32-character lowercase UUID hex string")
                    title = payload.get("title")
                    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
                        raise ValueError("title must contain 1-120 characters")
                    prompt = payload.get("prompt")
                    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 1800:
                        raise ValueError("prompt must contain 1-1800 characters")
                    negative_prompt = payload.get("negative_prompt", "")
                    if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
                        raise ValueError("negative_prompt must be at most 1000 characters")
                    aspect_ratio = payload.get("aspect_ratio", "9:16")
                    if aspect_ratio not in {"9:16", "16:9"}:
                        raise ValueError("aspect_ratio must be 9:16 or 16:9")
                    duration_seconds = payload.get("duration_seconds", 5.0)
                    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or not 2 <= duration_seconds <= 5:
                        raise ValueError("duration_seconds must be between 2 and 5")
                    steps = payload.get("steps", 20)
                    if isinstance(steps, bool) or not isinstance(steps, int) or not 8 <= steps <= 30:
                        raise ValueError("steps must be between 8 and 30")
                    narration_script = payload.get("narration_script", "")
                    if not isinstance(narration_script, str) or len(narration_script) > 12000:
                        raise ValueError("narration_script must be at most 12000 characters")
                    def business_text(name, default, maximum=4000):
                        value = payload.get(name, default)
                        if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
                            raise ValueError(f"{name} must contain 1-{maximum} characters")
                        return value.strip()
                    customer_segment = business_text(
                        "customer_segment", "待研究的短视频受众（尚无独立客户访谈）", 500,
                    )
                    customer_problem = business_text(
                        "customer_problem",
                        f"待验证：围绕主题“{title.strip()}”的受众需求尚无独立证据。",
                    )
                    proposed_offer = business_text(
                        "proposed_offer",
                        f"围绕“{title.strip()}”的内容/服务概念；具体交付与定价待验证。",
                    )
                    validation_test = business_text(
                        "validation_test",
                        "先制作一条样片，再向真实目标受众展示并收集观看、点击、咨询或访谈反馈；当前尚未执行。",
                    )
                    success_signal = business_text(
                        "success_signal",
                        "获得至少一项可追溯的真实用户需求信号；阈值待预先设定。",
                        1000,
                    )
                    video_brief = {
                        "title": title.strip(),
                        "prompt": prompt.strip(),
                        "negative_prompt": negative_prompt,
                        "aspect_ratio": aspect_ratio,
                        "duration_seconds": float(duration_seconds),
                        "steps": steps,
                        "resolution_tier": "wan21_480p_master",
                        "scenes": [
                            {
                                "prompt": prompt.strip(),
                                "duration_seconds": float(duration_seconds) / 2,
                            },
                            {
                                "prompt": (
                                    prompt.strip()[:1400]
                                    + "；第二镜头从另一机位展示同一主题的关键细节与完成状态，保持主体与视觉风格一致。"
                                )[:1800],
                                "duration_seconds": float(duration_seconds) / 2,
                            },
                        ],
                        "narration": {
                            "enabled": True,
                            "language": "zh-HK",
                            "style": "yujie_canto",
                            "segments": 3,
                            "research_text": narration_script.strip() or prompt.strip(),
                            "inspiration": "以沉稳、知性、自然的香港粤语讲解；不把假设说成已验证事实。",
                            "asr_enabled": True,
                        },
                    }
                    business_path = workspace_root / "data" / "business" / "opportunities.sqlite3"
                    from muse.business_opportunities import BusinessOpportunityStore
                    with BusinessOpportunityStore(business_path) as business:
                        opportunity = business.create(
                            idempotency_key=f"video-creation:{request_id}",
                            title=title.strip(),
                            customer_segment=customer_segment,
                            customer_problem=customer_problem,
                            proposed_offer=proposed_offer,
                            validation_test=validation_test,
                            success_signal=success_signal,
                            ratings={
                                "demand_signal": 1, "willingness_to_pay": 1,
                                "delivery_fit": 1, "competition_gap": 1,
                                "repeatability": 1, "risk": 5,
                            },
                            currency="USD",
                            estimated_price_minor=0,
                            estimated_cost_minor=0,
                        )
                        opportunity_id = opportunity["id"]
                        business.add_evidence(
                            opportunity_id,
                            idempotency_key="creator-video-request",
                            evidence_type="creator_observation",
                            epistemic_status="assumption",
                            summary="用户提交了视频主题与创作要求；这不是市场需求、付费意愿、客户见证或收入的证据。",
                        )
                        promoted = business.promote_to_initiative(
                            opportunity_id,
                            initiative_database=initiatives_path,
                            video_brief=video_brief,
                        )
                        initiative_id = promoted["initiative"]["id"]
                        existing_event = business.connection.execute(
                            "SELECT details_json FROM business_opportunity_events "
                            "WHERE opportunity_id=? AND event_type='video_approval_requested' "
                            "ORDER BY sequence DESC LIMIT 1",
                            (opportunity_id,),
                        ).fetchone()
                        requested = None
                        if existing_event is not None:
                            details = json.loads(existing_event["details_json"])
                            existing_ticket_id = details.get("ticket_id") if isinstance(details, dict) else None
                            if isinstance(existing_ticket_id, str):
                                from muse.task_queue import TaskQueue
                                with TaskQueue(task_path) as queue:
                                    existing_ticket = queue.get(existing_ticket_id)
                                if (isinstance(existing_ticket, dict)
                                        and existing_ticket.get("payload", {}).get("video_brief") == video_brief):
                                    requested = {"ticket": existing_ticket, "initiative_id": initiative_id}
                        if requested is None:
                            planner = _build_video_commander_planner(memory_path)
                            requested = business.request_video_approval(
                                opportunity_id,
                                initiative_database=initiatives_path,
                                task_database=task_path,
                                commander_planner=planner,
                            )
                    ticket = requested["ticket"]
                    if ticket.get("status") not in {"waiting_approval", "queued"}:
                        raise ValueError("video approval ticket must start in waiting_approval state")
                    self._send(202, {
                        "api_version": 1,
                        "approval_required": True,
                        "request_id": request_id,
                        "opportunity_id": opportunity_id,
                        "initiative_id": initiative_id,
                        "evidence_state": opportunity.get("evidence_summary", {}).get("validation_state", "needs_more_evidence"),
                        "approval": {
                            "task_id": ticket["id"],
                            "status": ticket["status"],
                            "scope": "one_video_attempt_only",
                        },
                        "attempt_id": ticket.get("payload", {}).get("attempt_id"),
                    })
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
                    self._send(400, {"error": str(exc)[:300]})
                except Exception:
                    self._send(503, {
                        "error": "strict Commander video approval request could not be created",
                        "opportunity_id": opportunity_id,
                        "initiative_id": initiative_id,
                        "approval_ticket_created": False,
                        "retry_with_same_request_id": True,
                    })
                return

            approval_match = re.fullmatch(r"/api/v1/video-approval-requests/([0-9a-f]{32})/approve", parsed.path)
            if approval_match:
                task_id = approval_match.group(1)
                if initiatives_path is None:
                    self._send(503, {"error": "Creator Initiative store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                approval_persisted = False
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 256:
                        raise ValueError("approval confirmation body must contain 1-256 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    confirmation = json.loads(raw.decode("utf-8"))
                    if not isinstance(confirmation, dict) or confirmation != {"confirmation": "APPROVE-VIDEO-ONCE"}:
                        raise ValueError("explicit APPROVE-VIDEO-ONCE confirmation is required")
                    from muse.task_queue import TaskQueue
                    with TaskQueue(task_path) as queue:
                        ticket = queue.get(task_id)
                        if ticket is None:
                            self._send(404, {"error": "video approval ticket not found"})
                            return
                        ticket_payload = ticket.get("payload") if isinstance(ticket.get("payload"), dict) else {}
                        approval_kind = ticket_payload.get("kind")
                        if (approval_kind not in {"business_opportunity_video_approval", "creator_initiative_video_approval"}
                                or ticket_payload.get("approval_scope") != "one_video_attempt_only"):
                            self._send(404, {"error": "one-time video approval ticket not found"})
                            return
                        if ticket.get("status") == "waiting_approval":
                            ticket = queue.approve(task_id, approved_by="local-dashboard-user")
                            approval_persisted = True
                        elif ticket.get("status") == "queued":
                            approval = ticket_payload.get("_approval")
                            if not isinstance(approval, dict) or not approval.get("approved_by"):
                                self._send(409, {"error": "queued ticket has no persisted human approval"})
                                return
                            approval_persisted = True
                        else:
                            self._send(409, {"error": "video approval ticket is no longer approvable"})
                            return
                        opportunity_id = ticket_payload.get("opportunity_id")
                    if approval_kind == "creator_initiative_video_approval":
                        from muse.video_factory_intake import queue_approved_video_pipeline
                        queued = queue_approved_video_pipeline(workspace_root, task_id)
                        attempt_id = queued["attempt_id"]
                        execution_ticket_id = queued["execution_task_id"]
                    else:
                        business_path = workspace_root / "data" / "business" / "opportunities.sqlite3"
                        from muse.business_opportunities import BusinessOpportunityStore
                        with BusinessOpportunityStore(business_path) as business:
                            queued = business.queue_video_after_approval(
                                opportunity_id,
                                task_id,
                                initiative_database=initiatives_path,
                                task_database=task_path,
                            )
                        attempt_id = queued["attempt"]["attempt_id"]
                        execution_ticket_id = queued["execution_ticket_id"]
                    self._send(202, {
                        "api_version": 1,
                        "approval_persisted": True,
                        "execution_queued": True,
                        "attempt_id": attempt_id,
                        "execution_ticket_id": execution_ticket_id,
                        "gpu_execution": "not_started",
                        # B391-R4a: the loopback dashboard has no per-person accounts; the
                        # approver is the authenticated local session, recorded honestly.
                        "approved_by": "local-dashboard-user",
                        "approver_scope": "local_single_user_session",
                    })
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, PermissionError, KeyError) as exc:
                    self._send(409, {
                        "error": str(exc)[:300],
                        "approval_persisted": approval_persisted,
                        "execution_queued": False,
                    })
                except Exception:
                    self._send(503, {
                        "error": "video approval could not be queued; retry only if approval_persisted is true",
                        "approval_persisted": approval_persisted,
                        "execution_queued": False,
                    })
                return

            if parsed.path == "/api/v1/video-products":
                if products_path is None:
                    self._send(503, {"error": "product store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 8192:
                        raise ValueError("request body must contain 1-8192 bytes")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError("body must be a JSON object")
                    mode = payload.get("mode", "local_assets")
                    if mode not in {"local_assets", "prompt_to_video"}:
                        raise ValueError("mode must be local_assets or prompt_to_video")
                    title = payload.get("title")
                    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
                        raise ValueError("title must contain 1-160 characters")
                    creator_initiative_id = payload.get("creator_initiative_id")
                    evolution_cycle_id = payload.get("evolution_cycle_id")
                    if creator_initiative_id is not None and (
                        not isinstance(creator_initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", creator_initiative_id)
                    ):
                        raise ValueError("creator_initiative_id must be a 32-character lowercase UUID hex string")
                    if evolution_cycle_id is not None and (
                        not isinstance(evolution_cycle_id, str) or not re.fullmatch(r"cycle_[0-9a-f]{32}", evolution_cycle_id)
                    ):
                        raise ValueError("evolution_cycle_id must be a valid Muse Evolution Cycle ID")
                    motion_profile = payload.get("motion_profile", "none")
                    if motion_profile not in {"none", "brand_intro_outro", "brand_scene_transitions"}:
                        raise ValueError("motion_profile must be none, brand_intro_outro or brand_scene_transitions")
                    if payload.get("aspect_ratio", "16:9") not in {"16:9", "9:16", "1:1"}:
                        raise ValueError("aspect_ratio must be 16:9, 9:16 or 1:1")
                    if mode == "prompt_to_video":
                        if motion_profile == "brand_scene_transitions":
                            raise ValueError("brand_scene_transitions is available for multi-scene local assets; AI clip uses brand_intro_outro")
                        allowed = {"mode", "title", "prompt", "negative_prompt", "aspect_ratio", "duration_seconds", "steps", "seed", "creator_initiative_id", "evolution_cycle_id", "motion_profile", "recipe_sha256"}
                        if set(payload) - allowed or "prompt" not in payload:
                            raise ValueError("AI video body requires title and prompt with only documented generation settings")
                        prompt = payload["prompt"]
                        negative_prompt = payload.get("negative_prompt", "")
                        duration_seconds = payload.get("duration_seconds", 5.0)
                        steps = payload.get("steps", 20)
                        seed = payload.get("seed")
                        if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 2000:
                            raise ValueError("prompt must contain 1-2000 characters")
                        if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
                            raise ValueError("negative_prompt must be at most 1000 characters")
                        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or not 1 <= duration_seconds <= 5:
                            raise ValueError("duration_seconds must be between 1 and 5")
                        if isinstance(steps, bool) or not isinstance(steps, int) or not 8 <= steps <= 30:
                            raise ValueError("steps must be between 8 and 30")
                        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1):
                            raise ValueError("seed must be an unsigned 32-bit integer")
                        recipe_sha256 = payload.get("recipe_sha256")
                        if recipe_sha256 is None and creator_initiative_id is not None and initiatives_path is not None:
                            from muse.initiative_engine import InitiativeStore
                            with InitiativeStore(initiatives_path) as source_store:
                                source_initiative = source_store.get_by_id(creator_initiative_id)
                            if source_initiative is not None:
                                try:
                                    source_concept = json.loads(source_initiative["concept"])
                                except (TypeError, json.JSONDecodeError):
                                    source_concept = {}
                                source_brief = source_concept.get("creator_brief") if isinstance(source_concept, dict) else None
                                source_video = source_brief.get("video") if isinstance(source_brief, dict) else None
                                if isinstance(source_video, dict):
                                    recipe_sha256 = source_video.get("recipe_sha256")
                        if recipe_sha256 is not None and (
                            not isinstance(recipe_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", recipe_sha256)
                        ):
                            raise ValueError("creator brief recipe_sha256 must be a lowercase SHA-256 digest")
                        payload["recipe_sha256"] = recipe_sha256
                        self._send(409, {
                            "code": "video.commander_admission_required",
                            "error": "AI video generation must be submitted through Commander approval and Video Admission",
                            "approval_required": True,
                        })
                        return
                    else:
                        allowed = {"mode", "source", "title", "audio", "audio_mode", "narration_script", "aspect_ratio", "fps", "image_seconds", "encoder", "creator_initiative_id", "evolution_cycle_id", "motion_profile"}
                        if set(payload) - allowed or "source" not in payload:
                            raise ValueError("local asset mode requires source and title with only documented optional settings")
                        workspace = products_path.parent.parent
                        VideoProductBuilder(workspace)._source(payload["source"], payload.get("audio"))
                        fps = payload.get("fps", 30)
                        if isinstance(fps, bool) or not isinstance(fps, int) or fps not in {24, 25, 30, 50, 60}:
                            raise ValueError("fps must be one of 24, 25, 30, 50 or 60")
                        image_seconds = payload.get("image_seconds", 4.0)
                        if isinstance(image_seconds, bool) or not isinstance(image_seconds, (int, float)) or not 0.5 <= image_seconds <= 60:
                            raise ValueError("image_seconds must be between 0.5 and 60")
                        if payload.get("encoder", "auto") not in {"auto", "amf", "software"}:
                            raise ValueError("encoder must be auto, amf or software")
                        if payload.get("audio_mode", "music") not in {"music", "narration"}:
                            raise ValueError("audio_mode must be music or narration")
                        narration_script = payload.get("narration_script")
                        if narration_script is not None and (
                            not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 20000
                        ):
                            raise ValueError("narration_script must contain 1-20000 characters")
                        if narration_script is not None and payload.get("audio") is not None and payload.get("audio_mode", "music") == "narration":
                            raise ValueError("when narration_script is supplied, an audio file can only be background music")
                    if not video_job_slot.acquire(blocking=False):
                        self._send(409, {"error": "another video render is already running"})
                        return
                    job_id = secrets.token_hex(16)
                    now = datetime.now(timezone.utc).isoformat()
                    from muse.commander_routes import HANDLER_VIDEO_PRODUCT_ADMIT, submit_and_wait
                    try:
                        routed = submit_and_wait(
                            workspace_root,
                            handler=HANDLER_VIDEO_PRODUCT_ADMIT,
                            route_args={
                                "initiatives_path": str(initiatives_path),
                                "job_id": job_id,
                                "mode": mode,
                                "initiative_id": creator_initiative_id,
                                "evolution_cycle_id": payload.get("evolution_cycle_id"),
                                "recipe_sha256": payload.get("recipe_sha256"),
                            },
                            title="Admit video product job",
                            objective="通过 MuseCommander 登记并准入视频产品构建任务",
                            request_key=f"video-product:{job_id}",
                        )
                        if routed["status"] != "succeeded" or not (routed.get("output") or {}).get("ok"):
                            video_job_slot.release()
                            self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                       {"error": f"commander ticket {routed['status']}",
                                        "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
                            return
                    except Exception:
                        video_job_slot.release()
                        raise
                    cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}
                    with video_jobs_lock:
                        if len(video_jobs) >= 50:
                            for old_id in list(video_jobs):
                                if video_jobs[old_id].get("status") in {"succeeded", "failed"}:
                                    del video_jobs[old_id]
                                    if len(video_jobs) < 40:
                                        break
                        video_jobs[job_id] = {"id": job_id, "status": "queued", "created_at": now, "updated_at": now}

                    thread = Thread(target=_run_video_job, args=(job_id, payload), daemon=True, name="MuseVideoProduct")
                    try:
                        thread.start()
                    except RuntimeError:
                        video_job_slot.release()
                        try:
                            from muse.initiative_engine import InitiativeStore
                            with InitiativeStore(initiatives_path) as attempts_store:
                                attempts_store.fail_video_attempt(
                                    job_id, error_type="RuntimeError",
                                    failure_code="video.worker_start_failed",
                                    initiative_id=creator_initiative_id,
                                )
                        except Exception as _muse_suppressed:
                            record_suppressed_error("status_api.py:3621", _muse_suppressed)
                        with video_jobs_lock:
                            video_jobs[job_id]["status"] = "failed"
                            video_jobs[job_id]["error"] = "video worker could not start"
                        raise
                    self._send(202, {"api_version": 1, "job": {"id": job_id, "status": "queued"}, "commander": cmd_meta})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError, OSError) as exc:
                    self._send(400, {"error": str(exc)})
                except Exception:
                    self._send(503, {"error": "video product request unavailable"})
                return
            if parsed.path == "/api/v1/radar/scan":
                if improvement_path is None:
                    self._send(503, {"error": "improvement store is not configured"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length != 0:
                    self._send(400, {"error": "radar scan does not accept a request body"})
                    return
                if not Path(task_path).is_file():  # same 400 contract as before C5
                    self._send(400, {"error": f"task database does not exist: {task_path}"})
                    return
                try:
                    # C5: the scan writes improvement proposals → runs as a Commander ticket.
                    from muse.commander_routes import HANDLER_RADAR, submit_and_wait
                    routed = submit_and_wait(
                        workspace_root, handler=HANDLER_RADAR,
                        route_args={"task_path": str(task_path), "improvement_path": str(improvement_path)},
                        title="Capability radar scan", objective="能力雷达扫描（生成待审批改进提案）",
                        request_key=uuid.uuid4().hex)
                    if routed["status"] != "succeeded" or not isinstance(routed.get("output"), dict):
                        self._send(409 if routed["status"] == "queued" else 503,
                                   {"error": f"commander ticket {routed['status']}", "detail": routed.get("detail"),
                                    "commander": {k: routed.get(k) for k in ("ticket_id", "status", "gate")}})
                        return
                    result = routed["output"]
                    self._send(200, {
                        "api_version": 1,
                        "signals_seen": result["signals_seen"],
                        "created": result["created"],
                        "existing": result["existing"],
                        "trend": result["trend"],
                        "approval_required": True,
                        "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")},
                    })
                except (ValueError, FileNotFoundError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "capability scan unavailable"})
                except Exception:
                    self._send(503, {"error": "capability scan unavailable"})
                return
            if parsed.path == "/api/v1/inspirations/evolve":
                if knowledge_path is None:
                    self._send(503, {"error": "inspiration store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length < 0:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length > 4096:
                    self._send(413, {"error": "request body exceeds 4096 bytes"})
                    return
                try:
                    payload: dict[str, Any] = {}
                    if length > 0:
                        raw = self.rfile.read(length)
                        if len(raw) != length:
                            raise ValueError("incomplete request body")
                        _validate_json_nesting(raw)
                        payload = json.loads(raw.decode("utf-8"))
                    allowed_fields = {"inspiration_id", "request_id", "enqueue_video", "aspect_ratios", "create_offline_product"}
                    if not isinstance(payload, dict) or set(payload) - allowed_fields:
                        raise ValueError("body accepts request_id and optional inspiration_id, enqueue_video, aspect_ratios, create_offline_product")
                    request_id = payload.get("request_id")
                    if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
                        raise ValueError("request_id must be a 32-char hex string")
                    insp_id = payload.get("inspiration_id")
                    if insp_id is not None and (not isinstance(insp_id, str) or not re.fullmatch(r"[0-9a-f]{32}", insp_id)):
                        raise ValueError("inspiration_id must be a 32-char hex string")
                    enqueue_video = payload.get("enqueue_video", False)
                    if not isinstance(enqueue_video, bool):
                        raise ValueError("enqueue_video must be boolean")
                    create_offline_product = payload.get("create_offline_product", False)
                    if not isinstance(create_offline_product, bool):
                        raise ValueError("create_offline_product must be boolean")
                    ratios = payload.get("aspect_ratios") or ["9:16"]
                    if (not isinstance(ratios, list) or not 1 <= len(ratios) <= 2
                            or any(not isinstance(r, str) or r not in {"9:16", "16:9"} for r in ratios)
                            or len(set(ratios)) != len(ratios)):
                        raise ValueError("aspect_ratios must contain one or two unique supported ratios")
                    task_payload = {
                        "kind": "inspiration_evolution", "request_id": request_id,
                        "inspiration_id": insp_id, "enqueue_video": enqueue_video,
                        "aspect_ratios": ratios,
                        "create_offline_product": create_offline_product,
                    }
                    # T2: the runtime enqueue happens only inside a Muse Commander ticket; video/product
                    # evolutions spend GPU or create products, so they wait for a human approval.
                    from muse.commander_routes import HANDLER_EVOLVE, submit_and_wait
                    payload_digest = hashlib.sha256(json.dumps(task_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
                    from muse.task_queue import TaskQueue  # read-only conflict check, function-local by design (B391-P2-29)
                    with TaskQueue(task_path) as queue:
                        existing = queue.get_by_idempotency_key("inspiration-evolution:" + request_id)
                    if existing is not None and isinstance(existing.get("payload"), dict):
                        existing_request = {key: existing["payload"].get(key, False) if key == "create_offline_product"
                                            else existing["payload"].get(key) for key in task_payload}
                        if existing_request != task_payload:
                            raise ValueError("request_id was already used for a different inspiration evolution")
                    routed = submit_and_wait(
                        workspace_root, handler=HANDLER_EVOLVE,
                        route_args={"task_path": str(task_path), "task_payload": task_payload},
                        title="Evolve creator inspiration", objective="灵感进化交接到运行时队列",
                        request_key=request_id + ":" + payload_digest,
                        risk_override="medium" if (enqueue_video or create_offline_product) else None,
                    )
                    commander_info = {key: routed.get(key) for key in ("ticket_id", "status", "risk", "receipt_sha256", "gate")}
                    if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                        out = routed["output"]
                        # Report the runtime ticket's *current* status (the stored output is a handoff snapshot).
                        with TaskQueue(task_path) as queue:
                            runtime_task = queue.get(out["runtime_task_id"])
                        current_status = runtime_task["status"] if runtime_task is not None else out["runtime_status"]
                        self._send(202, {
                            "api_version": 1, "accepted": True, "task_id": out["runtime_task_id"],
                            "status": current_status, "deduplicated": bool(out["deduplicated"] or routed.get("replayed")),
                            "execution": "commander_ticket_then_runtime_queue", "commander": commander_info,
                        })
                    elif routed["status"] == "pending_approval":
                        self._send(202, {
                            "api_version": 1, "accepted": True, "task_id": None, "status": "pending_approval",
                            "deduplicated": bool(routed.get("replayed")),
                            "execution": "commander_ticket_waiting_human_approval", "commander": commander_info,
                        })
                    else:
                        self._send(503 if routed["status"] == "queued" else 502,
                                   {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code"),
                                    "commander": commander_info})
                except KeyError as exc:
                    self._send(404, {"error": str(exc)})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError, PipelineError) as exc:
                    self._send(400, {"error": str(exc)})
                except RecursionError:
                    self._send(400, {"error": "request nesting exceeds the supported limit"})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "inspiration evolution store unavailable"})
                return
            if parsed.path == "/api/v1/inspirations":
                if knowledge_path is None:

                    self._send(503, {"error": "inspiration store is not configured"})
                    return
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length < 1:
                    self._send(400, {"error": "request body is required"})
                    return
                if length > 8192:
                    self._send(413, {"error": "request body exceeds 8192 bytes"})
                    return
                try:
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    required_fields = {"content", "allow_external_research"}
                    optional_fields = {"title", "tags", "research_domains", "source"}
                    if (
                        not isinstance(payload, dict)
                        or not required_fields.issubset(payload)
                        or set(payload) - required_fields - optional_fields
                    ):
                        raise ValueError("body must contain content and allow_external_research, with optional title/tags/research_domains/source")
                    content = payload["content"]
                    allow_external = payload["allow_external_research"]
                    if not isinstance(content, str) or not content.strip() or len(content.strip()) > 2000:
                        raise ValueError("content must contain 1-2000 characters")
                    if not isinstance(allow_external, bool):
                        raise ValueError("allow_external_research must be boolean")
                    content = content.strip()
                    raw_title = payload.get("title")
                    if raw_title is not None and (
                        not isinstance(raw_title, str) or not raw_title.strip() or len(raw_title.strip()) > 80
                    ):
                        raise ValueError("title must contain 1-80 characters")
                    title = raw_title.strip() if isinstance(raw_title, str) else (content.splitlines()[0].strip()[:80] or "未命名灵感")

                    def normalize_labels(field: str) -> list[str]:
                        values = payload.get(field, [])
                        if not isinstance(values, list) or len(values) > 12:
                            raise ValueError(f"{field} must be a list containing at most 12 labels")
                        normalized: list[str] = []
                        seen: set[str] = set()
                        for value in values:
                            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 60:
                                raise ValueError(f"{field} labels must contain 1-60 characters")
                            label = " ".join(value.split())
                            if label.casefold() not in seen:
                                normalized.append(label)
                                seen.add(label.casefold())
                        return normalized

                    tags = normalize_labels("tags")
                    research_domains = normalize_labels("research_domains")
                    source_kind = payload.get("source", "muse_local_dashboard")
                    if not isinstance(source_kind, str) or source_kind not in {"chatgpt_daily_inspiration", "muse_local_dashboard", "user_manual"}:
                        raise ValueError("source must be chatgpt_daily_inspiration, muse_local_dashboard, or user_manual")
                    # T2: no direct write — the capture runs inside a Muse Commander ticket.
                    from muse.commander_routes import HANDLER_CAPTURE, submit_and_wait
                    fields = {"content": content, "title": title, "allow_external_research": allow_external,
                              "tags": tags, "research_domains": research_domains, "source": source_kind}
                    routed = submit_and_wait(
                        workspace_root, handler=HANDLER_CAPTURE,
                        route_args={"knowledge_path": str(knowledge_path), "fields": fields},
                        title="Capture creator inspiration", objective="记录创作者灵感（待验证假设）",
                        request_key=hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
                    )
                    commander_info = {key: routed.get(key) for key in ("ticket_id", "status", "risk", "receipt_sha256", "gate")}
                    if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                        self._send(201, {"api_version": 1, "inspiration": routed["output"], "commander": commander_info})
                    else:
                        self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                   {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code"),
                                    "commander": commander_info})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "inspiration store unavailable"})
                return
            if parsed.path == "/api/v1/galaxy/route-preview":
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length < 1 or length > 2048:
                    self._send(413 if length > 2048 else 400, {"error": "request body must be 1-2048 bytes"})
                    return
                try:
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    if not isinstance(payload, dict) or set(payload) != {"goal"}:
                        raise ValueError("body accepts goal only")
                    goal_val = payload["goal"]
                    if not isinstance(goal_val, str) or not goal_val.strip() or len(goal_val.strip()) > 500:
                        raise ValueError("goal must contain 1-500 non-whitespace characters")
                    from muse.commander_routes import HANDLER_ROUTE_PREVIEW, submit_and_wait
                    routed = submit_and_wait(
                        workspace_root,
                        handler=HANDLER_ROUTE_PREVIEW,
                        route_args={
                            "goal": goal_val,
                            "task_db": str(task_path) if task_path else None,
                            "agent_db": str(agent_path) if agent_path else None,
                        },
                        title="Specialist route preview",
                        objective="只读评估专家路由评分（不触发派发）",
                        request_key=uuid.uuid4().hex,
                    )
                    if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                        self._send(200, {"api_version": 1, **routed["output"],
                                         "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
                    else:
                        self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                   {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    self._send(503, {"error": "route preview unavailable"})
                return
            if parsed.path == "/api/v1/metaphysics/yijing":
                if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                    self._send(415, {"error": "application/json required"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid content length"})
                    return
                if length < 1 or length > 4096:
                    self._send(413 if length > 4096 else 400, {"error": "request body must be 1-4096 bytes"})
                    return
                try:
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("incomplete request body")
                    payload = json.loads(raw.decode("utf-8"))
                    allowed = {"mode", "seed", "line_values", "lower_bits", "upper_bits", "goal", "frameworks"}
                    if not isinstance(payload, dict) or set(payload) - allowed:
                        raise ValueError("body contains unsupported fields")
                    # Pre-validate synchronous input shape so malformed inputs return 400 before creating a ticket.
                    run_yijing_inquiry(payload)
                    from muse.commander_routes import HANDLER_YIJING, submit_and_wait
                    routed = submit_and_wait(
                        workspace_root,
                        handler=HANDLER_YIJING,
                        route_args={"payload": payload},
                        title="Symbolic Yijing inquiry",
                        objective="执行周易象数结构推演（仅象征假设，非实证）",
                        request_key=uuid.uuid4().hex,
                    )
                    if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                        self._send(200, {"api_version": 1, **routed["output"],
                                         "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
                    else:
                        self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                                   {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send(400, {"error": str(exc)})
                return
            if parsed.path != "/api/v1/feedback":
                self._send(405, {"error": "mutation not allowed"})
                return
            if improvement_path is None:
                self._send(503, {"error": "feedback store is not configured"})
                return
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                self._send(415, {"error": "application/json required"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send(400, {"error": "invalid content length"})
                return
            if length < 1:
                self._send(400, {"error": "request body is required"})
                return
            if length > 4096:
                self._send(413, {"error": "request body exceeds 4096 bytes"})
                return
            try:
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("incomplete request body")
                payload = json.loads(raw.decode("utf-8"))
                if not isinstance(payload, dict) or set(payload) != {"category", "tag", "severity"}:
                    raise ValueError("body must contain category, tag and severity only")
                if not isinstance(payload["category"], str) or not isinstance(payload["tag"], str):
                    raise ValueError("category and tag must be strings")
                severity = payload["severity"]
                if isinstance(severity, bool) or not isinstance(severity, int) or not 1 <= severity <= 5:
                    raise ValueError("severity must be an integer from 1 to 5")
                from muse.improvement import _FEEDBACK_CATEGORIES, _FEEDBACK_TAGS
                if payload["category"] not in _FEEDBACK_CATEGORIES:
                    raise ValueError("unsupported feedback category")
                if payload["tag"] not in _FEEDBACK_TAGS:
                    raise ValueError("unsupported feedback tag")
                from muse.commander_routes import HANDLER_FEEDBACK, submit_and_wait
                routed = submit_and_wait(
                    workspace_root,
                    handler=HANDLER_FEEDBACK,
                    route_args={
                        "improvement_path": str(improvement_path),
                        "category": payload["category"],
                        "tag": payload["tag"],
                        "severity": severity,
                    },
                    title="Record structured feedback",
                    objective="登记白名单结构化使用反馈",
                    request_key=uuid.uuid4().hex,
                )
                if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                    self._send(201, {"api_version": 1, "feedback": routed["output"],
                                     "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
                else:
                    self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                               {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                self._send(400, {"error": str(exc)})
            except (OSError, sqlite3.Error):
                self._send(503, {"error": "feedback store unavailable"})

        do_PUT = do_POST
        do_PATCH = do_POST
        do_DELETE = do_POST

    server = BoundedStatusServer(("127.0.0.1", port), StatusHandler)
    return server, bearer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start Muse loopback status and structured-feedback API")
    parser.add_argument("--task-db", required=True)
    parser.add_argument("--progress-db", required=True)
    parser.add_argument("--capability-db", required=True)
    parser.add_argument("--agent-db")
    parser.add_argument("--improvement-db")
    parser.add_argument("--knowledge-db")
    parser.add_argument("--report-dir")
    parser.add_argument("--products-dir")
    parser.add_argument("--gpu-resource-db")
    parser.add_argument("--memory-db")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    # Derive the remaining stores from the task DB layout when the caller
    # (Tauri/CLI) does not pass them explicitly, so every desktop panel sees
    # real project data instead of a 503 empty shell.
    task_root = Path(args.task_db).resolve().parent.parent
    knowledge_db = args.knowledge_db or str(task_root / "research" / "knowledge.sqlite3")
    report_dir = args.report_dir or str(task_root / "research" / "reports")
    products_dir = args.products_dir or str(task_root / "products")
    gpu_resource_db = args.gpu_resource_db or str(task_root / "gpu-resources.sqlite3")
    memory_db = args.memory_db or str(task_root / "memory" / "muse.sqlite3")
    server, token = create_status_server(
        task_db=args.task_db, progress_db=args.progress_db,
        capability_db=args.capability_db, agent_db=args.agent_db,
        improvement_db=args.improvement_db, port=args.port,
        knowledge_db=knowledge_db if Path(knowledge_db).exists() else None,
        report_dir=report_dir if Path(report_dir).is_dir() else None,
        products_dir=products_dir if Path(products_dir).is_dir() else None,
        gpu_resource_db=gpu_resource_db if Path(gpu_resource_db).exists() else None,
        memory_db=memory_db,
    )
    print(json.dumps({"address": "127.0.0.1", "port": server.server_address[1], "token": token}))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
