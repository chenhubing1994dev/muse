"""Multi-Channel Brand Profile Matrix & Active Studio Channel Switcher.

Manages multiple creator channels/sub-brands (language, editorial style, visual theme, brand watermark
tag, corner placement, BGM mood, intro/outro duration, loudness target) in a persistent local JSON
registry with Markdown matrix & SHA-256 snapshot export.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_PROFILES_PATH = Path("artifacts/studio_memory/channel_profiles.json")
_SLUG_RE = re.compile(r"[^a-zA-Z0-9_-]+")

BUILTIN_CHANNEL_PROFILES: dict[str, dict[str, Any]] = {
    "cantonese_tech_main": {
        "profile_id": "cantonese_tech_main",
        "display_name": "粤语硬核科技主频道",
        "brand_tag": "MUSE TECH LAB",
        "language": "zh-HK",
        "style": "editorial",
        "theme": "obsidian_gold",
        "corner": "top_right",
        "bgm_mood": "editorial",
        "intro_sec": 2.5,
        "outro_sec": 3.0,
        "target_lufs": -14.0,
        "primary_platforms": ["bilibili", "youtube", "xiaohongshu"],
    },
    "mandarin_tutorial_fast": {
        "profile_id": "mandarin_tutorial_fast",
        "display_name": "普通话实操提效副频道",
        "brand_tag": "MUSE FAST FLOW",
        "language": "zh-CN",
        "style": "tutorial",
        "theme": "emerald_tech",
        "corner": "top_left",
        "bgm_mood": "tutorial",
        "intro_sec": 2.0,
        "outro_sec": 2.5,
        "target_lufs": -14.0,
        "primary_platforms": ["douyin", "xiaohongshu", "wechat_mp"],
    },
    "overseas_shorts_en": {
        "profile_id": "overseas_shorts_en",
        "display_name": "Overseas Shorts & Podcast Channel",
        "brand_tag": "MUSE GLOBAL",
        "language": "en-US",
        "style": "story",
        "theme": "cinema_crimson",
        "corner": "bottom_right",
        "bgm_mood": "story",
        "intro_sec": 1.5,
        "outro_sec": 2.0,
        "target_lufs": -14.0,
        "primary_platforms": ["youtube_shorts", "apple_podcasts"],
    },
}


def load_channel_profiles(registry_path: str | Path | None = None) -> dict[str, Any]:
    """Load channel profile registry merged with built-in defaults."""
    path = Path(registry_path) if registry_path is not None else DEFAULT_PROFILES_PATH
    profiles = {k: dict(v) for k, v in BUILTIN_CHANNEL_PROFILES.items()}
    active_id = "cantonese_tech_main"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                raw_map = data.get("profiles") or {}
                if isinstance(raw_map, dict):
                    for pid, cfg in raw_map.items():
                        if isinstance(cfg, dict):
                            profiles[str(pid)] = dict(cfg)
                if data.get("active_profile_id") in profiles:
                    active_id = str(data["active_profile_id"])
        except Exception as exc:
            record_suppressed_error("creative_channel_profiles.load_channel_profiles", exc)
    return {
        "active_profile_id": active_id,
        "profiles_count": len(profiles),
        "registry_file": str(path.resolve()),
        "profiles": profiles,
    }


def _persist_registry(reg: dict[str, Any], registry_path: str | Path | None = None) -> Path:
    path = Path(registry_path) if registry_path is not None else DEFAULT_PROFILES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "active_profile_id": reg["active_profile_id"],
        "profiles": reg["profiles"],
    }
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def save_channel_profile(
    profile_id: str,
    *,
    display_name: str,
    brand_tag: str = "MUSE STUDIO",
    language: str = "zh-HK",
    style: str = "editorial",
    theme: str = "obsidian_gold",
    corner: str = "top_right",
    bgm_mood: str = "editorial",
    intro_sec: float = 2.5,
    outro_sec: float = 3.0,
    target_lufs: float = -14.0,
    primary_platforms: list[str] | None = None,
    activate: bool = False,
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    clean_id = _SLUG_RE.sub("_", str(profile_id or "").strip()).strip("_").lower()
    if not clean_id:
        raise ValueError("profile_id must contain alphanumeric characters")
    reg = load_channel_profiles(registry_path)
    reg["profiles"][clean_id] = {
        "profile_id": clean_id,
        "display_name": str(display_name or clean_id).strip(),
        "brand_tag": str(brand_tag or "MUSE STUDIO").strip(),
        "language": str(language or "zh-HK").strip(),
        "style": str(style or "editorial").strip(),
        "theme": str(theme or "obsidian_gold").strip(),
        "corner": str(corner or "top_right").strip(),
        "bgm_mood": str(bgm_mood or "editorial").strip(),
        "intro_sec": max(1.0, min(8.0, float(intro_sec))),
        "outro_sec": max(1.0, min(8.0, float(outro_sec))),
        "target_lufs": float(target_lufs),
        "primary_platforms": list(primary_platforms or ["bilibili", "douyin", "xiaohongshu"]),
    }
    if activate:
        reg["active_profile_id"] = clean_id
    saved = _persist_registry(reg, registry_path)
    reg["profiles_count"] = len(reg["profiles"])
    reg["registry_file"] = str(saved.resolve())
    return reg


def set_active_channel_profile(profile_id: str, *, registry_path: str | Path | None = None) -> dict[str, Any]:
    reg = load_channel_profiles(registry_path)
    pid = str(profile_id or "").strip()
    if pid not in reg["profiles"]:
        raise KeyError(f"Channel profile not found: {pid}")
    reg["active_profile_id"] = pid
    saved = _persist_registry(reg, registry_path)
    reg["registry_file"] = str(saved.resolve())
    return reg


def resolve_active_channel_profile(
    profile_id: str | None = None,
    *,
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    reg = load_channel_profiles(registry_path)
    pid = str(profile_id or reg["active_profile_id"]).strip()
    if pid not in reg["profiles"]:
        raise KeyError(f"Channel profile not found: {pid}")
    return dict(reg["profiles"][pid])


def export_channel_profiles_matrix(
    output_dir: str | Path,
    *,
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    reg = load_channel_profiles(registry_path)
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    md_lines = [
        "# Muse 多账号/多频道配置矩阵",
        "",
        f"- **当前激活频道**：`{reg['active_profile_id']}`｜**总频道数**：{reg['profiles_count']}",
        "",
        "| 频道 ID | 名称 | 品牌标 | 语言 | 风格 | 视觉主题 | BGM 情绪 | 片头/片尾 | 目标响度 | 状态 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | ---: | --- |",
    ]
    for pid, cfg in sorted(reg["profiles"].items()):
        mark = "**ACTIVE**" if pid == reg["active_profile_id"] else "-"
        md_lines.append(
            f"| `{pid}` | {cfg['display_name']} | `{cfg['brand_tag']}` | `{cfg['language']}` | `{cfg['style']}` "
            f"| `{cfg['theme']}` | `{cfg['bgm_mood']}` | {cfg['intro_sec']}s / {cfg['outro_sec']}s | {cfg['target_lufs']} LUFS | {mark} |"
        )
    md_lines.append("")

    md_path = out / "CHANNEL_PROFILES_MATRIX.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    snap_path = out / "channel_profiles_snapshot.json"
    snap_path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(snap_path)}  {snap_path.name}")

    sums_path = out / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "active_profile_id": reg["active_profile_id"],
        "profiles_count": reg["profiles_count"],
        "output_dir": str(out),
        "artifacts": {
            "matrix_md": md_path.name,
            "snapshot_json": snap_path.name,
            "sha256sums": sums_path.name,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse profile",
        description="Manage Multi-Channel Brand Profile Matrix (list, save, use active channel, export matrix).",
    )
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_list = sub.add_parser("list", help="List all built-in and custom channel profiles")
    p_list.add_argument("--registry", default=str(DEFAULT_PROFILES_PATH))

    p_save = sub.add_parser("save", help="Create or update a custom channel profile")
    p_save.add_argument("--registry", default=str(DEFAULT_PROFILES_PATH))
    p_save.add_argument("--id", required=True, help="Profile slug ID")
    p_save.add_argument("--name", required=True, help="Display name")
    p_save.add_argument("--brand-tag", default="MUSE STUDIO")
    p_save.add_argument("--language", default="zh-HK")
    p_save.add_argument("--style", default="editorial")
    p_save.add_argument("--theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold")
    p_save.add_argument("--corner", choices=("top_right", "top_left", "bottom_right", "bottom_left"), default="top_right")
    p_save.add_argument("--bgm-mood", default="editorial")
    p_save.add_argument("--intro-sec", type=float, default=2.5)
    p_save.add_argument("--outro-sec", type=float, default=3.0)
    p_save.add_argument("--target-lufs", type=float, default=-14.0)
    p_save.add_argument("--activate", action="store_true", help="Also set as active default profile")

    p_use = sub.add_parser("use", help="Switch active studio default channel profile")
    p_use.add_argument("profile_id", help="Profile ID to activate")
    p_use.add_argument("--registry", default=str(DEFAULT_PROFILES_PATH))

    p_exp = sub.add_parser("export", help="Export Markdown matrix, JSON snapshot & SHA256SUMS")
    p_exp.add_argument("--output-dir", required=True)
    p_exp.add_argument("--registry", default=str(DEFAULT_PROFILES_PATH))

    args = parser.parse_args(argv)
    if args.subcmd == "list":
        res: Any = load_channel_profiles(args.registry)
    elif args.subcmd == "save":
        res = save_channel_profile(
            args.id,
            display_name=args.name,
            brand_tag=args.brand_tag,
            language=args.language,
            style=args.style,
            theme=args.theme,
            corner=args.corner,
            bgm_mood=args.bgm_mood,
            intro_sec=args.intro_sec,
            outro_sec=args.outro_sec,
            target_lufs=args.target_lufs,
            activate=bool(args.activate),
            registry_path=args.registry,
        )
    elif args.subcmd == "use":
        res = set_active_channel_profile(args.profile_id, registry_path=args.registry)
    else:
        res = export_channel_profiles_matrix(args.output_dir, registry_path=args.registry)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
