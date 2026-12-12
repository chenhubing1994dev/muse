"""Muse Phase 37 Studio — Printable Offline Zero-CDN Wave Release Sheet HTML & Full-Workspace Sovereign Health + SHA-256 Asset Integrity Verifier.

Adds three sovereign offline capabilities on top of Phases 13–36:
  1. Zero-CDN Printable Offline Wave Release Sheet HTML (`render_wave_release_sheet_html`,
     `list_wave_release_sheets`, `read_wave_release_sheet_html`):
     compiles any Phase 36 Four-Platform Sovereign Publish Wave (or automatically generates one
     when none exists) into a print-ready (`@media print`) Zero-CDN self-contained HTML release
     handbook (`WAVE_RELEASE_SHEET.html`) embedding the inline Wave Timeline SVG, four-platform
     human sign-off checklist (Xiaohongshu / Douyin / Bilibili / YouTube Shorts), vitality spirit
     material swatches (`M01`–`M16` + custom `M17+`), and Realm Progress Seal. Optionally seals
     a secret-free SHA-256 Sovereign Archive ZIP (`sheetzip_...zip`, 100% compatible with Phase 25
     Manifest Inspector & Bearer download; strictly `manual_by_human_only`, `auto_post_enabled=False`,
     `zero_cdn=True`, `secret_free=True`, `+80` spirit_power, `+30 XP` on `T72`, Agent Track only).
  2. Full-Workspace Sovereign Health & SHA-256 Asset Integrity Verifier (`run_sovereign_health_audit`,
     `list_sovereign_health_audits`, `get_latest_sovereign_health`, `render_sovereign_health_svg`):
     performs a read-only deep integrity sweep across the 72-Transformations studio workspace—
     verifying SHA-256 digests and secret-free hygiene across Sovereign ZIP vaults (`release_zips/*.zip`),
     checking Zero-CDN compliance of offline HTML deliverables (Grimoire / Almanac / Wave Sheet),
     verifying JSONL ledger parse integrity, and rendering an offline Zero-CDN Health Ring SVG
     (`sovereign_health_ring.svg`) + `HEALTH_REPORT.md` (`+70` spirit_power, `+25 XP` on `T66`,
     Agent Track only).
  3. Offline Zero-CDN Grimoire HTML Section 22 (`render_phase37_grimoire_section22_html`).
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import re
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_FORBIDDEN_SECRET_TOKENS: tuple[str, ...] = (
    "sk-",
    "ghp_",
    "xoxb-",
    "-----begin ",
    "openai_api_key",
    "anthropic_api_key",
    "bearer ",
    "aws_secret_access_key",
)
_TEXT_SCAN_EXTS: set[str] = {".json", ".md", ".html", ".svg", ".txt", ".jsonl", ".csv"}
_URL_RE = re.compile(r"https?://[^\s\"'<>()]+", re.IGNORECASE)
_SVG_NS_PREFIXES: tuple[str, ...] = (
    "http://www.w3.org/2000/svg",
    "https://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xlink",
    "https://www.w3.org/1999/xlink",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _wave_sheets_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "wave_release_sheets.jsonl"


def _health_audits_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "sovereign_health_audits.jsonl"


def _find_secret_tokens(text: str) -> list[str]:
    low = (text or "").lower()
    hits: list[str] = []
    for tok in _FORBIDDEN_SECRET_TOKENS:
        if tok in low:
            hits.append(tok.strip())
    return hits


def _find_non_svg_urls(html_text: str) -> list[str]:
    bad: list[str] = []
    for m in _URL_RE.findall(html_text or ""):
        low = m.lower()
        if any(low.startswith(pref) for pref in _SVG_NS_PREFIXES):
            continue
        bad.append(m[:120])
    return bad


def list_wave_release_sheets(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent printable Zero-CDN wave release sheets (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_wave_sheets_log_path(ws), limit=max(1, min(40, int(limit or 12))))


def read_wave_release_sheet_html(workspace_root: str | Path, *, sheet_id: str = "") -> dict[str, Any]:
    """Read a stored printable Zero-CDN wave release sheet HTML for in-app preview/print (read-only)."""
    ws = Path(workspace_root).resolve()
    sheets = list_wave_release_sheets(ws, limit=30)
    target: dict[str, Any] | None = None
    sid = str(sheet_id or "").strip()
    if sid:
        for row in sheets:
            if str(row.get("sheet_id") or "") == sid:
                target = row
                break
    elif sheets:
        target = sheets[0]

    if target is None:
        return {
            "ok": False,
            "error": "尚未生成可打印四平台宣发手账，请先一键生成手账 HTML。",
            "sheet": None,
            "html": "",
            "zero_cdn": True,
            "printable": True,
        }

    rel = str(target.get("html_rel_path") or "")
    fpath = (ws / rel).resolve() if rel else Path("")
    if not rel or not fpath.is_file():
        return {
            "ok": False,
            "error": f"宣发手账 HTML 文件不存在：{rel or target.get('sheet_id')}",
            "sheet": target,
            "html": "",
            "zero_cdn": True,
            "printable": True,
        }
    html_text = fpath.read_text(encoding="utf-8")
    return {
        "ok": True,
        "sheet": target,
        "html": html_text,
        "zero_cdn": len(_find_non_svg_urls(html_text)) == 0,
        "printable": True,
    }


def render_wave_release_sheet_html(
    workspace_root: str | Path,
    *,
    wave_id: str = "",
    title: str = "",
    pack_zip: bool = True,
) -> dict[str, Any]:
    """Compile a Phase 36 publish wave into a Zero-CDN printable HTML release sheet + optional SHA-256 ZIP."""
    from muse.soul_72_phase36_studio import (
        list_publish_waves,
        render_publish_wave_svg,
        schedule_publish_wave,
    )
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )

    t0 = time.perf_counter()
    ws = Path(workspace_root).resolve()
    waves = list_publish_waves(ws, limit=30)
    wid = str(wave_id or "").strip()
    target_wave: dict[str, Any] | None = None
    if wid:
        for w in waves:
            if str(w.get("wave_id") or "") == wid:
                target_wave = w
                break
    elif waves:
        target_wave = waves[0]

    if target_wave is None:
        created = schedule_publish_wave(
            ws,
            title=str(title or "").strip(),
            cadence_days=2,
            pack_zip=False,
        )
        target_wave = created["wave"]

    realm_state = compute_cultivation_realm_state(ws)
    cur_realm = realm_state.get("current_realm") or {}
    active_tide = realm_state.get("active_tide") or {}
    realm_name = str(cur_realm.get("name") or "凡尘启灵")
    spirit_power = int(realm_state.get("spirit_power") or 0)
    tide_name = str(active_tide.get("name") or "春木生机灵潮")
    tide_element = str(active_tide.get("element") or "木")

    materials = [m for m in (realm_state.get("materials") or []) if isinstance(m, dict)]
    custom_mats = [m for m in materials if m.get("custom")]
    featured_mats = (custom_mats[:3] + [m for m in materials if not m.get("custom")][:6])[:6]

    sheet_id = f"wsheet_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    sheet_title = (
        str(title or "").strip()[:90]
        or f"四平台主权宣发手账 · {str(target_wave.get('title') or target_wave.get('wave_id') or '')}"
    )
    timeline_svg = render_publish_wave_svg(target_wave)
    slots = [s for s in (target_wave.get("slots") or []) if isinstance(s, dict)]
    signed_cnt = sum(1 for s in slots if s.get("status") in {"human_signed_ready", "manual_published_logged"})
    pending_cnt = max(0, len(slots) - signed_cnt)

    slot_rows_html: list[str] = []
    for sl in slots:
        st = str(sl.get("status") or "pending_human_approval")
        st_label = {
            "human_signed_ready": "已人工核准（待手动发布）",
            "manual_published_logged": "已人工登记发布",
            "deferred": "暂缓排期",
        }.get(st, "待人工签核")
        st_cls = "badge-ok" if st in {"human_signed_ready", "manual_published_logged"} else "badge-wait"
        chk = "&#9745;" if st in {"human_signed_ready", "manual_published_logged"} else "&#9744;"
        slot_rows_html.append(
            "<tr>"
            f"<td class='chk'>{chk}</td>"
            f"<td><code>{_html.escape(str(sl.get('slot_id') or ''))}</code></td>"
            f"<td><strong>{_html.escape(str(sl.get('platform_label') or sl.get('platform') or ''))}</strong></td>"
            f"<td>{_html.escape(str(sl.get('target_date') or ''))} {_html.escape(str(sl.get('recommended_window') or ''))}</td>"
            f"<td><code>{_html.escape(str(sl.get('pack_id') or ''))}</code></td>"
            f"<td>{_html.escape(str(sl.get('topic') or ''))}<br/><small>{_html.escape(str(sl.get('vitality_motif') or ''))}</small></td>"
            f"<td><span class='{st_cls}'>{_html.escape(st_label)}</span></td>"
            "</tr>"
        )

    mat_cards_html: list[str] = []
    for mat in featured_mats:
        code = _html.escape(str(mat.get("code") or ""))
        name = _html.escape(str(mat.get("name") or ""))
        elem = _html.escape(str(mat.get("element") or ""))
        freq = _html.escape(str(mat.get("sound_freq_hz") or mat.get("base_freq_hz") or 432))
        palette = str(mat.get("palette") or mat.get("aura_color") or "#38e8d4")
        hex_match = re.search(r"#[0-9a-fA-F]{6}", palette)
        swatch = hex_match.group(0) if hex_match else "#38e8d4"
        tag = "自炼灵材" if mat.get("custom") else "珍稀典藏"
        mat_cards_html.append(
            "<div class='mat-card'>"
            f"<span class='swatch' style='background:{swatch};'></span>"
            f"<div><b>{code} · {name}</b><small>{tag} · {elem}脉 · {freq}Hz</small></div>"
            "</div>"
        )

    esc_title = _html.escape(sheet_title)
    esc_wave_id = _html.escape(str(target_wave.get("wave_id") or ""))
    esc_created = _html.escape(_now_iso())
    html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc_title}</title>
<style>
  :root {{ --bg:#0b0f17; --card:#131926; --line:rgba(245,197,66,.26); --gold:#f5c542; --cyan:#38e8d4; --text:#f4f0e8; --dim:#9ca3af; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:24px; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--text); line-height:1.55; }}
  main {{ max-width:1040px; margin:0 auto; }}
  .head {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:12px; align-items:flex-end; border-bottom:2px solid var(--line); padding-bottom:14px; margin-bottom:18px; }}
  h1 {{ margin:0; font-size:22px; color:var(--gold); }}
  h2 {{ margin:20px 0 10px; font-size:15px; color:var(--cyan); border-left:3px solid var(--gold); padding-left:8px; }}
  .pills {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }}
  .pill {{ font-size:11.5px; padding:3px 9px; border-radius:999px; border:1px solid var(--line); background:rgba(245,197,66,.09); color:var(--gold); }}
  .pill-safe {{ border-color:rgba(56,232,212,.45); background:rgba(56,232,212,.1); color:var(--cyan); }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; margin-bottom:14px; }}
  .svg-wrap svg {{ width:100%; height:auto; display:block; border-radius:8px; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ text-align:left; padding:8px 9px; border-bottom:1px solid rgba(255,255,255,.09); vertical-align:top; }}
  th {{ color:var(--gold); font-weight:600; background:rgba(245,197,66,.06); }}
  td.chk {{ font-size:16px; text-align:center; width:36px; }}
  code {{ font-family:ui-monospace,Consolas,monospace; font-size:11.5px; color:var(--cyan); }}
  .badge-ok {{ display:inline-block; padding:2px 8px; border-radius:999px; background:rgba(56,232,212,.16); color:#38e8d4; border:1px solid rgba(56,232,212,.4); font-size:11px; }}
  .badge-wait {{ display:inline-block; padding:2px 8px; border-radius:999px; background:rgba(245,197,66,.14); color:#f5c542; border:1px solid rgba(245,197,66,.35); font-size:11px; }}
  .mat-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:8px; }}
  .mat-card {{ display:flex; align-items:center; gap:9px; padding:8px 10px; border-radius:9px; border:1px solid rgba(255,255,255,.1); background:rgba(255,255,255,.02); }}
  .mat-card b {{ display:block; font-size:12.5px; color:var(--text); }}
  .mat-card small {{ font-size:11px; color:var(--dim); }}
  .swatch {{ width:18px; height:18px; border-radius:50%; flex:0 0 18px; border:1px solid rgba(255,255,255,.35); }}
  .sign-box {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:10px; font-size:12px; color:var(--dim); }}
  .sign-line {{ border-bottom:1px dashed var(--line); padding:10px 4px 4px; color:var(--text); }}
  .print-btn {{ padding:7px 14px; border-radius:8px; border:1px solid var(--gold); background:rgba(245,197,66,.16); color:var(--gold); cursor:pointer; font-weight:600; }}
  footer {{ margin-top:18px; padding-top:10px; border-top:1px solid var(--line); display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; font-size:11px; color:var(--dim); }}
  @media print {{
    body {{ background:#ffffff; color:#111827; padding:0; }}
    .card {{ background:#ffffff; border:1px solid #d1d5db; break-inside:avoid; }}
    h1 {{ color:#92400e; }}
    h2 {{ color:#0f766e; border-left-color:#d97706; }}
    th {{ background:#fef3c7; color:#78350f; }}
    td, th {{ border-bottom:1px solid #e5e7eb; }}
    code {{ color:#0f766e; }}
    .pill {{ border-color:#d1d5db; color:#1f2937; background:#f9fafb; }}
    .print-btn {{ display:none; }}
  }}
</style>
</head>
<body>
<main>
  <div class="head">
    <div>
      <h1>{esc_title}</h1>
      <div class="pills">
        <span class="pill">手账编号 {sheet_id}</span>
        <span class="pill">源波次 {esc_wave_id}</span>
        <span class="pill">灵境里程碑 {_html.escape(realm_name)} · 灵力 {spirit_power}</span>
        <span class="pill">当令灵潮 {_html.escape(tide_name)}（{_html.escape(tide_element)}脉）</span>
        <span class="pill pill-safe">仅人工签发 manual_by_human_only · auto_post=False · zero_cdn=True</span>
      </div>
    </div>
    <button type="button" class="print-btn" onclick="window.print()">打印 / 存为 PDF</button>
  </div>

  <h2>一、四平台错峰多波次时间轴星历（零外链矢量 SVG）</h2>
  <div class="card svg-wrap">{timeline_svg}</div>

  <h2>二、四平台人工签发核验清单（已核准 {signed_cnt} / 总计 {len(slots)} 档 · 待签 {pending_cnt} 档）</h2>
  <div class="card">
    <table>
      <thead>
        <tr><th>签</th><th>档位</th><th>目标平台</th><th>计划档期</th><th>宣发包 ID</th><th>主题与生机意象</th><th>人工门禁状态</th></tr>
      </thead>
      <tbody>
        {"".join(slot_rows_html)}
      </tbody>
    </table>
  </div>

  <h2>三、本期配套珍稀生机灵材色板与声景基频（共 {len(materials)} 味 · 自炼 {len(custom_mats)} 味）</h2>
  <div class="card">
    <div class="mat-grid">{"".join(mat_cards_html)}</div>
  </div>

  <h2>四、创作者人工最终签发留痕栏</h2>
  <div class="card sign-box">
    <div>人工审核签字：<div class="sign-line"></div></div>
    <div>实际手动发布日期：<div class="sign-line"></div></div>
    <div>复盘备注 / 下一波灵感：<div class="sign-line"></div></div>
  </div>

  <footer>
    <span>Muse Sovereign Printable Wave Release Sheet · {sheet_id}</span>
    <span>生成时间 {esc_created} · zero_cdn=True · secret_free=True · offline_export_only=True</span>
  </footer>
</main>
</body>
</html>
"""

    non_svg_urls = _find_non_svg_urls(html_doc)
    secret_hits = _find_secret_tokens(html_doc)
    if non_svg_urls:
        raise ValueError(f"printable wave sheet violated zero_cdn rule: {non_svg_urls[:2]}")
    if secret_hits:
        raise ValueError(f"printable wave sheet violated secret_free rule: {secret_hits[:2]}")

    sheet_dir = (_skills_root(ws) / "wave_sheets" / sheet_id).resolve()
    sheet_dir.mkdir(parents=True, exist_ok=True)
    html_bytes = html_doc.encode("utf-8")
    html_path = (sheet_dir / "WAVE_RELEASE_SHEET.html").resolve()
    html_path.write_bytes(html_bytes)
    latest_path = (_skills_root(ws) / "wave_sheets" / "latest.html").resolve()
    latest_path.write_bytes(html_bytes)
    html_sha = _sha256_bytes(html_bytes)

    zip_id = ""
    zip_rel_path = ""
    zip_sha = ""
    zip_size = 0
    zip_files_count = 0
    if pack_zip:
        zip_id = f"sheetzip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        zdir = (_skills_root(ws) / "release_zips").resolve()
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = (zdir / f"{zip_id}.zip").resolve()

        svg_bytes = timeline_svg.encode("utf-8")
        meta_bytes = json.dumps(
            {
                "schema_version": "muse_wave_release_sheet_v1",
                "sheet_id": sheet_id,
                "wave_id": str(target_wave.get("wave_id") or ""),
                "title": sheet_title,
                "created_at": _now_iso(),
                "slots_count": len(slots),
                "signed_ready_count": signed_cnt,
                "publish_mode": "manual_by_human_only",
                "auto_post_enabled": False,
                "zero_cdn": True,
                "secret_free": True,
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        payload_files: list[tuple[str, bytes]] = [
            ("WAVE_RELEASE_SHEET.html", html_bytes),
            ("wave_sheet_meta.json", meta_bytes),
            ("publish_wave_timeline.svg", svg_bytes),
        ]
        entries = [
            {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
            for arc, blob in payload_files
        ]
        rel_manifest = {
            "schema_version": "muse_wave_sheet_zip_manifest_v1",
            "zip_id": zip_id,
            "source_kind": "printable_wave_release_sheet",
            "source_id": sheet_id,
            "created_at": _now_iso(),
            "secret_free": True,
            "zero_cdn": True,
            "offline_export_only": True,
            "publish_mode": "manual_by_human_only",
            "files_count": len(entries) + 1,
            "entries": entries,
        }
        rman_bytes = json.dumps(rel_manifest, ensure_ascii=False, indent=2).encode("utf-8")
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for arc, blob in payload_files:
                zf.writestr(arc, blob)
            zf.writestr("RELEASE_MANIFEST.json", rman_bytes)
        zblob = zpath.read_bytes()
        zip_rel_path = zpath.relative_to(ws).as_posix()
        zip_sha = _sha256_bytes(zblob)
        zip_size = len(zblob)
        zip_files_count = len(payload_files) + 1

    receipt: dict[str, Any] = {
        "schema_version": "muse_72_wave_release_sheet_v1",
        "sheet_id": sheet_id,
        "wave_id": str(target_wave.get("wave_id") or ""),
        "title": sheet_title,
        "created_at": _now_iso(),
        "slots_count": len(slots),
        "signed_ready_count": signed_cnt,
        "pending_count": pending_cnt,
        "html_rel_path": html_path.relative_to(ws).as_posix(),
        "html_bytes": len(html_bytes),
        "html_sha256": html_sha,
        "zip_id": zip_id,
        "zip_rel_path": zip_rel_path,
        "zip_sha256": zip_sha,
        "zip_size_bytes": zip_size,
        "zip_files_count": zip_files_count,
        "zero_cdn": True,
        "printable": True,
        "publish_mode": "manual_by_human_only",
        "auto_post_enabled": False,
        "secret_free": True,
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_wave_sheets_log_path(ws), receipt)
    _bump_mastery(ws, "T72", xp_gain=30)
    _record_agent_episode(
        ws,
        f"Phase 37 生成零外链可打印四平台宣发手账：{sheet_title}（{len(slots)} 档 · {len(html_bytes)} B · {sheet_id}）",
        source="soul_72_phase37_studio:render_wave_release_sheet_html",
    )

    return {
        "ok": True,
        "sheet": receipt,
        "html_preview_length": len(html_doc),
        "cultivation_realm": compute_cultivation_realm_state(ws),
    }


def list_sovereign_health_audits(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent sovereign workspace health & SHA-256 audit receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_health_audits_log_path(ws), limit=max(1, min(40, int(limit or 12))))


def render_sovereign_health_svg(audit: dict[str, Any] | None) -> str:
    """Render an offline Zero-CDN Sovereign Health Ring & 4-Pillar SVG Gauge."""
    score = int((audit or {}).get("health_score") or 0)
    grade = str((audit or {}).get("grade") or "待巡检")
    pillars = (audit or {}).get("pillars") or {}
    p_zip = int(pillars.get("zip_sha256") or 0)
    p_cdn = int(pillars.get("zero_cdn") or 0)
    p_sec = int(pillars.get("secret_free") or 0)
    p_led = int(pillars.get("ledger_integrity") or 0)
    zips_ok = int((audit or {}).get("zips_verified_count") or 0)
    zips_tot = int((audit or {}).get("zips_scanned_count") or 0)
    html_ok = int((audit or {}).get("html_zero_cdn_ok_count") or 0)
    html_tot = int((audit or {}).get("html_scanned_count") or 0)
    issues_cnt = len((audit or {}).get("issues") or [])

    radius = 52
    circ = 2 * 3.14159265 * radius
    dash = max(0.0, min(circ, circ * (score / 100.0)))
    ring_color = "#38e8d4" if score >= 90 else ("#f5c542" if score >= 70 else "#ff5d73")

    bars = [
        ("ZIP SHA-256 验真", p_zip, 25, "#38e8d4"),
        ("零外链离线 HTML", p_cdn, 25, "#60a5fa"),
        ("零密文隐私卫士", p_sec, 25, "#f5c542"),
        ("JSONL 账本完好率", p_led, 25, "#c084fc"),
    ]
    bar_svg: list[str] = []
    for idx, (label, val, max_v, col) in enumerate(bars):
        y = 46 + idx * 32
        pct = max(0.0, min(1.0, val / max(1, max_v)))
        fill_w = round(235 * pct, 1)
        bar_svg.append(
            f'<text x="215" y="{y}" fill="#e5e7eb" font-size="11.5" font-weight="600">{_html.escape(label)}</text>'
            f'<text x="585" y="{y}" text-anchor="end" fill="{col}" font-size="11.5" font-weight="700">{val}/{max_v}</text>'
            f'<rect x="330" y="{y - 10}" width="235" height="10" rx="5" fill="#1e2536" />'
            f'<rect x="330" y="{y - 10}" width="{fill_w}" height="10" rx="5" fill="{col}" />'
        )

    subtitle = f"ZIP {zips_ok}/{zips_tot} 验真 · HTML {html_ok}/{html_tot} 零外链 · 告警 {issues_cnt} 项"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 192" role="img" aria-label="主权工作区健康度与SHA-256完整性巡检仪">'
        '<rect x="0" y="0" width="620" height="192" rx="14" fill="#0d121d" stroke="rgba(245,197,66,0.34)" stroke-width="1.2" />'
        '<text x="20" y="24" fill="#f5c542" font-size="13" font-weight="700">全工作区主权健康度 &amp; SHA-256 资产完整性巡检仪（Zero-CDN）</text>'
        f'<text x="600" y="24" text-anchor="end" fill="#9ca3af" font-size="10.5">{_html.escape(subtitle)}</text>'
        f'<circle cx="105" cy="108" r="{radius}" fill="none" stroke="#1e2536" stroke-width="11" />'
        f'<circle cx="105" cy="108" r="{radius}" fill="none" stroke="{ring_color}" stroke-width="11" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 105 108)" />'
        f'<text x="105" y="106" text-anchor="middle" fill="{ring_color}" font-size="28" font-weight="800">{score}</text>'
        f'<text x="105" y="126" text-anchor="middle" fill="#e5e7eb" font-size="11.5">{_html.escape(grade)}</text>'
        f'{"".join(bar_svg)}'
        '<text x="215" y="176" fill="#9ca3af" font-size="10.5">只读深度巡检 · 绝不触碰生产 data/*.sqlite3 / .env / PROTECTED_SURFACES · manual_by_human_only</text>'
        "</svg>"
    )


def _audit_single_zip(zpath: Path, ws: Path) -> dict[str, Any]:
    rel = zpath.relative_to(ws).as_posix()
    res: dict[str, Any] = {
        "zip_id": zpath.stem,
        "zip_rel_path": rel,
        "size_bytes": zpath.stat().st_size if zpath.is_file() else 0,
        "entries_count": 0,
        "manifest_present": False,
        "manifest_verified": False,
        "zip_slip_safe": True,
        "secret_free": True,
        "issues": [],
    }
    try:
        with zipfile.ZipFile(zpath, "r") as zf:
            names = zf.namelist()
            res["entries_count"] = len(names)
            for name in names:
                norm = name.replace("\\", "/")
                if norm.startswith("/") or ".." in Path(norm).parts:
                    res["zip_slip_safe"] = False
                    res["issues"].append(f"zip_slip_path:{name}")

            manifest_data: dict[str, Any] | None = None
            if "RELEASE_MANIFEST.json" in names:
                res["manifest_present"] = True
                try:
                    raw_m = zf.read("RELEASE_MANIFEST.json")
                    parsed_m = json.loads(raw_m.decode("utf-8"))
                    if isinstance(parsed_m, dict):
                        manifest_data = parsed_m
                except Exception as exc:
                    res["issues"].append(f"manifest_parse_error:{exc}")

            if manifest_data is not None:
                m_entries = manifest_data.get("entries") or manifest_data.get("files") or []
                all_match = True
                checked_any = False
                for ent in m_entries:
                    if not isinstance(ent, dict):
                        continue
                    arc = str(ent.get("arcname") or ent.get("path") or "")
                    exp_sha = str(ent.get("sha256") or "").lower().strip()
                    if not arc or not exp_sha:
                        continue
                    checked_any = True
                    if arc not in names:
                        all_match = False
                        res["issues"].append(f"missing_entry:{arc}")
                        continue
                    actual_sha = _sha256_bytes(zf.read(arc))
                    if actual_sha != exp_sha:
                        all_match = False
                        res["issues"].append(f"sha256_mismatch:{arc}")
                res["manifest_verified"] = bool(all_match and (checked_any or len(names) == 1))
            else:
                bad_crc = zf.testzip()
                if bad_crc is not None:
                    res["issues"].append(f"corrupt_crc:{bad_crc}")
                else:
                    res["manifest_verified"] = True

            for name in names:
                ext = Path(name).suffix.lower()
                if ext in _TEXT_SCAN_EXTS:
                    try:
                        raw_t = zf.read(name)
                        if len(raw_t) <= 2 * 1024 * 1024:
                            hits = _find_secret_tokens(raw_t.decode("utf-8", errors="ignore"))
                            if hits:
                                res["secret_free"] = False
                                res["issues"].append(f"secret_token:{name}:{hits[0]}")
                    except Exception as exc:
                        res["issues"].append(f"text_scan_error:{name}:{exc}")
    except Exception as exc:
        res["issues"].append(f"zip_open_error:{exc}")
    return res


def run_sovereign_health_audit(
    workspace_root: str | Path,
    *,
    max_zips: int = 32,
    write_md: bool = True,
) -> dict[str, Any]:
    """Deeply verify SHA-256 Sovereign ZIP vaults, Zero-CDN HTML deliverables, secret hygiene, and JSONL ledgers."""
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )

    t0 = time.perf_counter()
    ws = Path(workspace_root).resolve()
    sroot = _skills_root(ws)
    cap_zips = max(1, min(100, int(max_zips or 32)))

    zdir = (sroot / "release_zips").resolve()
    zip_files: list[Path] = []
    if zdir.is_dir():
        zip_files = sorted(
            [p for p in zdir.glob("*.zip") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:cap_zips]
    zip_audits = [_audit_single_zip(zp, ws) for zp in zip_files]
    zips_verified = sum(1 for z in zip_audits if z["manifest_verified"] and z["zip_slip_safe"])
    zips_secret_clean = sum(1 for z in zip_audits if z["secret_free"])

    html_candidates: list[tuple[str, Path]] = [
        ("grimoire_latest", sroot / "grimoire" / "latest.html"),
        ("wave_sheet_latest", sroot / "wave_sheets" / "latest.html"),
    ]
    almanac_dir = sroot / "almanac_html"
    if almanac_dir.is_dir():
        almanac_htmls = sorted(
            [p for p in almanac_dir.rglob("*.html") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if almanac_htmls:
            html_candidates.append(("almanac_latest", almanac_htmls[0]))

    html_audits: list[dict[str, Any]] = []
    for label, hpath in html_candidates:
        if not hpath.is_file():
            continue
        txt = hpath.read_text(encoding="utf-8", errors="ignore")
        bad_urls = _find_non_svg_urls(txt)
        sec_hits = _find_secret_tokens(txt)
        html_audits.append(
            {
                "label": label,
                "rel_path": hpath.relative_to(ws).as_posix(),
                "bytes": len(txt.encode("utf-8")),
                "zero_cdn": len(bad_urls) == 0,
                "non_svg_urls_count": len(bad_urls),
                "secret_free": len(sec_hits) == 0,
                "secret_hits": sec_hits,
            }
        )
    html_zero_cdn_ok = sum(1 for h in html_audits if h["zero_cdn"])
    html_secret_clean = sum(1 for h in html_audits if h["secret_free"])

    jsonl_files = sorted([p for p in sroot.glob("*.jsonl") if p.is_file()]) if sroot.is_dir() else []
    ledger_total = len(jsonl_files)
    ledger_ok = 0
    ledger_bad_lines: list[str] = []
    for jf in jsonl_files:
        file_clean = True
        try:
            for ln_no, raw_ln in enumerate(jf.read_text(encoding="utf-8").splitlines(), start=1):
                s = raw_ln.strip()
                if not s:
                    continue
                try:
                    json.loads(s)
                except json.JSONDecodeError:
                    file_clean = False
                    ledger_bad_lines.append(f"{jf.name}:L{ln_no}")
        except OSError as exc:
            file_clean = False
            ledger_bad_lines.append(f"{jf.name}:{exc}")
        if file_clean:
            ledger_ok += 1

    issues: list[str] = []
    for za in zip_audits:
        for iss in za["issues"]:
            issues.append(f"ZIP[{za['zip_id']}]: {iss}")
    for ha in html_audits:
        if not ha["zero_cdn"]:
            issues.append(f"HTML[{ha['label']}]: 发现 {ha['non_svg_urls_count']} 处非 SVG 外链")
        if not ha["secret_free"]:
            issues.append(f"HTML[{ha['label']}]: 疑似敏感凭据字样")
    for bl in ledger_bad_lines:
        issues.append(f"LEDGER[{bl}]: JSON 解析异常")

    p_zip = 25 if not zip_audits else round(25 * (zips_verified / len(zip_audits)))
    p_cdn = 25 if not html_audits else round(25 * (html_zero_cdn_ok / len(html_audits)))
    sec_total = len(zip_audits) + len(html_audits)
    sec_ok = zips_secret_clean + html_secret_clean
    p_sec = 25 if sec_total == 0 else round(25 * (sec_ok / sec_total))
    p_led = 25 if ledger_total == 0 else round(25 * (ledger_ok / ledger_total))
    health_score = int(p_zip + p_cdn + p_sec + p_led)
    grade = (
        "鸿蒙满格 · Sovereign A+"
        if health_score >= 95
        else ("稳健清净 · Sovereign A" if health_score >= 85 else ("需复核修复 · Sovereign B" if health_score >= 70 else "完整性告警 · Sovereign C"))
    )

    realm_now = compute_cultivation_realm_state(ws)
    audit_id = f"health_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    provisional: dict[str, Any] = {
        "schema_version": "muse_72_sovereign_health_audit_v1",
        "audit_id": audit_id,
        "created_at": _now_iso(),
        "health_score": health_score,
        "grade": grade,
        "pillars": {
            "zip_sha256": p_zip,
            "zero_cdn": p_cdn,
            "secret_free": p_sec,
            "ledger_integrity": p_led,
        },
        "zips_scanned_count": len(zip_audits),
        "zips_verified_count": zips_verified,
        "zips_secret_clean_count": zips_secret_clean,
        "html_scanned_count": len(html_audits),
        "html_zero_cdn_ok_count": html_zero_cdn_ok,
        "ledgers_scanned_count": ledger_total,
        "ledgers_clean_count": ledger_ok,
        "zip_audits": zip_audits[:16],
        "html_audits": html_audits,
        "issues": issues[:24],
        "inventory": {
            "spirit_power": int(realm_now.get("spirit_power") or 0),
            "cultivation_realm_name": str((realm_now.get("current_realm") or {}).get("name") or "凡尘启灵"),
            "awakened_skills": int(realm_now.get("awakened_skills") or 0),
            "custom_materials_count": int(realm_now.get("custom_materials_count") or 0),
            "publish_waves_count": int(realm_now.get("publish_waves_count") or 0),
            "migration_bundles_count": int(realm_now.get("migration_bundles_count") or 0),
            "wave_sheets_count": len(list_wave_release_sheets(ws, limit=40)),
        },
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
        "secret_free": (sec_ok == sec_total),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }

    svg_text = render_sovereign_health_svg(provisional)
    audit_dir = (sroot / "health_audits" / audit_id).resolve()
    audit_dir.mkdir(parents=True, exist_ok=True)
    svg_path = (audit_dir / "sovereign_health_ring.svg").resolve()
    svg_path.write_text(svg_text, encoding="utf-8")
    provisional["health_svg_rel_path"] = svg_path.relative_to(ws).as_posix()

    if write_md:
        md_lines = [
            f"# Muse 全工作区主权健康度与 SHA-256 资产完整性巡检报告（{audit_id}）",
            "",
            f"- **综合健康分**: `{health_score}/100`（`{grade}`）",
            f"- **四大支柱**: ZIP SHA-256 `{p_zip}/25` · Zero-CDN HTML `{p_cdn}/25` · 零密文卫士 `{p_sec}/25` · JSONL 账本完好率 `{p_led}/25`",
            f"- **ZIP 宝库核验**: `{zips_verified}/{len(zip_audits)}` 通过逐文件 SHA-256 与路径安全验真（无密文 `{zips_secret_clean}/{len(zip_audits)}`）",
            f"- **离线 HTML 零外链**: `{html_zero_cdn_ok}/{len(html_audits)}` 零外链通过",
            f"- **JSONL 账本完好**: `{ledger_ok}/{ledger_total}` 解析零异常",
            "- **主权边界**: `protected_surfaces_locked=True` · `user_track_mutated=False` · 只读扫描不触碰生产数据库",
            "",
        ]
        if issues:
            md_lines.append("## 发现项与修复建议")
            md_lines.extend(f"- {iss}" for iss in issues[:24])
        else:
            md_lines.append("## 巡检结论\n- 全工作区 SHA-256 宝库、零外链离线手账/典籍、零密文边界与 JSONL 账本全部清净无异常。")
        md_bytes = ("\n".join(md_lines) + "\n").encode("utf-8")
        md_path = (audit_dir / "HEALTH_REPORT.md").resolve()
        md_path.write_bytes(md_bytes)
        provisional["report_md_rel_path"] = md_path.relative_to(ws).as_posix()
        provisional["report_md_sha256"] = _sha256_bytes(md_bytes)

    _append_jsonl(_health_audits_log_path(ws), provisional)
    _bump_mastery(ws, "T66", xp_gain=25)
    _record_agent_episode(
        ws,
        f"Phase 37 完成全工作区主权健康度与 SHA-256 资产完整性巡检：{health_score}/100（ZIP {zips_verified}/{len(zip_audits)} · HTML {html_zero_cdn_ok}/{len(html_audits)} · {audit_id}）",
        source="soul_72_phase37_studio:run_sovereign_health_audit",
    )

    return {
        "ok": True,
        "audit": provisional,
        "health_svg": svg_text,
        "cultivation_realm": compute_cultivation_realm_state(ws),
    }


def get_latest_sovereign_health(workspace_root: str | Path, *, limit: int = 8) -> dict[str, Any]:
    """Return latest sovereign health audit summary + SVG gauge (read-only)."""
    ws = Path(workspace_root).resolve()
    audits = list_sovereign_health_audits(ws, limit=limit)
    latest = audits[0] if audits else None
    return {
        "ok": True,
        "audits_count": len(audits),
        "latest_audit": latest,
        "audits": audits,
        "health_svg": render_sovereign_health_svg(latest),
    }


def render_phase37_grimoire_section22_html(workspace_root: str | Path) -> str:
    """Render Offline Zero-CDN Grimoire HTML Section 22 (strictly escaped, zero external URLs)."""
    ws = Path(workspace_root).resolve()
    sheets = list_wave_release_sheets(ws, limit=6)
    health_state = get_latest_sovereign_health(ws, limit=6)
    latest_health = health_state.get("latest_audit")

    sheet_rows: list[str] = []
    for sh in sheets:
        sheet_rows.append(
            "<div class='skill-card' style='padding:10px;'>"
            f"<div><b>{_html.escape(str(sh.get('title') or sh.get('sheet_id') or ''))}</b></div>"
            f"<div style='font-size:12px;color:#a8a296;margin-top:4px;'>"
            f"编号 {_html.escape(str(sh.get('sheet_id') or ''))} · "
            f"档位 {int(sh.get('signed_ready_count') or 0)}/{int(sh.get('slots_count') or 0)} 人工核准 · "
            f"体积 {int(sh.get('html_bytes') or 0)} B · ZIP {_html.escape(str(sh.get('zip_id') or '无'))} · 零外链可打印"
            "</div></div>"
        )
    sheets_block = (
        f"<div class='radar-grid'>{''.join(sheet_rows)}</div>"
        if sheet_rows
        else "<p style='color:#a8a296;font-size:13px;'>尚未生成可打印四平台宣发手账，可在前端或 CLI `muse soul-72 wave-sheet` 一键生成。</p>"
    )

    health_summary = (
        f"最新巡检综合分 <b>{int(latest_health.get('health_score') or 0)}/100</b>（{_html.escape(str(latest_health.get('grade') or ''))}）· "
        f"ZIP SHA-256 {int(latest_health.get('zips_verified_count') or 0)}/{int(latest_health.get('zips_scanned_count') or 0)} · "
        f"HTML 零外链 {int(latest_health.get('html_zero_cdn_ok_count') or 0)}/{int(latest_health.get('html_scanned_count') or 0)} · "
        f"账本完好 {int(latest_health.get('ledgers_clean_count') or 0)}/{int(latest_health.get('ledgers_scanned_count') or 0)}"
        if isinstance(latest_health, dict)
        else "尚未执行全工作区主权健康巡检，可在前端或 CLI `muse soul-72 health-audit` 一键启动。"
    )

    return (
        "<section style='margin-top:26px;'>"
        "<h2>二十二、零外链可打印宣发手账 HTML &amp; 全工作区主权健康度与 SHA-256 资产完整性巡检仪（Phase 37）</h2>"
        f"<p style='font-size:13px;color:#f3efe6;margin:6px 0 12px;'>{health_summary}</p>"
        f"<div style='margin-bottom:14px;'>{health_state['health_svg']}</div>"
        f"{sheets_block}"
        "</section>"
    )
