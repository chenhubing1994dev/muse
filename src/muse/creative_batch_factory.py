"""Batch creative factory: single-topic multi-angle expansion and file-driven batch copy packs."""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.cantonese_copy_director import (
    CREATIVE_STYLES,
    compose_autonomous_creative_pack,
    write_creative_pack_artifacts,
)
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_ANGLE_BLUEPRINTS_HK: tuple[dict[str, Any], ...] = (
    {
        "angle_id": "contrarian_pitfall",
        "label": "反常識避坑",
        "style": "contrarian",
        "topic_suffix": "最易中伏嘅三個誤區",
        "extra_points": ["拆穿常見低效做法", "換成可驗證嘅核心步驟"],
    },
    {
        "angle_id": "tutorial_fasttrack",
        "label": "三步速通實操",
        "style": "tutorial",
        "topic_suffix": "新手三步上手實操",
        "extra_points": ["準備清單一次睇清", "跟住步驟零門檻落地"],
    },
    {
        "angle_id": "editorial_efficiency",
        "label": "效率對比拆解",
        "style": "editorial",
        "topic_suffix": "高效標準化流程拆解",
        "extra_points": ["標準化減少重複返工", "輸出前自動質檢兜底"],
    },
    {
        "angle_id": "story_review",
        "label": "真實實測復盤",
        "style": "story",
        "topic_suffix": "實測前後效果對比復盤",
        "extra_points": ["實測踩坑與關鍵轉折", "可直接套用嘅優化參數"],
    },
)

_ANGLE_BLUEPRINTS_CN: tuple[dict[str, Any], ...] = (
    {
        "angle_id": "contrarian_pitfall",
        "label": "反常识避坑",
        "style": "contrarian",
        "topic_suffix": "最容易踩坑的三个误区",
        "extra_points": ["拆穿常见低效做法", "换成可验证的核心步骤"],
    },
    {
        "angle_id": "tutorial_fasttrack",
        "label": "三步速通实操",
        "style": "tutorial",
        "topic_suffix": "新手三步上手实操",
        "extra_points": ["准备清单一次看清", "按步骤低门槛落地"],
    },
    {
        "angle_id": "editorial_efficiency",
        "label": "效率对比拆解",
        "style": "editorial",
        "topic_suffix": "高效标准化流程拆解",
        "extra_points": ["标准化减少重复返工", "输出前自动质检兜底"],
    },
    {
        "angle_id": "story_review",
        "label": "真实实测复盘",
        "style": "story",
        "topic_suffix": "实测前后效果对比复盘",
        "extra_points": ["实测踩坑与关键转折", "可直接复用的优化参数"],
    },
)


def _slugify(text: str, index: int) -> str:
    ascii_part = re.sub(r"[^A-Za-z0-9]+", "_", str(text or "")).strip("_").lower()[:24]
    if ascii_part:
        return f"{index:02d}_{ascii_part}"
    cjk_part = re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]+", "", str(text or ""))[:10]
    return f"{index:02d}_{cjk_part or 'topic'}"


def expand_topic_angles(
    topic: str,
    *,
    count: int = 3,
    language: str = "zh-HK",
    audience: str = "創作者同埋自媒體人",
    key_points: Sequence[str] = (),
    target_seconds: int = 35,
) -> list[dict[str, Any]]:
    """Expand one core topic into 1..4 differentiated editorial angles."""
    clean_topic = str(topic or "").strip()
    if not clean_topic:
        raise ValueError("topic must not be empty")
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}
    blueprints = _ANGLE_BLUEPRINTS_HK if is_canto else _ANGLE_BLUEPRINTS_CN
    n = max(1, min(len(blueprints), int(count or 3)))
    base_points = [str(kp).strip() for kp in key_points if str(kp or "").strip()]
    items: list[dict[str, Any]] = []
    for bp in blueprints[:n]:
        merged_points = list(base_points)
        for ep in bp["extra_points"]:
            if len(merged_points) >= 3:
                break
            if ep not in merged_points:
                merged_points.append(ep)
        items.append({
            "topic": f"{clean_topic}：{bp['topic_suffix']}",
            "angle_id": bp["angle_id"],
            "angle_label": bp["label"],
            "style": bp["style"],
            "audience": audience,
            "language": language,
            "key_points": merged_points[:3],
            "target_seconds": int(target_seconds),
        })
    return items


