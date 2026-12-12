"""Side-by-side Studio A/B Delivery Comparator & Quantitative Release Gate.

Compares any two Muse delivery directories (e.g., kinetic zero-footage vs real-shot backfill,
offline copy vs live Qwen4, or Angle A vs Angle B) across copy quality, compliance, real-shot
coverage, video QA, audio loudness mastering, and omnichannel format readiness, producing a
deterministic winner recommendation plus zero-CDN `AB_COMPARE_REPORT.html`, Markdown, and JSON.
"""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_ab_compare._load_json", exc)
        return None


def _snapshot_delivery(root: Path) -> dict[str, Any]:
    pack = _load_json(root / "creative_pack.json") or {}
    audit = pack.get("quality_audit") or {}
    risks = [r for r in (audit.get("risk_words_found") or []) if isinstance(r, dict) and r.get("term")]
    dm = _load_json(root / "delivery_manifest.json") or {}
    bf = _load_json(root / "shot_backfill_plan.json") or {}
    am = _load_json(root / "audio_master" / "audio_master_report.json") or {}
    sl = _load_json(root / "highlight_slices" / "slices_manifest.json") or {}
    car = _load_json(root / "carousel_kit" / "carousel_manifest.json") or {}
    loc = _load_json(root / "localized" / "localization_manifest.json") or {}
    art = _load_json(root / "article_kit" / "article_manifest.json") or {}

    total_bytes = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    has_master_video = bool(dm) or any(root.rglob("*.mp4"))
    qa_passed = dm.get("all_qa_passed") is True if dm else False
    real_cov = float(bf.get("real_coverage_pct") or 0.0) if bf else 0.0
    lufs_ok = am.get("within_tolerance") is True if am else False
    after_lufs = (am.get("after_metrics") or {}).get("integrated_lufs") if am else None

    formats_ready = {
        "master_video": has_master_video,
        "audio_master": lufs_ok,
        "highlight_shorts": bool(sl and sl.get("all_decode_ok")),
        "social_carousel": bool(car and (car.get("slides_count") or 0) > 0),
        "localized_editions": bool(loc and (loc.get("locales_generated") or [])),
        "longform_article": bool(art and (art.get("sections_count") or 0) > 0),
    }
    formats_count = sum(1 for v in formats_ready.values() if v)
    q_score = float(audit.get("score") or 0.0)

    # Composite release readiness score (0..100)
    composite = round(
        min(35.0, q_score * 0.35)
        + (15.0 if len(risks) == 0 else 0.0)
        + (15.0 if qa_passed else (8.0 if has_master_video else 0.0))
        + min(15.0, real_cov * 0.15)
        + min(20.0, formats_count * 3.34),
        1,
    )

    cover_rel = None
    for cand in ("cover_16x9.jpg", "cover_9x16.jpg"):
        if (root / cand).is_file():
            cover_rel = cand
            break

    return {
        "dir_name": root.name,
        "abs_path": str(root),
        "topic": str(pack.get("topic") or root.name),
        "style": str(pack.get("style") or "-"),
        "language": str(pack.get("language") or "-"),
        "quality_score": q_score,
        "compliant": len(risks) == 0,
        "risk_words_count": len(risks),
        "has_master_video": has_master_video,
        "video_qa_passed": qa_passed,
        "real_shot_coverage_pct": real_cov,
        "audio_master_lufs": after_lufs,
        "audio_master_ok": lufs_ok,
        "formats_ready": formats_ready,
        "formats_count": formats_count,
        "storage_mb": round(total_bytes / (1024 * 1024), 2),
        "cover_file": cover_rel,
        "composite_score": composite,
    }


def _render_compare_html(report: dict[str, Any]) -> str:
    esc = html.escape
    a, b = report["candidate_a"], report["candidate_b"]
    metrics = [
        ("综合发布评分", f"{a['composite_score']} / 100", f"{b['composite_score']} / 100"),
        ("文案质检分", f"{a['quality_score']}", f"{b['quality_score']}"),
        ("平台合规性", "通过" if a["compliant"] else f"风险词({a['risk_words_count']})", "通过" if b["compliant"] else f"风险词({b['risk_words_count']})"),
        ("视频 QA 状态", "PASS" if a["video_qa_passed"] else ("有视频" if a["has_master_video"] else "无"), "PASS" if b["video_qa_passed"] else ("有视频" if b["has_master_video"] else "无")),
        ("实景镜头占比", f"{a['real_shot_coverage_pct']}%", f"{b['real_shot_coverage_pct']}%"),
        ("广播响度校准", f"{a['audio_master_lufs']} LUFS" if a["audio_master_lufs"] is not None else "未母带", f"{b['audio_master_lufs']} LUFS" if b["audio_master_lufs"] is not None else "未母带"),
        ("全渠道就绪形态", f"{a['formats_count']} / 6", f"{b['formats_count']} / 6"),
        ("总磁盘占用", f"{a['storage_mb']} MB", f"{b['storage_mb']} MB"),
    ]
    rows = "".join(
        f"<tr><td><strong>{esc(lbl)}</strong></td><td>{esc(va)}</td><td>{esc(vb)}</td></tr>"
        for lbl, va, vb in metrics
    )
    reasons = "".join(f"<li>{esc(r)}</li>" for r in report["win_reasons"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Studio A/B 交付对比与发布门禁</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1100px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); }}
