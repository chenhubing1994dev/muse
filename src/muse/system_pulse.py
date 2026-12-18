"""Lightweight read-only host probe and system pulse snapshot helpers."""
from __future__ import annotations

import platform
import shutil
import socket
import sys
from pathlib import Path


def _port_open(port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def collect_probe() -> dict[str, object]:
    """Return a lightweight cross-platform toolchain and local-service snapshot."""
    qwen_8081 = _port_open(8081)
    qwen_8080 = _port_open(8080)
    return {
        "platform": platform.system(),
        "arch": platform.machine(),
        "python": sys.version.split()[0],
        "tools": {name: bool(shutil.which(name)) for name in ("ffmpeg", "node", "cargo", "git")},
        "services": {
            "qwen4_8081": qwen_8081,
            "qwen4_8080": qwen_8080,
            "qwen4_online": qwen_8081 or qwen_8080,
            "comfyui_8188": _port_open(8188),
        },
    }


def collect_pulse(
    *,
    task_db: str = "data/tasks.db",
    memory_db: str = "data/memory.db",
) -> dict[str, object]:
    """Return a single read-only health & workload snapshot for CLI and dashboard."""
    probe = collect_probe()
    disk = shutil.disk_usage(".")
    disk_free_gb = round(disk.free / (1024**3), 1)
    disk_total_gb = round(disk.total / (1024**3), 1)

    tasks: dict[str, object] = {"available": False, "total": 0, "waiting_approval": 0, "counts": {}}
    if Path(task_db).is_file():
        try:
            from muse.task_queue import TaskQueue

            with TaskQueue(task_db) as queue:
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
    if Path(memory_db).is_file():
        try:
            from muse.memory import MemoryStore

            with MemoryStore(memory_db) as store:
                active = store.list_memories(limit=200)
                pending = store.list_pending(limit=200)
            memory = {
                "available": True,
                "active_count": len(active),
                "pending_count": len(pending),
            }
        except Exception as exc:
            memory = {"available": False, "error": str(exc)}

    tips: list[str] = []
    services = probe["services"]
    if not services["qwen4_online"]:  # type: ignore[index]
        tips.append("本地 Qwen4(:8081) 未监听，规划草拟将自动回退离线规则模式")
    elif not services["qwen4_8081"] and services["qwen4_8080"]:  # type: ignore[index]
        tips.append("检测到旧端口 :8080 在线但规范端口 :8081 未监听，建议对齐本地 LLM 配置")
    if not services["comfyui_8188"]:  # type: ignore[index]
        tips.append("ComfyUI(:8188) 离线，GPU 视频渲染将保持保守阻断")
    if disk_free_gb < 10.0:
        tips.append(f"当前磁盘可用空间偏低（{disk_free_gb} GB），建议清理旧渲染缓存")
    if int(tasks.get("waiting_approval", 0) or 0) > 0:
        tips.append(f"有 {tasks['waiting_approval']} 个任务等待人工审批")
    if int(memory.get("pending_count", 0) or 0) > 0:
        tips.append(f"有 {memory['pending_count']} 条待审记忆候选可归档")

    grade = "healthy" if not tips else ("attention" if disk_free_gb >= 5.0 else "warning")
    return {
        "grade": grade,
        "probe": probe,
        "disk": {"free_gb": disk_free_gb, "total_gb": disk_total_gb},
        "tasks": tasks,
        "memory": memory,
        "tips": tips,
    }
