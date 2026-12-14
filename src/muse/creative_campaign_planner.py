"""Multi-episode content campaign & weekly series planner with cross-episode continuity and CSV/batch execution."""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_EPISODE_ARC_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "arc_id": "ep_hook_pitfall",
        "phase": "第1集 · 痛點破局",
        "style": "contrarian",
        "topic_zh_hk": "{series}：90%新手最易踩嘅3個坑",
        "topic_zh_cn": "{series}：90%新手最容易踩的3个坑",
        "default_points_hk": ["常見低效誤區拆解", "第一步點樣快速止損", "下期預告：完整落地方案"],
        "default_points_cn": ["常见低效误区拆解", "第一步如何快速避坑", "下期预告：完整实操流程"],
    },
    {
        "arc_id": "ep_step_tutorial",
        "phase": "第2集 · 保姆實操",
        "style": "tutorial",
        "topic_zh_hk": "{series}：三步搭好開箱即用實戰流程",
        "topic_zh_cn": "{series}：三步搭好开箱即用实战流程",
        "default_points_hk": ["環境同核心配置一次搞掂", "標準化執行三步驟", "可直接套用嘅檢查清單"],
        "default_points_cn": ["环境与核心参数一次配好", "标准化执行三步骤", "可直接复用的自查清单"],
    },
    {
        "arc_id": "ep_case_story",
        "phase": "第3集 · 真實案例",
        "style": "story",
        "topic_zh_hk": "{series}：實測一週後嘅真實效率變化",
        "topic_zh_cn": "{series}：实测一周后的真实效率变化",
        "default_points_hk": ["改造前最耗時嘅瓶頸", "切換工作流後嘅實測對比", "邊類創作者最值得跟進"],
        "default_points_cn": ["改造前最耗时的核心瓶颈", "切换流程后的真实对比", "哪类创作者最值得跟进"],
    },
    {
        "arc_id": "ep_deep_editorial",
        "phase": "第4集 · 進階提效",
        "style": "editorial",
        "topic_zh_hk": "{series}：點樣把單次爆發變成穩定日更",
        "topic_zh_cn": "{series}：如何把单次爆发变成稳定日更",
        "default_points_hk": ["建立可複用素材同模板庫", "雙畫幅與A/B封面覆盤機制", "自動化質檢減少返工"],
        "default_points_cn": ["建立可复用素材与模板库", "双画幅与A/B封面复盘机制", "自动化质检减少返工"],
    },
    {
        "arc_id": "ep_master_recap",
        "phase": "第5集 · 終極總結",
        "style": "editorial",
        "topic_zh_hk": "{series}：全套工具鏈與終極落地路線圖",
        "topic_zh_cn": "{series}：全套工具链与终极落地路线图",
        "default_points_hk": ["從靈感到發布完整閉環回顧", "按資源配置選擇最佳起點", "收藏合集一次跟齊"],
        "default_points_cn": ["从灵感到发布完整闭环回顾", "按预算配置选择最佳起点", "收藏合集一次跟齐"],
    },
)


