"""One-command Omnichannel Delivery Pipeline ("One-Source-Five-Formats") with resumable stage checkpoints.

Orchestrates an existing creative delivery directory through:
1. Broadcast EBU R128 Audio Mastering + auto-ducked ambient bed + Podcast MP3 (`audio_master/`)
2. Vertical 9:16 Highlight Shorts Slicer + shifted SRT + covers (`highlight_slices/`)
3. Multi-slide Xiaohongshu / WeChat / Bilibili Graphic Carousel (`carousel_kit/`)
4. Multi-Locale Copy, Bilingual SRT & Optional Burned Video (`localized/`)
5. Publish Kit refresh + Full-Tree SHA-256 Verification + Zero-CDN `OMNI_HUB.html`
"""
from __future__ import annotations

import html
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_omni_pipeline._safe_json", exc)
        return None


def _find_master_video(root: Path) -> Path | None:
    for cand in (
        root / "series_compilation_16x9.mp4",
        *(sorted((root / "landscape_720p").glob("*.mp4")) if (root / "landscape_720p").is_dir() else []),
        *sorted(root.glob("*.mp4")),
    ):
        if cand.is_file() and cand.stat().st_size > 4096:
            return cand
    return None


def _find_master_srt(root: Path) -> Path | None:
    for cand in (
        root / "landscape_720p" / "subtitles.srt",
        root / "portrait_720p" / "subtitles.srt",
        root / "subtitles.srt",
    ):
        if cand.is_file() and cand.stat().st_size > 16:
            return cand
    return None


