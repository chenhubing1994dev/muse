"""Multi-Channel Matrix Batch Producer (`muse matrix`).

Derives multiple channel-branded editions from a single source delivery directory using saved or
built-in channel profiles (`creative_channel_profiles`), reusing checkpointed `run_channel_production`
stages and generating a zero-CDN side-by-side comparison hub (`CHANNEL_MATRIX_HUB.html`), Markdown
matrix summary (`CHANNEL_MATRIX_SUMMARY.md`), JSON manifest, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_channel_producer import run_channel_production
from muse.creative_channel_profiles import load_channel_profiles
from muse.hashing import sha256_file as _sha256_file


def _render_matrix_hub_html(manifest: dict[str, Any]) -> str:
    cards: list[str] = []
    for ch in manifest["channels"]:
        prof = ch.get("profile") or {}
        vid_rel = ch.get("final_video_rel") or ""
        vid_html = (
            f"<video controls preload='metadata' src='{html.escape(vid_rel)}'></video>"
            if vid_rel
            else "<div class='empty'>无视频预览（Dry-Run 或跳过渲染）</div>"
        )
        links = []
        if ch.get("receipt_rel"):
            links.append(f"<a href='{html.escape(str(ch['receipt_rel']))}' target='_blank'>交付单</a>")
        if ch.get("checklist_rel"):
            links.append(f"<a href='{html.escape(str(ch['checklist_rel']))}' target='_blank'>发布勾选清单</a>")
        if ch.get("shifted_srt_rel"):
            links.append(f"<a href='{html.escape(str(ch['shifted_srt_rel']))}' target='_blank'>顺延字幕 SRT</a>")
        if ch.get("archive_rel"):
            links.append(f"<a href='{html.escape(str(ch['archive_rel']))}' target='_blank'>校验归档 ZIP</a>")
        size_mb = round(int(ch.get("final_video_bytes") or 0) / (1024.0 * 1024.0), 2)
        cards.append(
            "<div class='card'>"
            "<div class='head'>"
            f"<div><h2>{html.escape(str(prof.get('display_name') or ch['profile_id']))}</h2>"
            f"<div class='sub'><code>{html.escape(str(ch['profile_id']))}</code> · 品牌标 <b>{html.escape(str(prof.get('brand_tag') or '-'))}</b> · 主题 <code>{html.escape(str(prof.get('theme') or '-'))}</code></div></div>"
            f"<span class='pill ok'>{html.escape(str(prof.get('language') or '-'))}</span>"
            "</div>"
            f"{vid_html}"
            "<div class='meta'>"
            f"<span>BGM: <b>{html.escape(str(prof.get('bgm_mood') or '-'))}</b></span>"
            f"<span>响度: <b>{prof.get('target_lufs', -14.0)} LUFS</b></span>"
            f"<span>片头/片尾: <b>{prof.get('intro_sec', 2.5)}s / {prof.get('outro_sec', 3.0)}s</b></span>"
            f"<span>成品: <b>{size_mb} MB</b></span>"
            f"<span>耗时: <b>{ch.get('total_elapsed_sec', 0.0)}s</b></span>"
            f"<span>执行/复用: <b>{ch.get('executed_stages', 0)} / {ch.get('resumed_stages', 0)}</b></span>"
            "</div>"
            f"<div class='links'>{' '.join(links)}</div>"
            "</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 多频道矩阵派生总控台</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1280px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:18px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; display:flex; flex-direction:column; gap:12px; }}
.head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:10px; }}
.head h2 {{ margin:0; font-size:17px; color:var(--gold); }}
video {{ width:100%; border-radius:10px; background:#05070c; border:1px solid var(--line); max-height:240px; }}
.empty {{ padding:32px; text-align:center; border:1px dashed var(--line); border-radius:10px; color:var(--muted); font-size:13px; }}
.meta {{ display:flex; flex-wrap:wrap; gap:8px 14px; font-size:12px; color:var(--muted); }}
.meta b {{ color:var(--text); }}
.links {{ display:flex; flex-wrap:wrap; gap:8px; }}
.links a {{ text-decoration:none; font-size:12px; color:#0b0e15; background:var(--gold); padding:5px 10px; border-radius:8px; font-weight:700; }}
.pill {{ display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse 多频道矩阵派生总控台</h1>
    <div class="sub">源交付目录：{html.escape(str(manifest['source_name']))} · 生成时间 (UTC)：{html.escape(str(manifest['generated_at']))}</div>
  </div>
  <div class="sub">派生频道数：<b>{manifest['channels_count']}</b> · 总耗时：<b>{manifest['total_elapsed_sec']}s</b></div>
</header>
<div class="grid">
  {"".join(cards)}
</div>
</div>
</body>
</html>
"""


