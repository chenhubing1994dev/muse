"""Studio Telemetry & Hardware Throughput Ledger — [DEPRECATED LEGACY REPORT].

DEPRECATED (Phase 10 Convergence): Replaced by Muse's live Autonomous Soul Grand Theater
Telemetry (`src/muse/soul_autonomous_theater.py`, `/api/v1/soul/theater`) and 3-thread
concurrent 12GB VRAM telemetry (`src/muse/vram_pipeline_orchestrator.py`). Retained solely
for backward-compatible ledger reads.
"""
from __future__ import annotations

DEPRECATED_LEGACY_TELEMETRY_NOTICE = (
    "creative_studio_telemetry.py is deprecated as of Phase 10; use /api/v1/soul/theater "
    "and vram_pipeline_orchestrator.py live telemetry instead."
)

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_TELEMETRY_PATH = Path("artifacts/studio_memory/telemetry_ledger.json")
MAX_LEDGER_ENTRIES = 500


def _load_raw_ledger(ledger_path: str | Path | None = None) -> tuple[Path, list[dict[str, Any]]]:
    path = Path(ledger_path) if ledger_path is not None else DEFAULT_TELEMETRY_PATH
    if not path.is_file():
        return path, []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return path, [e for e in data["entries"] if isinstance(e, dict)]
    except Exception as exc:
        record_suppressed_error("creative_studio_telemetry._load_raw_ledger", exc)
    return path, []


def _write_raw_ledger(path: Path, entries: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bounded = entries[-MAX_LEDGER_ENTRIES:]
    payload = {
        "schema": "muse_studio_telemetry_v20",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "entries_count": len(bounded),
        "entries": bounded,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def record_telemetry_event(
    stage: str,
    *,
    duration_sec: float,
    status: str = "ok",
    encoder: str | None = None,
    media_duration_sec: float | None = None,
    input_bytes: int = 0,
    output_bytes: int = 0,
    profile_id: str | None = None,
    target: str | None = None,
    notes: str | None = None,
    ledger_path: str | Path | None = None,
) -> dict[str, Any]:
    """Append one stage execution event to the local telemetry ledger."""
    path, entries = _load_raw_ledger(ledger_path)
    dur = max(0.001, round(float(duration_sec), 3))
    med = round(float(media_duration_sec), 2) if media_duration_sec is not None and float(media_duration_sec) > 0 else None
    out_b = max(0, int(output_bytes or 0))
    in_b = max(0, int(input_bytes or 0))
    speed_x = round(med / dur, 2) if med is not None else None
    mb_s = round((out_b / (1024.0 * 1024.0)) / dur, 2) if out_b > 0 else None
    enc = str(encoder or "cpu_non_video").strip().lower()

    entry: dict[str, Any] = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "stage": str(stage or "unknown").strip(),
        "status": str(status or "ok").strip().lower(),
        "duration_sec": dur,
        "encoder": enc,
        "media_duration_sec": med,
        "realtime_speed_x": speed_x,
        "input_bytes": in_b,
        "output_bytes": out_b,
        "throughput_mb_s": mb_s,
        "profile_id": str(profile_id).strip() if profile_id else None,
        "target": str(target).strip() if target else None,
        "notes": str(notes).strip() if notes else None,
    }
    entries.append(entry)
    _write_raw_ledger(path, entries)
    return {
        "ledger_file": str(path.resolve()),
        "entries_count": min(len(entries), MAX_LEDGER_ENTRIES),
        "event": entry,
    }


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 3)


def summarize_studio_telemetry(ledger_path: str | Path | None = None) -> dict[str, Any]:
    """Compute per-stage throughput, encoder share, and hardware acceleration KPIs."""
    path, entries = _load_raw_ledger(ledger_path)
    total = len(entries)
    ok_count = sum(1 for e in entries if e.get("status") in {"ok", "resumed", "completed"})
    total_wall = round(sum(float(e.get("duration_sec") or 0.0) for e in entries), 2)
    total_media = round(sum(float(e.get("media_duration_sec") or 0.0) for e in entries), 2)
    total_out_mb = round(sum(int(e.get("output_bytes") or 0) for e in entries) / (1024.0 * 1024.0), 2)

    encoder_counts: dict[str, int] = {}
    stage_buckets: dict[str, list[dict[str, Any]]] = {}
    speeds: list[float] = []
    hw_video_encodes = 0
    total_video_encodes = 0

    for e in entries:
        enc = str(e.get("encoder") or "cpu_non_video").strip().lower()
        encoder_counts[enc] = encoder_counts.get(enc, 0) + 1
        if enc in {"h264_amf", "hevc_amf", "h264_nvenc", "h264_qsv"}:
            hw_video_encodes += 1
            total_video_encodes += 1
        elif enc in {"libx264", "libx265"}:
            total_video_encodes += 1
        st = str(e.get("stage") or "unknown")
        stage_buckets.setdefault(st, []).append(e)
        if e.get("realtime_speed_x") is not None:
            speeds.append(float(e["realtime_speed_x"]))

    stages_summary: list[dict[str, Any]] = []
    for st_name, rows in sorted(stage_buckets.items()):
        durs = [float(r.get("duration_sec") or 0.0) for r in rows]
        sp = [float(r["realtime_speed_x"]) for r in rows if r.get("realtime_speed_x") is not None]
        out_mb = round(sum(int(r.get("output_bytes") or 0) for r in rows) / (1024.0 * 1024.0), 2)
        stages_summary.append(
            {
                "stage": st_name,
                "runs": len(rows),
                "avg_duration_sec": round(sum(durs) / max(1, len(durs)), 3),
                "p95_duration_sec": _percentile(durs, 95.0),
                "avg_speed_x": round(sum(sp) / len(sp), 2) if sp else None,
                "total_output_mb": out_mb,
                "last_encoder": rows[-1].get("encoder"),
                "last_status": rows[-1].get("status"),
            }
        )

    hw_ratio = round((hw_video_encodes / total_video_encodes) * 100.0, 1) if total_video_encodes else 100.0
    avg_speed = round(sum(speeds) / len(speeds), 2) if speeds else 0.0
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ledger_file": str(path.resolve()),
        "total_runs": total,
        "success_rate_pct": round((ok_count / total) * 100.0, 1) if total else 100.0,
        "total_wall_sec": total_wall,
        "total_media_sec": total_media,
        "total_output_mb": total_out_mb,
        "hw_accel_ratio_pct": hw_ratio,
        "hw_video_encodes": hw_video_encodes,
        "total_video_encodes": total_video_encodes,
        "avg_speed_x": avg_speed,
        "encoder_counts": encoder_counts,
        "stages": stages_summary,
        "recent_events": entries[-20:][::-1],
    }


