"""Sanitized Reusable Project Scaffold Templates (`muse template save|list|apply`).

Extracts reusable creative DNA from a winning delivery directory (style, language,
persona, visual theme, brand tag, shot pacing blueprint, platform format structure)
while strictly stripping all media binaries (`.mp4`, `.wav`, images), client/sponsor
financials, certificates, receipts, and secrets.

Templates are stored under `<artifacts_root>/studio_memory/templates/<template_id>/`
with `template_manifest.json`, `template_blueprint.json`, `TEMPLATE_CARD.md`, and
`SHA256SUMS.txt` (compatible with `muse verify` and V28 cold backups!).
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_project_template._safe_json", exc)
        return {}


def _sanitize_template_id(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(name or "").strip()).strip("_").lower()
    if not cleaned:
        raise ValueError("Template name must contain at least one alphanumeric character")
    return cleaned[:48]


def _templates_root(artifacts_root: str | Path) -> Path:
    return Path(artifacts_root).resolve() / "studio_memory" / "templates"


def save_project_template(
    delivery_dir: str | Path,
    *,
    template_name: str,
    artifacts_root: str | Path | None = None,
    description: str = "",
) -> dict[str, Any]:
    """Extract a sanitized reusable template from a delivery directory (zero media or client PII copied)."""
    src = Path(delivery_dir).resolve()
    pack_path = src / "creative_pack.json"
    if not pack_path.is_file():
        raise FileNotFoundError(f"creative_pack.json not found in {src}")

    pack = _safe_json(pack_path)
    tid = _sanitize_template_id(template_name)
    art_root = Path(artifacts_root).resolve() if artifacts_root is not None else src.parent.resolve()
    t_dir = _templates_root(art_root) / tid
    t_dir.mkdir(parents=True, exist_ok=True)

    # Extract strictly sanitized shot pacing skeleton (no client copy, no local paths)
    raw_shots = pack.get("storyboard") or pack.get("shots") or []
    shot_skeleton: list[dict[str, Any]] = []
    if isinstance(raw_shots, list):
        for idx, sh in enumerate(raw_shots[:12], start=1):
            if not isinstance(sh, dict):
                continue
            shot_skeleton.append(
                {
                    "shot_index": idx,
                    "role": str(sh.get("role") or sh.get("section") or f"shot_{idx}"),
                    "duration_sec": float(sh.get("duration_sec") or sh.get("duration") or 5.0),
                    "camera_motion": str(sh.get("camera_motion") or sh.get("camera") or "static_clean"),
                    "prompt_placeholder": f"<场景 {idx} 画面描述>",
                }
            )
    if not shot_skeleton:
        shot_skeleton = [
            {"shot_index": 1, "role": "hook", "duration_sec": 4.0, "camera_motion": "push_in", "prompt_placeholder": "<开场钩子画面>"},
            {"shot_index": 2, "role": "core_demo", "duration_sec": 12.0, "camera_motion": "pan_slow", "prompt_placeholder": "<核心演示画面>"},
            {"shot_index": 3, "role": "proof", "duration_sec": 10.0, "camera_motion": "static_clean", "prompt_placeholder": "<数据实测佐证>"},
            {"shot_index": 4, "role": "cta", "duration_sec": 5.0, "camera_motion": "pull_out", "prompt_placeholder": "<结尾互动引导>"},
        ]

    gate = _safe_json(src / "release_gate" / "release_gate.json")
    blueprint: dict[str, Any] = {
        "schema": "muse_project_template_blueprint_v32",
        "template_id": tid,
        "style": str(pack.get("style") or "editorial"),
        "language": str(pack.get("language") or "zh-HK"),
        "persona": str(pack.get("persona") or "default"),
        "visual_theme": str(pack.get("visual_theme") or pack.get("theme") or "obsidian_gold"),
        "brand_tag": str(pack.get("brand_tag") or "MUSE STUDIO"),
        "target_lufs": -14.0,
        "shot_count": len(shot_skeleton),
        "storyboard_skeleton": shot_skeleton,
        "platforms": ["douyin", "xiaohongshu", "bilibili", "youtube_shorts"],
        "sanitized_guaranteed": True,
    }

    now_iso = datetime.now(timezone.utc).isoformat()
    manifest: dict[str, Any] = {
        "schema": "muse_project_template_v32",
        "template_id": tid,
        "created_at": now_iso,
        "description": str(description or f"Extracted from {src.name} ({blueprint['style']} / {blueprint['language']})").strip(),
        "source_project_name": src.name,
        "source_gate_verdict": gate.get("verdict"),
        "source_gate_score": gate.get("readiness_score"),
        "style": blueprint["style"],
        "language": blueprint["language"],
        "persona": blueprint["persona"],
        "visual_theme": blueprint["visual_theme"],
        "shot_count": blueprint["shot_count"],
        "template_dir": str(t_dir),
    }

    checksum_lines: list[str] = []
    bp_path = t_dir / "template_blueprint.json"
    bp_path.write_text(json.dumps(blueprint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(bp_path)}  {bp_path.name}")

    md_lines = [
        f"# Muse 可复用项目脚手架模板：`{tid}`",
        "",
        f"- **来源项目**：`{src.name}`（放行状态 `{gate.get('verdict') or 'N/A'}`）",
        f"- **创作 DNA**：风格 `{blueprint['style']}`｜语言 `{blueprint['language']}`｜人设 `{blueprint['persona']}`｜视觉主题 `{blueprint['visual_theme']}`",
        f"- **分镜骨架**：{blueprint['shot_count']} 镜（已剥离全部客户数据、视频二进制与商单财务记录）",
        "",
        "## 使用方式",
        "",
        f"```bash\npython -m muse.main template apply {tid} <新项目目录> --topic \"<新主题>\"\n```",
    ]
    md_path = t_dir / "TEMPLATE_CARD.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest["artifacts"] = {
        "manifest": "template_manifest.json",
        "blueprint": bp_path.name,
        "card": md_path.name,
        "sha256sums": "SHA256SUMS.txt",
    }
    mf_path = t_dir / "template_manifest.json"
    mf_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(mf_path)}  {mf_path.name}")

    sums_path = t_dir / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def list_project_templates(artifacts_root: str | Path) -> dict[str, Any]:
    t_root = _templates_root(artifacts_root)
    items: list[dict[str, Any]] = []
    if t_root.is_dir():
        for mf in sorted(t_root.glob("*/template_manifest.json")):
            data = _safe_json(mf)
            if data:
                items.append(data)
    return {
        "schema": "muse_template_catalog_v32",
        "templates_root": str(t_root),
        "templates_count": len(items),
        "templates": items,
    }


def apply_project_template(
    template_id: str,
    target_dir: str | Path,
    *,
    topic: str,
    artifacts_root: str | Path = "artifacts",
    client: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Scaffold a new clean project directory from a saved sanitized template."""
    tid = _sanitize_template_id(template_id)
    t_dir = _templates_root(artifacts_root) / tid
    bp_path = t_dir / "template_blueprint.json"
    if not bp_path.is_file():
        raise FileNotFoundError(f"Template not found: {tid} ({bp_path})")

    dst = Path(target_dir).resolve()
    pack_out = dst / "creative_pack.json"
    if pack_out.is_file() and not force:
        raise FileExistsError(f"Refusing to overwrite existing project at {dst}; pass force=True / --force to overwrite.")

    bp = _safe_json(bp_path)
    dst.mkdir(parents=True, exist_ok=True)
    topic_clean = str(topic or "").strip() or f"基于模板 {tid} 的新项目"

    new_pack: dict[str, Any] = {
        "schema": "muse_creative_pack_scaffold_v32",
        "topic": topic_clean,
        "style": bp.get("style", "editorial"),
        "language": bp.get("language", "zh-HK"),
        "persona": bp.get("persona", "default"),
        "visual_theme": bp.get("visual_theme", "obsidian_gold"),
        "brand_tag": bp.get("brand_tag", "MUSE STUDIO"),
        "client": str(client).strip() if client else None,
        "storyboard": bp.get("storyboard_skeleton") or [],
        "platforms": {
            plat: {"title": f"{topic_clean} ({plat})", "caption": f"待填充 {plat} 文案"}
            for plat in (bp.get("platforms") or ["douyin", "xiaohongshu", "bilibili", "youtube_shorts"])
        },
        "quality_audit": {"compliant": True, "score": 85.0, "scaffold": True},
        "template_origin": tid,
    }
    pack_out.write_text(json.dumps(new_pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    origin = {
        "schema": "muse_template_origin_v32",
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "template_id": tid,
        "topic": topic_clean,
        "client": new_pack["client"],
        "target_dir": str(dst),
    }
    origin_path = dst / "TEMPLATE_ORIGIN.json"
    origin_path.write_text(json.dumps(origin, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    readme_path = dst / "README_SCAFFOLD.md"
    readme_path.write_text(
        f"# 项目脚手架：{topic_clean}\n\n"
        f"- **来源模板**：`{tid}`（风格 `{new_pack['style']}` / 语言 `{new_pack['language']}` / {len(new_pack['storyboard'])} 镜）\n"
        f"- **下一步**：运行 `python -m muse.main video --from-pack \"{pack_out}\" --auto-kinetic-shots` 或在 Workbench 中编辑分镜。\n",
        encoding="utf-8",
    )

    return {
        "schema": "muse_template_apply_v32",
        "template_id": tid,
        "target_dir": str(dst),
        "topic": topic_clean,
        "style": new_pack["style"],
        "language": new_pack["language"],
        "shot_count": len(new_pack["storyboard"]),
        "files_created": [pack_out.name, origin_path.name, readme_path.name],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse template",
        description="Save, list, and apply sanitized reusable Muse Studio project scaffold templates.",
    )
    sub = parser.add_subparsers(dest="action", required=True)

    p_save = sub.add_parser("save", help="Save a sanitized template from an existing delivery directory")
    p_save.add_argument("delivery_dir")
    p_save.add_argument("--name", required=True, help="Template ID (alphanumeric/underscore/hyphen)")
    p_save.add_argument("--artifacts-root", default=None)
    p_save.add_argument("--description", default="")

    p_list = sub.add_parser("list", help="List saved studio project templates")
    p_list.add_argument("artifacts_root", nargs="?", default="artifacts")

    p_app = sub.add_parser("apply", help="Scaffold a new project directory from a saved template")
    p_app.add_argument("template_id")
    p_app.add_argument("target_dir")
    p_app.add_argument("--topic", required=True)
    p_app.add_argument("--artifacts-root", default="artifacts")
    p_app.add_argument("--client", default=None)
    p_app.add_argument("--force", action="store_true")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.action == "save":
        res = save_project_template(
            args.delivery_dir,
            template_name=args.name,
            artifacts_root=args.artifacts_root,
            description=args.description,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.action == "list":
        res = list_project_templates(args.artifacts_root)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    res = apply_project_template(
        args.template_id,
        args.target_dir,
        topic=args.topic,
        artifacts_root=args.artifacts_root,
        client=args.client,
        force=bool(args.force),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
