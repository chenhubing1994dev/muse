"""Dual-aspect studio delivery bundle and 3x2 visual QA contact-sheet helpers for Cantonese Wan 2.1 videos."""
from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DELIVERY_PRESETS: dict[str, dict[str, Any]] = {
    "landscape_480p": {"width": 832, "height": 480, "fps": 24, "layout_mode": "fill"},
    "landscape_720p": {"width": 1280, "height": 720, "fps": 24, "layout_mode": "fill"},
    "portrait_720p": {"width": 720, "height": 1280, "fps": 24, "layout_mode": "cinema_blur"},
}


def generate_video_contact_sheet(
    video_path: str | Path,
    output_path: str | Path,
    *,
    ffmpeg_path: str,
    duration_seconds: float,
    tile_width: int = 426,
) -> dict[str, Any]:
    """Generate a 3x2 visual QA contact sheet spanning title card, body cues, and closing outro."""
    vid = Path(video_path)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(1.5, float(duration_seconds))
    tw = max(120, int(tile_width))
    timestamps = [
        min(1.0, dur * 0.12),
        dur * 0.22,
        dur * 0.42,
        dur * 0.62,
        dur * 0.80,
        max(1.0, dur - 1.2),
    ]
    tmp_frames: list[Path] = []
    try:
        for idx, t_sec in enumerate(timestamps):
            frame_path = out.parent / f"._muse_sheet_f{idx}.png"
            subprocess.run(
                [
                    ffmpeg_path, "-y", "-ss", f"{t_sec:.2f}", "-i", str(vid),
                    "-frames:v", "1", "-vf", f"scale={tw}:-2:flags=lanczos",
                    str(frame_path),
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            tmp_frames.append(frame_path)
        cmd = [ffmpeg_path, "-y"]
        for fp in tmp_frames:
            cmd.extend(["-i", str(fp)])
        cmd.extend([
            "-filter_complex",
            "xstack=inputs=6:layout=0_0|w0+6_0|w0+w1+12_0|0_h0+6|w0+6_h0+6|w0+w1+12_h0+6:fill=0x101218",
            "-frames:v", "1", "-q:v", "3", str(out),
        ])
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    finally:
        for fp in tmp_frames:
            fp.unlink(missing_ok=True)
    return {
        "file": out.name,
        "bytes": out.stat().st_size,
        "sha256": _sha256_file(out),
        "timestamps": [round(t, 2) for t in timestamps],
    }


def compose_cantonese_dual_aspect_bundle(
    *,
    narration_text: str,
    shot_paths: list[str | Path],
    output_dir: str | Path,
    presets: Sequence[str] = ("landscape_720p", "portrait_720p"),
    filename_stem: str = "muse_cantonese",
    generate_contact_sheet: bool = True,
    generate_covers: bool = True,
    cover_theme: str = "obsidian_gold",
    accent_hex: str | None = None,
    generate_cover_ab: bool = False,
    generate_publish_kit: bool = True,
    creative_pack: dict[str, Any] | None = None,
    composer_fn: Callable[..., dict[str, Any]] | None = None,
    **compose_kwargs: Any,
) -> dict[str, Any]:
    """Produce a multi-preset studio bundle while executing TTS, Whisper ASR, and audio mastering only once."""
    preset_list = [str(p).strip() for p in presets if str(p).strip()]
    if not preset_list:
        raise ValueError("presets must contain at least one delivery preset name")
    unknown = [p for p in preset_list if p not in DELIVERY_PRESETS]
    if unknown:
        raise ValueError(f"Unknown delivery preset(s): {', '.join(unknown)}")

    if composer_fn is None:
        from muse import cantonese_wan21_composer as _composer_mod
        composer_fn = _composer_mod.compose_cantonese_wan21_video

    bundle_root = Path(output_dir)
    bundle_root.mkdir(parents=True, exist_ok=True)
    t_bundle = time.monotonic()

    variants: dict[str, dict[str, Any]] = {}
    first_dir: Path | None = None
    first_ev: dict[str, Any] | None = None
    base_kwargs = {
        k: v
        for k, v in compose_kwargs.items()
        if k not in {
            "width", "height", "fps", "layout_mode", "output_filename",
            "precomputed_asr", "precomputed_asr_srt_path",
            "precomputed_mastered_wav", "precomputed_audio_mix_info",
            "generate_contact_sheet",
        }
    }

    for idx, preset_name in enumerate(preset_list):
        cfg = DELIVERY_PRESETS[preset_name]
        variant_dir = bundle_root / preset_name
        variant_file = f"{filename_stem}_{preset_name}.mp4"
        call_kwargs = dict(base_kwargs)
        if idx > 0 and first_dir is not None and first_ev is not None:
            shared_wav = first_dir / "cantonese_narration_48k.wav"
            if shared_wav.is_file():
                call_kwargs["existing_wav"] = shared_wav
            call_kwargs["precomputed_asr"] = first_ev.get("asr_summary")
            shared_asr_srt = first_dir / "subtitles_asr.srt"
            if shared_asr_srt.is_file():
                call_kwargs["precomputed_asr_srt_path"] = shared_asr_srt
            shared_master = first_dir / "mastered_audio_48k.wav"
            if shared_master.is_file():
                call_kwargs["precomputed_mastered_wav"] = shared_master
                call_kwargs["precomputed_audio_mix_info"] = first_ev.get("audio_mix")

        ev = composer_fn(
            narration_text=narration_text,
            shot_paths=shot_paths,
            output_dir=variant_dir,
            output_filename=variant_file,
            width=int(cfg["width"]),
            height=int(cfg["height"]),
            fps=int(cfg["fps"]),
            layout_mode=str(cfg["layout_mode"]),
            generate_contact_sheet=generate_contact_sheet,
            **call_kwargs,
        )
        if idx == 0:
            first_dir = variant_dir
            first_ev = ev
        variants[preset_name] = ev

    total_elapsed = round(time.monotonic() - t_bundle, 3)
    all_qa_passed = all(bool((ev.get("video_qa") or {}).get("passed")) for ev in variants.values())
    manifest = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dual_aspect_studio_bundle",
        "presets": preset_list,
        "total_elapsed_seconds": total_elapsed,
        "all_qa_passed": all_qa_passed,
        "shared_reuse": {
            "tts_calls": 0 if base_kwargs.get("existing_wav") else 1,
            "asr_calls": 1,
            "audio_master_calls": 1 if base_kwargs.get("enable_bgm_ducking", True) else 0,
        },
        "variants": {
            name: {
                "directory": name,
                "mp4_file": f"{name}/{(ev.get('final_mp4') or {}).get('file')}",
                "mp4_bytes": (ev.get("final_mp4") or {}).get("bytes"),
                "mp4_sha256": (ev.get("final_mp4") or {}).get("sha256"),
                "contact_sheet": (
                    f"{name}/{(ev.get('contact_sheet') or {}).get('file')}"
                    if ev.get("contact_sheet")
                    else None
                ),
                "encode_elapsed_seconds": ev.get("encode_elapsed_seconds"),
                "asr_elapsed_seconds": ev.get("asr_elapsed_seconds"),
                "asr_reused": bool((ev.get("asr_summary") or {}).get("reused")),
                "audio_master_reused": bool((ev.get("audio_mix") or {}).get("reused_master")),
                "video_qa_passed": bool((ev.get("video_qa") or {}).get("passed")),
                "warnings": (ev.get("video_qa") or {}).get("warnings") or [],
            }
            for name, ev in variants.items()
        },
    }
    covers_info: dict[str, dict[str, Any]] | None = None
    if generate_covers:
        from muse.creative_cover_studio import generate_dual_aspect_covers

        land_mp4 = None
        port_mp4 = None
        for pname, info in manifest["variants"].items():
            mp4_rel = info.get("mp4_file")
            if not mp4_rel:
                continue
            full_mp4 = bundle_root / mp4_rel
            if not full_mp4.is_file():
                continue
            if "portrait" in pname and port_mp4 is None:
                port_mp4 = full_mp4
            elif land_mp4 is None:
                land_mp4 = full_mp4
        cover_title = str(
            base_kwargs.get("title_card")
            or (creative_pack or {}).get("title_card")
            or filename_stem.replace("_", " ")
        )
        cover_sub = str(base_kwargs.get("outro_card") or (creative_pack or {}).get("outro_card") or "粵語雙畫幅高清實戰版")
        alt_title = None
        if isinstance(creative_pack, dict):
            bili = ((creative_pack.get("platforms") or {}).get("bilibili") or {})
            cands = bili.get("title_candidates") or []
            if len(cands) >= 2:
                alt_title = str(cands[1])[:18]
        covers_info = generate_dual_aspect_covers(
            title=cover_title,
            output_dir=bundle_root,
            brand_tag=str(base_kwargs.get("brand_tag") or "MUSE STUDIO"),
            subtitle=cover_sub,
            badge="720P 雙畫幅",
            landscape_video=land_mp4,
            portrait_video=port_mp4,
            accent_hex=accent_hex,
            theme=cover_theme,
            alt_title=alt_title,
            generate_ab_sheet=generate_cover_ab,
        )
        manifest["covers"] = covers_info

    effective_pack = creative_pack
    if effective_pack is None and (bundle_root / "creative_pack.json").is_file():
        try:
            effective_pack = json.loads((bundle_root / "creative_pack.json").read_text(encoding="utf-8"))
        except Exception as exc:
            record_suppressed_error("cantonese_studio_bundle.compose_cantonese_dual_aspect_bundle", exc)
            effective_pack = None
    if effective_pack is not None or covers_info is not None:
        from muse.creative_cover_studio import write_delivery_handoff_readme

        manifest["delivery_readme"] = write_delivery_handoff_readme(
            output_dir=bundle_root,
            creative_pack=effective_pack,
            bundle_manifest=manifest,
            covers=covers_info,
        )

    manifest_path = bundle_root / "delivery_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    publish_kit_info: dict[str, Any] | None = None
    if generate_publish_kit and (effective_pack is not None or manifest.get("variants")):
        from muse.creative_publish_studio import build_publish_kit

        publish_kit_info = build_publish_kit(bundle_root)
        manifest["publish_kit"] = publish_kit_info
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    bundle_sums: list[str] = []
    for name, info in manifest["variants"].items():
        if info.get("mp4_sha256") and info.get("mp4_file"):
            bundle_sums.append(f"{info['mp4_sha256']}  {info['mp4_file']}")
        sheet_rel = info.get("contact_sheet")
        if sheet_rel and (bundle_root / sheet_rel).is_file():
            bundle_sums.append(f"{_sha256_file(bundle_root / sheet_rel)}  {sheet_rel}")
    if covers_info:
        for cinfo in covers_info.values():
            if cinfo.get("sha256") and cinfo.get("file"):
                bundle_sums.append(f"{cinfo['sha256']}  {cinfo['file']}")
    if manifest.get("delivery_readme") and manifest["delivery_readme"].get("sha256"):
        bundle_sums.append(f"{manifest['delivery_readme']['sha256']}  {manifest['delivery_readme']['file']}")
    if publish_kit_info:
        for key in ("studio_preview_html", "publish_calendar_csv", "wan21_shots_queue_json"):
            item_info = publish_kit_info.get(key)
            if isinstance(item_info, dict) and item_info.get("sha256") and item_info.get("file"):
                bundle_sums.append(f"{item_info['sha256']}  {item_info['file']}")
    bundle_sums.append(f"{_sha256_file(manifest_path)}  {manifest_path.name}")
    (bundle_root / "SHA256SUMS.txt").write_text("\n".join(bundle_sums) + "\n", encoding="utf-8")
    return manifest
