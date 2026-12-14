"""Live bridge connecting Muse's SQLite TaskQueue directly to Fascon's native `@jobs[4096]`
ABA-proof scheduler arena and O(1) `bump_arena @dag_scratch` dependency DAG validator.

All bridge operations fail open cleanly if the native DLL is disabled so SQLite remains
authoritative while live Commander traffic automatically populates `@jobs[4096]`.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import zlib
from collections import OrderedDict
from typing import Any, Sequence

from .fascon_core import FasconPipelineScheduler, load_fascon_core_lib

_BRIDGE_LOCK = threading.Lock()
_TASK_HANDLES: "OrderedDict[str, int]" = OrderedDict()
_MAX_MIRRORED_JOBS = 3600


def _ext_id_for_task(task_id: str) -> int:
    return int(zlib.crc32(task_id.encode("utf-8")) & 0xFFFFFFFF) or 1


def _evict_finished_if_needed() -> None:
    if len(_TASK_HANDLES) < _MAX_MIRRORED_JOBS:
        return
    to_drop: list[str] = []
    for tid, handle in _TASK_HANDLES.items():
        snap = FasconPipelineScheduler.inspect(handle)
        if snap is None or snap["state"] in ("done", "failed", "cancelled"):
            try:
                FasconPipelineScheduler.free(handle)
            except Exception:
                pass
            to_drop.append(tid)
        if len(_TASK_HANDLES) - len(to_drop) <= _MAX_MIRRORED_JOBS - 256:
            break
    for tid in to_drop:
        _TASK_HANDLES.pop(tid, None)


def validate_task_dependency_dag(
    connection: sqlite3.Connection,
    new_task_id: str,
    depends_on: Sequence[str],
) -> dict[str, Any] | None:
    """Validate the reachable dependency subgraph in Fascon's O(1) `bump_arena @dag_scratch`."""
    if not depends_on or load_fascon_core_lib() is None:
        return None
    node_to_idx: dict[str, int] = {new_task_id: 0}
    edges: list[tuple[int, int]] = []
    frontier: list[str] = list(depends_on)
    visited: set[str] = {new_task_id}

    for dep in depends_on:
        if dep not in node_to_idx:
            node_to_idx[dep] = len(node_to_idx)
        edges.append((node_to_idx[dep], 0))

    while frontier and len(node_to_idx) < 256 and len(edges) < 512:
        batch = [tid for tid in frontier if tid not in visited][:64]
        frontier = frontier[len(batch):]
        if not batch:
            continue
        visited.update(batch)
        placeholders = ",".join("?" for _ in batch)
        rows = connection.execute(
            f"SELECT id, depends_on_json FROM tasks WHERE id IN ({placeholders})",
            batch,
        ).fetchall()
        for row in rows:
            child_id = str(row["id"])
            child_idx = node_to_idx.get(child_id)
            if child_idx is None:
                continue
            raw = row["depends_on_json"]
            deps = [] if raw == "[]" else json.loads(raw)
            for parent_id in deps:
                if parent_id not in node_to_idx:
                    if len(node_to_idx) >= 256:
                        break
                    node_to_idx[parent_id] = len(node_to_idx)
                if len(edges) >= 512:
                    break
                edges.append((node_to_idx[parent_id], child_idx))
                if parent_id not in visited:
                    frontier.append(parent_id)

    return FasconPipelineScheduler.validate_dag(len(node_to_idx), edges)


def mirror_task_enqueued(task_id: str, *, priority: int = 50) -> int | None:
    """Mirror a newly enqueued Commander task into Fascon's `@jobs[4096]` arena."""
    if load_fascon_core_lib() is None:
        return None
    mapped_prio = max(1, min(10, (int(priority) // 10) + 1))
    with _BRIDGE_LOCK:
        if task_id in _TASK_HANDLES:
            return _TASK_HANDLES[task_id]
        try:
            _evict_finished_if_needed()
            handle = FasconPipelineScheduler.submit(
                _ext_id_for_task(task_id),
                priority=mapped_prio,
                initial_vruntime=max(0, (100 - int(priority)) * 10),
            )
            _TASK_HANDLES[task_id] = handle
            return handle
        except Exception:
            return None


def mirror_task_claimed(task_id: str) -> dict[str, Any] | None:
    """Advance a mirrored Commander task from QUEUED -> RUNNING inside `seq`."""
    if load_fascon_core_lib() is None:
        return None
    with _BRIDGE_LOCK:
        handle = _TASK_HANDLES.get(task_id)
        if handle is None:
            handle = mirror_task_enqueued_unlocked(task_id, priority=50)
        if handle is None:
            return None
        try:
            res = FasconPipelineScheduler.advance(handle, signal="advance")
            FasconPipelineScheduler.charge_running_vruntime(10)
            return res
        except Exception:
            return None


def mirror_task_enqueued_unlocked(task_id: str, *, priority: int = 50) -> int | None:
    mapped_prio = max(1, min(10, (int(priority) // 10) + 1))
    try:
        _evict_finished_if_needed()
        handle = FasconPipelineScheduler.submit(
            _ext_id_for_task(task_id),
            priority=mapped_prio,
            initial_vruntime=max(0, (100 - int(priority)) * 10),
        )
        _TASK_HANDLES[task_id] = handle
        return handle
    except Exception:
        return None


def mirror_task_finished(task_id: str, *, status: str) -> dict[str, Any] | None:
    """Advance a mirrored Commander task to DONE / FAILED / CANCELLED / PAUSED."""
    if load_fascon_core_lib() is None:
        return None
    with _BRIDGE_LOCK:
        handle = _TASK_HANDLES.get(task_id)
        if handle is None:
            return None
        try:
            if status == "succeeded":
                res: dict[str, Any] | None = None
                for _ in range(8):
                    res = FasconPipelineScheduler.advance(handle, signal="advance")
                    if res.get("completed") or not res.get("ok"):
                        break
                return res
            if status == "failed":
                return FasconPipelineScheduler.advance(handle, signal="fail")
            if status == "cancelled":
                return FasconPipelineScheduler.advance(handle, signal="cancel")
            if status == "waiting_approval":
                return FasconPipelineScheduler.advance(handle, signal="pause")
            return None
        except Exception:
            return None


def bridge_stats() -> dict[str, Any]:
    with _BRIDGE_LOCK:
        tracked = len(_TASK_HANDLES)
    return {"tracked_tasks": tracked, "max_mirrored_jobs": _MAX_MIRRORED_JOBS}
