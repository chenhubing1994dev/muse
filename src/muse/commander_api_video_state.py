"""In-memory video-produce task state & SSE streaming extracted from muse.commander_api."""
from __future__ import annotations

from collections.abc import Iterator
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any


_TASK_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")
_MAX_VIDEO_PRODUCE_TASKS = 64


class _VideoProduceTaskState:
    """Thread-safe in-memory progress & SSE event log for a MuseCommander video-produce run."""

    def __init__(self, task_id: str, meta: dict[str, Any] | None = None) -> None:
        now = time.time()
        self.task_id = task_id
        self.plan_id = task_id
        self.meta: dict[str, Any] = dict(meta or {})
        self.status: str = "queued"
        self.stage: str = "queued"
        self.percent: int = 0
        self.message: str = "已提交至 MuseCommander 任务队列"
        self.elapsed_seconds: float = 0.0
        self.cache_hit: bool = False
        self.events: list[dict[str, Any]] = []
        self.production: dict[str, Any] | None = None
        self.error: str | None = None
        self.created_at: float = now
        self.updated_at: float = now
        self.started_mono: float = time.monotonic()
        self._lock = threading.Lock()
        self.cond = threading.Condition(self._lock)
        self._seq: int = 0

    def append_event(self, payload: dict[str, Any], *, event_type: str = "progress") -> dict[str, Any]:
        with self.cond:
            self._seq += 1
            elapsed = payload.get("elapsed_seconds")
            if not isinstance(elapsed, (int, float)):
                elapsed = round(max(0.0, time.monotonic() - self.started_mono), 3)
            pct = payload.get("percent", self.percent)
            pct_int = int(max(0, min(100, round(float(pct)))))
            stage = str(payload.get("stage") or self.stage)
            msg = str(payload.get("message") or "")
            hit = bool(payload.get("cache_hit", False))
            data: dict[str, Any] = {
                **payload,
                "task_id": self.task_id,
                "plan_id": self.plan_id,
                "stage": stage,
                "percent": pct_int,
                "message": msg,
                "elapsed_seconds": round(float(elapsed), 3),
                "cache_hit": hit,
            }
            record = {"id": self._seq, "event": event_type, "data": data}
            self.events.append(record)
            self.stage = stage
            self.percent = pct_int
            self.message = msg
            self.elapsed_seconds = round(float(elapsed), 3)
            self.cache_hit = hit
            if event_type == "done":
                self.status = "done"
                if isinstance(payload.get("production"), dict):
                    self.production = payload["production"]
            elif event_type == "error":
                self.status = "error"
                self.error = str(payload.get("error") or msg or "video production failed")
                if isinstance(payload.get("production"), dict):
                    self.production = payload["production"]
            else:
                if self.status == "queued":
                    self.status = "running"
            self.updated_at = time.time()
            self.cond.notify_all()
            return record

    def snapshot(self) -> dict[str, Any]:
        with self.cond:
            return {
                "task_id": self.task_id,
                "plan_id": self.plan_id,
                "status": self.status,
                "stage": self.stage,
                "percent": self.percent,
                "message": self.message,
                "elapsed_seconds": self.elapsed_seconds,
                "cache_hit": self.cache_hit,
                "events": [
                    {"id": ev["id"], "event": ev["event"], **ev["data"]}
                    for ev in self.events
                ],
                "production": self.production,
                "error": self.error,
                "sole_scheduler": "MuseCommander",
            }


_VIDEO_PRODUCE_LOCK = threading.Lock()
_VIDEO_PRODUCE_TASKS: dict[str, _VideoProduceTaskState] = {}


def _prune_video_produce_tasks_locked() -> None:
    if len(_VIDEO_PRODUCE_TASKS) <= _MAX_VIDEO_PRODUCE_TASKS:
        return
    ordered = sorted(_VIDEO_PRODUCE_TASKS.items(), key=lambda kv: kv[1].updated_at)
    for tid, st in ordered:
        if len(_VIDEO_PRODUCE_TASKS) <= _MAX_VIDEO_PRODUCE_TASKS:
            break
        if st.status in {"done", "error"}:
            _VIDEO_PRODUCE_TASKS.pop(tid, None)


