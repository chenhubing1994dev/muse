"""Clean-room Muse-native Herk Edit Kit method adapter.

The Herk upstream application is not installed or imported. Muse independently
implements conservative transcript-aligned review suggestions and delegates
scheduling, approvals, recovery and product accounting to existing Muse stores.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from muse.initiative_engine import InitiativeStore
from muse.task_queue import TaskQueue
from .base import VideoAdapter
from .rendering import (
    VideoRenderError,
    finalize_product_package,
    keep_intervals,
    probe_media,
    render_video_segments,
    retime_word_segments,
    safe_media_file,
    safe_workspace_output_path,
    sha256_file,
    validate_non_overlapping_cuts,
    verify_product_package,
    verify_video,
)


class HerkEditKitError(RuntimeError):
    """Herk-style review or local FFmpeg execution failed."""


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _review_digest(package: dict[str, Any]) -> str:
    bound = {
        key: value for key, value in package.items()
        if key not in {"review_sha256", "approval"}
    }
    canonical = json.dumps(bound, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _normalize_token(value: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:'\"“”‘’（）()\[\]{}]+", "", value).casefold()


def _timestamped_words(segments: list[dict[str, Any]], duration: float) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for segment in segments:
        segment_words = segment.get("words")
        if not isinstance(segment_words, list) or not segment_words:
            raise HerkEditKitError("Herk review requires local ASR word-level timestamps")
        for word in segment_words:
            if not isinstance(word, dict):
                raise HerkEditKitError("ASR word record is invalid")
            start, end, text = word.get("start"), word.get("end"), word.get("text")
            if (
                isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not isinstance(text, str) or not text.strip()
                or not math.isfinite(float(start)) or not math.isfinite(float(end))
                or start < 0 or end <= start or end > duration + 0.001
            ):
                raise HerkEditKitError("ASR returned an invalid or out-of-range word timestamp")
            words.append({"start": float(start), "end": float(end), "text": text.strip()})
    words.sort(key=lambda item: (item["start"], item["end"]))
    for left, right in zip(words, words[1:]):
        if right["start"] < left["end"] - 0.001:
            raise HerkEditKitError("ASR word timestamps overlap; refusing unsafe cut suggestions")
    return words

def _srt_seconds(value: str) -> float:
    match = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})", value)
    if not match:
        raise HerkEditKitError("subtitle timestamp is malformed")
    hours, minutes, seconds, milliseconds = (int(item) for item in match.groups())
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000.0


def _verify_srt_file(path: Path, expected: list[dict[str, Any]]) -> int:
    if path.is_symlink() or not path.is_file():
        raise HerkEditKitError("rendered subtitle sidecar is missing or unsafe")
    content = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
    blocks = [block for block in content.split("\n\n") if block.strip()]
    if len(blocks) != len(expected):
        raise HerkEditKitError("subtitle cue count differs from the word-timestamp mapping")
    for block, cue in zip(blocks, expected):
        lines = block.splitlines()
        if len(lines) < 3 or not lines[0].strip().isdigit():
            raise HerkEditKitError("subtitle cue structure is malformed")
        timing = re.fullmatch(r"(.+) --> (.+)", lines[1].strip())
        if not timing:
            raise HerkEditKitError("subtitle cue timing line is malformed")
        actual_start = _srt_seconds(timing.group(1))
        actual_end = _srt_seconds(timing.group(2))
        expected_text = str(cue["text"])
        actual_text = "\n".join(lines[2:])
        if (
            abs(actual_start - float(cue["start"])) > 0.0011
            or abs(actual_end - float(cue["end"])) > 0.0011
            or actual_text != expected_text
        ):
            raise HerkEditKitError("subtitle timing/text differs from original word timestamps")
    return len(blocks)



class HerkEditKitAdapter(VideoAdapter):
    adapter_id = "herk-edit-kit"
    WORKER_ID = "muse-video-herk-edit"
    FILLERS = {"呃", "嗯", "啊", "呃呃", "嗯嗯"}
    CORRECTION_MARKERS = {"我講錯", "講錯", "講錯咗", "更正", "我說錯", "說錯"}
    BROLL_KEYWORDS = {
        "產品": "插入產品實物或產品介面特寫，作為講解畫面的輔助鏡頭",
        "數據": "插入相關數據圖表或來源截圖，保留來源標註",
        "流程": "插入流程步驟示意圖，突出目前講解的步驟",
        "示範": "插入實際操作畫面，與旁白時間點對齊",
        "工具": "插入工具介面或操作特寫，不生成或下載素材",
        "效果": "插入前後對比或結果畫面，避免無來源的數字",
    }

    def __init__(
        self, workspace: str | Path, *, ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None, asr_model_dir: str | Path | None = None,
        asr_transcriber: Callable[[Path, str], dict[str, Any]] | None = None,
        runner: Callable[..., Any] = subprocess.run,
    ) -> None:
        self.workspace = Path(workspace).resolve()
        if not self.workspace.is_dir():
            raise ValueError("workspace must be an existing directory")
        self.ffmpeg = ffmpeg_path or shutil.which("ffmpeg")
        self.ffprobe = ffprobe_path or shutil.which("ffprobe")
        self.asr_model_dir = Path(asr_model_dir).resolve() if asr_model_dir else None
        self.asr_transcriber = asr_transcriber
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
            faster_whisper = importlib.util.find_spec("faster_whisper") is not None
        except (ImportError, ValueError):
            faster_whisper = False
        model_dir = self._model_dir(language)
        model_present = model_dir.is_dir() and not model_dir.is_symlink()
        upstream_executable = shutil.which("herk-edit-kit")
        components = {
            "ffmpeg": {"available": bool(self.ffmpeg), "path": self.ffmpeg},
            "ffprobe": {"available": bool(self.ffprobe), "path": self.ffprobe},
            "faster_whisper": {"available": faster_whisper},
            "local_asr_model": {"available": model_present, "path": str(model_dir)},
            "herk_upstream_process": {
                "available": bool(upstream_executable),
                "path": upstream_executable,
                "reason": None if upstream_executable else "上游未安装，使用 Muse-native 降级实现",
            },
        }
        missing = [
            key for key in ("ffmpeg", "ffprobe")
            if not components[key]["available"]
        ]
        if self.asr_transcriber is None:
            missing.extend(
                key for key in ("faster_whisper", "local_asr_model")
                if not components[key]["available"]
            )
        return {
            "adapter_id": self.adapter_id,
            "status": "available" if not missing else "degraded",
            "execution_mode": "muse_native_local_fallback",
            "fallback_notice": "上游未安装，使用 Muse-native 降级实现",
            "language": language,
            "components": components,
            "missing_required": missing,
        }

    def _probe(self, source: Path) -> dict[str, Any]:
        try:
            return probe_media(self.ffprobe, self.runner, source)
        except VideoRenderError as exc:
            raise HerkEditKitError(str(exc)) from exc

    def _extract_audio(self, source: Path, output: Path) -> None:
        if not self.ffmpeg:
            raise HerkEditKitError("ffmpeg is missing")
        try:
            result = self.runner(
                [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                 "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
                 "-c:a", "pcm_s16le", str(output)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=600, check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise HerkEditKitError(f"audio extraction failed: {type(exc).__name__}") from exc
        if result.returncode != 0 or not output.is_file() or output.stat().st_size <= 44:
            raise HerkEditKitError("audio extraction failed: " + str((result.stderr or "")[-600:]))

    def _transcribe_audio(self, audio: Path, language: str) -> dict[str, Any]:
        if self.asr_transcriber is not None:
            return self.asr_transcriber(audio, language)
        model_dir = self._model_dir(language)
        if language == "cantonese":
            from muse.cantonese_asr import transcribe_cantonese
            result = transcribe_cantonese(
                audio, model_dir=model_dir, device="cpu", compute_type="int8",
            )
            return {
                "engine": result["engine"], "model_repo": result["model_repo"],
                "model_revision": result["model_revision"], "transcript": result["transcript"],
                "segments": result["segments"], "audio_sha256": result["audio_sha256"],
            }
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise HerkEditKitError("faster-whisper is not installed for local Mandarin ASR") from exc
        if not model_dir.is_dir() or model_dir.is_symlink():
            raise HerkEditKitError(f"local Mandarin model is missing: {model_dir}")
        model = WhisperModel(str(model_dir), device="cpu", compute_type="int8", local_files_only=True)
        raw, info = model.transcribe(
            str(audio), language="zh", word_timestamps=True, vad_filter=False,
        )
        segments = []
        for item in raw:
            text = str(item.text).strip()
            if text:
                segments.append({
                    "start": float(item.start), "end": float(item.end), "text": text,
                    "words": [
                        {"start": float(word.start), "end": float(word.end), "text": str(word.word)}
                        for word in (getattr(item, "words", None) or [])
                    ],
                })
        transcript = "".join(item["text"] for item in segments).strip()
        if not transcript:
            raise HerkEditKitError("local Mandarin ASR returned an empty transcript")
        return {
            "engine": "faster-whisper-local", "model_repo": "local-model",
            "model_revision": "local-unpinned-user-model", "language": getattr(info, "language", "zh"),
            "transcript": transcript, "segments": segments,
        }

    def _detect_silence(self, audio: Path, duration: float) -> list[tuple[float, float]]:
        if not self.ffmpeg:
            raise HerkEditKitError("ffmpeg is missing")
        result = self.runner(
            [self.ffmpeg, "-hide_banner", "-nostdin", "-i", str(audio),
             "-af", "silencedetect=noise=-35dB:d=0.35", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300, check=False,
        )
        if result.returncode != 0:
            raise HerkEditKitError("FFmpeg silence detection failed")
        starts = [float(value) for value in re.findall(r"silence_start: ([0-9.]+)", result.stderr or "")]
        ends = [float(value) for value in re.findall(r"silence_end: ([0-9.]+)", result.stderr or "")]
        intervals = []
        for index, start in enumerate(starts):
            end = ends[index] if index < len(ends) else duration
            if end - start >= 0.35:
                intervals.append((max(0.0, start), min(duration, end)))
        return intervals

    def _suggestions(
        self, words: list[dict[str, Any]], silence: list[tuple[float, float]],
    ) -> list[dict[str, Any]]:
        suggestions: list[dict[str, Any]] = []

        def add(kind: str, start: float, end: float, confidence: float, evidence: str) -> None:
            if end <= start:
                return
            suggestions.append({
                "id": f"{kind}-{len(suggestions) + 1}",
                "type": kind,
                "start": round(start, 3),
                "end": round(end, 3),
                "confidence": round(confidence, 3),
                "evidence_text": evidence,
                "default_action": "suggest_cut",
                "approved": False,
            })

        # Silence boundaries are placed 10 ms inside the measured silent region.
        for start, end in silence:
            cut_start, cut_end = start + 0.01, end - 0.01
            if cut_end <= cut_start:
                continue
            if any(word["start"] < cut_end and word["end"] > cut_start for word in words):
                continue
            add("pause", cut_start, cut_end, 0.99, f"FFmpeg silencedetect 靜音區間 {start:.3f}-{end:.3f}s")

        tokens = [_normalize_token(item["text"]) for item in words]
        used_repeat_ranges: list[tuple[int, int]] = []
        for length in range(4, 1, -1):
            for index in range(length, len(words) - length + 1):
                previous = tokens[index - length:index]
                current = tokens[index:index + length]
                if not previous or previous != current or any(not token for token in current):
                    continue
                current_range = (index, index + length)
                if any(not (current_range[1] <= left or current_range[0] >= right) for left, right in used_repeat_ranges):
                    continue
                phrase = "".join(item["text"] for item in words[index:index + length])
                add(
                    "repeat", words[index]["start"], words[index + length - 1]["end"],
                    0.96, f"重複詞組：{phrase}",
                )
                used_repeat_ranges.append(current_range)

        for index, word in enumerate(words):
            token = _normalize_token(word["text"])
            if token in self.FILLERS:
                add("filler", word["start"], word["end"], 0.92, f"可能語助/填充詞：{word['text']}")
            if token in self.CORRECTION_MARKERS:
                add("mistake", word["start"], word["end"], 0.88, f"自我更正提示：{word['text']}")

        suggestions.sort(key=lambda item: (item["start"], item["end"], item["type"]))
        for index, item in enumerate(suggestions, 1):
            item["id"] = f"{item['type']}-{index:03d}"
        return suggestions

    def _broll_suggestions(self, words: list[dict[str, Any]]) -> list[dict[str, Any]]:
        results = []
        seen: set[str] = set()
        for word in words:
            token = _normalize_token(word["text"])
            for keyword, suggestion in self.BROLL_KEYWORDS.items():
                if keyword in token and keyword not in seen:
                    results.append({
                        "anchor_time": round(word["end"], 3),
                        "keyword": keyword,
                        "evidence_text": word["text"],
                        "suggestion_text": suggestion,
                        "asset_generated": False,
                    })
                    seen.add(keyword)
        return results

    @staticmethod
    def _subtitle_adjustments(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
        suggestions = []
        for index, segment in enumerate(segments):
            text = str(segment.get("text", "")).strip()
            start, end = float(segment["start"]), float(segment["end"])
            words = segment.get("words") or []
            if (len(text) > 16 or end - start > 4.5) and len(words) >= 2:
                midpoint = len(words) // 2
                left, right = words[midpoint - 1], words[midpoint]
                anchor = (float(left["end"]) + float(right["start"])) / 2
                suggestions.append({
                    "segment_index": index,
                    "anchor_time": round(anchor, 3),
                    "action": "split_subtitle_at_word_boundary",
                    "reason": "字幕過長，建議按詞級時間戳拆分",
                    "asset_generated": False,
                })
        return suggestions

    def plan(self, input_video: str, *, job_dir: str, language: str = "cantonese") -> dict[str, Any]:
        available = self.detect_available(language=language)
        if not self.ffmpeg or not self.ffprobe:
            raise HerkEditKitError("ffmpeg and ffprobe are required")
        if self.asr_transcriber is None and available["missing_required"]:
            raise HerkEditKitError("missing required local components: " + ", ".join(available["missing_required"]))
        source = safe_media_file(input_video, "input video")
        source_info = self._probe(source)
        raw_directory = Path(job_dir).expanduser()
        if raw_directory.is_symlink():
            raise HerkEditKitError("job directory must not be a symlink")
        directory = raw_directory.resolve()
        if self.workspace not in directory.parents:
            raise HerkEditKitError("review package directory must remain inside the Muse workspace")
        directory.mkdir(parents=True, exist_ok=True)
        source_hash = sha256_file(source)
        with tempfile.TemporaryDirectory(prefix="muse-herk-plan-") as temporary:
            audio = Path(temporary) / "audio.wav"
            self._extract_audio(source, audio)
            asr = self._transcribe_audio(audio, language)
            segments = asr.get("segments")
            if not isinstance(segments, list) or not segments:
                raise HerkEditKitError("ASR returned no timestamped segments")
            words = _timestamped_words(segments, source_info["duration"])
            silence = self._detect_silence(audio, source_info["duration"])
        suggestions = self._suggestions(words, silence)
        if sha256_file(source) != source_hash:
            raise HerkEditKitError("source media changed while generating the review package")
        plan = {
            "schema_version": 1,
            "adapter_id": self.adapter_id,
            "status": "awaiting_human_review",
            "execution_mode": "muse_native_local_fallback",
            "upstream_notice": "上游未安装，使用 Muse-native 降级实现",
            "language": language,
            "source_path": str(source),
            "source_sha256": source_hash,
            "source_duration_seconds": source_info["duration"],
            "frame_rate": source_info["frame_rate"],
            "job_dir": str(directory),
            "transcript": str(asr.get("transcript", "")).strip(),
            "asr": {
                "engine": asr.get("engine", "fixture-or-local"),
                "model_repo": asr.get("model_repo"),
                "model_revision": asr.get("model_revision"),
            },
            "segments": segments,
            "word_count": len(words),
            "suggestions": suggestions,
            "b_roll_suggestions": self._broll_suggestions(words),
            "subtitle_adjustments": self._subtitle_adjustments(segments),
            "approved_decision_ids": [],
            "review_status": "pending",
        }
        plan["review_sha256"] = _review_digest(plan)
        _write_json(directory / "review.json", plan)
        return plan

    def execute(
        self, plan: dict[str, Any], *, output_video: str, approval: dict[str, Any],
    ) -> dict[str, Any]:
        if (
            not isinstance(approval, dict) or approval.get("decision") != "approved"
            or not approval.get("event_id") or not approval.get("approved_by")
        ):
            raise PermissionError("Muse TaskQueue approval is required before rendering")
        if plan.get("review_status") not in {"approved", "pending"}:
            raise PermissionError("Herk review package has not been approved")
        approved_ids = plan.get("approved_decision_ids", [])
        if plan.get("review_status") == "pending" and approved_ids:
            raise PermissionError("pending review package cannot carry approved cuts")
        if not isinstance(approval.get("review_sha256"), str) or _review_digest(plan) != approval["review_sha256"]:
            raise PermissionError("approved Herk review package SHA-256 does not match")
        source = safe_media_file(plan["source_path"], "approved source video")
        if sha256_file(source) != plan.get("source_sha256"):
            raise PermissionError("source video changed after review approval")
        suggestions = plan.get("suggestions")
        if not isinstance(suggestions, list) or not isinstance(approved_ids, list):
            raise HerkEditKitError("Herk review decisions are malformed")
        known_ids = {item.get("id") for item in suggestions if isinstance(item, dict)}
        if len(set(approved_ids)) != len(approved_ids) or not set(approved_ids).issubset(known_ids):
            raise HerkEditKitError("approved decision IDs are unknown or duplicated")
        marked = {item["id"] for item in suggestions if item.get("approved") is True}
        if marked != set(approved_ids):
            raise PermissionError("approved decision markers do not match the TaskQueue-bound decision set")
        duration = float(plan["source_duration_seconds"])
        approved = [item for item in suggestions if item["id"] in set(approved_ids)]
        cuts = validate_non_overlapping_cuts(
            [(float(item["start"]), float(item["end"])) for item in approved], duration,
        )
        keep = keep_intervals(duration, cuts)
        retimed = retime_word_segments(plan["segments"], keep)
        try:
            result = render_video_segments(
                plan["source_path"], output_video,
                ffmpeg=self.ffmpeg, ffprobe=self.ffprobe, cuts=cuts,
                subtitle_segments=retimed, runner=self.runner, audio_fade_ms=20,
                max_av_delta_seconds=0.04, enforce_one_frame_duration=True,
            )
            result["qa"] = self.verify(plan["source_path"], output_video, plan=plan)
            return result
        except VideoRenderError as exc:
            raise HerkEditKitError(str(exc)) from exc

    def verify(self, input_video: str, output_video: str, *, plan: dict[str, Any]) -> dict[str, Any]:
        source = safe_media_file(input_video, "source video")
        planned_source = Path(plan["source_path"]).resolve()
        if source != planned_source or sha256_file(source) != plan.get("source_sha256"):
            raise HerkEditKitError("verification source differs from the approved review package")
        suggestions = plan.get("suggestions", [])
        approved_ids = set(plan.get("approved_decision_ids", []))
        approved = [item for item in suggestions if item.get("id") in approved_ids]
        cuts = validate_non_overlapping_cuts(
            [(float(item["start"]), float(item["end"])) for item in approved],
            float(plan["source_duration_seconds"]),
        )
        keep = keep_intervals(float(plan["source_duration_seconds"]), cuts)
        retimed = retime_word_segments(plan["segments"], keep)
        expected = sum(end - start for start, end in keep)
        output_info = self._probe(output_video)
        frame_tolerance = output_info.get("frame_duration_seconds")
        if frame_tolerance is None or frame_tolerance <= 0:
            raise HerkEditKitError("rendered output frame rate is unavailable for one-frame QA")
        try:
            qa = verify_video(
                source, output_video, ffmpeg=self.ffmpeg, ffprobe=self.ffprobe,
                runner=self.runner, max_av_delta_seconds=frame_tolerance,
                expected_duration_seconds=expected, duration_tolerance_seconds=frame_tolerance,
                subtitle_segments=retimed,
            )
        except VideoRenderError as exc:
            raise HerkEditKitError(str(exc)) from exc
        subtitle_count = _verify_srt_file(Path(output_video).with_name("subtitles.srt"), retimed)
        qa["subtitle_cue_count"] = subtitle_count
        qa["subtitle_out_of_bounds_count"] = 0
        qa["approved_cut_duration_seconds"] = round(sum(end - start for start, end in cuts), 6)
        qa["expected_output_duration_seconds"] = round(expected, 6)
        qa["subtitle_mapping"] = "verified_against_original_word_timestamps"
        qa["subtitle_file_verified"] = True
        return qa


def _task_approval(queue: TaskQueue, task: dict[str, Any]) -> dict[str, Any]:
    payload = task.get("payload", {})
    marker = payload.get("_approval") if isinstance(payload, dict) else None
    events = queue.events(task["id"], limit=200)
    decisions = [
        event for event in events
        if event.get("event_type") == "human.decision"
        and isinstance(event.get("payload"), dict)
        and event["payload"].get("decision") == "approved"
    ]
    if task.get("status") not in {"queued", "running"} or not marker or not decisions:
        raise PermissionError("task is not approved by Muse TaskQueue")
    decision = decisions[-1]
    if not queue.approval_timestamp_matches_event(marker.get("approved_at"), decision.get("created_at")):
        raise PermissionError("TaskQueue approval timestamp does not match its decision event")
    review_path = Path(payload.get("review_path", ""))
    if review_path.is_symlink() or not review_path.is_file():
        raise PermissionError("approved Herk review package is missing or unsafe")
    job_dir = Path(payload.get("job_dir", ""))
    if job_dir.is_symlink() or review_path.resolve().parent != job_dir.resolve():
        raise PermissionError("approved Herk review package is outside its job directory")
    try:
        package = json.loads(review_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise PermissionError("approved Herk review package is missing or unreadable") from exc
    actual_hash = _review_digest(package)
    bound_hash = decision.get("payload", {}).get("payload_hash")
    if bound_hash is None:
        bound_hash = payload.get("review_sha256")
    if payload.get("_approved") is not True or not isinstance(bound_hash, str) or actual_hash != bound_hash:
        raise PermissionError("Herk review package changed after human approval")
    return {
        "decision": "approved", "approved_by": marker.get("approved_by"),
        "approved_at": marker.get("approved_at"), "event_id": decision.get("event_id"),
        "review_sha256": actual_hash,
    }


def prepare_herk_edit_job(
    workspace: str | Path, database: str | Path, input_video: str | Path, *,
    language: str = "cantonese", asr_model_dir: str | Path | None = None,
    adapter: HerkEditKitAdapter | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    source = safe_media_file(input_video, "input video")
    source_hash = sha256_file(source)
    idempotency_key = f"muse-herk-edit:{source_hash}:{language}"
    with TaskQueue(database) as queue:
        existing = queue.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return {"status": "existing", "task": existing}
    initiative_db = root / "data" / "initiatives" / "muse.sqlite3"
    with InitiativeStore(initiative_db) as initiatives:
        initiative = initiatives.propose(
            f"口播智能剪辑 · {source_hash[:12]}", kind="creative_output",
            creator_value="人工审批后输出词级对齐的口播剪辑",
            concept=f"对本地口播视频 {source_hash[:12]} 生成剪切建议和量化 QA",
            first_step="本地 ASR 词级对齐、停顿/重复/口误/填充词建议",
            expected_output="人工批准的 MP4、字幕、QA 报告与产品 ZIP",
            inspiration_refs=(f"sha256:{source_hash}",), priority=70,
        )
    job_dir = root / "data" / "video_herk_jobs" / source_hash[:20]
    engine = adapter or HerkEditKitAdapter(root, asr_model_dir=asr_model_dir)
    plan = engine.plan(str(source), job_dir=str(job_dir), language=language)
    plan["initiative_id"] = initiative["id"]
    plan["input_sha256"] = source_hash
    review_path = job_dir / "review.json"
    plan["review_sha256"] = _review_digest(plan)
    _write_json(review_path, plan)
    review_hash = _review_digest(plan)
    with TaskQueue(database) as queue:
        task = queue.enqueue(
            f"口播智能剪辑待审批：{source.name[:80]}（{len(plan['suggestions'])} 项建议）",
            {
                "kind": "video_herk_edit", "adapter_id": engine.adapter_id,
                "initiative_id": initiative["id"], "input_sha256": source_hash,
                "job_dir": str(job_dir), "review_path": str(review_path),
                "review_sha256": review_hash, "source_path": str(source),
                "language": language,
            },
            priority=75, recovery_policy="retry", idempotency_key=idempotency_key,
            require_approval=True, workload_class="media", estimated_seconds=900,
        )
    with InitiativeStore(initiative_db) as initiatives:
        if initiatives.get_video_attempt(task["id"]) is None:
            initiatives.start_video_attempt(
                task["id"], mode="local_assets", initiative_id=initiative["id"],
                approval_task_id=task["id"], recipe_sha256=review_hash,
            )
    return {
        "status": "waiting_approval", "task": task, "initiative_id": initiative["id"],
        "review_path": str(review_path), "review_sha256": review_hash,
        "suggestions": plan["suggestions"], "b_roll_suggestions": plan["b_roll_suggestions"],
        "subtitle_adjustments": plan["subtitle_adjustments"],
        "availability": engine.detect_available(language=language),
    }


def decide_herk_edit_job(
    database: str | Path, task_id: str, *, decision: str, actor: str,
    approved_decision_ids: list[str] | None = None, reason: str = "",
) -> dict[str, Any]:
    with TaskQueue(database) as queue:
        task = queue.get(task_id)
        if task is None or task.get("payload", {}).get("kind") != "video_herk_edit":
            raise KeyError("Herk edit task not found")
        if not isinstance(actor, str) or not actor.startswith(("user:", "human:")) or not actor.split(":", 1)[1].strip():
            raise PermissionError("Herk decision requires an explicit user: or human: identity")
        if decision == "rejected":
            updated = queue.cancel(task_id, cancelled_by=actor, reason=reason or "Herk edit rejected")
            queue.record_human_decision(
                task_id, decision="rejected", actor=actor, confirmation="REJECT",
                source="muse-video-herk",
            )
            return {"task_id": task_id, "status": updated["status"], "decision": decision}
        if decision != "approved":
            raise ValueError("decision must be approved or rejected")
        review_path = Path(task["payload"]["review_path"])
        job_dir = Path(task["payload"]["job_dir"])
        if review_path.is_symlink() or not review_path.is_file() or job_dir.is_symlink() or review_path.resolve().parent != job_dir.resolve():
            raise PermissionError("Herk review package path is missing or unsafe")
        package = json.loads(review_path.read_text(encoding="utf-8"))
        suggestions = package.get("suggestions")
        if not isinstance(suggestions, list):
            raise HerkEditKitError("review package suggestions are malformed")
        known_ids = {item.get("id") for item in suggestions if isinstance(item, dict)}
        selected = list(approved_decision_ids or [])
        if len(set(selected)) != len(selected) or not set(selected).issubset(known_ids):
            raise ValueError("approved decision IDs must be unique IDs from this review package")
        for item in suggestions:
            item["approved"] = item.get("id") in set(selected)
        package["approved_decision_ids"] = sorted(selected)
        package["review_status"] = "approved"
        package.pop("review_sha256", None)
        package["review_sha256"] = _review_digest(package)
        _write_json(review_path, package)
        bound_hash = _review_digest(package)
        updated = queue.approve(task_id, approved_by=actor, payload_hash=bound_hash)
        return {
            "task_id": task_id, "status": updated["status"], "decision": decision,
            "approved_decision_ids": sorted(selected), "review_sha256": bound_hash,
        }


def render_approved_herk_job(
    workspace: str | Path, database: str | Path, task_id: str, *,
    adapter: HerkEditKitAdapter | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    with TaskQueue(database) as queue:
        pending = queue.get(task_id)
        if pending is None or pending.get("payload", {}).get("kind") != "video_herk_edit":
            raise KeyError("Herk edit task not found")
        if pending.get("status") == "succeeded":
            stored_result = pending.get("result") or pending.get("payload", {}).get("_result")
            return {"status": "completed", "task": pending, "result": stored_result}
        _task_approval(queue, pending)
        payload = pending["payload"]
        initiative_id = payload.get("initiative_id")
        if not isinstance(initiative_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", initiative_id):
            raise VideoRenderError("product initiative id is not a safe path component")
        products_root = safe_workspace_output_path(root, root / "data" / "products", "product root")
        safe_workspace_output_path(root, products_root / initiative_id, "product initiative")
        claimed = queue.claim_next(worker_id=HerkEditKitAdapter.WORKER_ID, task_id=task_id)
        if claimed is None:
            raise RuntimeError("approved Herk task could not be claimed by the Muse TaskQueue")
    payload = claimed["payload"]
    raw_job_dir = Path(payload["job_dir"])
    if raw_job_dir.is_symlink():
        raise HerkEditKitError("Herk job directory must not be a symlink")
    job_dir = raw_job_dir.resolve()
    if root not in job_dir.parents:
        raise HerkEditKitError("Herk job directory must remain inside the Muse workspace")
    review_path = Path(payload["review_path"])
    if review_path.is_symlink() or review_path.resolve().parent != job_dir:
        raise HerkEditKitError("Herk review package path is outside its job directory")
    plan = json.loads(review_path.read_text(encoding="utf-8"))
    with TaskQueue(database) as queue:
        approval = _task_approval(queue, claimed)
    engine = adapter or HerkEditKitAdapter(root)
    source = safe_media_file(payload["source_path"], "approved source video")
    if sha256_file(source) != payload["input_sha256"]:
        raise HerkEditKitError("source video changed after human approval")
    output = job_dir / "rendered.mp4"
    state_path = job_dir / "render-state.json"
    intent_path = job_dir / "render-intent.json"
    if state_path.is_symlink() or intent_path.is_symlink():
        raise HerkEditKitError("render state/intent paths must not be symlinks")
    try:
        approved = [
            item for item in plan.get("suggestions", [])
            if item.get("id") in set(plan.get("approved_decision_ids", []))
        ]
        cuts = validate_non_overlapping_cuts(
            [(float(item["start"]), float(item["end"])) for item in approved],
            float(plan["source_duration_seconds"]),
        )
        keep = keep_intervals(float(plan["source_duration_seconds"]), cuts)
        intent = {
            "review_sha256": approval["review_sha256"],
            "source_sha256": payload["input_sha256"],
            "approved_decision_ids": sorted(plan.get("approved_decision_ids", [])),
            "cut_intervals": [[start, end] for start, end in cuts],
            "keep_intervals": [[start, end] for start, end in keep],
        }
        if output.exists():
            if output.is_symlink() or not intent_path.is_file() or intent_path.is_symlink():
                raise HerkEditKitError("interrupted render lacks a trustworthy render-intent record")
            stored_intent = json.loads(intent_path.read_text(encoding="utf-8"))
            if stored_intent != intent:
                raise HerkEditKitError("interrupted render intent does not match the approved review package")
            subtitle = output.with_name("subtitles.srt")
            if subtitle.is_symlink() or not subtitle.is_file():
                raise HerkEditKitError("interrupted render subtitle sidecar is missing")
            qa = engine.verify(payload["source_path"], str(output), plan=plan)
            video_sha = sha256_file(output)
            subtitle_sha = sha256_file(subtitle)
            if state_path.exists():
                if state_path.is_symlink():
                    raise HerkEditKitError("render state path is unsafe")
                state = json.loads(state_path.read_text(encoding="utf-8"))
                if (
                    state.get("review_sha256") != approval["review_sha256"]
                    or state.get("source_sha256") != payload["input_sha256"]
                    or state.get("video_sha256") != video_sha
                    or state.get("subtitle_sha256") != subtitle_sha
                ):
                    raise HerkEditKitError("interrupted render state does not match its verified files")
            else:
                _write_json(state_path, {
                    **intent, "video_sha256": video_sha,
                    "subtitle_sha256": subtitle_sha, "qa": qa,
                })
            result = {
                "status": "completed", "video_path": str(output), "video_sha256": video_sha,
                "subtitle_path": str(subtitle), "subtitle_sha256": subtitle_sha,
                "qa": qa, "cut_intervals": cuts, "keep_intervals": keep,
            }
        else:
            if intent_path.exists():
                if intent_path.is_symlink() or json.loads(intent_path.read_text(encoding="utf-8")) != intent:
                    raise HerkEditKitError("existing render intent does not match the approved review package")
            else:
                _write_json(intent_path, intent)
            result = engine.execute(plan, output_video=str(output), approval=approval)
            _write_json(state_path, {
                **intent, "video_sha256": result["video_sha256"],
                "subtitle_sha256": result["subtitle_sha256"], "qa": result["qa"],
            })
        initiative_id = payload["initiative_id"]
        product_version = hashlib.sha256(
            (result["video_sha256"] + result["subtitle_sha256"] + task_id).encode("utf-8")
        ).hexdigest()[:20]
        product_dir = safe_workspace_output_path(
            root, products_root / initiative_id / product_version, "product destination",
        )
        staging = safe_workspace_output_path(
            root, product_dir.parent / f".staging-herk-{task_id}", "product staging",
        )
        qa_path = Path(payload["job_dir"]) / "qa-report.json"
        _write_json(qa_path, result["qa"])
        readme = (
            "# Muse 口播智能剪辑产品\n\n"
            f"- Task: {task_id}\n- Approval: {approval['approved_by']} at {approval['approved_at']}\n"
            f"- Source SHA-256: {payload['input_sha256']}\n- Video SHA-256: {result['video_sha256']}\n"
            "- Renderer: Muse-native FFmpeg; Herk upstream is not installed.\n"
        )
        if staging.exists():
            if staging.is_symlink() or not staging.is_dir():
                raise HerkEditKitError("product staging path is unsafe")
            shutil.rmtree(staging)
        staging.mkdir(parents=True, exist_ok=False)
        (staging / "README.md").write_text(readme, encoding="utf-8")
        shutil.copy2(output, staging / "video.mp4")
        shutil.copy2(result["subtitle_path"], staging / "subtitles.srt")
        shutil.copy2(review_path, staging / "review.json")
        shutil.copy2(qa_path, staging / "qa-report.json")
        manifest, files = finalize_product_package(
            staging, product_dir,
            manifest_base={
                "schema_version": 1, "initiative_id": initiative_id,
                "version_id": product_version, "product_kind": "video_talking_head",
                "title": Path(payload["source_path"]).stem + " · Herk 风格口播剪辑",
                "status": "testing", "generated_at": datetime.now(timezone.utc).isoformat(),
                "builder_version": 1, "video_metadata": result["qa"]["ffprobe"],
                "quality_gate": {"status": "passed"}, "task_id": task_id,
                "adapter_id": engine.adapter_id, "approval": approval,
            },
        )
        verify_product_package(product_dir)
        package_sha = files["product.zip"]
        with InitiativeStore(root / "data" / "initiatives" / "muse.sqlite3") as initiatives:
            initiatives.record_product_artifact(
                initiative_id, relative_path=product_dir.relative_to(root).as_posix(),
                package_sha256=package_sha, validated=True,
                artifact_metadata={
                    "task_id": task_id, "video_sha256": files["video.mp4"],
                    "adapter_id": engine.adapter_id,
                },
            )
            initiatives.complete_video_attempt(
                task_id, initiative_id=initiative_id, product_id=initiative_id,
                version_id=product_version, mp4_sha256=files["video.mp4"],
                package_sha256=package_sha, manifest_sha256=sha256_file(product_dir / "manifest.json"),
            )
        with TaskQueue(database) as queue:
            finished = queue.finish(
                task_id, status="succeeded", worker_id=HerkEditKitAdapter.WORKER_ID,
                result={
                    "initiative_id": initiative_id, "version_id": product_version,
                    "download_path": f"/api/v1/products/{initiative_id}/{product_version}/download",
                    "video_path": f"/api/v1/products/{initiative_id}/{product_version}/video",
                    "qa": result["qa"], "package_sha256": package_sha,
                },
            )
        return {
            "status": "completed", "task": finished, "product": manifest,
            "download_path": f"/api/v1/products/{initiative_id}/{product_version}/download",
            "video_path": f"/api/v1/products/{initiative_id}/{product_version}/video",
        }
    except Exception as exc:
        with TaskQueue(database) as queue:
            current = queue.get(task_id)
            if current and current.get("status") == "running":
                queue.finish(
                    task_id, status="failed", worker_id=HerkEditKitAdapter.WORKER_ID,
                    result={
                        "error_code": "video.herk_edit_render_failed",
                        "failure_category": "execution", "retryable": True,
                        "recovery_guidance": "Retry through Muse Commander after resolving the local media or approval error.",
                        "exception_type": type(exc).__name__,
                    },
                )
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Muse-native Herk Edit Kit method adapter")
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
        if command == "approve":
            item.add_argument("--actor", required=True)
            item.add_argument("--approve-id", action="append", default=[])
        elif command == "reject":
            item.add_argument("--actor", required=True)
            item.add_argument("--reason", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            result = prepare_herk_edit_job(
                args.workspace, args.database, args.input,
                language=args.language, asr_model_dir=args.asr_model_dir,
            )
        elif args.command in {"approve", "reject"}:
            result = decide_herk_edit_job(
                args.database, args.task_id,
                decision="approved" if args.command == "approve" else "rejected",
                actor=args.actor,
                approved_decision_ids=getattr(args, "approve_id", []),
                reason=getattr(args, "reason", ""),
            )
        elif args.command == "render":
            result = render_approved_herk_job(args.workspace, args.database, args.task_id)
        else:
            with TaskQueue(args.database) as queue:
                task = queue.get(args.task_id)
            if task is None:
                raise KeyError(args.task_id)
            if args.command == "status":
                result = {
                    "task_id": args.task_id, "status": task["status"],
                    "approval": task["payload"].get("_approval"),
                    "kind": task["payload"].get("kind"),
                }
            else:
                if task["status"] != "succeeded":
                    raise PermissionError("task has no completed Herk output to verify")
                payload = task["payload"]
                plan = json.loads(Path(payload["review_path"]).read_text(encoding="utf-8"))
                output = Path(payload["job_dir"]) / "rendered.mp4"
                qa = HerkEditKitAdapter(args.workspace).verify(
                    payload["source_path"], str(output), plan=plan,
                )
                stored = payload.get("_result") or {}
                product_dir = (
                    Path(args.workspace).resolve() / "data" / "products"
                    / stored["initiative_id"] / stored["version_id"]
                )
                manifest, files = verify_product_package(product_dir)
                if files.get("product.zip") != stored.get("package_sha256"):
                    raise HerkEditKitError("product ZIP SHA-256 differs from the TaskQueue result")
                result = {
                    "status": "passed", "qa": qa,
                    "product_zip_sha256": files["product.zip"],
                    "product_files": files, "zip_crc": "passed",
                    "manifest": manifest,
                }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({
            "status": "blocked" if isinstance(exc, (PermissionError, FileNotFoundError)) else "failed",
            "error": f"{type(exc).__name__}: {exc}",
        }, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