def _split_points(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x or "").strip()]
    text = str(raw or "").strip()
    if not text:
        return []
    return [seg.strip() for seg in re.split(r"[;；|]+", text) if seg.strip()]


def load_topics_file(
    path: str | Path,
    *,
    default_language: str = "zh-HK",
    default_audience: str = "創作者同埋自媒體人",
    default_target_seconds: int = 35,
) -> list[dict[str, Any]]:
    """Load batch topic definitions from `.txt`, `.csv`, or `.json`."""
    fp = Path(path)
    if not fp.is_file():
        raise FileNotFoundError(f"Topics file not found: {fp}")
    suffix = fp.suffix.lower()
    items: list[dict[str, Any]] = []

    if suffix == ".json":
        data = json.loads(fp.read_text(encoding="utf-8-sig"))
        rows = data if isinstance(data, list) else (data.get("topics") if isinstance(data, dict) else [])
        for row in rows:
            if isinstance(row, str) and row.strip():
                items.append({
                    "topic": row.strip(),
                    "style": "editorial",
                    "audience": default_audience,
                    "language": default_language,
                    "key_points": [],
                    "target_seconds": default_target_seconds,
                })
            elif isinstance(row, dict) and str(row.get("topic") or "").strip():
                style = str(row.get("style") or "editorial").strip()
                items.append({
                    "topic": str(row["topic"]).strip(),
                    "style": style if style in CREATIVE_STYLES else "editorial",
                    "audience": str(row.get("audience") or default_audience).strip(),
                    "language": str(row.get("language") or default_language).strip(),
                    "key_points": _split_points(row.get("key_points")),
                    "target_seconds": int(row.get("target_seconds") or default_target_seconds),
                })
    elif suffix == ".csv":
        with fp.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                topic = str((row or {}).get("topic") or "").strip()
                if not topic:
                    continue
                style = str((row or {}).get("style") or "editorial").strip()
                items.append({
                    "topic": topic,
                    "style": style if style in CREATIVE_STYLES else "editorial",
                    "audience": str((row or {}).get("audience") or default_audience).strip(),
                    "language": str((row or {}).get("language") or default_language).strip(),
                    "key_points": _split_points((row or {}).get("key_points")),
                    "target_seconds": int((row or {}).get("target_seconds") or default_target_seconds),
                })
    else:
        for line in fp.read_text(encoding="utf-8-sig").splitlines():
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue
            parts = [p.strip() for p in clean.split("|")]
            topic = parts[0]
            kps = _split_points(parts[1]) if len(parts) >= 2 else []
            style = parts[2] if len(parts) >= 3 and parts[2] in CREATIVE_STYLES else "editorial"
            items.append({
                "topic": topic,
                "style": style,
                "audience": default_audience,
                "language": default_language,
                "key_points": kps,
                "target_seconds": default_target_seconds,
            })

    if not items:
        raise ValueError(f"No valid topics found in {fp}")
    return items