def register_video_produce_task(task_id: str, *, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    if not _TASK_ID_RE.fullmatch(task_id):
        raise ValueError("invalid task_id")
    state = _VideoProduceTaskState(task_id, meta=meta)
    with _VIDEO_PRODUCE_LOCK:
        _VIDEO_PRODUCE_TASKS[task_id] = state
        _prune_video_produce_tasks_locked()
    return state.snapshot()


def _get_video_produce_state_obj(task_id: str) -> _VideoProduceTaskState | None:
    if not _TASK_ID_RE.fullmatch(task_id):
        return None
    with _VIDEO_PRODUCE_LOCK:
        return _VIDEO_PRODUCE_TASKS.get(task_id)


def append_video_produce_event(
    task_id: str,
    payload: dict[str, Any],
    *,
    event_type: str = "progress",
) -> dict[str, Any] | None:
    state = _get_video_produce_state_obj(task_id)
    if state is None:
        return None
    return state.append_event(payload, event_type=event_type)


def complete_video_produce_task(
    task_id: str,
    *,
    ok: bool,
    production: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any] | None:
    state = _get_video_produce_state_obj(task_id)
    if state is None:
        return None
    elapsed = round(max(0.0, time.monotonic() - state.started_mono), 3)
    if ok:
        return state.append_event(
            {
                "stage": "verify_and_done",
                "percent": 100,
                "message": "一次成片完成并通过校验",
                "elapsed_seconds": elapsed,
                "cache_hit": state.cache_hit,
                "production": production or {},
            },
            event_type="done",
        )
    return state.append_event(
        {
            "stage": state.stage or "error",
            "percent": state.percent,
            "message": str(error or "video production failed"),
            "elapsed_seconds": elapsed,
            "cache_hit": False,
            "error": str(error or "video production failed"),
            **({"production": production} if production is not None else {}),
        },
        event_type="error",
    )


def get_video_produce_task_state(task_id: str) -> dict[str, Any] | None:
    state = _get_video_produce_state_obj(task_id)
    return state.snapshot() if state is not None else None


def format_sse_frame(event_id: int, event_name: str, data: dict[str, Any]) -> str:
    payload_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {event_id}\nevent: {event_name}\ndata: {payload_json}\n\n"


def iter_video_produce_sse_frames(
    task_id: str,
    *,
    last_event_id: int = 0,
    heartbeat_interval: float = 5.0,
    max_duration: float = 300.0,
) -> Iterator[bytes]:
    """Yield UTF-8 SSE frames for a video-produce task with Last-Event-ID resume & heartbeats."""
    state = _get_video_produce_state_obj(task_id)
    if state is None:
        raise KeyError(task_id)

    cursor = max(0, int(last_event_id))
    hb = max(0.05, float(heartbeat_interval))
    deadline = time.monotonic() + max(0.5, float(max_duration))

    while True:
        with state.cond:
            pending = [ev for ev in state.events if ev["id"] > cursor]
            is_terminal = state.status in {"done", "error"}
            if not pending and not is_terminal:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                state.cond.wait(timeout=min(hb, remaining))
                pending = [ev for ev in state.events if ev["id"] > cursor]
                is_terminal = state.status in {"done", "error"}

        if pending:
            terminal_sent = False
            for ev in pending:
                yield format_sse_frame(ev["id"], ev["event"], ev["data"]).encode("utf-8")
                cursor = ev["id"]
                if ev["event"] in {"done", "error"}:
                    terminal_sent = True
            if terminal_sent:
                return
        elif is_terminal:
            return
        else:
            if time.monotonic() >= deadline:
                return
            yield b": keep-alive\n\n"


def _build_video_produce_http_payload(
    outcome: dict[str, Any],
    *,
    topic: str,
    platform: str,
    language: str,
    template_id: str | None,
    shot_source: str,
    color_grade: str | None,
    camera_easing: str,
    burn_ass_subtitles: bool,
) -> tuple[int, dict[str, Any]]:
    plan_id = str(outcome.get("plan_id") or "")
    if not outcome.get("ok"):
        step_errors = outcome.get("errors") or {}
        first_err = next(iter(step_errors.values()), "")
        return 422, {
            "api_version": 1,
            "error": first_err or f"video production failed at steps: {', '.join(outcome.get('failed_steps') or [])}",
            "production": {
                "ok": False,
                "plan_id": plan_id,
                "failed_steps": outcome.get("failed_steps") or [],
                "errors": step_errors,
                "statuses": outcome.get("statuses") or {},
            },
        }
    prod = outcome.get("product") or {}
    qa = outcome.get("qa") or {}
    qa_meta = qa.get("metadata") or {}
    duration_s = qa.get("duration_seconds") if qa.get("duration_seconds") is not None else qa_meta.get("duration_seconds")
    files_sha = prod.get("files_sha256") or {}
    return 201, {
        "api_version": 1,
        "production": {
            "ok": True,
            "plan_id": plan_id,
            "initiative_id": prod.get("initiative_id"),
            "version_id": prod.get("version_id"),
            "topic": topic,
            "platform": platform,
            "language": language,
            "template_id": template_id,
            "shot_source": shot_source,
            "color_grade": color_grade,
            "camera_easing": camera_easing,
            "burn_ass_subtitles": burn_ass_subtitles,
            "statuses": outcome.get("statuses") or {},
            "qa_passed": bool(qa.get("passed")),
            "duration_seconds": duration_s,
            "width": qa.get("width") or qa_meta.get("width"),
            "height": qa.get("height") or qa_meta.get("height"),
            "fps": qa.get("fps") or qa_meta.get("fps"),
            "audio_lufs": (qa.get("audio_quality") or {}).get("integrated_lufs"),
            "video_bytes": prod.get("video_bytes"),
            "zip_bytes": prod.get("zip_bytes"),
            "video_sha256": files_sha.get("video.mp4"),
            "zip_sha256": files_sha.get("product.zip"),
            "scene_sources": prod.get("scene_sources") or [],
            "dashboard_routes": prod.get("dashboard_routes") or {},
            "preview_url": f"/api/v1/commander/video-media?plan_id={plan_id}&version=0",
            "download_url": f"/api/v1/commander/video-media?plan_id={plan_id}&version=0&download=1",
        },
    }