def _render_omni_hub_html(manifest: dict[str, Any], root: Path) -> str:
    esc = html.escape
    topic = str(manifest.get("topic") or root.name)
    st = manifest.get("stages") or {}
    verify = manifest.get("verification") or {}
    verified_ok = bool(verify.get("passed")) and (verify.get("sha256_all_ok") is not False)

    stage_rows = []
    for key, info in st.items():
        status = str(info.get("status") or "unknown")
        cls = "ok" if status in {"executed", "resumed"} else "muted"
        stage_rows.append(
            f"<tr><td><code>{esc(key)}</code></td>"
            f"<td><span class='pill {cls}'>{esc(status)}</span></td>"
            f"<td>{info.get('elapsed_sec', 0.0)}s</td>"
            f"<td>{esc(str(info.get('detail') or '-'))}</td></tr>"
        )

    # Media widgets (all relative links, zero external CDN)
    audio_block = ""
    am = _safe_json(root / "audio_master" / "audio_master_report.json")
    if am:
        after = am.get("after_metrics") or {}
        before = am.get("before_metrics") or {}
        vid_rel = f"audio_master/{am['mastered_video']['file']}" if am.get("mastered_video") else None
        mp3_rel = f"audio_master/{am['podcast_mp3']['file']}" if am.get("podcast_mp3") else None
        audio_block = (
            "<div class='card'><h2>广播级母带成片 & 播客音频</h2>"
            f"<div class='sub'>响度校准：<code>{before.get('integrated_lufs')} LUFS</code> → <b>{after.get('integrated_lufs')} LUFS</b>"
            f" · True Peak <code>{after.get('true_peak_dbtp')} dBTP</code> · 铺底 <code>{esc(str(am.get('ambient_bed') or '无'))}</code></div>"
            + (f"<video controls preload='metadata' src='{esc(vid_rel)}' style='width:100%;max-height:340px;margin-top:10px;border-radius:10px;background:#000;'></video>" if vid_rel else "")
            + (f"<div style='margin-top:10px;'><div class='sub' style='margin-bottom:4px;'>播客直出 MP3 (192k)：<a href='{esc(mp3_rel)}'>{esc(mp3_rel)}</a></div><audio controls src='{esc(mp3_rel)}' style='width:100%;'></audio></div>" if mp3_rel else "")
            + "</div>"
        )

    slices_block = ""
    sm = _safe_json(root / "highlight_slices" / "slices_manifest.json")
    if sm and (sm.get("clips") or []):
        cards = []
        for c in sm["clips"][:6]:
            rel_v = f"highlight_slices/{c['file']}"
            rel_c = f"highlight_slices/{c['cover_file']}" if c.get("cover_file") else None
            cards.append(
                "<div class='mini'>"
                f"<div><b>#{c['clip_index']:02d} {esc(str(c.get('title') or c['file']))}</b></div>"
                f"<div class='sub'>{c.get('start_sec')}s–{c.get('end_sec')}s · {esc(str(c.get('used_encoder')))}</div>"
                + (f"<img src='{esc(rel_c)}' style='width:100%;max-height:180px;object-fit:cover;border-radius:8px;margin-top:6px;'>" if rel_c else "")
                + f"<video controls preload='metadata' src='{esc(rel_v)}' style='width:100%;max-height:220px;margin-top:6px;border-radius:8px;background:#000;'></video>"
                "</div>"
            )
        slices_block = f"<div class='card'><h2>竖屏高光切片 Shorts（共 {len(sm['clips'])} 条）</h2><div class='grid'>{''.join(cards)}</div></div>"

    carousel_block = ""
    cm = _safe_json(root / "carousel_kit" / "carousel_manifest.json")
    if cm:
        sheet = cm.get("contact_sheet") or {}
        sheet_rel = f"carousel_kit/{sheet['file']}" if sheet.get("file") else None
        carousel_block = (
            f"<div class='card'><h2>小红书 / 公众号图文滑卡（{cm.get('slides_count', 0)} 页 · {esc(str(cm.get('aspect')))}）</h2>"
            + (f"<a href='{esc(sheet_rel)}' target='_blank'><img src='{esc(sheet_rel)}' style='width:100%;border-radius:10px;border:1px solid var(--line);margin-top:8px;'></a>" if sheet_rel else "")
            + "<div class='sub' style='margin-top:8px;'><a href='carousel_kit/CAROUSEL_POST.md' target='_blank'>打开图文发布文案 CAROUSEL_POST.md</a></div></div>"
        )

    loc_block = ""
    lm = _safe_json(root / "localized" / "localization_manifest.json")
    if lm and (lm.get("locales_generated") or []):
        loc_items = "".join(
            f"<li><code>{esc(loc)}</code> — <a href='localized/{esc(loc)}/COPY_KIT_{esc(loc)}.md' target='_blank'>文案包</a></li>"
            for loc in lm["locales_generated"]
        )
        loc_block = f"<div class='card'><h2>多语言出海 / 普通话衍生版</h2><ul>{loc_items}</ul></div>"

    art_block = ""
    arm = _safe_json(root / "article_kit" / "article_manifest.json")
    if arm:
        art_block = (
            f"<div class='card'><h2>公众号 / 知乎图文长文（约 {arm.get('reading_time_min', 1)} 分钟 · {arm.get('stills_generated', 0)} 张实景配图）</h2>"
            "<div class='sub'>"
            "<a href='article_kit/ARTICLE_WECHAT.html' target='_blank'>打开公众号一键粘贴排版 ARTICLE_WECHAT.html</a>"
            " · <a href='article_kit/ARTICLE_MARKDOWN.md' target='_blank'>知乎 / Substack Markdown</a>"
            "</div></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Omnichannel Hub — {esc(topic)}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1240px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
h2 {{ margin:0 0 10px; font-size:17px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:18px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:14px; margin-top:10px; }}
.mini {{ background:#0e131e; border:1px solid var(--line); border-radius:10px; padding:12px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); }}
th {{ color:var(--muted); }}
.pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.muted {{ background:rgba(148,163,184,.15); color:var(--muted); }}
a {{ color:var(--gold); text-decoration:none; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse 全渠道一鱼五吃交付中心 (OMNI HUB)</h1>
    <div class="sub">主题：{esc(topic)} · 总耗时：{manifest.get('total_elapsed_sec', 0.0)}s · 全离线运行</div>
  </div>
  <div><span class="pill {'ok' if verified_ok else 'warn'}">SHA-256 全树核验：{'PASS' if verified_ok else 'CHECK'}（{verify.get('sha256_manifests_checked', 0)} 份清单）</span></div>
</header>
<div class="card">
  <h2>流水线阶段执行总览</h2>
  <table>
    <thead><tr><th>阶段</th><th>状态</th><th>耗时</th><th>产出摘要</th></tr></thead>
    <tbody>{''.join(stage_rows)}</tbody>
  </table>
</div>
{audio_block}
{slices_block}
{carousel_block}
{art_block}
{loc_block}
</div>
</body>
</html>
"""


def run_omnichannel_pipeline(
    delivery_dir: str | Path,
    *,
    preset: str = "video_social",
    ambient_bed: str | None = "warm_studio",
    slice_count: int = 2,
    slice_max_sec: float = 20.0,
    carousel_aspect: str = "3:4",
    theme: str = "obsidian_gold",
    locales: Sequence[str] = ("zh-CN", "en-US"),
    burn_localized_video: bool = False,
    resume: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run or resume the full omnichannel delivery pipeline on an existing creative/video delivery folder."""
    root = Path(delivery_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")

    t0 = time.perf_counter()
    pack_path = root / "creative_pack.json"
    pack = _safe_json(pack_path)
    master_vid = _find_master_video(root)
    master_srt = _find_master_srt(root)
    chapters_cand = root / "SERIES_CHAPTERS.txt"

    topic = str((pack or {}).get("topic") or root.name)
    planned_stages = {
        "audio_master": {"eligible": master_vid is not None, "already_done": (_safe_json(root / "audio_master" / "audio_master_report.json") or {}).get("within_tolerance") is True},
        "highlight_slices": {"eligible": master_vid is not None, "already_done": (_safe_json(root / "highlight_slices" / "slices_manifest.json") or {}).get("all_decode_ok") is True},
        "social_carousel": {"eligible": pack is not None, "already_done": (root / "carousel_kit" / "carousel_manifest.json").is_file()},
        "localization": {"eligible": pack is not None, "already_done": (root / "localized" / "localization_manifest.json").is_file() and not burn_localized_video},
        "publish_and_verify": {"eligible": True, "already_done": False},
    }
    if dry_run:
        return {
            "dry_run": True,
            "delivery_dir": str(root),
            "topic": topic,
            "has_pack": pack is not None,
            "master_video": str(master_vid) if master_vid else None,
            "planned_stages": planned_stages,
        }

    stages: dict[str, dict[str, Any]] = {}
    effective_video = master_vid

    # 1. Broadcast EBU R128 Audio Mastering + Podcast MP3
    s0 = time.perf_counter()
    am_dir = root / "audio_master"
    am_existing = _safe_json(am_dir / "audio_master_report.json")
    if master_vid is None:
        stages["audio_master"] = {"status": "skipped_no_video", "elapsed_sec": 0.0, "detail": "无视频源文件"}
    elif resume and am_existing and am_existing.get("within_tolerance") is True:
        mv = am_existing.get("mastered_video") or {}
        if mv.get("file") and (am_dir / mv["file"]).is_file():
            effective_video = am_dir / mv["file"]
        stages["audio_master"] = {"status": "resumed", "elapsed_sec": 0.0, "detail": f"复用母带 {am_existing.get('after_metrics', {}).get('integrated_lufs')} LUFS"}
    else:
        from muse.creative_audio_master import master_delivery_audio

        am_res = master_delivery_audio(
            master_vid,
            output_dir=am_dir,
            preset=preset,
            ambient_bed=ambient_bed,
            voice_clarity=True,
            export_podcast_mp3=True,
        )
        mv = am_res.get("mastered_video") or {}
        if mv.get("file") and (am_dir / mv["file"]).is_file():
            effective_video = am_dir / mv["file"]
        stages["audio_master"] = {
            "status": "executed",
            "elapsed_sec": round(time.perf_counter() - s0, 2),
            "detail": f"{am_res['before_metrics']['integrated_lufs']} -> {am_res['after_metrics']['integrated_lufs']} LUFS + podcast_master.mp3",
        }

    # 2. Vertical 9:16 Highlight Shorts Slicer
    s1 = time.perf_counter()
    sl_dir = root / "highlight_slices"
    sl_existing = _safe_json(sl_dir / "slices_manifest.json")
    if effective_video is None:
        stages["highlight_slices"] = {"status": "skipped_no_video", "elapsed_sec": 0.0, "detail": "无视频源文件"}
    elif resume and sl_existing and sl_existing.get("all_decode_ok") is True:
        stages["highlight_slices"] = {"status": "resumed", "elapsed_sec": 0.0, "detail": f"复用 {sl_existing.get('clips_count', 0)} 条切片"}
    else:
        from muse.creative_clip_slicer import slice_video_into_shorts

        sl_res = slice_video_into_shorts(
            effective_video,
            sl_dir,
            srt_path=master_srt,
            chapters_path=chapters_cand if chapters_cand.is_file() else None,
            count=slice_count,
            aspect="9:16",
            max_sec=slice_max_sec,
            generate_covers=True,
            cover_theme=theme,
        )
        stages["highlight_slices"] = {
            "status": "executed",
            "elapsed_sec": round(time.perf_counter() - s1, 2),
            "detail": f"{sl_res['clips_count']} 条 9:16 切片 ({sl_res['strategy']})",
        }

    # 3. Multi-slide Social Graphic Carousel
    s2 = time.perf_counter()
    car_dir = root / "carousel_kit"
    car_existing = _safe_json(car_dir / "carousel_manifest.json")
    if pack is None:
        stages["social_carousel"] = {"status": "skipped_no_pack", "elapsed_sec": 0.0, "detail": "缺少 creative_pack.json"}
    elif resume and car_existing:
        stages["social_carousel"] = {"status": "resumed", "elapsed_sec": 0.0, "detail": f"复用 {car_existing.get('slides_count', 0)} 页图文滑卡"}
    else:
        from muse.creative_carousel_studio import generate_social_carousel

        car_res = generate_social_carousel(
            root,
            output_dir=car_dir,
            aspect=carousel_aspect,
            theme=theme,
            include_video_frames=master_vid is not None,
        )
        stages["social_carousel"] = {
            "status": "executed",
            "elapsed_sec": round(time.perf_counter() - s2, 2),
            "detail": f"{car_res['slides_count']} 页 {car_res['aspect']} 图卡 + 拼图",
        }

    # 4. Multi-locale Localization
    s3 = time.perf_counter()
    loc_manifest_path = root / "localized" / "localization_manifest.json"
    loc_existing = _safe_json(loc_manifest_path)
    if pack is None or not locales:
        stages["localization"] = {"status": "skipped_no_pack", "elapsed_sec": 0.0, "detail": "缺少 creative_pack.json 或未指定语种"}
    elif resume and loc_existing and not burn_localized_video:
        stages["localization"] = {"status": "resumed", "elapsed_sec": 0.0, "detail": f"复用 {', '.join(loc_existing.get('locales_generated') or [])}"}
    else:
        from muse.creative_localization import localize_delivery_directory

        loc_res = localize_delivery_directory(
            root,
            locales=locales,
            generate_covers=False,
            cover_theme=theme,
            burn_video=bool(burn_localized_video),
        )
        stages["localization"] = {
            "status": "executed",
            "elapsed_sec": round(time.perf_counter() - s3, 2),
            "detail": f"语种 {', '.join(loc_res.get('locales_generated') or [])}",
        }

    # 4b. Long-form Illustrated Article (WeChat MP HTML + Zhihu/Substack Markdown)
    s3b = time.perf_counter()
    art_dir = root / "article_kit"
    art_existing = _safe_json(art_dir / "article_manifest.json")
    if pack is None:
        stages["longform_article"] = {"status": "skipped_no_pack", "elapsed_sec": 0.0, "detail": "缺少 creative_pack.json"}
    elif resume and art_existing:
        stages["longform_article"] = {"status": "resumed", "elapsed_sec": 0.0, "detail": f"复用长文 ({art_existing.get('sections_count', 0)} 节)"}
    else:
        from muse.creative_article_studio import generate_longform_article

        art_res = generate_longform_article(root, output_dir=art_dir, include_video_stills=master_vid is not None)
        stages["longform_article"] = {
            "status": "executed",
            "elapsed_sec": round(time.perf_counter() - s3b, 2),
            "detail": f"{art_res['sections_count']} 节长文 + {art_res['stills_generated']} 张实景配图",
        }

    # 5. Refresh Publish Kit + sync root SHA256SUMS for regenerated publish_kit files + Full-Tree SHA-256 Verification
    s4 = time.perf_counter()
    from muse.creative_llm_bench import verify_delivery_directory
    from muse.creative_publish_studio import build_publish_kit

    if pack is not None:
        build_publish_kit(root)
        root_sums = root / "SHA256SUMS.txt"
        if root_sums.is_file():
            refreshed_lines: list[str] = []
            for raw_ln in root_sums.read_text(encoding="utf-8-sig").splitlines():
                parts = raw_ln.strip().split(None, 1)
                if len(parts) == 2:
                    rel_name = parts[1].strip()
                    if rel_name == "studio_preview.html" or rel_name.startswith("publish_kit/"):
                        fp = root / rel_name
                        if fp.is_file():
                            refreshed_lines.append(f"{_sha256_file(fp)}  {rel_name}")
                            continue
                if raw_ln.strip():
                    refreshed_lines.append(raw_ln)
            root_sums.write_text("\n".join(refreshed_lines) + "\n", encoding="utf-8")
    verify_res = verify_delivery_directory(root)
    stages["publish_and_verify"] = {
        "status": "executed",
        "elapsed_sec": round(time.perf_counter() - s4, 2),
        "detail": f"verify={'PASS' if verify_res['passed'] else 'FAIL'} ({verify_res['sha256_manifests_checked']} 份 SHA256SUMS)",
    }

    total_elapsed = round(time.perf_counter() - t0, 2)
    manifest: dict[str, Any] = {
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(root),
        "topic": topic,
        "total_elapsed_sec": total_elapsed,
        "stages": stages,
        "verification": {
            "passed": verify_res["passed"],
            "sha256_manifests_checked": verify_res["sha256_manifests_checked"],
            "sha256_all_ok": verify_res["sha256_all_ok"],
            "errors": verify_res["errors"],
        },
        "formats_ready": {
            "master_video": master_vid is not None,
            "audio_master_and_podcast": (am_dir / "podcast_master.mp3").is_file(),
            "highlight_shorts": (sl_dir / "slices_manifest.json").is_file(),
            "social_carousel": (car_dir / "carousel_manifest.json").is_file(),
            "localized_editions": loc_manifest_path.is_file(),
            "longform_article": (art_dir / "article_manifest.json").is_file(),
        },
    }

    hub_html = root / "OMNI_HUB.html"
    hub_html.write_text(_render_omni_hub_html(manifest, root), encoding="utf-8")

    md_lines = [
        f"# Muse 全渠道一鱼五吃交付报告：{topic}",
        "",
        f"- **总耗时**：`{total_elapsed}s`｜**全树 SHA-256 核验**：`{'PASS' if verify_res['passed'] else 'CHECK'}`（{verify_res['sha256_manifests_checked']} 份清单）",
        f"- **离线交付总控台**：`{hub_html.name}`",
        "",
        "| 阶段 | 状态 | 耗时 | 摘要 |",
        "|---|---|---|---|",
    ]
    for sk, sv in stages.items():
        md_lines.append(f"| `{sk}` | `{sv['status']}` | {sv['elapsed_sec']}s | {sv['detail']} |")
    summary_md = root / "OMNI_SUMMARY.md"
    summary_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    manifest["hub_html"] = hub_html.name
    manifest["summary_md"] = summary_md.name
    man_path = root / "omni_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest["artifacts"] = {
        "hub_html": {"file": hub_html.name, "sha256": _sha256_file(hub_html)},
        "summary_md": {"file": summary_md.name, "sha256": _sha256_file(summary_md)},
        "manifest_json": {"file": man_path.name, "sha256": _sha256_file(man_path)},
    }
    return manifest