def _render_telemetry_html(summary: dict[str, Any]) -> str:
    max_dur = max([float(s["avg_duration_sec"]) for s in summary["stages"]] or [1.0])
    stage_rows = []
    for s in summary["stages"]:
        bar_w = min(100.0, round((float(s["avg_duration_sec"]) / max(0.01, max_dur)) * 100.0, 1))
        sp_str = f"{s['avg_speed_x']}x" if s["avg_speed_x"] is not None else "-"
        enc = str(s.get("last_encoder") or "-")
        pill_cls = "ok" if enc in {"h264_amf", "copy"} else "muted"
        stage_rows.append(
            "<tr>"
            f"<td><strong>{html.escape(str(s['stage']))}</strong></td>"
            f"<td>{s['runs']}</td>"
            f"<td>{s['avg_duration_sec']}s<div class='bar'><i style='width:{bar_w}%'></i></div></td>"
            f"<td>{s['p95_duration_sec']}s</td>"
            f"<td><b>{sp_str}</b></td>"
            f"<td>{s['total_output_mb']} MB</td>"
            f"<td><span class='pill {pill_cls}'>{html.escape(enc)}</span></td>"
            "</tr>"
        )

    event_rows = []
    for ev in summary["recent_events"]:
        sp = f"{ev['realtime_speed_x']}x" if ev.get("realtime_speed_x") is not None else "-"
        out_mb = round(int(ev.get("output_bytes") or 0) / (1024.0 * 1024.0), 2)
        event_rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(ev.get('recorded_at', ''))[:19].replace('T', ' '))}</code></td>"
            f"<td><strong>{html.escape(str(ev.get('stage')))}</strong></td>"
            f"<td><code>{html.escape(str(ev.get('profile_id') or '-'))}</code></td>"
            f"<td>{ev.get('duration_sec')}s</td>"
            f"<td>{sp}</td>"
            f"<td>{out_mb} MB</td>"
            f"<td><code>{html.escape(str(ev.get('encoder') or '-'))}</code></td>"
            f"<td><span class='pill ok'>{html.escape(str(ev.get('status') or 'ok'))}</span></td>"
            "</tr>"
        )

    enc_pills = " ".join(
        f"<span class='pill ok'>{html.escape(k)}: {v}</span>"
        for k, v in sorted(summary["encoder_counts"].items())
    ) or "<span class='pill muted'>暂无编码记录</span>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Studio 硬件吞吐与管线遥测看板</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1200px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:14px; margin-bottom:20px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:15px; }}
