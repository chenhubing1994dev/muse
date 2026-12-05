"""Muse-native Chinese talking-head cut workbench.

The upstream Chengfeng VideoCut project is not vendored or imported. This adapter
uses its transcript-aligned review/workbench concept while keeping execution local
through Muse's existing FFmpeg, TaskQueue and InitiativeStore boundaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from muse.initiative_engine import InitiativeStore
from muse.task_queue import TaskQueue
from .rendering import (
    VideoRenderError, finalize_product_package, probe_media,
    safe_workspace_output_path,
    render_video_segments, verify_video,
)


class VideoAdapterError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_regular_file(value: str | Path, label: str) -> Path:
    path = Path(value).expanduser()
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
        raise VideoAdapterError(f"{label} path must not contain symlinks")
    if not path.is_file():
        raise FileNotFoundError(f"{label} does not exist: {path}")
    return path.resolve(strict=True)


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _review_digest(plan: dict[str, Any]) -> str:
    bound = {key: value for key, value in plan.items()
             if key not in {"human_approved", "review_status", "approval"}}
    canonical = json.dumps(bound, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _timestamp(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    whole, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole:02d},{millis:03d}"


def _write_srt(path: Path, segments: list[dict[str, Any]]) -> int:
    cues = []
    for item in segments:
        start, end, text = float(item["start"]), float(item["end"]), str(item["text"]).strip()
        if text and end > start:
            cues.append(f"{len(cues) + 1}\n{_timestamp(start)} --> {_timestamp(end)}\n{text}")
    if not cues:
        raise VideoAdapterError("approved transcript produced no valid subtitle cues")
    path.write_text("\n\n".join(cues) + "\n", encoding="utf-8-sig")
    return len(cues)


def _merge_intervals(intervals: list[tuple[float, float]], duration: float) -> list[tuple[float, float]]:
    bounded = sorted((max(0.0, a), min(duration, b)) for a, b in intervals if b > a)
    merged: list[list[float]] = []
    for start, end in bounded:
        if end <= start:
            continue
        if merged and start <= merged[-1][1] + 0.04:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(a, b) for a, b in merged]


def _keep_intervals(duration: float, cuts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in _merge_intervals(cuts, duration):
        if start - cursor >= 0.12:
            keep.append((cursor, start))
        cursor = max(cursor, end)
    if duration - cursor >= 0.12:
        keep.append((cursor, duration))
    if not keep:
        raise VideoAdapterError("approved cuts would remove the entire video")
    return keep


def _retime_segments(segments: list[dict[str, Any]], keep: list[tuple[float, float]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    offset = 0.0
    for keep_start, keep_end in keep:
        for segment in segments:
            start, end = float(segment["start"]), float(segment["end"])
            left, right = max(start, keep_start), min(end, keep_end)
            if right - left >= 0.08:
                result.append({"start": round(offset + left - keep_start, 3),
                               "end": round(offset + right - keep_start, 3),
                               "text": str(segment["text"]).strip()})
        offset += keep_end - keep_start
    result.sort(key=lambda item: (item["start"], item["end"]))
    return result


class ChengfengVideoCutAdapter:
    """Transcript-first adapter with a local FFmpeg fallback and explicit QA."""

    adapter_id = "chengfeng-videocut"
    WORKER_ID = "muse-video-cut"

    def __init__(
        self,
        workspace: str | Path,
        *,
        ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None,
        asr_model_dir: str | Path | None = None,
        runner: Callable[..., Any] = subprocess.run,
    ) -> None:
        self.workspace = Path(workspace).resolve()
        if not self.workspace.is_dir():
            raise ValueError("workspace must be an existing directory")
        self.ffmpeg = ffmpeg_path or shutil.which("ffmpeg")
        self.ffprobe = ffprobe_path or shutil.which("ffprobe")
        self.asr_model_dir = Path(asr_model_dir).resolve() if asr_model_dir else None
        self.runner = runner

    def _model_dir(self, language: str) -> Path:
        if self.asr_model_dir is not None:
            return self.asr_model_dir
        name = "whisper-small-cantonese" if language == "cantonese" else "whisper-large-v3"
        return self.workspace / "models" / name

    def detect_available(self, *, language: str = "cantonese") -> dict[str, Any]:
        if language not in {"cantonese", "mandarin"}:
            raise ValueError("language must be cantonese or mandarin")
        try:
            import importlib.util
            asr_runtime = importlib.util.find_spec("faster_whisper") is not None
        except (ImportError, ValueError):
            asr_runtime = False
        model_dir = self._model_dir(language)
        model_present = model_dir.is_dir() and not model_dir.is_symlink()
        components = {
            "ffmpeg": {"available": bool(self.ffmpeg), "path": self.ffmpeg},
            "ffprobe": {"available": bool(self.ffprobe), "path": self.ffprobe},
            "faster_whisper": {"available": asr_runtime},
            "local_asr_model": {"available": model_present, "path": str(model_dir)},
            "chengfeng_upstream_process": {
                "available": False,
                "reason": "upstream process not installed/configured; Muse-native FFmpeg fallback is used",
            },
        }
        required = ("ffmpeg", "ffprobe", "faster_whisper", "local_asr_model")
        missing = [name for name in required if not components[name]["available"]]
        return {
            "adapter_id": self.adapter_id,
            "status": "available" if not missing else "degraded",
            "execution_mode": "muse_native_local",
            "language": language,
            "components": components,
            "missing_required": missing,
            "degradation": "chengfeng upstream is unavailable; no external code is loaded" if not components["chengfeng_upstream_process"]["available"] else None,
        }

    def _probe(self, video: Path) -> dict[str, Any]:
        try:
            return probe_media(self.ffprobe, self.runner, video)
        except VideoRenderError as exc:
            raise VideoAdapterError(str(exc)) from exc
    def _extract_audio(self, source: Path, audio: Path) -> None:
        if not self.ffmpeg:
            raise VideoAdapterError("ffmpeg is missing")
        result = self.runner(
            [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
             "-c:a", "pcm_s16le", str(audio)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=600, check=False,
        )
        if result.returncode != 0 or not audio.is_file() or audio.stat().st_size <= 44:
            raise VideoAdapterError("audio extraction failed: " + str((result.stderr or "")[-600:]))

    def _transcribe_audio(self, audio: Path, language: str) -> dict[str, Any]:
        model_dir = self._model_dir(language)
        if language == "cantonese":
            from muse.cantonese_asr import transcribe_cantonese
            result = transcribe_cantonese(audio, model_dir=model_dir, device="cpu", compute_type="int8")
            return {"engine": result["engine"], "model_repo": result["model_repo"],
                    "model_revision": result["model_revision"], "transcript": result["transcript"],
                    "segments": result["segments"], "audio_sha256": result["audio_sha256"]}
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise VideoAdapterError("faster-whisper is not installed for local Mandarin ASR") from exc
        if not model_dir.is_dir() or model_dir.is_symlink():
            raise VideoAdapterError(f"local Mandarin model is missing: {model_dir}")
        model = WhisperModel(str(model_dir), device="cpu", compute_type="int8", local_files_only=True)
        raw, info = model.transcribe(str(audio), language="zh", word_timestamps=True, vad_filter=False)
        segments = []
        for item in raw:
            text = str(item.text).strip()
            if text:
                segments.append({"start": float(item.start), "end": float(item.end), "text": text,
                                 "words": [{"start": float(w.start), "end": float(w.end), "text": str(w.word)}
                                           for w in (getattr(item, "words", None) or [])]})
        transcript = "".join(x["text"] for x in segments).strip()
        if not transcript:
            raise VideoAdapterError("local Mandarin ASR returned an empty transcript")
        return {"engine": "faster-whisper-local", "model_repo": "local-model",
                "model_revision": "local-unpinned-user-model", "language": getattr(info, "language", "zh"),
                "transcript": transcript, "segments": segments, "audio_sha256": _sha256(audio)}

    def _silence_suggestions(self, audio: Path, duration: float) -> list[dict[str, Any]]:
        if not self.ffmpeg:
            raise VideoAdapterError("ffmpeg is missing")
        result = self.runner(
            [self.ffmpeg, "-hide_banner", "-nostdin", "-i", str(audio),
             "-af", "silencedetect=noise=-35dB:d=0.7", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300, check=False,
        )
        if result.returncode != 0:
            raise VideoAdapterError("FFmpeg silence detection failed")
        starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", result.stderr or "")]
        ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", result.stderr or "")]
        suggestions = []
        for index, start in enumerate(starts):
            end = ends[index] if index < len(ends) else duration
            if end - start >= 0.7:
                left, right = max(0.0, start - 0.08), min(duration, end + 0.08)
                if right - left >= 0.25:
                    suggestions.append({"id": f"pause-{index + 1}", "start": round(left, 3),
                                        "end": round(right, 3), "reason": "long_pause",
                                        "selected": True})
        return suggestions

    def plan(self, input_video: str, *, job_dir: str, language: str = "cantonese") -> dict[str, Any]:
        available = self.detect_available(language=language)
        if available["missing_required"]:
            raise VideoAdapterError("missing required local components: " + ", ".join(available["missing_required"]))
        source = _safe_regular_file(input_video, "input video")
        source_probe = self._probe(source)
        directory = Path(job_dir).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        if directory.is_symlink():
            raise VideoAdapterError("job directory must not be a symlink")
        source_copy = directory / "source.mp4"
        if source != source_copy.resolve():
            shutil.copy2(source, source_copy)
        audio = directory / "audio.wav"
        self._extract_audio(source_copy, audio)
        asr = self._transcribe_audio(audio, language)
        segments = asr.get("segments")
        if not isinstance(segments, list) or not segments:
            raise VideoAdapterError("ASR returned no timestamped segments")
        for segment in segments:
            start, end = segment.get("start"), segment.get("end")
            if (isinstance(start, bool) or not isinstance(start, (int, float))
                    or isinstance(end, bool) or not isinstance(end, (int, float))
                    or not math.isfinite(start) or not math.isfinite(end)
                    or start < 0 or end <= start or end > source_probe["duration"] + 0.25):
                raise VideoAdapterError("ASR returned invalid or out-of-range timestamps")
        suggestions = self._silence_suggestions(audio, source_probe["duration"])
        filler = re.compile(r"(?:呃|嗯|啊{2,}|即係|就是那个|那个)")
        for index, segment in enumerate(segments):
            text = str(segment.get("text", "")).strip()
            if filler.search(text):
                suggestions.append({"id": f"filler-{index + 1}", "start": float(segment["start"]),
                                    "end": float(segment["end"]), "reason": "possible_filler_or_misstatement",
                                    "selected": False})
            if index and text and text == str(segments[index - 1].get("text", "")).strip():
                suggestions.append({"id": f"repeat-{index + 1}", "start": float(segment["start"]),
                                    "end": float(segment["end"]), "reason": "repeated_phrase",
                                    "selected": False})
        plan = {
            "schema_version": 1, "adapter_id": self.adapter_id, "status": "awaiting_human_review",
            "language": language, "source_path": str(source_copy), "source_sha256": _sha256(source_copy),
            "source_duration_seconds": source_probe["duration"], "audio_path": str(audio),
            "audio_sha256": _sha256(audio), "asr": {k: v for k, v in asr.items() if k != "segments"},
            "transcript": asr["transcript"], "segments": segments,
            "cut_suggestions": suggestions, "review_status": "pending",
            "human_approved": False, "approval": None,
            "upstream_fallback": "chengfeng-videocut process unavailable; Muse-native local FFmpeg adapter selected",
        }
        _write_json(directory / "review.json", plan)
        return plan

    def execute(self, plan: dict[str, Any], *, output_video: str, approval: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(approval, dict) or approval.get("decision") != "approved":
            raise PermissionError("Muse TaskQueue approval is required before rendering")
        if plan.get("human_approved") is not True or plan.get("review_status") != "approved":
            raise PermissionError("the timestamped transcript and cut suggestions have not been human-approved")
        source = _safe_regular_file(plan.get("source_path", ""), "planned source video")
        output = Path(output_video).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        duration = float(plan["source_duration_seconds"])
        if output.exists() or output.is_symlink():
            if output.is_symlink() or not output.is_file():
                raise VideoAdapterError("existing render path is not a regular file")
            subtitle = output.with_name("subtitles.srt")
            if not subtitle.is_file() or subtitle.is_symlink():
                raise VideoAdapterError("interrupted render has no matching subtitle sidecar")
            selected_existing = [x for x in plan["cut_suggestions"] if x.get("selected") is True]
            cuts_existing = _merge_intervals(
                [(float(x["start"]), float(x["end"])) for x in selected_existing], duration,
            )
            keep_existing = _keep_intervals(duration, cuts_existing)
            retimed_existing = _retime_segments(plan["segments"], keep_existing)
            qa_existing = self.verify(str(source), str(output), plan=plan)
            qa_existing["subtitle_cue_count"] = len(retimed_existing)
            qa_existing["subtitle_max_end_seconds"] = max(
                (x["end"] for x in retimed_existing), default=0.0,
            )
            qa_existing["subtitle_out_of_bounds_count"] = sum(
                x["end"] > qa_existing["ffprobe"]["output_duration_seconds"] + 0.05
                for x in retimed_existing
            )
            if qa_existing["subtitle_out_of_bounds_count"]:
                raise VideoAdapterError("recovered subtitle timing exceeds rendered video duration")
            return {
                "status": "completed", "video_path": str(output), "video_sha256": _sha256(output),
                "subtitle_path": str(subtitle), "subtitle_sha256": _sha256(subtitle),
                "cut_intervals": cuts_existing, "keep_intervals": keep_existing, "qa": qa_existing,
            }
        selected = [item for item in plan["cut_suggestions"] if item.get("selected") is True]
        cuts = _merge_intervals([(float(x["start"]), float(x["end"])) for x in selected], duration)
        keep = _keep_intervals(duration, cuts)
        retimed = _retime_segments(plan["segments"], keep)
        try:
            result = render_video_segments(
                source, output, ffmpeg=self.ffmpeg, ffprobe=self.ffprobe,
                cuts=cuts, subtitle_segments=retimed, runner=self.runner,
                audio_fade_ms=0, max_av_delta_seconds=0.25,
            )
        except VideoRenderError as exc:
            raise VideoAdapterError(str(exc)) from exc
        result["qa"]["subtitle_out_of_bounds_count"] = 0
        return result

    def verify(self, input_video: str, output_video: str, *, plan: dict[str, Any]) -> dict[str, Any]:
        source = _safe_regular_file(input_video, "source video")
        output = _safe_regular_file(output_video, "rendered video")
        try:
            return verify_video(
                source, output, ffmpeg=self.ffmpeg, ffprobe=self.ffprobe,
                runner=self.runner, max_av_delta_seconds=0.25,
            )
        except VideoRenderError as exc:
            raise VideoAdapterError(str(exc)) from exc


def _task_approval(queue: TaskQueue, task: dict[str, Any]) -> dict[str, Any]:
    payload = task.get("payload", {})
    approval = payload.get("_approval") if isinstance(payload, dict) else None
    events = queue.events(task["id"], limit=200)
    decisions = [x for x in events if x.get("event_type") == "human.decision"
                 and isinstance(x.get("payload"), dict) and x["payload"].get("decision") == "approved"]
    if task.get("status") not in {"queued", "running"} or not approval or not decisions:
        raise PermissionError("task is not approved by Muse's human approval mechanism")
    decision = decisions[-1]
    if not queue.approval_timestamp_matches_event(approval.get("approved_at"), decision.get("created_at")):
        raise PermissionError("TaskQueue approval metadata does not match its human decision event")
    review_path = Path(payload.get("review_path", ""))
    try:
        review = json.loads(review_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise PermissionError("approved review package is missing or unreadable") from exc
    actual_hash = _review_digest(review)
    bound_hash = decision.get("payload", {}).get("payload_hash")
    if payload.get("_approved") is not True:
        raise PermissionError("TaskQueue approval marker is missing")
    if bound_hash is None:
        bound_hash = payload.get("review_sha256")
    if not isinstance(bound_hash, str) or actual_hash != bound_hash:
        raise PermissionError("review package changed after human approval; request a fresh decision")
    return {"decision": "approved", "approved_by": approval.get("approved_by"),
            "approved_at": approval.get("approved_at"), "event_id": decision.get("event_id"),
            "review_sha256": actual_hash}


def prepare_talking_head_job(
    workspace: str | Path, database: str | Path, input_video: str | Path, *,
    language: str = "cantonese", asr_model_dir: str | Path | None = None,
    adapter: ChengfengVideoCutAdapter | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    if not root.is_dir():
        raise ValueError("workspace must be an existing directory")
    source = _safe_regular_file(input_video, "input video")
    input_hash = _sha256(source)
    idempotency_key = f"muse-talking-head:{input_hash}:{language}"
    with TaskQueue(database) as queue:
        existing = queue.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return {"status": "existing", "task": existing}
    initiative_db = root / "data" / "initiatives" / "muse.sqlite3"
    with InitiativeStore(initiative_db) as initiatives:
        initiative = initiatives.propose(
            f"口播剪辑 · {input_hash[:12]}", kind="creative_output",
            creator_value="人工确认后输出口播剪辑成片",
            concept=f"基于本地视频 {input_hash[:12]} 的逐字稿校对与剪辑建议",
            first_step="本地抽音、ASR、字幕校对和停顿/口误剪切建议",
            expected_output="人工批准的 MP4、字幕、QA 报告与产品 ZIP",
            inspiration_refs=(f"sha256:{input_hash}",), priority=70,
        )
    job_dir = root / "data" / "video_talking_head_jobs" / input_hash[:20]
    engine = adapter or ChengfengVideoCutAdapter(root, asr_model_dir=asr_model_dir)
    plan = engine.plan(str(source), job_dir=str(job_dir), language=language)
    plan["initiative_id"] = initiative["id"]
    plan["input_sha256"] = input_hash
    review_path = job_dir / "review.json"
    _write_json(review_path, plan)
    review_sha256 = _review_digest(plan)
    with TaskQueue(database) as queue:
        task = queue.enqueue(
            f"口播剪辑待人工审批：{source.name[:80]}（{len(plan['segments'])} 段字幕，{len(plan['cut_suggestions'])} 项剪切建议）",
            {"kind": "video_talking_head_cut", "adapter_id": engine.adapter_id,
             "initiative_id": initiative["id"], "input_sha256": input_hash,
             "job_dir": str(job_dir), "review_path": str(review_path), "review_sha256": review_sha256,
             "source_path": str(plan["source_path"]), "language": language},
            priority=75, recovery_policy="retry", idempotency_key=idempotency_key,
            require_approval=True, workload_class="media", estimated_seconds=900,
        )
    recipe = hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    with InitiativeStore(initiative_db) as initiatives:
        try:
            initiatives.start_video_attempt(
                task["id"], mode="local_assets", initiative_id=initiative["id"],
                approval_task_id=task["id"], recipe_sha256=recipe,
            )
        except ValueError:
            if initiatives.get_video_attempt(task["id"]) is None:
                raise
    return {"status": "waiting_approval", "task": task, "initiative_id": initiative["id"],
            "review_path": str(review_path), "transcript": plan["transcript"],
            "segment_count": len(plan["segments"]), "cut_suggestions": plan["cut_suggestions"],
            "availability": engine.detect_available(language=language)}


def decide_talking_head_job(
    database: str | Path, task_id: str, *, decision: str, actor: str, reason: str = "",
) -> dict[str, Any]:
    with TaskQueue(database) as queue:
        task = queue.get(task_id)
        if task is None or task.get("payload", {}).get("kind") != "video_talking_head_cut":
            raise KeyError("talking-head task not found")
        if decision == "approved" and (
            not isinstance(actor, str) or not actor.startswith(('user:', 'human:')) or not actor.split(':', 1)[1].strip()
        ):
            raise PermissionError("approval requires an explicit user: or human: identity")
        if decision == "approved":
            review_path = Path(task["payload"]["review_path"])
            review = json.loads(review_path.read_text(encoding="utf-8"))
            payload_hash = _review_digest(review)
            updated = queue.approve(task_id, approved_by=actor, payload_hash=payload_hash)
        elif decision == "rejected":
            updated = queue.cancel(task_id, cancelled_by=actor, reason=reason or "talking-head edit rejected")
            queue.record_human_decision(
                task_id, decision="rejected", actor=actor if actor.startswith(("user:", "human:")) else "user:" + actor,
                confirmation="REJECT", source="muse-video-talking-head",
            )
        else:
            raise ValueError("decision must be approved or rejected")
        return {"task_id": task_id, "status": updated["status"], "decision": decision}


def render_approved_talking_head_job(
    workspace: str | Path, database: str | Path, task_id: str, *,
    adapter: ChengfengVideoCutAdapter | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    with TaskQueue(database) as queue:
        pending = queue.get(task_id)
        if pending is None or pending.get("payload", {}).get("kind") != "video_talking_head_cut":
            raise KeyError("talking-head task not found")
        _task_approval(queue, pending)
        payload = pending["payload"]
        initiative_id = payload.get("initiative_id")
        if not isinstance(initiative_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", initiative_id):
            raise VideoRenderError("product initiative id is not a safe path component")
        products_root = safe_workspace_output_path(root, root / "data" / "products", "product root")
        safe_workspace_output_path(root, products_root / initiative_id, "product initiative")
        claimed = queue.claim_next(worker_id=ChengfengVideoCutAdapter.WORKER_ID, task_id=task_id)
        if claimed is None:
            raise RuntimeError("approved task could not be claimed by the Muse queue")
    payload = claimed["payload"]
    review_path = Path(payload["review_path"])
    plan = json.loads(review_path.read_text(encoding="utf-8"))
    with TaskQueue(database) as queue:
        approval = _task_approval(queue, claimed)
    recipe = hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    with InitiativeStore(root / "data" / "initiatives" / "muse.sqlite3") as initiatives:
        if initiatives.get_video_attempt(task_id) is None:
            initiatives.start_video_attempt(
                task_id, mode="local_assets", initiative_id=payload["initiative_id"],
                approval_task_id=task_id, recipe_sha256=recipe,
            )
    plan["human_approved"] = True
    plan["review_status"] = "approved"
    plan["approval"] = approval
    _write_json(review_path, plan)
    engine = adapter or ChengfengVideoCutAdapter(root)
    output = Path(payload["job_dir"]) / "rendered.mp4"
    try:
        result = engine.execute(plan, output_video=str(output), approval=approval)
        initiative_id = payload["initiative_id"]
        product_version = hashlib.sha256(
            (result["video_sha256"] + result["subtitle_sha256"] + task_id).encode("utf-8")
        ).hexdigest()[:20]
        product_dir = safe_workspace_output_path(
            root, products_root / initiative_id / product_version, "product destination",
        )
        staging = safe_workspace_output_path(
            root, product_dir.parent / f".staging-{task_id}", "product staging",
        )
        product_dir.parent.mkdir(parents=True, exist_ok=True)
        if staging.exists():
            if staging.is_symlink() or not staging.is_dir():
                raise VideoAdapterError("product staging path is unsafe")
            shutil.rmtree(staging)
        staging.mkdir()
        readme = (
            "# Muse 中文口播剪辑产品\n\n"
            f"- Task: {task_id}\n- Approval: {approval['approved_by']} at {approval['approved_at']}\n"
            f"- Source SHA-256: {payload['input_sha256']}\n- Video SHA-256: {result['video_sha256']}\n"
            "- Render path: Muse-native FFmpeg; the optional Chengfeng upstream process was unavailable.\n"
        )
        (staging / "README.md").write_text(readme, encoding="utf-8")
        shutil.copy2(output, staging / "video.mp4")
        shutil.copy2(result["subtitle_path"], staging / "subtitles.srt")
        shutil.copy2(review_path, staging / "review.json")
        qa_job_path = Path(payload["job_dir"]) / "qa-report.json"
        _write_json(qa_job_path, result["qa"])
        shutil.copy2(qa_job_path, staging / "qa-report.json")
        try:
            manifest, files = finalize_product_package(
                staging, product_dir,
                manifest_base={
                    "schema_version": 1, "initiative_id": initiative_id,
                    "version_id": product_version, "product_kind": "video_talking_head",
                    "title": Path(payload["source_path"]).stem + " · 口播剪辑",
                    "status": "testing", "generated_at": datetime.now(timezone.utc).isoformat(),
                    "builder_version": 1, "video_metadata": result["qa"]["ffprobe"],
                    "quality_gate": {"status": "passed"}, "task_id": task_id,
                    "approval": approval,
                },
            )
        except VideoRenderError as exc:
            raise VideoAdapterError(str(exc)) from exc
        manifest_path = product_dir / "manifest.json"
        from muse.status_api import _verified_product_files
        _verified_product_files(root / "data" / "products", initiative_id, product_version)
        package_sha = files["product.zip"]
        with InitiativeStore(root / "data" / "initiatives" / "muse.sqlite3") as initiatives:
            initiatives.record_product_artifact(
                initiative_id, relative_path=product_dir.relative_to(root).as_posix(),
                package_sha256=package_sha, validated=True,
                artifact_metadata={"task_id": task_id, "video_sha256": files["video.mp4"],
                                   "adapter_id": engine.adapter_id},
            )
            initiatives.complete_video_attempt(
                task_id, initiative_id=initiative_id, product_id=initiative_id,
                version_id=product_version, mp4_sha256=files["video.mp4"],
                package_sha256=package_sha, manifest_sha256=_sha256(manifest_path),
            )
        with TaskQueue(database) as queue:
            finished = queue.finish(task_id, status="succeeded", worker_id=ChengfengVideoCutAdapter.WORKER_ID,
                                    result={"initiative_id": initiative_id, "version_id": product_version,
                                            "download_path": f"/api/v1/products/{initiative_id}/{product_version}/download",
                                            "video_path": f"/api/v1/products/{initiative_id}/{product_version}/video",
                                            "qa": result["qa"]})
        return {"status": "completed", "task": finished, "product": manifest,
                "download_path": f"/api/v1/products/{initiative_id}/{product_version}/download",
                "video_path": f"/api/v1/products/{initiative_id}/{product_version}/video"}
    except Exception as exc:
        with TaskQueue(database) as queue:
            queue.finish(task_id, status="failed", worker_id=ChengfengVideoCutAdapter.WORKER_ID,
                         result={"error_code": "video.talking_head_render_failed",
                                 "failure_category": "execution", "retryable": True,
                                 "recovery_guidance": "Retry through Muse Commander after resolving the reported local component or media error.",
                                 "exception_type": type(exc).__name__})
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Muse local Chinese talking-head edit workbench")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--database", required=True, help="Path to Muse's existing TaskQueue database")
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--input", required=True)
    prepare.add_argument("--language", choices=("cantonese", "mandarin"), default="cantonese")
    prepare.add_argument("--asr-model-dir")
    for command in ("approve", "reject", "render", "status", "verify"):
        item = sub.add_parser(command)
        item.add_argument("--task-id", required=True)
        if command in {"approve", "reject"}:
            item.add_argument("--actor", required=True)
            item.add_argument("--reason", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            result = prepare_talking_head_job(args.workspace, args.database, args.input,
                                              language=args.language, asr_model_dir=args.asr_model_dir)
        elif args.command in {"approve", "reject"}:
            result = decide_talking_head_job(args.database, args.task_id,
                                             decision="approved" if args.command == "approve" else "rejected",
                                             actor=args.actor, reason=args.reason)
        elif args.command == "render":
            result = render_approved_talking_head_job(args.workspace, args.database, args.task_id)
        elif args.command == "status":
            with TaskQueue(args.database) as queue:
                task = queue.get(args.task_id)
            if task is None:
                raise KeyError(args.task_id)
            result = {"task_id": args.task_id, "status": task["status"],
                      "approval": task["payload"].get("_approval"), "kind": task["payload"].get("kind")}
        else:
            with TaskQueue(args.database) as queue:
                task = queue.get(args.task_id)
                if task is None:
                    raise KeyError(args.task_id)
                payload = task["payload"]
            if task["status"] != "succeeded":
                raise PermissionError("task has no completed output to verify")
            report = Path(payload["job_dir"]) / "qa-report.json"
            if not report.is_file():
                product_root = Path(args.workspace).resolve() / "data" / "products" / payload["initiative_id"]
                if product_root.is_dir():
                    report = next(product_root.glob("*/qa-report.json"), report)
            result = json.loads(report.read_text(encoding="utf-8"))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "blocked" if isinstance(exc, (PermissionError, FileNotFoundError)) else "failed",
                          "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