def run_batch_creative_factory(
    items: Sequence[dict[str, Any]],
    output_dir: str | Path,
    *,
    llm_endpoint: str = "auto",
    thinking_mode: str = "off",
    brand_tag: str = "MUSE STUDIO",
    llm_timeout_seconds: float = 60.0,
    generate_covers: bool = False,
    cover_theme: str | None = None,
    generate_cover_ab: bool = False,
    generate_publish_kit: bool = True,
    render_dual_aspect: bool = False,
    shot_paths: Sequence[str | Path] = (),
    resume: bool = False,
    persona: dict[str, Any] | None = None,
    bundle_fn: Any = None,
) -> dict[str, Any]:
    """Run autonomous creative generation (plus optional covers, A/B sheets, publish kit & dual-aspect rendering) across a batch."""
    if not items:
        raise ValueError("items must not be empty")
    if render_dual_aspect and not shot_paths:
        raise ValueError("render_dual_aspect requires at least one shot path via --shot or --shots-dir")

    from muse.creative_cover_studio import (
        apply_persona_post_audit,
        generate_dual_aspect_covers,
        write_delivery_handoff_readme,
    )

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    eff_brand = (persona or {}).get("brand_tag") or brand_tag
    eff_theme = str(cover_theme or (persona or {}).get("theme") or "obsidian_gold").strip().lower()
    accent_hex = (persona or {}).get("accent_hex")

    records: list[dict[str, Any]] = []
    md_lines = [
        "# 批量自主创作总览索引 (BATCH_INDEX)",
        "",
        f"- **生成时间 (UTC)**：{datetime.now(timezone.utc).isoformat()}",
        f"- **任务总数**：{len(items)}｜**自动封面**：{'开启' if (generate_covers or render_dual_aspect) else '关闭'}｜**封面主题**：`{eff_theme}`｜**批量双画幅成片**：{'开启' if render_dual_aspect else '仅文案'}",
        "- **离线交付预览看板**：[studio_preview.html](studio_preview.html)｜**Excel 排期表**：[publish_kit/publish_calendar.csv](publish_kit/publish_calendar.csv)｜**Wan 2.1 分镜队列**：[publish_kit/wan21_shots_queue.json](publish_kit/wan21_shots_queue.json)",
        "",
        "| 序号 | 主题 / 切入角 | 风格 | 片头主标题卡 | 预估时长 | 质检分 | 生成来源 | 交付状态 | 入口 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for idx, spec in enumerate(items, start=1):
        sub_name = _slugify(str(spec.get("angle_id") or spec.get("topic") or "topic"), idx)
        sub_dir = out_root / sub_name
        existing_pack_path = sub_dir / "creative_pack.json"
        existing_manifest_path = sub_dir / "delivery_manifest.json"

        # Resume support: skip already-verified completed items cleanly
        if resume and existing_pack_path.is_file():
            try:
                prev_pack = json.loads(existing_pack_path.read_text(encoding="utf-8"))
                prev_bundle = (
                    json.loads(existing_manifest_path.read_text(encoding="utf-8"))
                    if existing_manifest_path.is_file()
                    else None
                )
                can_skip = (not render_dual_aspect) or bool(prev_bundle and prev_bundle.get("all_qa_passed"))
                if can_skip:
                    audit = prev_pack.get("quality_audit") or {}
                    gen = prev_pack.get("generation") or {}
                    records.append({
                        "index": idx,
                        "directory": sub_name,
                        "topic": prev_pack.get("topic"),
                        "style": prev_pack.get("style"),
                        "language": prev_pack.get("language"),
                        "title_card": prev_pack.get("title_card"),
                        "estimated_duration_seconds": audit.get("estimated_duration_seconds"),
                        "quality_score": audit.get("score"),
                        "quality_passed": audit.get("passed"),
                        "generation_source": gen.get("source"),
                        "backend_kind": gen.get("backend_kind"),
                        "model_id": gen.get("model_id"),
                        "resumed_skipped": True,
                        "video_qa_passed": bool(prev_bundle.get("all_qa_passed")) if prev_bundle else None,
                    })
                    md_lines.append(
                        f"| {idx} | {prev_pack.get('topic')} | `{prev_pack.get('style')}` | {prev_pack.get('title_card')} | {audit.get('estimated_duration_seconds')}s | {audit.get('score')}/100 | `resumed` | 已跳过(完成) | [{sub_name}/COPY_KIT.md]({sub_name}/COPY_KIT.md) |"
                    )
                    continue
            except Exception as exc:
                record_suppressed_error("creative_batch_factory.run_batch_creative_factory", exc)

        eff_audience = str(spec.get("audience") or (persona or {}).get("audience") or "創作者同埋自媒體人")
        eff_lang = str(spec.get("language") or (persona or {}).get("language") or "zh-HK")
        pack = compose_autonomous_creative_pack(
            str(spec["topic"]),
            audience=eff_audience,
            style=str(spec.get("style") or "editorial"),
            language=eff_lang,
            key_points=spec.get("key_points") or (),
            brand_tag=eff_brand,
            target_seconds=int(spec.get("target_seconds") or 35),
            llm_endpoint=llm_endpoint,
            thinking_mode=thinking_mode,
            llm_timeout_seconds=llm_timeout_seconds,
        )
        pack = apply_persona_post_audit(pack, persona)
        arts = write_creative_pack_artifacts(pack, sub_dir)

        bundle_res: dict[str, Any] | None = None
        covers_res: dict[str, dict[str, Any]] | None = None
        if render_dual_aspect:
            runner = bundle_fn
            if runner is None:
                from muse.cantonese_studio_bundle import compose_cantonese_dual_aspect_bundle

                runner = compose_cantonese_dual_aspect_bundle
            bundle_res = runner(
                narration_text=str(pack["narration_script"]),
                shot_paths=list(shot_paths),
                output_dir=sub_dir,
                filename_stem=sub_name,
                title_card=pack.get("title_card"),
                brand_tag=eff_brand,
                outro_card=pack.get("outro_card"),
                creative_pack=pack,
                generate_covers=True,
                cover_theme=eff_theme,
                accent_hex=accent_hex,
                generate_cover_ab=generate_cover_ab,
            )
            covers_res = bundle_res.get("covers")
        elif generate_covers:
            bili_cands = ((pack.get("platforms") or {}).get("bilibili") or {}).get("title_candidates") or []
            alt_title = str(bili_cands[1])[:18] if len(bili_cands) >= 2 else None
            covers_res = generate_dual_aspect_covers(
                title=str(pack.get("title_card") or pack["topic"]),
                output_dir=sub_dir,
                brand_tag=eff_brand,
                subtitle=str(pack.get("outro_card") or ""),
                badge=(persona or {}).get("badge") or f"{pack.get('target_seconds', 35)}s 拆解",
                accent_hex=accent_hex,
                theme=eff_theme,
                alt_title=alt_title,
                generate_ab_sheet=generate_cover_ab,
            )
            arts["delivery_readme"] = write_delivery_handoff_readme(
                output_dir=sub_dir,
                creative_pack=pack,
                covers=covers_res,
            )

        audit = pack.get("quality_audit") or {}
        gen = pack.get("generation") or {}
        delivery_state = (
            ("双画幅QA通过" if (bundle_res or {}).get("all_qa_passed") else "视频待核查")
            if render_dual_aspect
            else ("文案+双封面" if covers_res else "文案包")
        )
        records.append({
            "index": idx,
            "directory": sub_name,
            "topic": pack["topic"],
            "style": pack["style"],
            "language": pack["language"],
            "title_card": pack["title_card"],
            "estimated_duration_seconds": audit.get("estimated_duration_seconds"),
            "quality_score": audit.get("score"),
            "quality_passed": audit.get("passed"),
            "generation_source": gen.get("source"),
            "backend_kind": gen.get("backend_kind"),
            "model_id": gen.get("model_id"),
            "resumed_skipped": False,
            "covers": covers_res,
            "video_qa_passed": bool(bundle_res.get("all_qa_passed")) if bundle_res else None,
            "artifacts": arts,
        })
        src_label = f"`{gen.get('model_id')}`" if gen.get("model_id") else "`offline_topic_engine`"
        entry_link = f"[{sub_name}/DELIVERY_README.md]({sub_name}/DELIVERY_README.md)" if (sub_dir / "DELIVERY_README.md").is_file() else f"[{sub_name}/COPY_KIT.md]({sub_name}/COPY_KIT.md)"
        md_lines.append(
            f"| {idx} | {pack['topic']} | `{pack['style']}` | {pack['title_card']} | {audit.get('estimated_duration_seconds')}s | {audit.get('score')}/100 | {src_label} | {delivery_state} | {entry_link} |"
        )

    index_path = out_root / "BATCH_INDEX.md"
    index_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_items": len(records),
        "all_quality_passed": all(bool(r.get("quality_passed")) for r in records),
        "render_dual_aspect": bool(render_dual_aspect),
        "all_videos_qa_passed": (
            all(bool(r.get("video_qa_passed")) for r in records)
            if render_dual_aspect
            else None
        ),
        "batch_index_md": {"file": index_path.name, "sha256": _sha256_file(index_path)},
        "items": records,
    }
    manifest_path = out_root / "batch_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if generate_publish_kit:
        from muse.creative_publish_studio import build_publish_kit

        manifest["publish_kit"] = build_publish_kit(out_root)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest["batch_manifest_json"] = {"file": manifest_path.name, "sha256": _sha256_file(manifest_path)}
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    """CLI for multi-angle topic expansion (--angles) and batch topic-file (--topics-file) generation."""
    parser = argparse.ArgumentParser(
        prog="muse batch",
        description="Expand one topic into multiple angles or run batch copy/cover/dual-aspect video generation (Qwen4 ROCm :8080 first).",
    )
    src_group = parser.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--topic", help="Core topic to expand into multiple differentiated angles")
    src_group.add_argument("--topics-file", help="Path to .txt / .csv / .json topic list")
    parser.add_argument("--angles", type=int, default=3, help="Number of angles to generate for --topic (1..4, default: 3)")
    parser.add_argument("--audience", default="創作者同埋自媒體人", help="Default target audience")
    parser.add_argument("--language", choices=("zh-HK", "zh-CN"), default="zh-HK", help="Default language (default: zh-HK)")
    parser.add_argument("--target-seconds", type=int, default=35, help="Default target duration in seconds (default: 35)")
    parser.add_argument("--key-point", action="append", default=[], help="Key point (repeatable)")
    parser.add_argument("--brand-tag", default="MUSE STUDIO", help="Brand tag")
    parser.add_argument("--persona", "--persona-file", dest="persona_spec", default=None, help="Built-in persona preset name or path to persona JSON")
    parser.add_argument("--generate-covers", action="store_true", help="Generate 16:9 and 9:16 editorial cover posters for every item")
    parser.add_argument("--cover-theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default=None, help="Editorial cover visual theme preset")
    parser.add_argument("--cover-ab", action="store_true", help="Also generate Variant B covers and side-by-side cover_ab_sheet.jpg")
    parser.add_argument("--render-dual-aspect", action="store_true", help="Render 16:9 + 9:16 HD masters, covers, and contact sheets for every item")
    parser.add_argument("--shot", action="append", default=[], help="Shot MP4 path for --render-dual-aspect (repeatable)")
    parser.add_argument("--shots-dir", default=None, help="Directory containing shot *.mp4 files for --render-dual-aspect")
    parser.add_argument("--resume", action="store_true", help="Skip items already completed in output-dir")
    parser.add_argument("--llm-endpoint", default="auto", help="Loopback endpoint or 'auto' (Qwen4 ROCm :8080 first)")
    parser.add_argument("--thinking", choices=("off", "on", "auto"), default="off", help="Qwen4 thinking mode toggle (default: off)")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    args = parser.parse_args(list(argv) if argv is not None else None)

    persona = None
    if args.persona_spec:
        from muse.creative_cover_studio import resolve_persona_profile

        persona = resolve_persona_profile(args.persona_spec)

    shot_paths: list[Path] = []
    if args.render_dual_aspect:
        from muse.cantonese_wan21_composer import resolve_shot_paths

        shot_paths = resolve_shot_paths(args.shot, args.shots_dir)

    if args.topics_file:
        items = load_topics_file(
            args.topics_file,
            default_language=(persona or {}).get("language") or args.language,
            default_audience=(persona or {}).get("audience") or args.audience,
            default_target_seconds=args.target_seconds,
        )
    else:
        items = expand_topic_angles(
            args.topic,
            count=int(args.angles),
            language=(persona or {}).get("language") or args.language,
            audience=(persona or {}).get("audience") or args.audience,
            key_points=args.key_point,
            target_seconds=args.target_seconds,
        )
    summary = run_batch_creative_factory(
        items,
        args.output_dir,
        llm_endpoint=args.llm_endpoint,
        thinking_mode=args.thinking,
        brand_tag=args.brand_tag,
        generate_covers=bool(args.generate_covers or args.cover_ab),
        cover_theme=args.cover_theme,
        generate_cover_ab=bool(args.cover_ab),
        render_dual_aspect=bool(args.render_dual_aspect),
        shot_paths=shot_paths,
        resume=bool(args.resume),
        persona=persona,
    )
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