def run_channel_matrix_production(
    delivery_dir: str | Path,
    *,
    profile_ids: Sequence[str] | None = None,
    profiles_registry_path: str | Path | None = None,
    glossary_path: str | Path | None = None,
    bgm_library_dir: str | Path = "artifacts/bgm_library",
    telemetry_ledger_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    fix_glossary: bool = False,
    skip_bgm: bool = False,
    skip_bumper: bool = False,
    skip_branding: bool = False,
    skip_checklist: bool = False,
    with_archive: bool = False,
    resume: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Produce branded multi-channel editions from one source delivery directory and build a comparison hub."""
    src_dir = Path(delivery_dir).resolve()
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src_dir}")

    reg = load_channel_profiles(profiles_registry_path)
    all_profiles = reg["profiles"]
    if profile_ids:
        selected = [str(p).strip() for p in profile_ids if str(p).strip()]
    else:
        selected = sorted(all_profiles.keys())

    missing = [pid for pid in selected if pid not in all_profiles]
    if missing:
        raise KeyError(f"Unknown channel profile(s): {', '.join(missing)}")
    if not selected:
        raise ValueError("At least one channel profile_id is required")

    out_root = Path(output_dir).resolve() if output_dir is not None else (src_dir / "channel_matrix")
    t_all = time.perf_counter()

    channels_out: list[dict[str, Any]] = []
    for pid in selected:
        ch_dir = out_root / pid
        res = run_channel_production(
            src_dir,
            profile_id=pid,
            profiles_registry_path=profiles_registry_path,
            glossary_path=glossary_path,
            bgm_library_dir=bgm_library_dir,
            telemetry_ledger_path=telemetry_ledger_path,
            output_dir=ch_dir,
            fix_glossary=fix_glossary,
            skip_bgm=skip_bgm,
            skip_bumper=skip_bumper,
            skip_branding=skip_branding,
            skip_checklist=skip_checklist,
            with_archive=with_archive,
            resume=resume,
            dry_run=dry_run,
        )
        if dry_run:
            channels_out.append(
                {
                    "profile_id": pid,
                    "profile": res["profile"],
                    "dry_run": True,
                    "stages": res["stages"],
                }
            )
        else:
            final_vid = res.get("final_video")
            vid_rel = f"{pid}/{final_vid}" if final_vid and not Path(str(final_vid)).is_absolute() else ""
            channels_out.append(
                {
                    "profile_id": pid,
                    "profile": res["profile"],
                    "output_dir": str(ch_dir),
                    "final_video_rel": vid_rel,
                    "final_video_bytes": int(res.get("final_video_bytes") or 0),
                    "receipt_rel": f"{pid}/PRODUCTION_RECEIPT.md",
                    "shifted_srt_rel": f"{pid}/{res['shifted_srt']}" if res.get("shifted_srt") else None,
                    "checklist_rel": f"{pid}/{res['checklist_html']}" if res.get("checklist_html") else None,
                    "archive_rel": f"{pid}/{res['archive_bundle']}" if res.get("archive_bundle") else None,
                    "total_elapsed_sec": res.get("total_elapsed_sec", 0.0),
                    "executed_stages": res.get("executed_stages", 0),
                    "resumed_stages": res.get("resumed_stages", 0),
                }
            )

    total_elapsed = round(time.perf_counter() - t_all, 3)
    if dry_run:
        return {
            "dry_run": True,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "delivery_dir": str(src_dir),
            "source_name": src_dir.name,
            "output_dir": str(out_root),
            "channels_count": len(channels_out),
            "channels": channels_out,
        }

    out_root.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "schema": "muse_channel_matrix_v21",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src_dir),
        "source_name": src_dir.name,
        "output_dir": str(out_root),
        "channels_count": len(channels_out),
        "total_elapsed_sec": total_elapsed,
        "total_executed_stages": sum(int(c.get("executed_stages") or 0) for c in channels_out),
        "total_resumed_stages": sum(int(c.get("resumed_stages") or 0) for c in channels_out),
        "total_video_bytes": sum(int(c.get("final_video_bytes") or 0) for c in channels_out),
        "channels": channels_out,
    }

    checksum_lines: list[str] = []
    hub_path = out_root / "CHANNEL_MATRIX_HUB.html"
    hub_path.write_text(_render_matrix_hub_html(manifest), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(hub_path)}  {hub_path.name}")

    md_lines = [
        f"# 多频道矩阵派生总览：{src_dir.name}",
        "",
        f"- **派生频道数**：{len(channels_out)} 个｜**总耗时**：{total_elapsed}s｜**执行/复用阶段**：{manifest['total_executed_stages']} / {manifest['total_resumed_stages']}",
        "",
        "| 频道 ID | 名称 | 品牌标 | 主题 | 语言 | 最终视频 (MB) | 耗时 (s) | 执行/复用 |",
        "| --- | --- | --- | --- | --- | ---: | ---: | --- |",
    ]
    for ch in channels_out:
        p = ch["profile"]
        mb = round(int(ch.get("final_video_bytes") or 0) / (1024.0 * 1024.0), 2)
        md_lines.append(
            f"| `{ch['profile_id']}` | {p['display_name']} | `{p['brand_tag']}` | `{p['theme']}` | `{p['language']}` | {mb} | {ch['total_elapsed_sec']} | {ch['executed_stages']} / {ch['resumed_stages']} |"
        )
    md_lines.append("")
    md_path = out_root / "CHANNEL_MATRIX_SUMMARY.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest["artifacts"] = {
        "hub_html": hub_path.name,
        "summary_md": md_path.name,
        "manifest_json": "channel_matrix_manifest.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    man_path = out_root / "channel_matrix_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse matrix",
        description="Multi-Channel Matrix Batch Producer (derive multiple branded channel editions + CHANNEL_MATRIX_HUB.html).",
    )
    parser.add_argument("delivery_dir", help="Source delivery directory containing MP4 & creative_pack.json")
    parser.add_argument("--profiles", default=None, help="Comma-separated channel profile IDs (default: all profiles)")
    parser.add_argument("--profiles-registry", default=None, help="Optional custom channel_profiles.json path")
    parser.add_argument("--glossary", default=None, help="Optional custom brand_glossary.json path")
    parser.add_argument("--bgm-library", default="artifacts/bgm_library", help="Local BGM library directory")
    parser.add_argument("--telemetry-ledger", default=None, help="Optional custom telemetry_ledger.json path")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <delivery_dir>/channel_matrix)")
    parser.add_argument("--fix-glossary", action="store_true", help="Auto-fix glossary aliases in-place")
    parser.add_argument("--skip-bgm", action="store_true", help="Skip BGM mixing stage")
    parser.add_argument("--skip-bumper", action="store_true", help="Skip Intro/Outro bumper stage")
    parser.add_argument("--skip-branding", action="store_true", help="Skip channel watermark/lower-third stage")
    parser.add_argument("--skip-checklist", action="store_true", help="Skip publish checklist stage")
    parser.add_argument("--with-archive", action="store_true", help="Also build verified ZIP archive per channel")
    parser.add_argument("--force", action="store_true", help="Re-run all stages instead of resuming checkpoints")
    parser.add_argument("--dry-run", action="store_true", help="Preview multi-channel derivation plan without rendering")
    args = parser.parse_args(list(argv) if argv is not None else None)

    pids = [x.strip() for x in str(args.profiles or "").split(",") if x.strip()] if args.profiles else None
    res = run_channel_matrix_production(
        args.delivery_dir,
        profile_ids=pids,
        profiles_registry_path=args.profiles_registry,
        glossary_path=args.glossary,
        bgm_library_dir=args.bgm_library,
        telemetry_ledger_path=args.telemetry_ledger,
        output_dir=args.output_dir,
        fix_glossary=bool(args.fix_glossary),
        skip_bgm=bool(args.skip_bgm),
        skip_bumper=bool(args.skip_bumper),
        skip_branding=bool(args.skip_branding),
        skip_checklist=bool(args.skip_checklist),
        with_archive=bool(args.with_archive),
        resume=not bool(args.force),
        dry_run=bool(args.dry_run),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
