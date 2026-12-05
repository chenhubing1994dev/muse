"""Clean-room Muse Shotcraft: ShotRecipe and frame-level plan/review QA only.

This module deliberately has no MP4 rendering path. It samples source frames and
creates a review artifact; a human approval bound to the review SHA-256 is
required before the review package is recorded in InitiativeStore.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from muse.initiative_engine import InitiativeStore
from muse.task_queue import TaskQueue

from .rendering import (
    finalize_product_package,
    safe_media_file,
    safe_workspace_output_path,
    sha256_file,
    verify_product_package,
)

Runner = Callable[..., subprocess.CompletedProcess]
DEFAULT_SAFE_AREA = (0.05, 0.05, 0.95, 0.95)
BRIGHTNESS_MIN = 20.0
BRIGHTNESS_MAX = 235.0
BLUR_MEAN_MAX = 15.0
FREEZE_NOISE_DB = -60
FREEZE_MIN_SECONDS = 0.5
SCENE_CHANGE_THRESHOLD = 10.0
KEYFRAME_SAMPLE_FPS = 1
CAMERA_MOTIONS = frozenset({
    "static", "pan", "tilt", "dolly", "tracking", "handheld", "crane", "zoom",
})
SHOT_SIZES = frozenset({"ECU", "CU", "MCU", "MS", "MLS", "LS", "ELS"})


class ShotcraftError(RuntimeError):
    """A Shotcraft planning or review validation error."""


@dataclass(frozen=True)
class ShotRecipe:
    shot_id: str
    camera_motion: str
    subject_position: tuple[float, float]
    shot_size: str
    safe_area: tuple[float, float, float, float]
    duration_seconds: float
    source_time_anchor_seconds: float
    subject_bounds: tuple[float, float, float, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _finite_tuple(value: Any, length: int, field: str) -> tuple[float, ...]:
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ShotcraftError(f"{field} must contain {length} normalized numbers")
    try:
        result = tuple(float(item) for item in value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ShotcraftError(f"{field} values must be numeric") from exc
    if any(not math.isfinite(item) or item < 0 or item > 1 for item in result):
        raise ShotcraftError(f"{field} values must be finite and within [0, 1]")
    return result

def normalize_recipe(value: ShotRecipe | dict[str, Any]) -> ShotRecipe:
    if isinstance(value, ShotRecipe):
        raw = value.to_dict()
    elif isinstance(value, dict):
        raw = dict(value)
    else:
        raise ShotcraftError("each ShotRecipe must be a ShotRecipe or object")
    shot_id = raw.get("shot_id")
    camera_motion = raw.get("camera_motion")
    shot_size = raw.get("shot_size")
    if not isinstance(shot_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", shot_id):
        raise ShotcraftError("shot_id must be 1-64 safe ASCII characters")
    if camera_motion not in CAMERA_MOTIONS:
        raise ShotcraftError("camera_motion is not supported")
    if shot_size not in SHOT_SIZES:
        raise ShotcraftError("shot_size is not supported")
    position = _finite_tuple(raw.get("subject_position"), 2, "subject_position")
    safe_area = _finite_tuple(raw.get("safe_area", DEFAULT_SAFE_AREA), 4, "safe_area")
    left, top, right, bottom = safe_area
    if right <= left or bottom <= top:
        raise ShotcraftError("safe_area must have positive width and height")
    bounds_raw = raw.get("subject_bounds")
    bounds = _finite_tuple(bounds_raw, 4, "subject_bounds") if bounds_raw is not None else None
    if bounds is not None and (bounds[2] <= bounds[0] or bounds[3] <= bounds[1]):
        raise ShotcraftError("subject_bounds must have positive width and height")
    try:
        duration = float(raw.get("duration_seconds"))
        anchor = float(raw.get("source_time_anchor_seconds"))
    except (TypeError, ValueError) as exc:
        raise ShotcraftError("duration and source time anchor must be numbers") from exc
    if not math.isfinite(duration) or not 0 < duration <= 120:
        raise ShotcraftError("duration_seconds must be in (0, 120]")
    if not math.isfinite(anchor) or anchor < 0:
        raise ShotcraftError("source_time_anchor_seconds must be finite and non-negative")
    return ShotRecipe(
        shot_id=shot_id,
        camera_motion=camera_motion,
        subject_position=(position[0], position[1]),
        shot_size=shot_size,
        safe_area=(safe_area[0], safe_area[1], safe_area[2], safe_area[3]),
        duration_seconds=duration,
        source_time_anchor_seconds=anchor,
        subject_bounds=(bounds[0], bounds[1], bounds[2], bounds[3]) if bounds else None,
    )


def _canonical_hash(value: dict[str, Any], *, omit: tuple[str, ...] = ()) -> str:
    payload = {key: item for key, item in value.items() if key not in omit}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _run(runner: Runner, command: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess:
    try:
        result = runner(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ShotcraftError(f"local media analysis could not start: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or "")[-1200:]
        raise ShotcraftError("FFmpeg/ffprobe analysis failed: " + detail)
    return result


def _parse_float_values(pattern: str, text: str) -> list[float]:
    values = []
    for raw in re.findall(pattern, text, flags=re.IGNORECASE):
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            values.append(value)
    return values


class ShotcraftReviewAdapter:
    """FFmpeg/ffprobe-backed plan/review adapter; rendering is intentionally disabled."""

    adapter_id = "muse.video.shotcraft_review"
    worker_id = "muse-shotcraft-review"

    def __init__(
        self,
        workspace: str | Path,
        *,
        ffmpeg: str | None = None,
        ffprobe: str | None = None,
        runner: Runner = subprocess.run,
    ):
        self.workspace = Path(workspace).resolve()
        self.ffmpeg = ffmpeg if ffmpeg is not None else shutil.which("ffmpeg")
        self.ffprobe = ffprobe if ffprobe is not None else shutil.which("ffprobe")
        self.runner = runner

    def detect_available(self) -> dict[str, Any]:
        missing = []
        if not self.ffmpeg:
            missing.append("ffmpeg")
        if not self.ffprobe:
            missing.append("ffprobe")
        filters = set()
        if self.ffmpeg:
            try:
                result = self.runner(
                    [self.ffmpeg, "-hide_banner", "-filters"],
                    capture_output=True, text=True, timeout=30,
                )
                if result.returncode == 0:
                    filters = set(re.findall(
                        r"^\s*\S+\s+([a-z][a-z0-9_]*)\s+V->V",
                        result.stdout + result.stderr, flags=re.MULTILINE,
                    ))
            except (OSError, subprocess.SubprocessError):
                filters = set()
        required = {"signalstats", "blurdetect", "freezedetect", "scdet"}
        missing.extend(sorted(required - filters))
        return {
            "available": not missing,
            "ffmpeg": self.ffmpeg,
            "ffprobe": self.ffprobe,
            "filters": sorted(filters),
            "missing_required": missing,
            "mode": "plan_review_only",
        }

    def _probe_source(self, source: Path) -> dict[str, Any]:
        assert self.ffprobe
        result = _run(self.runner, [
            self.ffprobe, "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,duration,avg_frame_rate,r_frame_rate",
            "-of", "json", str(source),
        ], timeout=60)
        try:
            payload = json.loads(result.stdout)
            streams = payload["streams"]
            container_duration = float(payload.get("format", {}).get("duration", 0.0))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ShotcraftError("ffprobe returned incomplete source metadata") from exc
        video = next((item for item in streams if item.get("codec_type") == "video"), None)
        if video is None:
            raise ShotcraftError("Shotcraft input must contain a video stream")
        try:
            duration = float(video.get("duration"))
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError("invalid video duration")
        except (TypeError, ValueError):
            duration = container_duration
        if not math.isfinite(duration) or duration <= 0:
            raise ShotcraftError("ffprobe did not provide a valid video duration")
        raw_rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/0"
        frame_rate = 0.0
        try:
            numerator, denominator = (float(part) for part in str(raw_rate).split("/", 1))
            if numerator > 0 and denominator > 0:
                frame_rate = numerator / denominator
        except (TypeError, ValueError, ZeroDivisionError):
            frame_rate = 0.0
        return {
            "duration": duration,
            "container_duration": container_duration,
            "video_stream": video,
            "frame_rate": frame_rate,
            "frame_duration_seconds": 1.0 / frame_rate if frame_rate > 0 else None,
        }

    def _run_filter(self, source: Path, recipe: ShotRecipe, filter_graph: str) -> str:
        assert self.ffmpeg
        result = _run(self.runner, [
            self.ffmpeg, "-hide_banner", "-loglevel", "info", "-nostdin",
            "-ss", f"{recipe.source_time_anchor_seconds:.6f}", "-i", str(source),
            "-t", f"{recipe.duration_seconds:.6f}", "-vf", filter_graph,
            "-an", "-f", "null", "-",
        ])
        return (result.stderr or "") + "\n" + (result.stdout or "")

    def _extract_keyframes(self, source: Path, recipe: ShotRecipe, job_dir: Path) -> list[dict[str, Any]]:
        assert self.ffmpeg
        pattern = job_dir / f"keyframe_{recipe.shot_id}_%03d.jpg"
        _run(self.runner, [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-ss", f"{recipe.source_time_anchor_seconds:.6f}", "-i", str(source),
            "-t", f"{recipe.duration_seconds:.6f}",
            "-vf", f"fps={KEYFRAME_SAMPLE_FPS},scale=640:-2",
            "-q:v", "3", "-start_number", "1", str(pattern),
        ])
        frames = sorted(job_dir.glob(f"keyframe_{recipe.shot_id}_*.jpg"))
        if not frames:
            raise ShotcraftError(f"no keyframes extracted for shot {recipe.shot_id}")
        result = []
        for index, frame in enumerate(frames):
            result.append({
                "path": frame.name,
                "sha256": sha256_file(frame),
                "timestamp_seconds": round(
                    recipe.source_time_anchor_seconds + index / KEYFRAME_SAMPLE_FPS, 3,
                ),
            })
        return result

    @staticmethod
    def _composition_check(recipe: ShotRecipe) -> dict[str, Any]:
        left, top, right, bottom = recipe.safe_area
        if recipe.subject_bounds is None:
            x, y = recipe.subject_position
            within = left <= x <= right and top <= y <= bottom
            measured = {"subject_position": [x, y]}
        else:
            x1, y1, x2, y2 = recipe.subject_bounds
            within = x1 >= left and y1 >= top and x2 <= right and y2 <= bottom
            measured = {"subject_bounds": [x1, y1, x2, y2]}
        return {
            "within_safe_area": within,
            "safe_area": [left, top, right, bottom],
            "measured": measured,
        }

    def _analyze_shot(self, source: Path, recipe: ShotRecipe, job_dir: Path) -> dict[str, Any]:
        keyframes = self._extract_keyframes(source, recipe, job_dir)
        brightness_log = self._run_filter(
            source, recipe, "fps=1,signalstats,metadata=print",
        )
        brightness = _parse_float_values(
            r"lavfi\.signalstats\.YAVG\s*=\s*([0-9.eE+-]+)", brightness_log,
        )
        blur_log = self._run_filter(source, recipe, "blurdetect")
        blur_values = _parse_float_values(r"blur mean:\s*([0-9.eE+-]+)", blur_log)
        blur_mean = blur_values[-1] if blur_values else None
        event_log = self._run_filter(
            source, recipe,
            f"freezedetect=n={FREEZE_NOISE_DB}dB:d={FREEZE_MIN_SECONDS:.3f},"
            f"scdet=threshold={SCENE_CHANGE_THRESHOLD:.1f},metadata=print",
        )
        freeze_starts = _parse_float_values(
            r"lavfi\.freezedetect\.freeze_start:\s*([0-9.eE+-]+)", event_log,
        )
        freeze_ends = _parse_float_values(
            r"lavfi\.freezedetect\.freeze_end:\s*([0-9.eE+-]+)", event_log,
        )
        freeze_intervals = []
        for start, end in zip(freeze_starts, freeze_ends):
            if end > start and end - start >= FREEZE_MIN_SECONDS:
                freeze_intervals.append({
                    "start_seconds": round(recipe.source_time_anchor_seconds + start, 3),
                    "end_seconds": round(recipe.source_time_anchor_seconds + end, 3),
                    "duration_seconds": round(end - start, 3),
                })
        scene_changes = []
        for match in re.finditer(
            r"lavfi\.scd\.score:\s*([0-9.eE+-]+),\s*lavfi\.scd\.time:\s*([0-9.eE+-]+)",
            event_log,
        ):
            score, timestamp = float(match.group(1)), float(match.group(2))
            if math.isfinite(score) and score >= SCENE_CHANGE_THRESHOLD:
                scene_changes.append({
                    "timestamp_seconds": round(recipe.source_time_anchor_seconds + timestamp, 3),
                    "score": round(score, 3),
                })
        composition = self._composition_check(recipe)
        brightness_outliers = [
            {"timestamp_seconds": frame["timestamp_seconds"], "yavg": round(value, 3)}
            for frame, value in zip(keyframes, brightness)
            if value < BRIGHTNESS_MIN or value > BRIGHTNESS_MAX
        ]
        findings = []
        recommendations = []
        if not composition["within_safe_area"]:
            findings.append({"code": "subject_outside_safe_area", "severity": "warning"})
            recommendations.append({
                "action": "reframe_subject",
                "reason": "subject bounds exceed the declared composition safe area",
            })
        if brightness_outliers:
            findings.append({"code": "brightness_out_of_range", "severity": "warning"})
            recommendations.append({
                "action": "review_exposure",
                "reason": "one or more sampled keyframes fall outside the YAVG range",
            })
        if blur_mean is not None and blur_mean > BLUR_MEAN_MAX:
            findings.append({"code": "blur_risk", "severity": "warning"})
            recommendations.append({
                "action": "review_focus_or_motion_blur",
                "reason": f"FFmpeg blurdetect mean {blur_mean:.3f} exceeds {BLUR_MEAN_MAX:.1f}",
            })
        if freeze_intervals:
            findings.append({"code": "frozen_frames_detected", "severity": "warning"})
            recommendations.append({
                "action": "review_frozen_segment",
                "reason": "freezedetect found one or more intervals at least 0.5 seconds long",
            })
        if scene_changes:
            recommendations.append({
                "action": "review_scene_cut",
                "reason": "scene-change candidates exceed the configured scdet threshold",
            })
        return {
            "recipe": recipe.to_dict(),
            "composition": composition,
            "keyframes": keyframes,
            "brightness": {
                "sample_fps": KEYFRAME_SAMPLE_FPS,
                "yavg_min": min(brightness) if brightness else None,
                "yavg_max": max(brightness) if brightness else None,
                "out_of_range": brightness_outliers,
                "sample_count": len(brightness),
            },
            "blur": {
                "filter": "blurdetect",
                "mean": round(blur_mean, 3) if blur_mean is not None else None,
                "threshold": BLUR_MEAN_MAX,
                "status": "measured" if blur_mean is not None else "N/A",
            },
            "freeze_intervals": freeze_intervals,
            "scene_changes": scene_changes,
            "findings": findings,
            "recommendations": recommendations,
        }

    def plan(
        self,
        input_video: str | Path,
        *,
        job_dir: str | Path,
        recipes: list[ShotRecipe | dict[str, Any]],
    ) -> dict[str, Any]:
        available = self.detect_available()
        if not available["available"]:
            raise ShotcraftError("missing local requirements: " + ", ".join(available["missing_required"]))
        source = safe_media_file(input_video, "source video")
        source_info = self._probe_source(source)
        normalized = [normalize_recipe(item) for item in recipes]
        if not normalized or len(normalized) > 64:
            raise ShotcraftError("ShotRecipe list must contain 1-64 items")
        ids = [item.shot_id for item in normalized]
        if len(set(ids)) != len(ids):
            raise ShotcraftError("ShotRecipe shot_id values must be unique")
        for recipe in normalized:
            if recipe.source_time_anchor_seconds + recipe.duration_seconds > (
                source_info["duration"] + (source_info["frame_duration_seconds"] or 0.0) + 1e-6
            ):
                raise ShotcraftError(f"shot {recipe.shot_id} exceeds source video duration")
        raw_directory = Path(job_dir)
        if raw_directory.is_symlink():
            raise ShotcraftError("Shotcraft job directory must not be a symlink")
        directory = raw_directory.resolve()
        if self.workspace not in directory.parents:
            raise ShotcraftError("Shotcraft job directory must remain inside the Muse workspace")
        directory.mkdir(parents=True, exist_ok=True)
        source_hash = sha256_file(source)
        shots = [self._analyze_shot(source, recipe, directory) for recipe in normalized]
        if sha256_file(source) != source_hash:
            raise ShotcraftError("source media changed during frame QA")
        qa_report = {
            "schema_version": 1,
            "source_sha256": source_hash,
            "source_duration_seconds": source_info["duration"],
            "source_frame_rate": source_info["frame_rate"],
            "thresholds": {
                "safe_area_default": list(DEFAULT_SAFE_AREA),
                "brightness_yavg": [BRIGHTNESS_MIN, BRIGHTNESS_MAX],
                "blurdetect_mean_max": BLUR_MEAN_MAX,
                "freezedetect_noise_db": FREEZE_NOISE_DB,
                "freezedetect_min_duration_seconds": FREEZE_MIN_SECONDS,
                "scdet_threshold": SCENE_CHANGE_THRESHOLD,
                "keyframe_sample_fps": KEYFRAME_SAMPLE_FPS,
            },
            "shots": shots,
            "rendered_video_created": False,
        }
        review = {
            "schema_version": 1,
            "adapter_id": self.adapter_id,
            "status": "awaiting_human_review",
            "execution_mode": "plan_review_only",
            "source_path": str(source),
            "source_sha256": source_hash,
            "job_dir": str(directory),
            "recipes": [item.to_dict() for item in normalized],
            "qa_report": qa_report,
            "rendered_video_created": False,
        }
        review["review_sha256"] = _canonical_hash(review, omit=("review_sha256",))
        _write_json(directory / "qa-report.json", qa_report)
        _write_json(directory / "review.json", review)
        return review

    def execute(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise PermissionError("Shotcraft P3 is plan/review only; video rendering is disabled")


def verify_shotcraft_review(review_path: str | Path) -> dict[str, Any]:
    path = Path(review_path)
    if path.is_symlink() or not path.is_file():
        raise PermissionError("Shotcraft review package is missing or unsafe")
    try:
        review = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise PermissionError("Shotcraft review package is unreadable") from exc
    actual = _canonical_hash(review, omit=("review_sha256",))
    if actual != review.get("review_sha256"):
        raise PermissionError("Shotcraft review SHA-256 does not match")
    source = safe_media_file(review.get("source_path", ""), "approved source video")
    if sha256_file(source) != review.get("source_sha256"):
        raise PermissionError("source video changed after Shotcraft review")
    raw_job_dir = Path(review.get("job_dir", ""))
    if raw_job_dir.is_symlink():
        raise PermissionError("Shotcraft job directory must not be a symlink")
    job_dir = raw_job_dir.resolve()
    if path.resolve().parent != job_dir:
        raise PermissionError("Shotcraft review is outside its job directory")
    qa_report_path = job_dir / "qa-report.json"
    if qa_report_path.is_symlink() or not qa_report_path.is_file():
        raise PermissionError("Shotcraft QA report is missing or unsafe")
    try:
        stored_qa_report = json.loads(qa_report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise PermissionError("Shotcraft QA report is unreadable") from exc
    reviewed_qa_report = review.get("qa_report")
    if (
        not isinstance(stored_qa_report, dict)
        or not isinstance(reviewed_qa_report, dict)
        or _canonical_hash(stored_qa_report) != _canonical_hash(reviewed_qa_report)
    ):
        raise PermissionError("Shotcraft QA report differs from the SHA-256-bound review")
    for shot in review.get("qa_report", {}).get("shots", []):
        for frame in shot.get("keyframes", []):
            name = frame.get("path")
            if not isinstance(name, str) or Path(name).name != name or name in {"", ".", ".."}:
                raise PermissionError("Shotcraft keyframe path is unsafe")
            frame_path = job_dir / name
            if frame_path.is_symlink() or not frame_path.is_file() or sha256_file(frame_path) != frame.get("sha256"):
                raise PermissionError("Shotcraft keyframe changed after review")
    return review


def prepare_shotcraft_review(
    workspace: str | Path,
    database: str | Path,
    input_video: str | Path,
    *,
    recipes: list[ShotRecipe | dict[str, Any]],
    adapter: ShotcraftReviewAdapter | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    source = safe_media_file(input_video, "input video")
    source_hash = sha256_file(source)
    normalized = [normalize_recipe(item).to_dict() for item in recipes]
    recipe_hash = hashlib.sha256(
        json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    idempotency_key = f"muse-shotcraft:{source_hash}:{recipe_hash}"
    with TaskQueue(database) as queue:
        existing = queue.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return {"status": "existing", "task": existing}
    job_key = hashlib.sha256(f"{source_hash}:{recipe_hash}".encode("ascii")).hexdigest()[:20]
    job_dir = root / "data" / "video_shotcraft_jobs" / job_key
    engine = adapter or ShotcraftReviewAdapter(root)
    review = engine.plan(source, job_dir=job_dir, recipes=recipes)
    if review.get("source_sha256") != source_hash:
        raise ShotcraftError("source media changed between idempotency check and frame QA")
    initiative_db = root / "data" / "initiatives" / "muse.sqlite3"
    with InitiativeStore(initiative_db) as initiatives:
        initiative = initiatives.propose(
            f"Shotcraft 帧级 QA · {source_hash[:12]} · {recipe_hash[:8]}",
            kind="creative_output",
            creator_value="基于 ShotRecipe 的镜头构图与帧级质量审阅",
            concept=f"对本地视频 {source_hash[:12]} 进行可量化帧级 QA，输出人工审阅建议",
            first_step="抽取关键帧并检查安全区、亮度、模糊、冻结帧与场景切换",
            expected_output="经 TaskQueue SHA-256 审批的 Shotcraft review ZIP 与 QA 报告",
            inspiration_refs=(f"sha256:{source_hash}",),
            priority=65,
        )
    review["initiative_id"] = initiative["id"]
    review["recipe_sha256"] = recipe_hash
    review["review_sha256"] = _canonical_hash(review, omit=("review_sha256",))
    _write_json(job_dir / "review.json", review)
    review_path = job_dir / "review.json"
    with TaskQueue(database) as queue:
        task = queue.enqueue(
            f"Shotcraft 镜头 QA 待审批：{source.name[:80]}（{len(review['recipes'])} 个镜头）",
            {
                "kind": "video_shotcraft_review",
                "adapter_id": engine.adapter_id,
                "initiative_id": initiative["id"],
                "source_path": str(source),
                "source_sha256": source_hash,
                "job_dir": str(job_dir),
                "review_path": str(review_path),
                "review_sha256": review["review_sha256"],
                "recipe_sha256": recipe_hash,
            },
            priority=65,
            recovery_policy="retry",
            idempotency_key=idempotency_key,
            require_approval=True,
            workload_class="media",
            estimated_seconds=120,
        )
    return {
        "status": "waiting_approval",
        "task": task,
        "initiative_id": initiative["id"],
        "review_path": str(review_path),
        "review_sha256": review["review_sha256"],
        "qa_report": review["qa_report"],
        "rendered_video_created": False,
    }


def _safe_path_component(value: Any, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise PermissionError(f"Shotcraft {label} is not a safe path component")
    return value


def approve_shotcraft_review(
    workspace: str | Path,
    database: str | Path,
    task_id: str,
    *,
    actor: str,
) -> dict[str, Any]:
    if not isinstance(actor, str) or not actor.startswith(("user:", "human:")) or not actor.split(":", 1)[1].strip():
        raise PermissionError("Shotcraft approval requires an explicit user: or human: identity")
    root = Path(workspace).resolve()
    worker_id = ShotcraftReviewAdapter.worker_id
    with TaskQueue(database) as queue:
        task = queue.get(task_id)
        if task is None or task.get("payload", {}).get("kind") != "video_shotcraft_review":
            raise KeyError("Shotcraft review task not found")
        if task.get("status") == "succeeded":
            return task.get("payload", {}).get("_result") or {"status": "completed", "task": task}
        payload = task["payload"]
        review_path = Path(payload["review_path"])
        job_dir = Path(payload["job_dir"])
        resolved_job_dir = job_dir.resolve()
        if (
            review_path.is_symlink() or job_dir.is_symlink()
            or root not in resolved_job_dir.parents
            or review_path.resolve().parent != resolved_job_dir
        ):
            raise PermissionError("Shotcraft review path is missing, unsafe, or outside the Muse workspace")
        review = verify_shotcraft_review(review_path)
        actual_hash = review["review_sha256"]
        if actual_hash != payload.get("review_sha256"):
            raise PermissionError("Shotcraft review differs from the TaskQueue payload hash")
        initiative_id = _safe_path_component(payload.get("initiative_id"), "initiative id")
        task_component = _safe_path_component(task_id, "task id")
        version_id = "shotcraft-" + actual_hash[:16]
        products_root = safe_workspace_output_path(root, root / "data" / "products", "product root")
        product_dir = safe_workspace_output_path(
            root, products_root / initiative_id / version_id, "product destination",
        )
        staging_dir = safe_workspace_output_path(
            root, products_root / (".staging-shotcraft-" + task_component), "product staging",
        )
        if task.get("status") == "waiting_approval":
            queue.approve(task_id, approved_by=actor, payload_hash=actual_hash)
        elif task.get("status") != "queued":
            raise PermissionError("Shotcraft task is not waiting for approval or ready for review packaging")
        events = queue.events(task_id, limit=200)
        approved_events = [
            event for event in events
            if event.get("event_type") == "human.decision"
            and isinstance(event.get("payload"), dict)
            and event["payload"].get("decision") == "approved"
        ]
        if not approved_events or approved_events[-1].get("payload", {}).get("payload_hash") != actual_hash:
            raise PermissionError("Shotcraft approval event is not bound to the current review SHA-256")
        claimed = queue.claim_next(worker_id=worker_id, task_id=task_id)
        if claimed is None:
            raise RuntimeError("approved Shotcraft review task could not be claimed")
        try:
            if staging_dir.exists():
                if not staging_dir.is_dir() or any(item.is_symlink() for item in staging_dir.iterdir()):
                    raise PermissionError("Shotcraft existing staging directory is unsafe")
            if staging_dir.exists():
                shutil.rmtree(staging_dir)
            staging_dir.mkdir(parents=True, exist_ok=False)
            shutil.copy2(review_path, staging_dir / "review.json")
            shutil.copy2(job_dir / "qa-report.json", staging_dir / "qa-report.json")
            for shot in review["qa_report"]["shots"]:
                for frame in shot["keyframes"]:
                    shutil.copy2(job_dir / frame["path"], staging_dir / frame["path"])
            manifest, files = finalize_product_package(
                staging_dir,
                product_dir,
                manifest_base={
                    "product_kind": "video_shotcraft_review",
                    "artifact_type": "review_only",
                    "task_id": task_id,
                    "initiative_id": initiative_id,
                    "source_sha256": payload["source_sha256"],
                    "review_sha256": actual_hash,
                    "rendered_video_created": False,
                },
            )
            verified_manifest, verified_files = verify_product_package(product_dir)
            if verified_manifest != manifest or verified_files != files:
                raise ShotcraftError("Shotcraft review ZIP verification changed after packaging")
            relative_path = product_dir.relative_to(root).as_posix()
            with InitiativeStore(root / "data" / "initiatives" / "muse.sqlite3") as initiatives:
                ledger_event = initiatives.record_product_artifact(
                    initiative_id,
                    relative_path=relative_path,
                    package_sha256=files["product.zip"],
                    validated=True,
                    artifact_metadata={
                        "artifact_kind": "video_shotcraft_review",
                        "task_id": task_id,
                        "review_sha256": actual_hash,
                        "rendered_video_created": False,
                    },
                )
            result = {
                "status": "completed",
                "task_id": task_id,
                "initiative_id": initiative_id,
                "product_path": relative_path,
                "product_zip_sha256": files["product.zip"],
                "review_sha256": actual_hash,
                "ledger_event_id": ledger_event["id"],
                "rendered_video_created": False,
            }
            finished = queue.finish(task_id, status="succeeded", result=result, worker_id=worker_id)
            if finished is None:
                raise RuntimeError("Shotcraft review task lease was lost before completion")
            return result
        except Exception as exc:
            queue.finish(
                task_id,
                status="failed",
                result={
                    "error_code": "shotcraft.review_package_failed",
                    "failure_category": "storage",
                    "retryable": False,
                    "recovery_guidance": "Inspect the review package and product directory before creating a new review task.",
                    "exception_type": type(exc).__name__,
                },
                worker_id=worker_id,
            )
            raise


def reject_shotcraft_review(
    database: str | Path,
    task_id: str,
    *,
    actor: str,
    reason: str = "",
) -> dict[str, Any]:
    if not isinstance(actor, str) or not actor.startswith(("user:", "human:")) or not actor.split(":", 1)[1].strip():
        raise PermissionError("Shotcraft rejection requires an explicit user: or human: identity")
    with TaskQueue(database) as queue:
        task = queue.get(task_id)
        if task is None or task.get("payload", {}).get("kind") != "video_shotcraft_review":
            raise KeyError("Shotcraft review task not found")
        updated = queue.cancel(task_id, cancelled_by=actor, reason=reason or "Shotcraft review rejected")
        queue.record_human_decision(
            task_id, decision="rejected", actor=actor, confirmation="REJECT",
            source="muse-video-shotcraft",
        )
        return {"task_id": task_id, "status": updated["status"], "decision": "rejected"}
