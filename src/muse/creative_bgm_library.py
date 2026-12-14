"""Local BGM Asset Library & Sidechain-Ducked Audio Stem Mixer (zero-reencode video `-c:v copy`).

Indexes local royalty-free BGM audio tracks (with optional procedural starter bed synthesis via FFmpeg),
probes acoustic metadata & loudness, auto-matches tracks by mood/style, and mixes sidechain-ducked BGM
into any delivery MP4 normalized to broadcast loudness while copying the video stream bit-for-bit.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac"}
_MOOD_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("editorial", ("warm", "editorial", "magazine", "ambient", "pad", "jazz")),
    ("story", ("lofi", "lo_fi", "story", "city", "groove", "chill", "night")),
    ("tutorial", ("tech", "focus", "pulse", "minimal", "tutorial", "clean")),
    ("contrarian", ("tension", "pulse", "drive", "cinematic", "beat")),
)
_STARTER_BEDS: tuple[tuple[str, str, str], ...] = (
    (
        "studio_warm_pad.wav",
        "editorial",
        "0.14*sin(2*PI*130.81*t)+0.11*sin(2*PI*196.00*t)+0.09*sin(2*PI*246.94*t)+0.06*sin(2*PI*329.63*t)*(0.7+0.3*sin(2*PI*0.25*t))",
    ),
    (
        "cantonese_lofi_groove.wav",
        "story",
        "0.13*sin(2*PI*110.00*t)+0.10*sin(2*PI*164.81*t)+0.08*sin(2*PI*196.00*t)*(0.6+0.4*sin(2*PI*1.2*t))+0.05*sin(2*PI*261.63*t)",
    ),
    (
        "tech_focus_pulse.wav",
        "tutorial",
        "0.12*sin(2*PI*146.83*t)+0.09*sin(2*PI*220.00*t)*(0.55+0.45*sin(2*PI*2.0*t))+0.07*sin(2*PI*293.66*t)",
    ),
)
_LUFS_RE = re.compile(r"\bI:\s*(-?\d+(?:\.\d+)?)\s*LUFS")
_MEAN_VOL_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")


def _resolve_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, f"{name}.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _infer_mood(filename: str) -> str:
    low = filename.lower()
    for mood, kws in _MOOD_KEYWORDS:
        if any(k in low for k in kws):
            return mood
    return "general"


def _probe_media(path: Path, ffprobe: str | None) -> dict[str, Any]:
    if not ffprobe:
        return {"duration_sec": 0.0, "sample_rate": 48000, "channels": 2, "codec": "unknown"}
    res = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return {"duration_sec": 0.0, "sample_rate": 48000, "channels": 2, "codec": "unknown"}
    payload = json.loads(res.stdout or "{}")
    st = (payload.get("streams") or [{}])[0]
    dur = float((payload.get("format") or {}).get("duration") or 0.0)
    return {
        "duration_sec": round(max(0.0, dur), 2),
        "sample_rate": int(st.get("sample_rate") or 48000),
        "channels": int(st.get("channels") or 2),
        "codec": str(st.get("codec_name") or "unknown"),
    }


def _measure_lufs(path: Path, ffmpeg: str | None) -> float | None:
    if not ffmpeg:
        return None
    res = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    matches = _LUFS_RE.findall(res.stderr or "")
    if matches:
        return round(float(matches[-1]), 2)
    m2 = _MEAN_VOL_RE.search(res.stderr or "")
    return round(float(m2.group(1)), 2) if m2 else None


def init_starter_bgm_library(
    library_dir: str | Path,
    *,
    duration_sec: float = 16.0,
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    """Synthesize 3 offline royalty-free stereo 48kHz starter BGM beds via FFmpeg."""
    ffmpeg = _resolve_bin("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to initialize starter BGM library")
    root = Path(library_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    dur = max(6.0, min(60.0, float(duration_sec)))
    fade_out_st = max(1.0, dur - 1.5)
    created: list[dict[str, Any]] = []
    for fname, mood, expr in _STARTER_BEDS:
        out_wav = root / fname
        if out_wav.is_file() and out_wav.stat().st_size > 4096 and not overwrite:
            created.append({"file": fname, "mood": mood, "status": "existing"})
            continue
        af = f"lowpass=f=1800,aecho=0.8:0.7:45:0.25,afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_st:.2f}:d=1.5"
        subprocess.run(
            [
                ffmpeg, "-y",
                "-f", "lavfi", "-i", f"aevalsrc={expr}|{expr}:s=48000:d={dur:.2f}",
                "-af", af,
                "-c:a", "pcm_s16le",
                str(out_wav),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        created.append({"file": fname, "mood": mood, "status": "created"})
    return created


def scan_bgm_library(
    library_dir: str | Path = "artifacts/bgm_library",
    *,
    init_starters: bool = False,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Scan local BGM folder, probe acoustic metrics & loudness, and export index, Markdown catalog & SHA256SUMS."""
    root = Path(library_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    starters_info = init_starter_bgm_library(root) if init_starters else []

    ffmpeg = _resolve_bin("ffmpeg")
    ffprobe = _resolve_bin("ffprobe")
    tracks: list[dict[str, Any]] = []

    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in _AUDIO_EXTS or p.name.startswith("._"):
            continue
        meta = _probe_media(p, ffprobe)
        lufs = _measure_lufs(p, ffmpeg)
        tracks.append(
            {
                "file": p.relative_to(root).as_posix(),
                "name": p.stem,
                "mood": _infer_mood(p.name),
                "duration_sec": meta["duration_sec"],
                "sample_rate": meta["sample_rate"],
                "channels": meta["channels"],
                "codec": meta["codec"],
                "integrated_lufs": lufs,
                "bytes": p.stat().st_size,
                "sha256": _sha256_file(p),
            }
        )

    out_root = Path(output_dir).resolve() if output_dir is not None else root
    out_root.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "library_dir": str(root),
        "tracks_count": len(tracks),
        "starters_initialized": starters_info,
        "tracks": tracks,
    }

    md_lines = [
        "# Muse 本地 BGM 音乐素材库目录",
        "",
        f"- **素材库路径**：`{root}`｜**可用曲目**：{len(tracks)} 首",
        "",
        "| 曲目文件 | 情绪标签 | 时长 (s) | 采样率 | 综合响度 (LUFS) | 大小 (KB) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for tr in tracks:
        lufs_s = f"{tr['integrated_lufs']}" if tr["integrated_lufs"] is not None else "-"
        md_lines.append(
            f"| `{tr['file']}` | `{tr['mood']}` | {tr['duration_sec']} | {tr['sample_rate']} Hz | {lufs_s} | {round(tr['bytes']/1024, 1)} |"
        )
    md_lines.append("")

    checksum_lines: list[str] = []
    md_path = out_root / "BGM_LIBRARY_CATALOG.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    idx_path = out_root / "bgm_library_index.json"
    idx_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(idx_path)}  {idx_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    payload["artifacts"] = {
        "catalog_md": md_path.name,
        "index_json": idx_path.name,
        "sha256sums": sums_path.name,
    }
    return payload


def _resolve_target_video(target: Path) -> tuple[Path, Path, dict[str, Any]]:
    pack: dict[str, Any] = {}
    if target.is_file():
        for cand_pack in (target.parent / "creative_pack.json", target.parent.parent / "creative_pack.json"):
            if cand_pack.is_file():
                try:
                    pack = json.loads(cand_pack.read_text(encoding="utf-8-sig"))
                except Exception as exc:
                    record_suppressed_error("creative_bgm_library._resolve_target_video", exc)
                    pack = {}
                break
        return target, target.parent / "bgm_mixed", pack

    if not target.is_dir():
        raise FileNotFoundError(f"Target video or delivery directory not found: {target}")
    if (target / "creative_pack.json").is_file():
        try:
            pack = json.loads((target / "creative_pack.json").read_text(encoding="utf-8-sig"))
        except Exception as exc:
            record_suppressed_error("creative_bgm_library._resolve_target_video", exc)
            pack = {}
    for cand in (
        *(sorted((target / "branded_video").glob("*_branded.mp4")) if (target / "branded_video").is_dir() else []),
        *(sorted((target / "audio_master").glob("*_mastered.mp4")) if (target / "audio_master").is_dir() else []),
        *(sorted((target / "landscape_720p").glob("*.mp4")) if (target / "landscape_720p").is_dir() else []),
        *sorted(target.glob("*.mp4")),
    ):
        if cand.is_file() and cand.stat().st_size > 4096:
            return cand, target / "bgm_mixed", pack
    raise FileNotFoundError(f"No playable MP4 video found under: {target}")


def mix_bgm_onto_video(
    target_path: str | Path,
    *,
    bgm_path: str | Path | None = None,
    library_dir: str | Path = "artifacts/bgm_library",
    mood: str | None = None,
    bgm_gain_db: float = -18.0,
    duck_threshold: float = 0.03,
    duck_ratio: float = 6.0,
    target_lufs: float = -14.0,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Mix sidechain-ducked local BGM onto a video while bit-for-bit copying the video stream (`-c:v copy`)."""
    ffmpeg = _resolve_bin("ffmpeg")
    ffprobe = _resolve_bin("ffprobe")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for BGM mixing")

    src_mp4, default_out, pack = _resolve_target_video(Path(target_path).resolve())
    out_root = Path(output_dir).resolve() if output_dir is not None else default_out
    out_root.mkdir(parents=True, exist_ok=True)

    desired_mood = str(mood or pack.get("style") or "editorial").strip().lower()
    chosen_bgm: Path
    if bgm_path is not None:
        chosen_bgm = Path(bgm_path).resolve()
        if not chosen_bgm.is_file():
            raise FileNotFoundError(f"BGM audio file not found: {chosen_bgm}")
    else:
        lib_root = Path(library_dir).resolve()
        lib_info = scan_bgm_library(lib_root, init_starters=True)
        tracks = lib_info["tracks"]
        matched = [t for t in tracks if t["mood"] == desired_mood]
        picked = matched[0] if matched else tracks[0]
        chosen_bgm = lib_root / picked["file"]

    vmeta = _probe_media(src_mp4, ffprobe)
    dur = max(1.0, float(vmeta["duration_sec"] or 10.0))
    fade_out_st = max(0.5, round(dur - min(2.0, dur * 0.2), 2))
    out_mp4 = out_root / f"{src_mp4.stem}_bgm.mp4"

    fc = (
        "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[voice_mix][voice_sc];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{dur:.2f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out_st:.2f}:d=1.8,volume={float(bgm_gain_db):.1f}dB[bgm_lvl];"
        f"[bgm_lvl][voice_sc]sidechaincompress=threshold={float(duck_threshold):.3f}:ratio={float(duck_ratio):.1f}:attack=25:release=300[bgm_ducked];"
        f"[voice_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"loudnorm=I={float(target_lufs):.1f}:TP=-1.5:LRA=11[aout]"
    )

    subprocess.run(
        [
            ffmpeg, "-y",
            "-i", str(src_mp4),
            "-stream_loop", "-1", "-i", str(chosen_bgm),
            "-filter_complex", fc,
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )

    dec = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    full_decode_ok = dec.returncode == 0 and not dec.stderr.strip()
    out_lufs = _measure_lufs(out_mp4, ffmpeg)
    mp4_sha = _sha256_file(out_mp4)
    checksum_lines = [f"{mp4_sha}  {out_mp4.name}"]

    md_lines = [
        f"# 智能闪避配乐混音报告：{src_mp4.name}",
        "",
        f"- **输出成片**：`{out_mp4.name}`（{round(out_mp4.stat().st_size / (1024 * 1024), 2)} MB，时长 {dur}s）",
        f"- **视频轨处理**：`copy`（零重编码无损保留画质）｜**解码核验**：`{'PASS' if full_decode_ok else 'CHECK'}`",
        f"- **选用 BGM**：`{chosen_bgm.name}`（情绪标签 `{_infer_mood(chosen_bgm.name)}`，基础增益 `{bgm_gain_db} dB`）",
        f"- **侧链闪避参数**：`threshold={duck_threshold}` · `ratio={duck_ratio}:1`｜**目标 / 实测响度**：`{target_lufs} LUFS` / `{out_lufs} LUFS`",
        "",
    ]
    md_path = out_root / "BGM_MIX_REPORT.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest: dict[str, Any] = {
        "mixed_at": datetime.now(timezone.utc).isoformat(),
        "source_video": str(src_mp4),
        "bgm_file": str(chosen_bgm),
        "bgm_name": chosen_bgm.name,
        "mood": desired_mood,
        "output_video": out_mp4.name,
        "duration_sec": dur,
        "bytes": out_mp4.stat().st_size,
        "sha256": mp4_sha,
        "video_stream_copied": True,
        "sidechain_ducking": {"threshold": duck_threshold, "ratio": duck_ratio, "bgm_gain_db": bgm_gain_db},
        "target_lufs": target_lufs,
        "measured_lufs": out_lufs,
        "full_decode_ok": full_decode_ok,
        "report_md": md_path.name,
    }
    man_path = out_root / "bgm_mix_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    manifest["sha256sums_file"] = sums_path.name
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse bgm",
        description="Local BGM Asset Library scanner & zero-reencode sidechain-ducked video BGM mixer.",
    )
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan local BGM library & optionally synthesize 3 royalty-free starter beds")
    p_scan.add_argument("--library-dir", default="artifacts/bgm_library", help="BGM library folder")
    p_scan.add_argument("--init-starters", action="store_true", help="Synthesize 3 offline stereo 48kHz starter beds")
    p_scan.add_argument("--output-dir", default=None, help="Optional catalog output directory")

    p_mix = sub.add_parser("mix", help="Mix sidechain-ducked BGM onto MP4 while copying video stream bit-for-bit")
    p_mix.add_argument("target_path", help="Delivery directory or MP4 file")
    p_mix.add_argument("--bgm", default=None, help="Optional explicit local BGM audio path")
    p_mix.add_argument("--library-dir", default="artifacts/bgm_library", help="Local BGM library directory")
    p_mix.add_argument("--mood", default=None, help="Preferred mood (editorial / story / tutorial / contrarian)")
    p_mix.add_argument("--bgm-gain-db", type=float, default=-18.0, help="Base BGM gain in dB (default: -18.0)")
    p_mix.add_argument("--target-lufs", type=float, default=-14.0, help="Final EBU R128 loudness target (default: -14.0)")
    p_mix.add_argument("--output-dir", default=None, help="Output directory (default: <target_dir>/bgm_mixed)")

    args = parser.parse_args(argv)
    if args.subcmd == "scan":
        res = scan_bgm_library(args.library_dir, init_starters=bool(args.init_starters), output_dir=args.output_dir)
    else:
        res = mix_bgm_onto_video(
            args.target_path,
            bgm_path=args.bgm,
            library_dir=args.library_dir,
            mood=args.mood,
            bgm_gain_db=args.bgm_gain_db,
            target_lufs=args.target_lufs,
            output_dir=args.output_dir,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