.pill {{ display:inline-block; padding:5px 14px; border-radius:999px; background:rgba(52,211,153,.16); color:var(--ok); font-weight:700; font-size:13px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:18px; }}
h2 {{ margin:0 0 12px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:14px; }}
th, td {{ text-align:left; padding:10px; border-bottom:1px solid var(--line); }}
th {{ color:var(--muted); }}
ul {{ margin:6px 0 0; padding-left:20px; line-height:1.75; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse Studio A/B 交付对比与发布门禁报告</h1>
    <div class="sub">候选 A：{esc(a['dir_name'])} vs 候选 B：{esc(b['dir_name'])} · 生成时间 (UTC)：{esc(report['compared_at'])}</div>
  </div>
  <span class="pill">推荐胜出：{esc(report['winner_label'])}（分差 {report['score_delta']:+.1f}）</span>
</header>
<div class="card">
  <h2>核心维度量化对比</h2>
  <table>
    <thead><tr><th>评估维度</th><th>候选 A · {esc(a['dir_name'])}</th><th>候选 B · {esc(b['dir_name'])}</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</div>
<div class="card">
  <h2>决策依据与优化建议</h2>
  <ul>{reasons}</ul>
</div>
</div>
</body>
</html>
"""


def compare_delivery_directories(
    dir_a: str | Path,
    dir_b: str | Path,
    *,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Compare two Muse delivery directories quantitatively and recommend the release winner."""
    pa = Path(dir_a).resolve()
    pb = Path(dir_b).resolve()
    if not pa.is_dir():
        raise FileNotFoundError(f"Delivery directory A not found: {pa}")
    if not pb.is_dir():
        raise FileNotFoundError(f"Delivery directory B not found: {pb}")

    a = _snapshot_delivery(pa)
    b = _snapshot_delivery(pb)
    delta = round(b["composite_score"] - a["composite_score"], 1)
    if abs(delta) < 0.5:
        winner = "tie"
        winner_label = "平局（旗鼓相当）"
    elif delta > 0:
        winner = "B"
        winner_label = f"候选 B ({b['dir_name']})"
    else:
        winner = "A"
        winner_label = f"候选 A ({a['dir_name']})"

    reasons: list[str] = []
    if b["real_shot_coverage_pct"] != a["real_shot_coverage_pct"]:
        diff_cov = round(b["real_shot_coverage_pct"] - a["real_shot_coverage_pct"], 1)
        reasons.append(f"实景镜头覆盖率变化：{a['real_shot_coverage_pct']}% → {b['real_shot_coverage_pct']}%（{diff_cov:+.1f}%）。")
    if b["formats_count"] != a["formats_count"]:
        reasons.append(f"全渠道就绪形态数：候选 A {a['formats_count']}/6 vs 候选 B {b['formats_count']}/6。")
    if b["quality_score"] != a["quality_score"]:
        reasons.append(f"文案质检得分：候选 A {a['quality_score']} vs 候选 B {b['quality_score']}。")
    if b["audio_master_ok"] != a["audio_master_ok"]:
        reasons.append(f"广播级响度母带：候选 A {'达标' if a['audio_master_ok'] else '未母带'} vs 候选 B {'达标' if b['audio_master_ok'] else '未母带'}。")
    if not reasons:
        reasons.append("两者核心质检与格式就绪度一致，建议结合封面视觉与发布复盘 A/B 数据择优首发。")

    report: dict[str, Any] = {
        "compared_at": datetime.now(timezone.utc).isoformat(),
        "winner": winner,
        "winner_label": winner_label,
        "score_delta": delta,
        "win_reasons": reasons,
        "candidate_a": a,
        "candidate_b": b,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        html_path = out / "AB_COMPARE_REPORT.html"
        html_path.write_text(_render_compare_html(report), encoding="utf-8")

        md_lines = [
            f"# Muse A/B 交付对比报告：{a['dir_name']} vs {b['dir_name']}",
            "",
            f"- **推荐胜出**：**{winner_label}**（候选 B 相对候选 A 综合分差 `{delta:+.1f}`）",
            "",
            "| 维度 | 候选 A | 候选 B |",
            "|---|---|---|",
            f"| 综合发布评分 | {a['composite_score']}/100 | {b['composite_score']}/100 |",
            f"| 文案质检分 | {a['quality_score']} | {b['quality_score']} |",
            f"| 实景镜头占比 | {a['real_shot_coverage_pct']}% | {b['real_shot_coverage_pct']}% |",
            f"| 全渠道形态数 | {a['formats_count']}/6 | {b['formats_count']}/6 |",
            f"| 磁盘占用 | {a['storage_mb']} MB | {b['storage_mb']} MB |",
            "",
            "## 决策依据",
            "",
            *[f"- {r}" for r in reasons],
            "",
        ]
        md_path = out / "AB_COMPARE_REPORT.md"
        md_path.write_text("\n".join(md_lines), encoding="utf-8")

        json_path = out / "ab_compare.json"
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report["artifacts"] = {
            "html": {"file": html_path.name, "sha256": _sha256_file(html_path)},
            "markdown": {"file": md_path.name, "sha256": _sha256_file(md_path)},
            "json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
        }

    return report