def plan_content_campaign(
    series_theme: str,
    *,
    output_dir: str | Path,
    episodes: int = 4,
    start_date: str | None = None,
    cadence_days: int = 2,
    language: str = "zh-HK",
    audience: str = "創作者同埋自媒體人",
    target_seconds: int = 35,
    persona: dict[str, Any] | None = None,
    preferred_style: str | None = None,
    key_points: Sequence[str] = (),
    execute: bool = False,
    generate_covers: bool = True,
    cover_ab: bool = False,
    cover_theme: str | None = None,
    llm_endpoint: str = "auto",
    thinking_mode: str = "off",
) -> dict[str, Any]:
    """Plan a cohesive multi-episode content series with publish dates, CSV export, and optional batch execution."""
    clean_theme = str(series_theme or "").strip()
    if not clean_theme:
        raise ValueError("series_theme must not be empty")

    n_eps = max(1, min(len(_EPISODE_ARC_TEMPLATES), int(episodes)))
    base_day = date.fromisoformat(str(start_date).strip()) if start_date else datetime.now().date()
    step = max(1, int(cadence_days))
    eff_lang = str((persona or {}).get("language") or language or "zh-HK").strip()
    eff_aud = str((persona or {}).get("audience") or audience or "創作者同埋自媒體人").strip()
    is_hk = eff_lang == "zh-HK"
    extra_kps = [str(k).strip() for k in key_points if str(k).strip()]

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    planned_episodes: list[dict[str, Any]] = []
    batch_items: list[dict[str, Any]] = []

    for idx in range(n_eps):
        tpl = _EPISODE_ARC_TEMPLATES[idx]
        pub_day = (base_day + timedelta(days=idx * step)).isoformat()
        topic_text = (tpl["topic_zh_hk"] if is_hk else tpl["topic_zh_cn"]).format(series=clean_theme)
        ep_kps = list(extra_kps[:2]) + list(tpl["default_points_hk"] if is_hk else tpl["default_points_cn"])
        ep_kps = ep_kps[:3]
        # Honor learned feedback preferred_style on the anchor episode (ep 1) when provided
        ep_style = preferred_style if (idx == 0 and preferred_style in {"editorial", "contrarian", "tutorial", "story"}) else tpl["style"]
        next_hint = (
            f"下期預告：{(_EPISODE_ARC_TEMPLATES[idx + 1]['phase'])}"
            if idx + 1 < n_eps
            else "系列收官：收藏完整合集一次跟齊"
        )

        ep_record = {
            "episode": idx + 1,
            "angle_id": f"ep{idx + 1:02d}_{tpl['arc_id']}",
            "phase": tpl["phase"],
            "publish_date": pub_day,
            "topic": topic_text,
            "style": ep_style,
            "language": eff_lang,
            "audience": eff_aud,
            "target_seconds": int(target_seconds),
            "key_points": ep_kps,
            "continuity_note": next_hint,
        }
        planned_episodes.append(ep_record)
        batch_items.append({
            "angle_id": ep_record["angle_id"],
            "topic": ep_record["topic"],
            "style": ep_record["style"],
            "language": ep_record["language"],
            "audience": ep_record["audience"],
            "key_points": ep_record["key_points"],
            "target_seconds": ep_record["target_seconds"],
        })

    # Write Excel-safe UTF-8-SIG topics_campaign.csv compatible with `muse batch --topics-file`
    csv_path = out_root / "topics_campaign.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["topic", "style", "language", "audience", "target_seconds", "key_points"])
        writer.writeheader()
        for ep in planned_episodes:
            writer.writerow({
                "topic": ep["topic"],
                "style": ep["style"],
                "language": ep["language"],
                "audience": ep["audience"],
                "target_seconds": ep["target_seconds"],
                "key_points": "; ".join(ep["key_points"]),
            })

    # Write CAMPAIGN_CALENDAR.md
    md_lines = [
        f"# 系列內容排期與劇本藍圖：{clean_theme}",
        "",
        f"- **規劃時間 (UTC)**：{datetime.now(timezone.utc).isoformat()}",
        f"- **總集數**：{n_eps} 集｜**首發日期**：`{base_day.isoformat()}`｜**更新頻率**：每 {step} 天一更｜**語言**：`{eff_lang}`",
        f"- **配套批量清單**：`topics_campaign.csv`（可直接交給 `python -m muse.main batch --topics-file`）",
        "",
        "| 集數 | 建議發布日 | 階段定位 | 風格 | 單集主題 | 連貫承接 |",
        "|---|---|---|---|---|---|",
    ]
    for ep in planned_episodes:
        md_lines.append(
            f"| EP{ep['episode']:02d} | `{ep['publish_date']}` | {ep['phase']} | `{ep['style']}` | {ep['topic']} | {ep['continuity_note']} |"
        )
    cal_md = out_root / "CAMPAIGN_CALENDAR.md"
    cal_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    batch_summary: dict[str, Any] | None = None
    if execute:
        from muse.creative_batch_factory import run_batch_creative_factory

        batch_summary = run_batch_creative_factory(
            batch_items,
            out_root,
            llm_endpoint=llm_endpoint,
            thinking_mode=thinking_mode,
            brand_tag=str((persona or {}).get("brand_tag") or "MUSE STUDIO"),
            generate_covers=bool(generate_covers or cover_ab),
            cover_theme=cover_theme,
            generate_cover_ab=bool(cover_ab),
            persona=persona,
        )

    plan_payload: dict[str, Any] = {
        "planned_at": datetime.now(timezone.utc).isoformat(),
        "series_theme": clean_theme,
        "episodes_count": n_eps,
        "start_date": base_day.isoformat(),
        "cadence_days": step,
        "language": eff_lang,
        "executed": bool(execute),
        "topics_campaign_csv": {"file": csv_path.name, "sha256": _sha256_file(csv_path)},
        "campaign_calendar_md": {"file": cal_md.name, "sha256": _sha256_file(cal_md)},
        "episodes": planned_episodes,
        "batch_summary": batch_summary,
    }
    plan_json = out_root / "campaign_plan.json"
    plan_json.write_text(json.dumps(plan_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    plan_payload["campaign_plan_json"] = {"file": plan_json.name, "sha256": _sha256_file(plan_json)}
    return plan_payload


def _resolve_ffmpeg_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, f"{name}.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _probe_video_duration_sec(mp4_path: Path, ffprobe: str | None) -> float:
    if not ffprobe or not mp4_path.is_file():
        return 0.0
    res = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(mp4_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return 0.0
    try:
        return max(0.0, float((res.stdout or "0").strip()))
    except ValueError:
        return 0.0


def _fmt_chapter_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"


def _discover_campaign_episode_dirs(campaign_root: Path) -> list[Path]:
    ep_dirs: list[Path] = []
    bm_path = campaign_root / "batch_manifest.json"
    if bm_path.is_file():
        try:
            bm = json.loads(bm_path.read_text(encoding="utf-8-sig"))
            for item in (bm.get("items") or []):
                if not isinstance(item, dict):
                    continue
                rel = item.get("output_dir") or item.get("item_dir") or item.get("slug")
                if rel:
                    cand = Path(str(rel))
                    if not cand.is_absolute():
                        cand = campaign_root / cand
                    if (cand / "creative_pack.json").is_file() and cand not in ep_dirs:
                        ep_dirs.append(cand)
        except Exception as exc:
            record_suppressed_error("creative_campaign_planner._discover_campaign_episode_dirs", exc)
    if not ep_dirs:
        for cp in sorted(campaign_root.glob("*/creative_pack.json")):
            if cp.parent not in ep_dirs:
                ep_dirs.append(cp.parent)
    return ep_dirs


def stitch_series_compilation(
    episode_entries: Sequence[dict[str, Any]],
    output_dir: str | Path,
) -> dict[str, Any]:
    """Stitch rendered landscape episode MP4s into a full-season 16:9 compilation with chapter timestamps."""
    root = Path(output_dir).resolve()
    ffprobe = _resolve_ffmpeg_bin("ffprobe")
    ffmpeg = _resolve_ffmpeg_bin("ffmpeg")

    valid_clips: list[tuple[Path, str, float]] = []
    for idx, entry in enumerate(episode_entries, start=1):
        mp4 = Path(str(entry.get("landscape_mp4") or ""))
        if mp4.is_file() and mp4.stat().st_size > 1024:
            dur = _probe_video_duration_sec(mp4, ffprobe) or float(entry.get("duration_sec") or 35.0)
            title = str(entry.get("topic") or f"EP{idx:02d}")
            valid_clips.append((mp4, title, dur))

    chapters: list[str] = []
    cursor = 0.0
    for idx, (_, title, dur) in enumerate(valid_clips, start=1):
        chapters.append(f"{_fmt_chapter_ts(cursor)} EP{idx:02d} {title}")
        cursor += dur
    chapters_path = root / "SERIES_CHAPTERS.txt"
    chapters_path.write_text("\n".join(chapters) + ("\n" if chapters else ""), encoding="utf-8")

    compilation_info: dict[str, Any] = {
        "chapters_file": chapters_path.name,
        "chapters_count": len(chapters),
        "total_duration_seconds": round(cursor, 2),
        "stitched": False,
        "compilation_mp4": None,
    }
    if len(valid_clips) < 2 or not ffmpeg:
        return compilation_info

    concat_list = root / "._series_concat_list.txt"
    out_mp4 = root / "series_compilation_16x9.mp4"
    try:
        lines = []
        for mp4, _, _ in valid_clips:
            escaped = mp4.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # Attempt lossless stream-copy first; fallback to normalized H.264/AAC transcode if streams differ
        copy_cmd = [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c", "copy", "-movflags", "+faststart", str(out_mp4),
        ]
        res = subprocess.run(copy_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        mode = "stream_copy"
        if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 4096:
            re_cmd = [
                ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4),
            ]
            subprocess.run(re_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            mode = "transcode_h264"
        compilation_info.update({
            "stitched": True,
            "stitch_mode": mode,
            "compilation_mp4": out_mp4.name,
            "bytes": out_mp4.stat().st_size,
            "sha256": _sha256_file(out_mp4),
        })
    finally:
        concat_list.unlink(missing_ok=True)
    return compilation_info


def render_campaign_series(
    campaign_dir: str | Path,
    *,
    auto_kinetic: bool = True,
    shot_pool_dir: str | Path | None = None,
    resume: bool = True,
    cover_ab: bool = False,
    cover_theme: str | None = None,
    build_compilation: bool = True,
    bundle_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Resumably render dual-aspect HD videos for every episode in a campaign and stitch a full-season compilation."""
    root = Path(campaign_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Campaign directory not found: {root}")

    ep_dirs = _discover_campaign_episode_dirs(root)
    if not ep_dirs:
        raise ValueError(f"No episode creative_pack.json directories found under {root} (run campaign with --execute first)")

    composer = bundle_fn
    if composer is None:
        from muse.cantonese_studio_bundle import compose_cantonese_dual_aspect_bundle

        composer = compose_cantonese_dual_aspect_bundle

    results: list[dict[str, Any]] = []
    rendered_count = 0
    skipped_count = 0
    eff_theme = str(cover_theme or "obsidian_gold").strip() or "obsidian_gold"

    for idx, ep_dir in enumerate(ep_dirs, start=1):
        pack = json.loads((ep_dir / "creative_pack.json").read_text(encoding="utf-8-sig"))
        dman_path = ep_dir / "delivery_manifest.json"
        if resume and dman_path.is_file():
            try:
                existing = json.loads(dman_path.read_text(encoding="utf-8-sig"))
                if existing.get("all_qa_passed") is True:
                    land_rel = ((existing.get("variants") or {}).get("landscape_720p") or {}).get("mp4_file")
                    land_abs = str((ep_dir / land_rel).resolve()) if land_rel and (ep_dir / land_rel).is_file() else None
                    skipped_count += 1
                    results.append({
                        "episode": idx,
                        "dir": ep_dir.relative_to(root).as_posix(),
                        "topic": pack.get("topic"),
                        "status": "skipped_completed",
                        "all_qa_passed": True,
                        "landscape_mp4": land_abs,
                    })
                    continue
            except Exception as exc:
                record_suppressed_error("creative_campaign_planner.render_campaign_series", exc)

        shot_paths: list[Path] = []
        if shot_pool_dir and Path(shot_pool_dir).is_dir():
            from muse.creative_studio_ops import scan_shot_library, select_shots_for_topic

            catalog = scan_shot_library([shot_pool_dir])
            query = " ".join([str(pack.get("topic") or ep_dir.name), *[str(k) for k in (pack.get("key_points") or ())]])
            picks = select_shots_for_topic(catalog, query, count=4, prefer_aspect="landscape")
            shot_paths = [Path(row["path"]) for row in picks if row.get("path") and Path(row["path"]).is_file()]

        if not shot_paths and auto_kinetic:
            from muse.creative_motion_shots import synthesize_kinetic_motion_shots

            k_res = synthesize_kinetic_motion_shots(
                topic=str(pack.get("topic") or ep_dir.name),
                output_dir=ep_dir / "kinetic_shots",
                key_points=pack.get("key_points") or (),
                visual_storyboard=pack.get("visual_storyboard") or (),
                brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                theme=eff_theme,
            )
            shot_paths = [Path(p) for p in k_res["shot_paths"]]

        if not shot_paths:
            raise ValueError(f"No shot clips available for episode {ep_dir.name}")

        bundle = composer(
            narration_text=str(pack.get("narration_script") or ""),
            shot_paths=shot_paths,
            output_dir=ep_dir,
            title_card=pack.get("title_card"),
            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
            outro_card=pack.get("outro_card"),
            creative_pack=pack,
            generate_covers=True,
            cover_theme=eff_theme,
            generate_cover_ab=bool(cover_ab),
            generate_publish_kit=True,
        )
        rendered_count += 1
        land_rel = ((bundle.get("variants") or {}).get("landscape_720p") or {}).get("mp4_file")
        land_abs = str((ep_dir / land_rel).resolve()) if land_rel and (ep_dir / land_rel).is_file() else None
        results.append({
            "episode": idx,
            "dir": ep_dir.relative_to(root).as_posix(),
            "topic": pack.get("topic"),
            "status": "rendered",
            "all_qa_passed": bool(bundle.get("all_qa_passed")),
            "landscape_mp4": land_abs,
        })

    compilation = stitch_series_compilation(results, root) if build_compilation else None
    manifest = {
        "rendered_at": datetime.now(timezone.utc).isoformat(),
        "campaign_dir": str(root),
        "total_episodes": len(results),
        "rendered_episodes": rendered_count,
        "skipped_episodes": skipped_count,
        "all_episodes_passed": all(bool(r.get("all_qa_passed")) for r in results),
        "episodes": results,
        "compilation": compilation,
    }
    man_path = root / "series_render_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_file"] = {"file": man_path.name, "sha256": _sha256_file(man_path)}
    return manifest
