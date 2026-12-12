"""Offline Creator Studio Operations Digest & Weekly Executive KPI Dashboard (zero external CDN).

Aggregates read-only operational telemetry across `artifacts/` (creative packs, dual-aspect renders,
campaigns, real-shot backfill coverage, localized derivatives, highlight slices, topic radars) and
the publishing feedback ledger into `STUDIO_WEEKLY_DIGEST.html`, `STUDIO_WEEKLY_DIGEST.md`, and JSON.
"""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_ops_digest._safe_load_json", exc)
        return None


def _render_digest_html(digest: dict[str, Any]) -> str:
    k = digest["kpis"]
    fb = digest["feedback_summary"]
    rows_html = []
    for item in digest["recent_deliveries"][:20]:
        badge_cls = "ok" if item.get("compliant", True) else "warn"
        rows_html.append(
            "<tr>"
            f"<td><strong>{html.escape(str(item.get('topic') or item.get('rel_dir')))}</strong>"
            f"<div class='sub'>{html.escape(str(item.get('rel_dir')))}</div></td>"
            f"<td><code>{html.escape(str(item.get('style') or '-'))}</code></td>"
            f"<td><b>{item.get('quality_score') if item.get('quality_score') is not None else '-'}</b></td>"
            f"<td><span class='pill {badge_cls}'>{'合规' if item.get('compliant', True) else '有风险词'}</span></td>"
            f"<td>{'有双画幅视频' if item.get('has_video') else '仅图文/看板'}</td>"
            f"<td>{item.get('real_coverage_pct') if item.get('real_coverage_pct') is not None else '-'}%</td>"
            "</tr>"
        )
    hints_html = "".join(f"<li>{html.escape(str(h))}</li>" for h in digest["next_actions"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Creator Studio 运营周报仪表盘</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1200px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:3px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:14px; margin-bottom:20px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:15px; }}