.kpi .val {{ font-size:26px; font-weight:800; color:var(--gold); margin-top:6px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:18px; }}
.card h2 {{ margin:0 0 12px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); }}
th {{ color:var(--muted); font-weight:600; }}
.bar {{ height:6px; background:#1c2436; border-radius:99px; overflow:hidden; margin-top:5px; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; margin-right:4px; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.muted {{ background:rgba(149,163,184,.16); color:var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse Studio 硬件吞吐与管线遥测看板</h1>
    <div class="sub">台账文件：{html.escape(summary['ledger_file'])} · 生成时间 (UTC)：{html.escape(summary['generated_at'])}</div>
  </div>
  <div>{enc_pills}</div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">累计管线阶段执行</div><div class="val">{summary['total_runs']}</div><div class="sub">成功率 {summary['success_rate_pct']}%</div></div>
  <div class="kpi"><div class="lbl">GPU 硬件加速占比</div><div class="val">{summary['hw_accel_ratio_pct']}%</div><div class="sub">硬编 {summary['hw_video_encodes']} / 视频编码 {summary['total_video_encodes']}</div></div>
  <div class="kpi"><div class="lbl">平均实时倍率</div><div class="val">{summary['avg_speed_x']}x</div><div class="sub">累计媒体时长 {summary['total_media_sec']}s</div></div>
  <div class="kpi"><div class="lbl">累计耗时 / 产出</div><div class="val">{summary['total_wall_sec']}s</div><div class="sub">总产出 {summary['total_output_mb']} MB</div></div>
</div>
<div class="card">
  <h2>分阶段性能与吞吐剖析</h2>
  <table>
    <thead><tr><th>阶段</th><th>次数</th><th>均值耗时</th><th>P95 耗时</th><th>实时倍率</th><th>累计产出</th><th>最近编码器</th></tr></thead>
    <tbody>{"".join(stage_rows) or "<tr><td colspan='7'>暂无阶段遥测数据</td></tr>"}</tbody>
  </table>
</div>
<div class="card">
  <h2>最近 20 条执行明细</h2>
  <table>
    <thead><tr><th>时间 (UTC)</th><th>阶段</th><th>频道配置</th><th>耗时</th><th>倍率</th><th>产出</th><th>编码器</th><th>状态</th></tr></thead>
    <tbody>{"".join(event_rows) or "<tr><td colspan='8'>暂无记录</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def export_studio_telemetry_report(
    output_dir: str | Path,
    *,
    ledger_path: str | Path | None = None,
) -> dict[str, Any]:
    """Export offline HTML, Markdown, JSON telemetry report and SHA256SUMS.txt."""
    summary = summarize_studio_telemetry(ledger_path)
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    html_path = out / "STUDIO_TELEMETRY.html"
    html_path.write_text(_render_telemetry_html(summary), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        "# Muse Studio 硬件吞吐与管线遥测报告",
        "",
        f"- **总执行阶段数**：{summary['total_runs']}（成功率 {summary['success_rate_pct']}%）",
        f"- **GPU 硬件加速占比**：{summary['hw_accel_ratio_pct']}%（硬编 {summary['hw_video_encodes']}/{summary['total_video_encodes']}）",
        f"- **平均实时处理倍率**：{summary['avg_speed_x']}x｜**累计耗时**：{summary['total_wall_sec']}s｜**累计产出**：{summary['total_output_mb']} MB",
        "",
        "| 阶段 | 次数 | 均值耗时 (s) | P95 (s) | 实时倍率 | 累计产出 (MB) | 最近编码器 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for s in summary["stages"]:
        sp = f"{s['avg_speed_x']}x" if s["avg_speed_x"] is not None else "-"
        md_lines.append(
            f"| `{s['stage']}` | {s['runs']} | {s['avg_duration_sec']} | {s['p95_duration_sec']} | {sp} | {s['total_output_mb']} | `{s['last_encoder']}` |"
        )
    md_lines.append("")
    md_path = out / "STUDIO_TELEMETRY.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    json_path = out / "studio_telemetry.json"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    summary["output_dir"] = str(out)
    summary["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": json_path.name,
        "sha256sums": sums_path.name,
    }
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse telemetry",
        description="Studio Telemetry & Hardware Throughput Ledger (report / record / export).",
    )
    sub = parser.add_subparsers(dest="action")

    p_rep = sub.add_parser("report", help="Summarize telemetry and optionally export offline HTML/MD/JSON")
    p_rep.add_argument("--ledger", default=None, help="Custom telemetry ledger JSON path")
    p_rep.add_argument("--output-dir", default=None, help="Optional export directory for STUDIO_TELEMETRY.html")

    p_rec = sub.add_parser("record", help="Manually append a stage telemetry event")
    p_rec.add_argument("stage", help="Stage identifier (e.g. brand_video, bumper_package)")
    p_rec.add_argument("--duration", type=float, required=True, help="Elapsed wall-clock seconds")
    p_rec.add_argument("--encoder", default="cpu_non_video", help="Encoder name (h264_amf, libx264, copy, cpu_non_video)")
    p_rec.add_argument("--media-duration", type=float, default=None, help="Processed media duration in seconds")
    p_rec.add_argument("--output-bytes", type=int, default=0, help="Output artifact size in bytes")
    p_rec.add_argument("--profile", default=None, help="Optional channel profile_id")
    p_rec.add_argument("--target", default=None, help="Optional target label")
    p_rec.add_argument("--ledger", default=None, help="Custom telemetry ledger JSON path")

    args = parser.parse_args(list(argv) if argv is not None else None)
    action = args.action or "report"

    if action == "record":
        res = record_telemetry_event(
            args.stage,
            duration_sec=args.duration,
            encoder=args.encoder,
            media_duration_sec=args.media_duration,
            output_bytes=args.output_bytes,
            profile_id=args.profile,
            target=args.target,
            ledger_path=args.ledger,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    ledger = getattr(args, "ledger", None)
    out_dir = getattr(args, "output_dir", None)
    res = export_studio_telemetry_report(out_dir, ledger_path=ledger) if out_dir else summarize_studio_telemetry(ledger)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
