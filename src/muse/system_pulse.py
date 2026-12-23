"""Lightweight read-only host probe, system pulse, and actionable briefing helpers."""
from __future__ import annotations

import json
import platform
import shutil
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Sequence

_PROBE_CACHE_TTL_SECS = 3.0
_probe_cache_lock = threading.Lock()
_probe_cache_at: float = 0.0
_probe_cache_val: dict[str, object] | None = None


def _port_open(port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


@lru_cache(maxsize=32)
def _has_tool(name: str) -> bool:
    if shutil.which(name):
        return True
    home = Path.home()
    suffix = ".exe" if sys.platform.startswith("win") else ""
    extra_dirs = (
        home / ".local" / "node" / "bin",
        home / ".cargo" / "bin",
        home / ".local" / "bin",
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
    )
    return any((d / f"{name}{suffix}").is_file() for d in extra_dirs)


def _probe_services_parallel() -> dict[str, bool]:
    ports = (8081, 8080, 8188)
    with ThreadPoolExecutor(max_workers=len(ports)) as pool:
        results = dict(zip(ports, pool.map(_port_open, ports)))
    qwen_8081 = results[8081]
    qwen_8080 = results[8080]
    return {
        "qwen4_8081": qwen_8081,
        "qwen4_8080": qwen_8080,
        "qwen4_online": qwen_8081 or qwen_8080,
        "comfyui_8188": results[8188],
    }


def collect_probe(*, use_cache: bool = True) -> dict[str, object]:
    """Return a lightweight cross-platform toolchain and local-service snapshot."""
    global _probe_cache_at, _probe_cache_val
    now = time.monotonic()
    if use_cache:
        with _probe_cache_lock:
            if _probe_cache_val is not None and (now - _probe_cache_at) < _PROBE_CACHE_TTL_SECS:
                return _probe_cache_val
    snapshot: dict[str, object] = {
        "platform": platform.system(),
        "arch": platform.machine(),
        "python": sys.version.split()[0],
        "tools": {name: _has_tool(name) for name in ("ffmpeg", "node", "cargo", "git")},
        "services": _probe_services_parallel(),
    }
    with _probe_cache_lock:
        _probe_cache_at = now
        _probe_cache_val = snapshot
    return snapshot


def _build_actions_and_score(
    probe: dict[str, object],
    disk_free_gb: float,
    waiting_approval: int,
    pending_memory: int,
) -> tuple[int, list[dict[str, str]]]:
    tools: dict[str, bool] = probe["tools"]  # type: ignore[assignment]
    services: dict[str, bool] = probe["services"]  # type: ignore[assignment]

    score = 100
    actions: list[dict[str, str]] = []

    missing_tools = [name for name, ok in tools.items() if not ok]
    if missing_tools:
        score -= min(20, 5 * len(missing_tools))
        actions.append(
            {
                "id": "missing_tools",
                "severity": "attention",
                "label": "补齐工具链",
                "summary": f"缺少本地工具：{', '.join(missing_tools)}",
                "command": "muse probe --json",
                "ui_action": "copy_cmd",
            }
        )

    if not services["qwen4_online"]:
        score -= 20
        actions.append(
            {
                "id": "fallback_dag",
                "severity": "attention",
                "label": "离线规划回退",
                "summary": "本地 Qwen4(:8081) 未监听，规划草拟将自动回退离线规则模式",
                "command": 'muse plan-draft "制作一期短视频" --prune --mermaid',
                "ui_action": "open_dag",
            }
        )
    elif not services["qwen4_8081"] and services["qwen4_8080"]:
        score -= 8
        actions.append(
            {
                "id": "align_qwen_port",
                "severity": "attention",
                "label": "对齐 Qwen4 端口",
                "summary": "检测到旧端口 :8080 在线但规范端口 :8081 未监听，建议对齐本地 LLM 配置",
                "command": "muse probe",
                "ui_action": "copy_cmd",
            }
        )

    if not services["comfyui_8188"]:
        score -= 12
        actions.append(
            {
                "id": "cpu_dag_mode",
                "severity": "attention",
                "label": "切换安全预演",
                "summary": "ComfyUI(:8188) 离线，GPU 视频渲染将保持保守阻断",
                "command": "muse plan-preview --gpu-state busy",
                "ui_action": "open_dag",
            }
        )

    if disk_free_gb < 10.0:
        score -= 25 if disk_free_gb < 5.0 else 12
        actions.append(
            {
                "id": "clean_cache",
                "severity": "warning" if disk_free_gb < 5.0 else "attention",
                "label": "清理缓存空间",
                "summary": f"当前磁盘可用空间偏低（{disk_free_gb} GB），建议清理旧渲染缓存",
                "command": "muse pulse --actions",
                "ui_action": "copy_cmd",
            }
        )

    if waiting_approval > 0:
        score -= min(15, 3 * waiting_approval)
        actions.append(
            {
                "id": "approve_tasks",
                "severity": "attention",
                "label": "前往审批",
                "summary": f"有 {waiting_approval} 个任务等待人工审批",
                "command": "muse task stats",
                "ui_action": "scroll_approvals",
            }
        )

    if pending_memory > 0:
        score -= min(10, 2 * pending_memory)
        actions.append(
            {
                "id": "review_memory",
                "severity": "info",
                "label": "归档待审记忆",
                "summary": f"有 {pending_memory} 条待审记忆候选可归档",
                "command": "muse memory stats",
                "ui_action": "copy_cmd",
            }
        )

    return max(0, min(100, score)), actions


def collect_pulse(
    *,
    task_db: str = "data/tasks.db",
    memory_db: str = "data/memory.db",
) -> dict[str, object]:
    """Return a single read-only health, readiness score, and actionable snapshot."""
    probe = collect_probe()
    disk = shutil.disk_usage(".")
    disk_free_gb = round(disk.free / (1024**3), 1)
    disk_total_gb = round(disk.total / (1024**3), 1)

    tasks: dict[str, object] = {"available": False, "total": 0, "waiting_approval": 0, "counts": {}}
    resolved_task_db = Path(task_db) if Path(task_db).is_file() else Path("data/tasks/muse.sqlite3")
    if resolved_task_db.is_file():
        try:
            from muse.task_queue import TaskQueue

            with TaskQueue(resolved_task_db) as queue:
                snap = queue.snapshot(limit=50)
            counts = snap.get("counts") or {}
            tasks = {
                "available": True,
                "total": sum(int(v) for v in counts.values()),
                "waiting_approval": int(counts.get("waiting_approval", 0)),
                "counts": counts,
            }
        except Exception as exc:
            tasks = {"available": False, "error": str(exc)}

    memory: dict[str, object] = {"available": False, "active_count": 0, "pending_count": 0}
    resolved_mem_db = Path(memory_db) if Path(memory_db).is_file() else Path("data/memory/muse.sqlite3")
    if resolved_mem_db.is_file():
        try:
            from muse.memory import MemoryStore

            with MemoryStore(resolved_mem_db) as store:
                active = store.list_memories(limit=200)
                pending = store.list_pending(limit=200)
            memory = {
                "available": True,
                "active_count": len(active),
                "pending_count": len(pending),
            }
        except Exception as exc:
            memory = {"available": False, "error": str(exc)}

    waiting_approval = int(tasks.get("waiting_approval", 0) or 0)
    pending_memory = int(memory.get("pending_count", 0) or 0)
    score, actions = _build_actions_and_score(probe, disk_free_gb, waiting_approval, pending_memory)
    tips = [item["summary"] for item in actions]
    if not actions:
        actions.append(
            {
                "id": "quick_dag_draft",
                "severity": "info",
                "label": "打开 DAG 预演",
                "summary": "当前系统状态良好，可随时启动工作流或编排新计划",
                "command": 'muse plan-draft "制作一期短视频" --prune --mermaid',
                "ui_action": "open_dag",
            }
        )

    grade = "healthy" if not tips else ("attention" if disk_free_gb >= 5.0 else "warning")
    return {
        "grade": grade,
        "score": score,
        "probe": probe,
        "disk": {"free_gb": disk_free_gb, "total_gb": disk_total_gb},
        "tasks": tasks,
        "memory": memory,
        "sql_engine": _collect_sql_engine_status(),
        "tips": tips,
        "actions": actions,
    }



def _sql_label(sql_info: object) -> str:
    if not isinstance(sql_info, dict):
        return "sqlite3 (WAL)"
    eng = str(sql_info.get("active_engine") or "sqlite3")
    mode = "MVCC" if sql_info.get("mvcc_concurrent_writes") else "WAL"
    cache_n = int(sql_info.get("wal_cache_entries") or 0)
    stats = sql_info.get("stats") if isinstance(sql_info.get("stats"), dict) else {}
    hits = int(stats.get("wal_cache_hits") or 0)
    return f"{eng} ({mode}) · 缓存库 {cache_n} / 命中 {hits}"


def _collect_sql_engine_status() -> dict[str, object]:
    try:
        from muse.turso_sql import get_sql_engine_status

        return get_sql_engine_status()
    except Exception:
        return {"active_engine": "sqlite3", "turso_available": False, "mvcc_concurrent_writes": False}


def _qwen_label(services: dict[str, bool], *, include_port_when_offline: bool = False) -> str:
    if services["qwen4_8081"]:
        return "在线(:8081)"
    if services["qwen4_8080"]:
        return "在线(旧:8080)"
    return "离线(:8081)" if include_port_when_offline else "离线"


def format_probe(info: dict[str, object]) -> str:
    """Format a compact toolchain and local-service probe summary."""
    tools: dict[str, bool] = info["tools"]  # type: ignore[assignment]
    services: dict[str, bool] = info["services"]  # type: ignore[assignment]
    return "\n".join(
        [
            f"Muse Probe — {info['platform']} {info['arch']} | Python {info['python']}",
            "工具链: " + " | ".join(f"{k}={'OK' if v else '缺失'}" for k, v in tools.items()),
            f"本地服务: Qwen4={_qwen_label(services, include_port_when_offline=True)} | ComfyUI(:8188)={'在线' if services['comfyui_8188'] else '离线'}",
        ]
    )


def format_pulse(
    snap: dict[str, object],
    *,
    markdown: bool = False,
    actions_only: bool = False,
) -> str:
    """Format a system pulse snapshot as terminal text, action list, or Markdown briefing."""
    p: dict[str, object] = snap["probe"]  # type: ignore[assignment]
    services: dict[str, bool] = p["services"]  # type: ignore[assignment]
    tools: dict[str, bool] = p["tools"]  # type: ignore[assignment]
    disk: dict[str, object] = snap["disk"]  # type: ignore[assignment]
    t: dict[str, object] = snap["tasks"]  # type: ignore[assignment]
    m: dict[str, object] = snap["memory"]  # type: ignore[assignment]
    actions: list[dict[str, str]] = snap.get("actions") or []  # type: ignore[assignment]
    score = snap.get("score", 100)
    qwen_label = _qwen_label(services)
    comfy_label = "在线" if services["comfyui_8188"] else "离线"
    task_label = f"总数 {t.get('total', 0)} / 待审批 {t.get('waiting_approval', 0)}" if t.get("available") else "未初始化/不可读"
    mem_label = f"活跃 {m.get('active_count', 0)} / 待审 {m.get('pending_count', 0)}" if m.get("available") else "未初始化/不可读"

    if actions_only:
        lines = [f"Muse 建议动作 [{snap['grade']} · 就绪 {score}/100]"]
        for item in actions:
            lines.append(f"  - [{item['severity']}] {item['label']}: {item['summary']}  →  {item['command']}")
        return "\n".join(lines)

    if markdown:
        lines = [
            f"## Muse 系统作战简报（{snap['grade']} · 就绪 {score}/100）",
            f"- **主机环境**：{p['platform']} {p['arch']} · Python {p['python']} · 磁盘可用 {disk['free_gb']}/{disk['total_gb']} GB",
            "- **工具链**：" + " / ".join(f"{k} {'✅' if v else '❌'}" for k, v in tools.items()),
            f"- **本地服务**：Qwen4 {qwen_label} · ComfyUI(:8188) {comfy_label}",
            f"- **任务队列**：{task_label}",
            f"- **记忆库**：{mem_label}",
            f"- **SQL 引擎**：{_sql_label(snap.get('sql_engine'))}",
            "",
            "### 推荐下一步",
        ]
        for item in actions:
            lines.append(f"- **{item['label']}**：{item['summary']}（`{item['command']}`）")
        return "\n".join(lines)

    lines = [
        f"Muse Pulse [{snap['grade']} · 就绪 {score}/100] — {p['platform']} {p['arch']} | Py {p['python']} | 磁盘可用 {disk['free_gb']}/{disk['total_gb']} GB",
        f"服务: Qwen4={qwen_label} | ComfyUI(:8188)={comfy_label}",
        f"队列: {task_label}",
        f"记忆: {mem_label}",
        f"SQL: {_sql_label(snap.get('sql_engine'))}",
    ]
    if snap.get("tips"):
        lines.append("建议:")
        for item in actions:
            lines.append(f"  - [{item['label']}] {item['summary']}  ({item['command']})")
    else:
        lines.append("建议: 当前系统状态良好，可随时启动工作流。")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--probe" in args:
        info = collect_probe()
        print(json.dumps(info, ensure_ascii=False, indent=2) if "--json" in args else format_probe(info))
        return 0
    snap = collect_pulse()
    if "--json" in args:
        print(json.dumps(snap, ensure_ascii=False, indent=2))
    else:
        print(format_pulse(snap, markdown="--markdown" in args, actions_only="--actions" in args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