.kpi .val {{ font-size:26px; font-weight:800; color:var(--gold); margin-top:6px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.bar {{ height:7px; background:#1c2436; border-radius:99px; overflow:hidden; margin-top:8px; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:18px; }}
.card h2 {{ margin:0 0 12px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); font-weight:600; }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
ul {{ margin:6px 0 0; padding-left:20px; line-height:1.7; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse Creator Studio 离线运营周报</h1>
    <div class="sub">统计根目录：{html.escape(digest['artifacts_root'])} · 生成时间 (UTC)：{html.escape(digest['generated_at'])}</div>
  </div>
  <div class="sub">总占用空间：<b>{k['total_storage_mb']} MB</b></div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">文案交付包</div><div class="val">{k['creative_packs']}</div><div class="sub">均分 {k['avg_quality_score']}/100</div></div>
  <div class="kpi"><div class="lbl">合规通过率</div><div class="val">{k['compliance_pass_rate_pct']}%</div><div class="bar"><i style="width:{min(100, k['compliance_pass_rate_pct'])}%"></i></div></div>
  <div class="kpi"><div class="lbl">双画幅视频成品</div><div class="val">{k['video_bundles']}</div><div class="sub">QA 通过率 {k['video_qa_pass_rate_pct']}%</div></div>
  <div class="kpi"><div class="lbl">实景回填覆盖均值</div><div class="val">{k['avg_real_shot_coverage_pct']}%</div><div class="bar"><i style="width:{min(100, k['avg_real_shot_coverage_pct'])}%"></i></div></div>
  <div class="kpi"><div class="lbl">多语言 / 切片 / 滑卡 / 母带</div><div class="val">{k['localized_editions']} / {k['sliced_clips']} / {k['carousel_decks']} / {k['audio_masters']}</div><div class="sub">全渠道总控 {k['omni_hubs']} · 品牌封装 {k['branded_videos']} · 企划 {k['campaigns']} · 雷达 {k['topic_radars']}</div></div>
  <div class="kpi"><div class="lbl">发布复盘总播放</div><div class="val">{fb.get('total_views', 0):,}</div><div class="sub">胜出风格 {html.escape(str(fb.get('recommended_style', '-')))} · 封面 {html.escape(str(fb.get('recommended_cover_variant', '-')))}</div></div>
</div>
<div class="card">
  <h2>下周创作与提效行动建议</h2>
  <ul>{hints_html}</ul>
</div>
<div class="card">
  <h2>近期交付台账（最新 20 条）</h2>
  <table>
    <thead><tr><th>主题与目录</th><th>风格</th><th>质检分</th><th>合规</th><th>视频状态</th><th>实景占比</th></tr></thead>
    <tbody>{"".join(rows_html) or "<tr><td colspan='6'>暂无交付记录</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def build_studio_ops_digest(
    artifacts_root: str | Path = "artifacts",
    *,
    ledger_path: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Scan artifacts_root read-only to produce an offline Creator Studio KPI digest (HTML, Markdown & JSON)."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts directory not found: {root}")

    packs_meta: list[dict[str, Any]] = []
    quality_scores: list[float] = []
    compliant_count = 0

    for cp in sorted(root.rglob("creative_pack.json")):
        pack = _safe_load_json(cp)
        if not pack:
            continue
        d = cp.parent
        audit = pack.get("quality_audit") or {}
        score = audit.get("score")
        if isinstance(score, (int, float)):
            quality_scores.append(float(score))
        risks = [r for r in (audit.get("risk_words_found") or []) if isinstance(r, dict) and r.get("term")]
        is_comp = len(risks) == 0
        if is_comp:
            compliant_count += 1

        bf = _safe_load_json(d / "shot_backfill_plan.json")
        packs_meta.append({
            "rel_dir": d.relative_to(root).as_posix(),
            "topic": pack.get("topic") or d.name,
            "style": pack.get("style"),
            "language": pack.get("language"),
            "quality_score": score,
            "compliant": is_comp,
            "has_video": (d / "delivery_manifest.json").is_file(),
            "real_coverage_pct": bf.get("real_coverage_pct") if bf else None,
            "mtime": cp.stat().st_mtime,
        })
    packs_meta.sort(key=lambda r: float(r.get("mtime") or 0.0), reverse=True)

    video_bundles = 0
    video_qa_passed = 0
    for dm_path in root.rglob("delivery_manifest.json"):
        dm = _safe_load_json(dm_path)
        if not dm:
            continue
        video_bundles += 1
        if dm.get("all_qa_passed") is True:
            video_qa_passed += 1

    campaigns = len(list(root.rglob("campaign_plan.json")))
    topic_radars = len(list(root.rglob("topic_radar.json")))

    localized_editions = 0
    for lm_path in root.rglob("localization_manifest.json"):
        lm = _safe_load_json(lm_path)
        if lm:
            localized_editions += len(lm.get("locales_generated") or [])

    sliced_clips = 0
    for sm_path in root.rglob("slices_manifest.json"):
        sm = _safe_load_json(sm_path)
        if sm:
            sliced_clips += int(sm.get("clips_count") or 0)

    carousel_decks = len(list(root.rglob("carousel_manifest.json")))
    audio_masters = len(list(root.rglob("audio_master_report.json")))
    omni_hubs = len(list(root.rglob("omni_manifest.json")))
    articles = len(list(root.rglob("article_manifest.json")))
    branded_videos = len(list(root.rglob("branding_manifest.json")))
    publish_checklists = len(list(root.rglob("publish_checklist.json")))
    bgm_mixes = len(list(root.rglob("bgm_mix_manifest.json")))
    glossary_audits = len(list(root.rglob("glossary_audit.json")))
    bumper_packages = len(list(root.rglob("bumper_manifest.json")))
    verified_archives = len(list(root.rglob("archive_manifest.json")))
    channel_productions = len(list(root.rglob("production_manifest.json")))
    channel_matrices = len(list(root.rglob("channel_matrix_manifest.json")))
    review_packs = len(list(root.rglob("review_pack_manifest.json")))
    podcast_feeds = len(list(root.rglob("podcast_rss_manifest.json")))
    release_gates = len(list(root.rglob("release_gate.json")))
    readiness_audits = len(list(root.rglob("studio_readiness_matrix.json")))
    signed_certificates = len(list(root.rglob("delivery_certificate.json")))
    publish_receipts = 0
    for pr_path in root.rglob("publish_receipts.json"):
        pr = _safe_load_json(pr_path)
        if pr and isinstance(pr.get("receipts"), list):
            publish_receipts += len(pr["receipts"])
    roi_reports = len(list(root.rglob("studio_roi_report.json")))
    sprint_blueprints = len(list(root.rglob("sprint_blueprint.json")))
    sponsor_settlements = len(list(root.rglob("sponsor_settlement.json")))
    revenue_ledgers = len(list(root.rglob("studio_revenue_ledger.json")))
    rights_clearances = len(list(root.rglob("rights_clearance.json")))
    client_portals = len(list(root.rglob("client_portal_manifest.json")))
    studio_cockpits = len(list(root.rglob("studio_cockpit.json")))
    closeout_runs = len(list(root.rglob("closeout_manifest.json")))
    studio_backups = len(list(root.rglob("studio_backup_manifest.json")))
    delivery_diffs = len(list(root.rglob("delivery_diff.json")))
    studio_watch_runs = len(list(root.rglob("studio_watch_latest.json")))
    client_crm_reports = len(list(root.rglob("client_crm.json")))
    retention_audits = len(list(root.rglob("retention_plan.json")))
    media_ratecards = len(list(root.rglob("media_ratecard.json")))
    exec_briefs = len(list(root.rglob("executive_brief.json")))
    sponsor_proposals = len(list(root.rglob("sponsor_proposal.json")))
    project_templates = len(list(root.rglob("template_manifest.json")))
    production_schedules = len(list(root.rglob("production_schedule.json")))
    receivables_ledgers = len(list(root.rglob("receivables_ledger.json")))
    project_pnl_reports = len(list(root.rglob("project_pnl_report.json")))
    quarterly_tax_packs = len(list(root.rglob("quarterly_tax_pack.json")))

    from muse.creative_studio_telemetry import DEFAULT_TELEMETRY_PATH, summarize_studio_telemetry

    eff_tel = root / "studio_memory" / "telemetry_ledger.json"
    if not eff_tel.is_file() and DEFAULT_TELEMETRY_PATH.is_file():
        eff_tel = DEFAULT_TELEMETRY_PATH
    tel_summary = summarize_studio_telemetry(eff_tel)

    backfill_covs = [float(p["real_coverage_pct"]) for p in packs_meta if p["real_coverage_pct"] is not None]
    total_bytes = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())

    from muse.creative_performance_loop import DEFAULT_LEDGER_PATH, load_performance_ledger, summarize_creative_insights

    eff_ledger = Path(ledger_path) if ledger_path else (root / "studio_memory" / "performance_ledger.json")
    if not eff_ledger.is_file() and ledger_path is None and DEFAULT_LEDGER_PATH.is_file():
        eff_ledger = DEFAULT_LEDGER_PATH
    ledger_data = load_performance_ledger(eff_ledger)
    fb_insights = summarize_creative_insights(ledger_data)
    ledger_entries = [e for e in (ledger_data.get("entries") or []) if isinstance(e, dict)]
    total_views = sum(int(r.get("views") or 0) for r in ledger_entries)
    fb_summary = {
        "total_records": fb_insights.get("total_records", 0),
        "total_views": total_views,
        "recommended_style": fb_insights.get("recommended_style"),
        "recommended_cover_variant": fb_insights.get("recommended_cover_variant"),
    }

    kpis = {
        "creative_packs": len(packs_meta),
        "avg_quality_score": round(sum(quality_scores) / max(1, len(quality_scores)), 1) if quality_scores else 0.0,
        "compliance_pass_rate_pct": round((compliant_count / max(1, len(packs_meta))) * 100.0, 1) if packs_meta else 100.0,
        "video_bundles": video_bundles,
        "video_qa_pass_rate_pct": round((video_qa_passed / max(1, video_bundles)) * 100.0, 1) if video_bundles else 0.0,
        "campaigns": campaigns,
        "topic_radars": topic_radars,
        "localized_editions": localized_editions,
        "sliced_clips": sliced_clips,
        "carousel_decks": carousel_decks,
        "audio_masters": audio_masters,
        "omni_hubs": omni_hubs,
        "articles": articles,
        "branded_videos": branded_videos,
        "publish_checklists": publish_checklists,
        "bgm_mixes": bgm_mixes,
        "glossary_audits": glossary_audits,
        "bumper_packages": bumper_packages,
        "verified_archives": verified_archives,
        "channel_productions": channel_productions,
        "channel_matrices": channel_matrices,
        "review_packs": review_packs,
        "podcast_feeds": podcast_feeds,
        "release_gates": release_gates,
        "readiness_audits": readiness_audits,
        "signed_certificates": signed_certificates,
        "publish_receipts": publish_receipts,
        "roi_reports": roi_reports,
        "sprint_blueprints": sprint_blueprints,
        "sponsor_settlements": sponsor_settlements,
        "revenue_ledgers": revenue_ledgers,
        "rights_clearances": rights_clearances,
        "client_portals": client_portals,
        "studio_cockpits": studio_cockpits,
        "closeout_runs": closeout_runs,
        "studio_backups": studio_backups,
        "delivery_diffs": delivery_diffs,
        "studio_watch_runs": studio_watch_runs,
        "client_crm_reports": client_crm_reports,
        "retention_audits": retention_audits,
        "media_ratecards": media_ratecards,
        "exec_briefs": exec_briefs,
        "sponsor_proposals": sponsor_proposals,
        "project_templates": project_templates,
        "production_schedules": production_schedules,
        "receivables_ledgers": receivables_ledgers,
        "project_pnl_reports": project_pnl_reports,
        "quarterly_tax_packs": quarterly_tax_packs,
        "telemetry_runs": tel_summary.get("total_runs", 0),
        "hw_accel_ratio_pct": tel_summary.get("hw_accel_ratio_pct", 100.0),
        "avg_real_shot_coverage_pct": round(sum(backfill_covs) / max(1, len(backfill_covs)), 1) if backfill_covs else 0.0,
        "total_storage_mb": round(total_bytes / (1024 * 1024), 2),
    }

    next_actions: list[str] = []
    if kpis["creative_packs"] > kpis["video_bundles"]:
        next_actions.append(f"当前有 {kpis['creative_packs'] - kpis['video_bundles']} 个文案包尚未渲染成片，可用 `muse video --auto-kinetic-shots` 或工作台一键出片。")
    if kpis["avg_real_shot_coverage_pct"] < 80.0 and kpis["video_bundles"] > 0:
        next_actions.append(f"当前实景镜头平均占比 {kpis['avg_real_shot_coverage_pct']}%，补充 Wan 2.1 或本地实景素材后运行 `muse backfill --recompose` 可复用配音快速升级成片。")
    if kpis["localized_editions"] == 0 and kpis["video_bundles"] > 0:
        next_actions.append("尚未生成多语言衍生版，可用 `muse localize --locales zh-CN,en-US --burn-video` 6 秒扩充普通话/海外分发渠道。")
    if fb_summary["total_records"] > 0:
        next_actions.append(f"复盘台账已累积 {fb_summary['total_records']} 条数据（总播放 {total_views:,}），下一批创作建议开启 `--use-feedback` 自动锁定胜出风格 `{fb_summary['recommended_style']}`。")
    else:
        next_actions.append("发布首批成片后使用 `muse feedback` 录入播放与点赞数据，开启自动风格/封面 A/B 优化闭环。")

    digest: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "kpis": kpis,
        "feedback_summary": fb_summary,
        "telemetry_summary": {
            "total_runs": tel_summary.get("total_runs", 0),
            "hw_accel_ratio_pct": tel_summary.get("hw_accel_ratio_pct", 100.0),
            "avg_speed_x": tel_summary.get("avg_speed_x", 0.0),
            "total_output_mb": tel_summary.get("total_output_mb", 0.0),
        },
        "next_actions": next_actions,
        "recent_deliveries": [{k2: v2 for k2, v2 in row.items() if k2 != "mtime"} for row in packs_meta[:25]],
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        html_path = out / "STUDIO_WEEKLY_DIGEST.html"
        html_path.write_text(_render_digest_html(digest), encoding="utf-8")

        md_lines = [
            "# Muse Creator Studio 离线运营周报",
            "",
            f"- **生成时间 (UTC)**：{digest['generated_at']}",
            f"- **文案交付包**：{kpis['creative_packs']}（均分 {kpis['avg_quality_score']}/100，合规率 {kpis['compliance_pass_rate_pct']}%）",
            f"- **双画幅视频成品**：{kpis['video_bundles']}（QA 通过率 {kpis['video_qa_pass_rate_pct']}%，实景回填均值 {kpis['avg_real_shot_coverage_pct']}%）",
            f"- **系列企划 / 选题雷达 / 多语言衍生 / 高光切片 / 图文滑卡 / 音频母带 / 品牌封装**：{kpis['campaigns']} / {kpis['topic_radars']} / {kpis['localized_editions']} / {kpis['sliced_clips']} / {kpis['carousel_decks']} / {kpis['audio_masters']} / {kpis['branded_videos']}",
            f"- **磁盘占用**：{kpis['total_storage_mb']} MB",
            "",
            "## 下周行动建议",
            "",
            *[f"- {h}" for h in next_actions],
            "",
        ]
        md_path = out / "STUDIO_WEEKLY_DIGEST.md"
        md_path.write_text("\n".join(md_lines), encoding="utf-8")

        json_path = out / "studio_ops_digest.json"
        json_path.write_text(json.dumps(digest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        digest["artifacts"] = {
            "html": {"file": html_path.name, "sha256": _sha256_file(html_path)},
            "markdown": {"file": md_path.name, "sha256": _sha256_file(md_path)},
            "json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
        }

    return digest
