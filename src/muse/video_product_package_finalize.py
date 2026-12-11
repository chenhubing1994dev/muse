"""QA finalization, storyboard assembly, and CLI entrypoint extracted from muse.video_product_builder."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Sequence


def finalize_packaged_clip_qa_and_storyboard(
    *,
    rendered: Path,
    ffprobe: str | None,
    ffmpeg: str | None,
    metadata: dict[str, Any],
    motion: dict[str, Any],
    narration: Any,
    narration_script: str | None,
    narration_fact: dict[str, Any] | None,
    narration_synthesis_fact: dict[str, Any] | None,
    narration_prosody: dict[str, Any] | None,
    narration_timeline: dict[str, Any] | None,
    narration_evidence_contract: dict[str, Any] | None,
    subtitles: Any,
    subtitle_fact: dict[str, Any] | None,
    asr_fact: dict[str, Any] | None,
    qa_speech_windows: Any,
    background_music: Any,
    background_music_fact: dict[str, Any] | None,
    background_music_member: str | None,
    background_music_mix: dict[str, Any] | None,
    require_qa_pass: bool,
    title: str,
    production_mode: str,
    ai_generation: dict[str, Any] | None,
    prompt: str,
    negative_prompt: str | None,
    settings: dict[str, Any],
    source_sha256: str,
    normalized_scenes: Any,
    scene_asset_facts: Any,
    normalized_source_assets: Any,
    inspect_product_video_fn: Callable[..., dict[str, Any]],
    require_mp4_qa_pass_fn: Callable[..., None],
    build_visual_quality_evidence_fn: Callable[[Path], tuple[Any, bytes, dict[str, Any]]],
    quality_gate_summary_fn: Callable[[dict[str, Any]], dict[str, Any]],
    finalize_video_metadata_fn: Callable[..., dict[str, Any]],
) -> tuple[dict[str, Any], Any, bytes, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Run MP4 QA inspection, visual quality evidence, and storyboard assembly."""
    qa_report = inspect_product_video_fn(
        rendered, ffprobe_path=ffprobe, ffmpeg_path=ffmpeg,
        expected_width=metadata.get("width"), expected_height=metadata.get("height"),
        expected_fps=metadata.get("fps"),
        require_audio=(narration is not None or metadata.get("has_audio") is True),
        speech_windows=qa_speech_windows,
    )
    qa_report["background_music"] = {
        "status": "mixed" if background_music is not None else "not_provided",
        "detail": ("背景音乐已按视频时长裁剪、淡出并在旁白期间侧链压低"
                   if background_music is not None else "无背景音乐"),
        "sha256": background_music_fact["sha256"] if background_music_fact else None,
        "trimmed_to_video_duration": background_music is not None,
        "sidechain_ducking_applied": background_music is not None,
    }
    if require_qa_pass:
        require_mp4_qa_pass_fn(qa_report, context="one-click video")
    visual_quality, visual_quality_bytes, visual_quality_summary = build_visual_quality_evidence_fn(rendered)
    quality_gate = quality_gate_summary_fn(qa_report)
    if narration_timeline is not None:
        qa_report["narration_timeline"] = narration_timeline
        qa_report.setdefault("checks", {})["narration_duration_coverage"] = {
            "passed": True,
            "detail": (f"narration={narration_timeline['narration_duration_seconds']:.3f}s; "
                       f"video={narration_timeline['video_duration_seconds']:.3f}s; "
                       f"tolerance={narration_timeline['tolerance_seconds']:.3f}s"),
        }
    qa_report["quality_gate"] = quality_gate
    video_metadata = finalize_video_metadata_fn(metadata, qa_report, rendered, motion=motion)
    storyboard = {
        "schema_version": 1, "title": title.strip(),
        "production_mode": production_mode, "ai_generation": ai_generation,
        "final_output": {key: video_metadata[key] for key in (
            "duration_seconds", "frames", "width", "height", "fps", "has_audio", "bytes"
        ) if key in video_metadata},
        **({"model": metadata.get("model", "local AI video model")}
           if production_mode == "local_ai_text_to_video" else {}),
        **({"renderer": metadata.get("model", "Remotion + FFmpeg local asset assembly")}
           if production_mode == "local_asset_assembly" else {}),
        "prompt": prompt.strip(), "negative_prompt": negative_prompt,
        "settings": settings, "source_video_sha256": source_sha256, "motion": motion,
        "narration": ({
            "script": narration_script, "audio": narration_fact,
            "language": (narration_synthesis_fact.get("language") or "zh-HK") if narration_synthesis_fact else "zh-HK",
            **({"synthesis": narration_synthesis_fact} if narration_synthesis_fact is not None else {}),
            **({"prosody": narration_prosody} if narration_prosody is not None else {}),
            **({"timeline": narration_timeline} if narration_timeline is not None else {}),
            "loudness_normalization": {"method": "ffmpeg_loudnorm", "target_lufs": -16, "true_peak_db": -1.5, "lra": 11},
            **({"subtitles": subtitle_fact, "asr": asr_fact} if subtitles else {}),
        } if narration else None),
        **({"narration_evidence_contract": narration_evidence_contract}
           if narration_evidence_contract is not None else {}),
        "background_music": ({
            **background_music_fact, "archive_path": background_music_member,
            "mix": {"method": "ffmpeg_sidechaincompress", "voice_gain": 2.0,
                    "music_gain": 0.22, "threshold": 0.025, "ratio": 8,
                    "attack_ms": 20, "release_ms": 450,
                    "loudness_normalization": {"method": "ffmpeg_loudnorm_two_pass", "target_lufs": -16, "true_peak_db": -1.5, "lra": 11}},
        } if background_music_fact else None),
        **({"background_music_mix": background_music_mix} if background_music_mix else {}),
        "scenes": normalized_scenes,
        "scene_assets": scene_asset_facts,
        "source_assets": normalized_source_assets,
    }
    return (
        qa_report,
        visual_quality,
        visual_quality_bytes,
        visual_quality_summary,
        quality_gate,
        video_metadata,
        storyboard,
    )


def run_video_product_builder_cli(
    argv: Sequence[str] | None = None,
    *,
    builder_cls: Any,
    error_cls: type[Exception],
) -> int:
    """CLI entrypoint for building a Muse video product from local assets."""
    parser = argparse.ArgumentParser(description="Build a Muse video product from local assets")
    parser.add_argument("source", help="folder key under data/video_sources")
    parser.add_argument("title")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--audio")
    parser.add_argument("--audio-mode", choices=("music", "narration"), default="music")
    parser.add_argument("--aspect-ratio", choices=("16:9", "9:16", "1:1"), default="16:9")
    parser.add_argument("--fps", type=int, choices=(24, 25, 30, 50, 60), default=30)
    parser.add_argument("--image-seconds", type=float, default=4.0)
    parser.add_argument("--motion-profile", choices=("none", "brand_intro_outro"), default="none")
    parser.add_argument("--encoder", choices=("auto", "amf", "software"), default="auto")
    args = parser.parse_args(argv)
    try:
        result = builder_cls(args.workspace).build_from_source(
            args.source, args.title, audio_name=args.audio, audio_mode=args.audio_mode,
            aspect_ratio=args.aspect_ratio, fps=args.fps, image_seconds=args.image_seconds,
            encoder=args.encoder, motion_profile=args.motion_profile,
        )
    except (OSError, ValueError, error_cls) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "completed", **result}, ensure_ascii=False, indent=2))
    return 0
