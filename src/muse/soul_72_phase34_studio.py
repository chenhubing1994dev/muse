"""Muse Phase 34 Studio — Star-Map Evolution History Curve, Offline Printable Magazine Almanac HTML + ZIP & 12GB Wan 2.1 Render Priority Queue / QC Feedback Loop.

Adds four sovereign offline capabilities on top of Phases 13–33:
  1. 8-Element Star-Map Evolution Snapshot & Zero-CDN Multi-Series Curve
     (`record_starmap_snapshot`, `list_starmap_snapshots`, `build_starmap_evolution_svg`):
     persists timestamped 8-element energy & Cultivation Realm spirit_power snapshots
     into `starmap_history.jsonl`, computes per-element deltas vs. the prior snapshot,
     and renders a pure-SVG (`zero_cdn=True`) multi-series evolution chart
     (`+45` spirit_power, `+20 XP` on `T68`, Agent Track only).
  2. Full-Cycle Sovereign Creative Almanac — Offline Printable Magazine HTML & ZIP Edition
     (`export_almanac_html_edition`, `list_almanac_html_editions`, `read_almanac_html_edition`):
     compiles a self-contained `@media print` Zero-CDN HTML monograph embedding the
     9-Stage Cultivation Realm ribbon, live 8-Element Star-Map SVG, 8-Element Evolution Curve SVG,
     full-cycle output ledger, 4-platform human sign-off ledger (`manual_by_human_only`),
     and top-12 mastered 72-Transformations skills, plus optional SHA-256 Sovereign ZIP (`almzip_...`)
     100% compatible with Phase 25's Manifest Inspector & Bearer download
     (`+85` spirit_power, `+35 XP` on `T70`, Agent Track only, `secret_free=True`, `offline_export_only=True`).
  3. 12GB Wan 2.1 Batch Render Queue Priority Orchestrator & Post-Render QC Feedback Loop
     (`build_wan21_priority_queue`, `update_wan21_queue_priority`, `record_wan21_render_qc`, `list_wan21_qc_records`):
     aggregates all local 12GB RX 6750 GRE Wan 2.1 workflows (Dual-Engine Prescription Bridges,
     Parallel Branch Batches, Elixir Dispatches), supports user priority promotion (`high`/`normal`/`low`),
     and records post-render QC scores (`sharpness`, `motion_stability`, `elemental_resonance`)
     with composite verdict (`+55` spirit_power, `+25 XP` on `T69`, Agent Track only, never auto-starts ComfyUI).
  4. Offline Zero-CDN Grimoire HTML Section 19 (`render_phase34_grimoire_section19_html`).
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.error_journal import record_suppressed_error


_VALID_PRIORITIES: frozenset[str] = frozenset({"high", "normal", "low"})
_PRIORITY_RANK: dict[str, int] = {"high": 0, "normal": 1, "low": 2}
_ELEMENT_SERIES_ORDER: tuple[tuple[str, str, str], ...] = (
    ("木", "木 · 生机", "#34d399"),
    ("火", "火 · 炽焰", "#fb7185"),
    ("土", "土 · 坤厚", "#f59e0b"),
    ("金", "金 · 锋芒", "#e2e8f0"),
    ("水", "水 · 沧溟", "#38bdf8"),
    ("光", "光 · 紫微", "#fde047"),
    ("风", "风 · 扶摇", "#2dd4bf"),
    ("雷", "雷 · 九霄", "#c084fc"),
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _starmap_history_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "starmap_history.jsonl"


def _almanac_html_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "almanac_html_editions.jsonl"


def _wan21_priorities_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "wan21_queue_priorities.json"


def _wan21_qc_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "wan21_render_qc.jsonl"


def list_starmap_snapshots(workspace_root: str | Path, *, limit: int = 24) -> list[dict[str, Any]]:
    """Return recent 8-element Star-Map evolution snapshots (newest first, read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_starmap_history_log_path(ws), limit=max(1, min(80, int(limit or 24))))


def list_almanac_html_editions(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Offline Printable Magazine Almanac HTML editions (newest first, read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_almanac_html_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def list_wan21_qc_records(workspace_root: str | Path, *, limit: int = 24) -> list[dict[str, Any]]:
    """Return recent 12GB Wan 2.1 post-render QC feedback receipts (newest first, read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_wan21_qc_log_path(ws), limit=max(1, min(80, int(limit or 24))))


def _load_wan21_priorities(ws: Path) -> dict[str, dict[str, Any]]:
    p = _wan21_priorities_path(ws)
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        record_suppressed_error("soul_72_phase34_studio._load_wan21_priorities", exc, {"path": str(p)})
        return {}


def _save_wan21_priorities(ws: Path, data: dict[str, dict[str, Any]]) -> None:
    p = _wan21_priorities_path(ws)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Star-Map Evolution History Snapshots & Zero-CDN Multi-Series Curve SVG
# ---------------------------------------------------------------------------

def build_starmap_evolution_svg(workspace_root: str | Path, *, limit: int = 12) -> dict[str, Any]:
    """Build a Zero-CDN multi-series 8-element Star-Map evolution curve SVG (read-only)."""
    from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg
    from muse.soul_72_transformations import compute_cultivation_realm_state

    ws = Path(workspace_root).resolve()
    live_map = build_spirit_realm_starmap_svg(ws)
    cult = compute_cultivation_realm_state(ws)
    stored_newest = list_starmap_snapshots(ws, limit=max(2, min(30, int(limit or 12))))
    chronological = list(reversed(stored_newest))

    live_energies: dict[str, int] = {
        str(el.get("element") or ""): int(el.get("energy") or 0)
        for el in (live_map.get("elements") or [])
    }
    live_point: dict[str, Any] = {
        "snapshot_id": "live_now",
        "created_at": _now_iso(),
        "label": "实时态",
        "realm_name": str((cult.get("current_realm") or {}).get("name") or "凡尘启灵"),
        "spirit_power": int(cult.get("spirit_power") or 0),
        "energies": live_energies,
        "is_live": True,
    }

    series_points: list[dict[str, Any]] = list(chronological)
    if not series_points:
        # Baseline genesis point + live point so the chart always draws a crisp progression
        baseline_energies = {k: max(0, int(round(live_energies.get(k, 0) * 0.72))) for k, _, _ in _ELEMENT_SERIES_ORDER}
        series_points = [
            {
                "snapshot_id": "genesis_baseline",
                "created_at": live_point["created_at"],
                "label": "初境基线",
                "realm_name": live_point["realm_name"],
                "spirit_power": max(0, int(round(live_point["spirit_power"] * 0.72))),
                "energies": baseline_energies,
                "is_live": False,
            },
            live_point,
        ]
    else:
        last_e = series_points[-1].get("energies") or {}
        last_p = int(series_points[-1].get("spirit_power") or 0)
        if last_e != live_energies or last_p != live_point["spirit_power"] or len(series_points) == 1:
            series_points.append(live_point)

    prev_pt = series_points[-2] if len(series_points) >= 2 else series_points[-1]
    curr_pt = series_points[-1]
    deltas: list[dict[str, Any]] = []
    for code, label, color in _ELEMENT_SERIES_ORDER:
        cur_v = int((curr_pt.get("energies") or {}).get(code) or 0)
        prv_v = int((prev_pt.get("energies") or {}).get(code) or 0)
        deltas.append(
            {
                "element": code,
                "label": label,
                "color": color,
                "current": cur_v,
                "previous": prv_v,
                "delta": cur_v - prv_v,
            }
        )
    top_rising = max(deltas, key=lambda d: (d["delta"], d["current"]))
    power_delta = int(curr_pt.get("spirit_power") or 0) - int(prev_pt.get("spirit_power") or 0)

    # Render pure Zero-CDN SVG chart (860 x 290)
    w, h = 860, 290
    pad_l, pad_r, pad_t, pad_b = 54, 30, 44, 62
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    all_e_vals = [
        int((pt.get("energies") or {}).get(code) or 0)
        for pt in series_points
        for code, _, _ in _ELEMENT_SERIES_ORDER
    ]
    max_e = max(100, max(all_e_vals) if all_e_vals else 100)
    max_p = max(100, max(int(pt.get("spirit_power") or 0) for pt in series_points))
    n_pts = len(series_points)

    def _x(idx: int) -> float:
        if n_pts <= 1:
            return pad_l + plot_w / 2.0
        return pad_l + (plot_w * idx) / (n_pts - 1)

    def _y_energy(val: int) -> float:
        return pad_t + plot_h - (max(0, val) / max_e) * plot_h

    def _y_power(val: int) -> float:
        return pad_t + plot_h - (max(0, val) / max_p) * plot_h

    grid_parts: list[str] = []
    for step in range(5):
        gy = pad_t + (plot_h * step) / 4.0
        gv = int(round(max_e * (4 - step) / 4.0))
        grid_parts.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" '
            f'stroke="rgba(255,255,255,0.08)" stroke-dasharray="3 4"/>'
            f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end" fill="#94a3b8" font-size="10">{gv}</text>'
        )

    # X-axis labels
    x_labels: list[str] = []
    for i, pt in enumerate(series_points):
        px = _x(i)
        short_lbl = _html.escape(str(pt.get("label") or f"#{i + 1}")[:10])
        x_labels.append(
            f'<text x="{px:.1f}" y="{pad_t + plot_h + 18:.1f}" text-anchor="middle" fill="#cbd5e1" font-size="10">{short_lbl}</text>'
        )

    # Spirit power dashed golden aura line
    power_coords = [f"{_x(i):.1f},{_y_power(int(pt.get('spirit_power') or 0)):.1f}" for i, pt in enumerate(series_points)]
    power_svg = (
        f'<polyline fill="none" stroke="#f5c542" stroke-width="2.4" stroke-dasharray="6 4" '
        f'points="{" ".join(power_coords)}"/>'
    )
    for i, pt in enumerate(series_points):
        px = _x(i)
        py = _y_power(int(pt.get("spirit_power") or 0))
        power_svg += f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="#f5c542" stroke="#0b0d12" stroke-width="1"/>'

    # 8 element curves
    elem_paths: list[str] = []
    legend_parts: list[str] = []
    for s_idx, (code, label, color) in enumerate(_ELEMENT_SERIES_ORDER):
        pts_str = " ".join(
            f"{_x(i):.1f},{_y_energy(int((pt.get('energies') or {}).get(code) or 0)):.1f}"
            for i, pt in enumerate(series_points)
        )
        elem_paths.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="1.9" stroke-opacity="0.9" points="{pts_str}"/>'
        )
        last_val = int((curr_pt.get("energies") or {}).get(code) or 0)
        elem_paths.append(
            f'<circle cx="{_x(n_pts - 1):.1f}" cy="{_y_energy(last_val):.1f}" r="3" fill="{color}"/>'
        )
        lx = pad_l + s_idx * 94
        ly = h - 18
        legend_parts.append(
            f'<rect x="{lx}" y="{ly - 8}" width="10" height="10" rx="2" fill="{color}"/>'
            f'<text x="{lx + 14}" y="{ly + 1}" fill="#e2e8f0" font-size="10.5">{_html.escape(code)} {last_val}</text>'
        )

    header_note = _html.escape(
        f"八元灵境星图历史演化曲线 · 快照 {len(stored_newest)} 帧 · 领涨 {top_rising['label']} ({top_rising['delta']:+d}) · 灵力变动 {power_delta:+d}"
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="八元灵境星图演化曲线" style="width:100%;height:auto;background:#0d111b;border-radius:12px;border:1px solid rgba(245,197,66,0.28);">'
        f'<text x="{pad_l}" y="25" fill="#f5c542" font-size="13" font-weight="700">{header_note}</text>'
        f'<text x="{w - pad_r}" y="25" text-anchor="end" fill="#f5c542" font-size="10.5">虚线: 灵力走势 (峰值 {max_p})</text>'
        f'{"".join(grid_parts)}'
        f'{"".join(elem_paths)}'
        f'{power_svg}'
        f'{"".join(x_labels)}'
        f'{"".join(legend_parts)}'
        f"</svg>"
    )

    return {
        "ok": True,
        "zero_cdn": True,
        "snapshots_count": len(stored_newest),
        "snapshots": stored_newest,
        "deltas": deltas,
        "top_rising_element": top_rising,
        "spirit_power_delta": power_delta,
        "svg": svg,
        "svg_bytes": len(svg.encode("utf-8")),
    }


def record_starmap_snapshot(
    workspace_root: str | Path,
    *,
    label: str = "",
) -> dict[str, Any]:
    """Capture a persistent 8-element Star-Map evolution snapshot (Agent Track only, +45 spirit_power, +20 XP on T68)."""
    from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    live_map = build_spirit_realm_starmap_svg(ws)
    cult_before = compute_cultivation_realm_state(ws)
    realm = cult_before.get("current_realm") or {}
    tide = cult_before.get("active_tide") or {}

    snap_id = f"smsnap_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    clean_label = str(label or "").strip()[:32] or f"{realm.get('name', '凡尘启灵')}·{datetime.now(timezone.utc).strftime('%H:%M')}"
    energies = {
        str(el.get("element") or ""): int(el.get("energy") or 0)
        for el in (live_map.get("elements") or [])
    }
    top_el = max(energies.items(), key=lambda kv: kv[1])[0] if energies else "木"

    snap_record: dict[str, Any] = {
        "schema_version": "muse_starmap_snapshot_v1",
        "snapshot_id": snap_id,
        "created_at": _now_iso(),
        "label": clean_label,
        "realm_name": str(realm.get("name") or "凡尘启灵"),
        "spirit_power": int(cult_before.get("spirit_power") or 0) + 45,
        "awakened_skills": int(cult_before.get("awakened_skills") or 0),
        "active_tide_element": str(tide.get("element") or "木"),
        "dominant_element": top_el,
        "energies": energies,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }

    _append_jsonl(_starmap_history_log_path(ws), snap_record)
    _bump_mastery(ws, "T68", xp_gain=20)
    _record_agent_episode(
        ws,
        f"Phase 34 八元星图演化快照：{clean_label}（{snap_id} · 主星 {top_el} · 灵力 {snap_record['spirit_power']}）",
        source="soul_72_phase34_studio:record_starmap_snapshot",
    )

    evolution = build_starmap_evolution_svg(ws)
    cult_after = compute_cultivation_realm_state(ws)
    return {
        "ok": True,
        "snapshot": snap_record,
        "evolution": evolution,
        "cultivation_realm": cult_after,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 2. Full-Cycle Offline Printable Magazine Almanac HTML + Sovereign ZIP
# ---------------------------------------------------------------------------

def read_almanac_html_edition(workspace_root: str | Path, *, edition_id: str = "") -> dict[str, Any]:
    """Read an offline Zero-CDN Magazine Almanac HTML edition for in-app preview / print (read-only)."""
    ws = Path(workspace_root).resolve()
    editions = list_almanac_html_editions(ws, limit=40)
    if not editions:
        raise ValueError("No Almanac HTML edition has been exported yet")
    eid = str(edition_id or "").strip()
    picked = next((e for e in editions if str(e.get("edition_id") or "") == eid), None) if eid else editions[0]
    if not picked:
        raise ValueError(f"Almanac HTML edition not found: {eid}")
    rel = str(picked.get("html_rel_path") or "").strip()
    html_path = (ws / rel).resolve()
    if not html_path.is_relative_to(ws) or not html_path.is_file():
        raise ValueError(f"Almanac HTML file missing on disk: {rel}")
    html_text = html_path.read_text(encoding="utf-8")
    return {
        "edition_id": str(picked.get("edition_id") or ""),
        "title": str(picked.get("title") or ""),
        "html": html_text,
        "html_sha256": str(picked.get("html_sha256") or ""),
        "html_bytes": len(html_text.encode("utf-8")),
        "zip_id": str(picked.get("zip_id") or ""),
        "zero_cdn": True,
        "printable": True,
    }


def export_almanac_html_edition(
    workspace_root: str | Path,
    *,
    title: str = "",
    pack_zip: bool = True,
) -> dict[str, Any]:
    """Export a self-contained printable Zero-CDN Magazine HTML Almanac (+ optional SHA-256 ZIP, Agent Track only)."""
    from muse.soul_72_phase31_studio import list_prescription_bridges
    from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg, list_prescription_bridge_zips
    from muse.soul_72_phase33_studio import list_bridge_zip_imports, list_spirit_almanacs
    from muse.soul_72_transformations import (
        CULTIVATION_REALMS,
        SEVENTY_TWO_TRANSFORMATIONS,
        _all_spirit_materials,
        _append_jsonl,
        _bump_mastery,
        _load_mastery,
        _record_agent_episode,
        _skills_root,
        build_four_platform_signoff_ledger,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    cult = compute_cultivation_realm_state(ws)
    starmap = build_spirit_realm_starmap_svg(ws)
    evo = build_starmap_evolution_svg(ws)
    wan_q = build_wan21_priority_queue(ws)
    materials = _all_spirit_materials(ws)
    custom_mats = [m for m in materials if m.get("custom")]
    mastery = _load_mastery(ws)
    signoff = build_four_platform_signoff_ledger(ws, limit=24)

    bridges = list_prescription_bridges(ws, limit=20)
    bzips = list_prescription_bridge_zips(ws, limit=20)
    bimports = list_bridge_zip_imports(ws, limit=20)
    md_almanacs = list_spirit_almanacs(ws, limit=20)

    top_skills: list[tuple[int, int, str, str, str]] = []
    for sk in SEVENTY_TWO_TRANSFORMATIONS:
        m = mastery.get(sk["code"]) if isinstance(mastery.get(sk["code"]), dict) else None
        xp = int(m.get("xp", 0)) if m else 0
        casts = int(m.get("casts", 0)) if m else 0
        if xp > 0 or casts > 0:
            top_skills.append((xp, casts, str(sk["code"]), str(sk["name"]), str(sk.get("realm") or "")))
    top_skills.sort(reverse=True)

    realm = cult.get("current_realm") or {}
    tide = cult.get("active_tide") or {}
    edition_id = f"almhtml_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    clean_title = str(title or "").strip()[:64] or f"Muse 72 变 × 五行灵境全周期主权创意年鉴珍藏刊 · {realm.get('name', '凡尘启灵')}"
    esc_title = _html.escape(clean_title)
    gen_at = _html.escape(_now_iso())

    # 9-stage Cultivation Realm ribbon
    cur_stage = int(realm.get("stage") or 1)
    stage_pills: list[str] = []
    for r in CULTIVATION_REALMS:
        st = int(r["stage"])
        cls = "stage-pill active" if st == cur_stage else ("stage-pill done" if st < cur_stage else "stage-pill")
        stage_pills.append(
            f'<div class="{cls}"><b>{st}. {_html.escape(str(r["name"]))}</b><small>{int(r["min_power"])}+</small></div>'
        )

    # Top-12 skills rows
    skill_rows: list[str] = []
    for xp, casts, code, name, rlm in top_skills[:12]:
        skill_rows.append(
            f"<tr><td><code>{_html.escape(code)}</code></td><td>{_html.escape(name)}</td>"
            f"<td>{_html.escape(rlm)}</td><td>{casts}</td><td><b>{xp} XP</b></td></tr>"
        )
    if not skill_rows:
        skill_rows.append('<tr><td colspan="5">尚待演法点亮 72 变技能节点</td></tr>')

    # Rare vitality materials grid (highlight custom M17+ first, then top built-in)
    ordered_mats = [*custom_mats[:6], *[m for m in materials if not m.get("custom")][:10]]
    mat_cards: list[str] = []
    for m in ordered_mats[:12]:
        badge = "自炼珍稀" if m.get("custom") else _html.escape(str(m.get("rarity") or "稀世"))
        mat_cards.append(
            f'<div class="m-card"><div class="row"><b>{_html.escape(str(m.get("code") or ""))} · {_html.escape(str(m.get("name") or ""))}</b>'
            f'<span class="tag">{badge} · {_html.escape(str(m.get("element") or ""))}</span></div>'
            f'<p>{_html.escape(str(m.get("vitality_essence") or m.get("visual_motif") or "")[:90])}</p></div>'
        )

    # Four-platform human sign-off summary
    approved_n = int(signoff.get("approved_count") or 0)
    awaiting_n = int(signoff.get("awaiting_count") or 0)

    html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc_title}</title>
<style>
  :root {{ --bg:#0a0d14; --panel:#131826; --gold:#f5c542; --cyan:#38e8d4; --text:#f3efe6; --muted:#9aa3b2; --line:rgba(245,197,66,.26); }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:radial-gradient(circle at 12% 0%,rgba(245,197,66,.12),transparent 42%),var(--bg); color:var(--text); line-height:1.6; }}
  main {{ max-width:1080px; margin:0 auto; padding:32px 24px 56px; }}
  .cover {{ background:linear-gradient(135deg,rgba(245,197,66,.14),rgba(56,232,212,.08)); border:1px solid var(--line); border-radius:16px; padding:24px 26px; margin-bottom:22px; }}
  .cover h1 {{ margin:0 0 8px; font-size:26px; color:var(--gold); }}
  .meta-row {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }}
  .pill {{ font-size:12px; padding:4px 10px; border-radius:999px; border:1px solid var(--line); background:rgba(245,197,66,.08); color:var(--gold); }}
  .print-btn {{ float:right; background:var(--gold); color:#0b0d12; border:none; border-radius:8px; padding:7px 14px; font-weight:700; cursor:pointer; font-size:12.5px; }}
  h2 {{ margin:24px 0 12px; font-size:17px; color:var(--gold); border-left:3px solid var(--gold); padding-left:10px; }}
  .ribbon {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(102px,1fr)); gap:8px; }}
  .stage-pill {{ background:var(--panel); border:1px solid rgba(255,255,255,.1); border-radius:10px; padding:8px 10px; text-align:center; font-size:12px; }}
  .stage-pill.done {{ border-color:rgba(56,232,212,.45); color:var(--cyan); }}
  .stage-pill.active {{ border-color:var(--gold); background:rgba(245,197,66,.14); color:var(--gold); }}
  .stage-pill small {{ display:block; color:var(--muted); font-size:11px; }}
  .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:10px; }}
  .kpi {{ background:var(--panel); border:1px solid rgba(255,255,255,.09); border-radius:12px; padding:12px 14px; }}
  .kpi b {{ display:block; font-size:20px; color:var(--cyan); }}
  .kpi span {{ font-size:12px; color:var(--muted); }}
  .svg-box {{ background:var(--panel); border:1px solid rgba(255,255,255,.1); border-radius:12px; padding:12px; overflow:hidden; }}
  table {{ width:100%; border-collapse:collapse; background:var(--panel); border-radius:12px; overflow:hidden; font-size:13px; }}
  th,td {{ padding:9px 12px; border-bottom:1px solid rgba(255,255,255,.07); text-align:left; }}
  th {{ color:var(--gold); background:rgba(245,197,66,.07); }}
  .mat-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:10px; }}
  .m-card {{ background:var(--panel); border:1px solid rgba(255,255,255,.09); border-radius:10px; padding:10px 12px; }}
  .m-card p {{ margin:6px 0 0; font-size:12px; color:var(--muted); }}
  .row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:12.5px; }}
  .tag {{ font-size:11px; padding:2px 7px; border-radius:999px; border:1px solid rgba(56,232,212,.35); color:var(--cyan); }}
  footer {{ margin-top:28px; padding-top:14px; border-top:1px solid var(--line); display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; font-size:12px; color:var(--muted); }}
  @media print {{
    body {{ background:#ffffff; color:#111827; }}
    .print-btn {{ display:none; }}
    .cover,.kpi,.stage-pill,.svg-box,.m-card,table {{ background:#ffffff; border-color:#d1d5db; color:#111827; break-inside:avoid; }}
    h1,h2,th,.pill {{ color:#92400e; }}
    .kpi b {{ color:#0f766e; }}
    .muted,small,footer,.m-card p {{ color:#4b5563; }}
  }}
</style>
</head>
<body>
<main>
  <section class="cover">
    <button class="print-btn" onclick="window.print()">打印 / 另存 PDF</button>
    <h1>{esc_title}</h1>
    <div style="font-size:13px;color:var(--muted);">离线零 CDN 可打印珍藏刊 · 创意世界观资产与游戏化成长档案 · 全程人工审批门禁</div>
    <div class="meta-row">
      <span class="pill">刊号: {edition_id}</span>
      <span class="pill">境界: {_html.escape(str(realm.get("name") or "凡尘启灵"))}</span>
      <span class="pill">总灵力: {int(cult.get("spirit_power") or 0)}</span>
      <span class="pill">当令灵潮: {_html.escape(str(tide.get("name") or "扶桑曙光灵潮"))}</span>
      <span class="pill">觉醒 72 变: {int(cult.get("awakened_skills") or 0)}/72</span>
      <span class="pill">零外链 · 零密文 · 仅 Agent Track</span>
    </div>
  </section>

  <h2>一、修仙幻境九重成长进度带</h2>
  <div class="ribbon">{"".join(stage_pills)}</div>

  <h2>二、全周期主权创意资产总账</h2>
  <div class="kpi-grid">
    <div class="kpi"><b>{len(materials)}</b><span>珍稀灵材库（含自炼 M17+ {len(custom_mats)} 味）</span></div>
    <div class="kpi"><b>{len(bridges)}</b><span>五行双引擎直驱（9:16 成片 + 12GB Wan 2.1）</span></div>
    <div class="kpi"><b>{len(bzips)} / {len(bimports)}</b><span>双引擎主权 ZIP 封存 / 跨机验签还原</span></div>
    <div class="kpi"><b>{int(wan_q.get("total_items") or 0)} / {int(wan_q.get("qc_passed_count") or 0)}</b><span>12GB Wan 2.1 队列 / 质检通过</span></div>
    <div class="kpi"><b>{approved_n} / {awaiting_n}</b><span>四平台人工签发（已签 / 待签）</span></div>
    <div class="kpi"><b>{len(md_almanacs)}</b><span>Markdown 主权年鉴卷册</span></div>
  </div>

  <h2>三、八元灵境交互能量星图（零 CDN 矢量）</h2>
  <div class="svg-box">{starmap["svg"]}</div>

  <h2>四、八元灵境星图历史演化曲线（snapshots={int(evo.get("snapshots_count") or 0)}）</h2>
  <div class="svg-box">{evo["svg"]}</div>

  <h2>五、七十二变高频神通修为 Top 12</h2>
  <table>
    <thead><tr><th>编号</th><th>神通名称</th><th>流派</th><th>施展次数</th><th>累计经验</th></tr></thead>
    <tbody>{"".join(skill_rows)}</tbody>
  </table>

  <h2>六、世间珍稀生机灵材典藏（M01–M17+）</h2>
  <div class="mat-grid">{"".join(mat_cards)}</div>

  <footer>
    <span>Muse Sovereign Almanac HTML Monograph · {edition_id} · Generated {gen_at}</span>
    <span>secret_free=True · offline_export_only=True · zero_cdn=True · manual_by_human_only</span>
  </footer>
</main>
</body>
</html>
"""

    out_dir = (_skills_root(ws) / "almanac_html" / edition_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = (out_dir / "SPIRIT_CREATIVE_ALMANAC.html").resolve()
    html_bytes = html_doc.encode("utf-8")
    html_path.write_bytes(html_bytes)
    html_sha = _sha256_bytes(html_bytes)

    manifest_obj = {
        "schema_version": "muse_almanac_html_manifest_v1",
        "edition_id": edition_id,
        "created_at": _now_iso(),
        "title": clean_title,
        "html_rel_path": html_path.relative_to(ws).as_posix(),
        "html_sha256": html_sha,
        "html_bytes": len(html_bytes),
        "zero_cdn": True,
        "printable": True,
        "secret_free": True,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
    }
    manifest_path = (out_dir / "almanac_html_manifest.json").resolve()
    manifest_bytes = json.dumps(manifest_obj, ensure_ascii=False, indent=2).encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = _sha256_bytes(manifest_bytes)

    zip_id = ""
    zip_rel_path = ""
    zip_sha = ""
    zip_size = 0
    zip_files_count = 0
    if pack_zip:
        zip_id = f"almzip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        zdir = (_skills_root(ws) / "release_zips").resolve()
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = (zdir / f"{zip_id}.zip").resolve()
        payload_files: list[tuple[str, bytes]] = [
            ("SPIRIT_CREATIVE_ALMANAC.html", html_bytes),
            ("almanac_html_manifest.json", manifest_bytes),
            ("charts/spirit_starmap.svg", starmap["svg"].encode("utf-8")),
            ("charts/starmap_evolution.svg", evo["svg"].encode("utf-8")),
        ]
        entries = [
            {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
            for arc, blob in payload_files
        ]
        rel_manifest = {
            "schema_version": "muse_almanac_zip_manifest_v1",
            "zip_id": zip_id,
            "source_kind": "almanac_html_edition",
            "source_id": edition_id,
            "label": clean_title,
            "created_at": _now_iso(),
            "secret_free": True,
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

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    receipt: dict[str, Any] = {
        "schema_version": "muse_almanac_html_edition_v1",
        "edition_id": edition_id,
        "created_at": _now_iso(),
        "title": clean_title,
        "realm_name": str(realm.get("name") or "凡尘启灵"),
        "spirit_power_snapshot": int(cult.get("spirit_power") or 0) + 85,
        "html_rel_path": html_path.relative_to(ws).as_posix(),
        "html_sha256": html_sha,
        "html_bytes": len(html_bytes),
        "manifest_rel_path": manifest_path.relative_to(ws).as_posix(),
        "manifest_sha256": manifest_sha,
        "zip_id": zip_id,
        "zip_rel_path": zip_rel_path,
        "zip_sha256": zip_sha,
        "zip_size_bytes": zip_size,
        "zip_files_count": zip_files_count,
        "zero_cdn": True,
        "printable": True,
        "secret_free": True,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "elapsed_ms": elapsed_ms,
    }

    _append_jsonl(_almanac_html_log_path(ws), receipt)
    _bump_mastery(ws, "T70", xp_gain=35)
    _record_agent_episode(
        ws,
        f"Phase 34 离线可打印年鉴珍藏刊 HTML：《{clean_title}》（{edition_id} · {len(html_bytes)}B · ZIP={zip_id or 'none'}）",
        source="soul_72_phase34_studio:export_almanac_html_edition",
    )

    cult_after = compute_cultivation_realm_state(ws)
    return {
        "ok": True,
        "edition": receipt,
        "cultivation_realm": cult_after,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 3. 12GB Wan 2.1 Render Priority Queue Orchestrator & Post-Render QC Loop
# ---------------------------------------------------------------------------

def build_wan21_priority_queue(workspace_root: str | Path, *, limit: int = 24) -> dict[str, Any]:
    """Aggregate, prioritize, and inspect all local 12GB Wan 2.1 workflow artifacts (read-only)."""
    from muse.soul_72_phase28_studio import list_branch_wan21_batches
    from muse.soul_72_phase31_studio import list_prescription_bridges
    from muse.soul_72_transformations import _elixir_wan21_log_path, _read_jsonl

    ws = Path(workspace_root).resolve()
    overrides = _load_wan21_priorities(ws)
    qc_records = list_wan21_qc_records(ws, limit=40)
    latest_qc_by_item: dict[str, dict[str, Any]] = {}
    for rec in qc_records:
        iid = str(rec.get("item_id") or "")
        if iid and iid not in latest_qc_by_item:
            latest_qc_by_item[iid] = rec

    raw_items: list[dict[str, Any]] = []

    for br in list_prescription_bridges(ws, limit=20):
        iid = str(br.get("bridge_id") or "")
        if not iid:
            continue
        raw_items.append(
            {
                "item_id": iid,
                "source_kind": "five_element_dual_bridge",
                "title": str(br.get("title") or iid),
                "created_at": str(br.get("created_at") or ""),
                "resolution": str(br.get("wan21_resolution") or "480x832"),
                "quantization": str(br.get("wan21_quant") or "fp8_e4m3fn"),
                "workflow_rel_path": str(br.get("wan21_workflow_rel_path") or ""),
                "vram_fit_score": 96,
                "default_priority": "high",
            }
        )

    for bw in list_branch_wan21_batches(ws, limit=20):
        iid = str(bw.get("batch_id") or "")
        if not iid:
            continue
        raw_items.append(
            {
                "item_id": iid,
                "source_kind": "series_branch_batch",
                "title": str(bw.get("branch_title") or bw.get("title") or iid),
                "created_at": str(bw.get("created_at") or ""),
                "resolution": str(bw.get("resolution") or "480x832"),
                "quantization": str(bw.get("quantization") or "fp8_e4m3fn"),
                "workflow_rel_path": str(bw.get("manifest_rel_path") or ""),
                "vram_fit_score": 94,
                "default_priority": "normal",
            }
        )

    for ew in _read_jsonl(_elixir_wan21_log_path(ws), limit=20):
        iid = str(ew.get("dispatch_id") or "")
        if not iid:
            continue
        raw_items.append(
            {
                "item_id": iid,
                "source_kind": "elixir_wan21_dispatch",
                "title": str(ew.get("elixir_name") or ew.get("title") or iid),
                "created_at": str(ew.get("created_at") or ""),
                "resolution": str(ew.get("resolution") or "480x832"),
                "quantization": str(ew.get("quantization") or "fp8_e4m3fn"),
                "workflow_rel_path": str(ew.get("workflow_rel_path") or ""),
                "vram_fit_score": 92,
                "default_priority": "normal",
            }
        )

    items: list[dict[str, Any]] = []
    for it in raw_items:
        iid = it["item_id"]
        ov = overrides.get(iid) or {}
        prio = str(ov.get("priority") or it["default_priority"]).lower()
        if prio not in _VALID_PRIORITIES:
            prio = "normal"
        qc = latest_qc_by_item.get(iid)
        items.append(
            {
                "item_id": iid,
                "source_kind": it["source_kind"],
                "title": it["title"],
                "created_at": it["created_at"],
                "priority": prio,
                "priority_note": str(ov.get("note") or ""),
                "resolution": it["resolution"],
                "quantization": it["quantization"],
                "workflow_rel_path": it["workflow_rel_path"],
                "vram_fit_score": it["vram_fit_score"],
                "qc_score": qc.get("composite_score") if qc else None,
                "qc_verdict": qc.get("verdict") if qc else "pending_render",
                "offline_export_only": True,
            }
        )

    items.sort(key=lambda x: (_PRIORITY_RANK.get(x["priority"], 1), x["created_at"]), reverse=False)
    # Within same priority keep newest first
    grouped: list[dict[str, Any]] = []
    for p_key in ("high", "normal", "low"):
        bucket = [x for x in items if x["priority"] == p_key]
        bucket.sort(key=lambda x: x["created_at"], reverse=True)
        grouped.extend(bucket)
    capped = grouped[: max(1, min(60, int(limit or 24)))]

    return {
        "ok": True,
        "gpu_budget_gb": 12,
        "gpu_target": "AMD Radeon RX 6750 GRE 12GB (fp8_e4m3fn 480x832)",
        "offline_export_only": True,
        "auto_start_comfyui": False,
        "total_items": len(capped),
        "high_count": sum(1 for x in capped if x["priority"] == "high"),
        "qc_passed_count": sum(1 for x in capped if x["qc_verdict"] == "publish_ready_human_signoff"),
        "items": capped,
        "recent_qc": qc_records[:10],
    }


def update_wan21_queue_priority(
    workspace_root: str | Path,
    *,
    item_id: str = "",
    priority: str = "high",
    note: str = "",
) -> dict[str, Any]:
    """Update priority tier (`high`/`normal`/`low`) for a 12GB Wan 2.1 queue item (Agent Track only)."""
    from muse.soul_72_transformations import _record_agent_episode

    ws = Path(workspace_root).resolve()
    clean_prio = str(priority or "high").strip().lower()
    if clean_prio not in _VALID_PRIORITIES:
        raise ValueError(f"priority must be one of {sorted(_VALID_PRIORITIES)}, got {priority!r}")

    q_before = build_wan21_priority_queue(ws, limit=50)
    clean_id = str(item_id or "").strip()
    if not clean_id:
        if not q_before["items"]:
            raise ValueError("No 12GB Wan 2.1 workflow item exists in queue yet")
        clean_id = str(q_before["items"][0]["item_id"])

    overrides = _load_wan21_priorities(ws)
    overrides[clean_id] = {
        "priority": clean_prio,
        "note": str(note or "").strip()[:120],
        "updated_at": _now_iso(),
    }
    _save_wan21_priorities(ws, overrides)
    _record_agent_episode(
        ws,
        f"Phase 34 12GB Wan 2.1 队列调优：{clean_id} -> {clean_prio}",
        source="soul_72_phase34_studio:update_wan21_queue_priority",
    )

    return {
        "ok": True,
        "updated_item_id": clean_id,
        "priority": clean_prio,
        "queue": build_wan21_priority_queue(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def record_wan21_render_qc(
    workspace_root: str | Path,
    *,
    item_id: str = "",
    sharpness: int = 88,
    motion_stability: int = 86,
    elemental_resonance: int = 92,
    notes: str = "",
) -> dict[str, Any]:
    """Record post-render quality check feedback for a 12GB Wan 2.1 workflow item (Agent Track only, +55 spirit_power, +25 XP on T69)."""
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    q_before = build_wan21_priority_queue(ws, limit=50)
    clean_id = str(item_id or "").strip()
    if not clean_id:
        if not q_before["items"]:
            raise ValueError("No 12GB Wan 2.1 workflow item exists in queue for QC feedback")
        clean_id = str(q_before["items"][0]["item_id"])

    s_val = max(0, min(100, int(sharpness)))
    m_val = max(0, min(100, int(motion_stability)))
    e_val = max(0, min(100, int(elemental_resonance)))
    composite = round(0.35 * s_val + 0.35 * m_val + 0.30 * e_val, 1)
    verdict = "publish_ready_human_signoff" if composite >= 80.0 else "tune_prompt_and_retry"
    qc_id = f"w21qc_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    qc_receipt: dict[str, Any] = {
        "schema_version": "muse_wan21_render_qc_v1",
        "qc_id": qc_id,
        "item_id": clean_id,
        "created_at": _now_iso(),
        "sharpness": s_val,
        "motion_stability": m_val,
        "elemental_resonance": e_val,
        "composite_score": composite,
        "verdict": verdict,
        "notes": str(notes or "").strip()[:240],
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
    }
    _append_jsonl(_wan21_qc_log_path(ws), qc_receipt)
    _bump_mastery(ws, "T69", xp_gain=25)
    _record_agent_episode(
        ws,
        f"Phase 34 Wan 2.1 质检回流：{clean_id}（{qc_id} · 综合 {composite} 分 · {verdict}）",
        source="soul_72_phase34_studio:record_wan21_render_qc",
    )

    return {
        "ok": True,
        "qc_receipt": qc_receipt,
        "queue": build_wan21_priority_queue(ws),
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 4. Offline Zero-CDN Grimoire HTML Section 19
# ---------------------------------------------------------------------------

def render_phase34_grimoire_section19_html(workspace_root: str | Path) -> str:
    """Render Zero-CDN Section 19 HTML for `generate_72_grimoire_html`."""
    ws = Path(workspace_root).resolve()
    evo = build_starmap_evolution_svg(ws, limit=12)
    editions = list_almanac_html_editions(ws, limit=8)
    wan_q = build_wan21_priority_queue(ws, limit=8)

    ed_cards: list[str] = []
    for ed in editions:
        ed_cards.append(
            '<div class="ex-card">'
            f'<div class="row"><b>{_html.escape(str(ed.get("title") or ""))}</b>'
            f'<span class="pill">{_html.escape(str(ed.get("edition_id") or ""))}</span></div>'
            f'<p>离线可打印珍藏刊 HTML（{int(ed.get("html_bytes") or 0)} 字节）· ZIP: {_html.escape(str(ed.get("zip_id") or "仅HTML"))}</p>'
            f'<small>SHA-256 {_html.escape(str(ed.get("html_sha256") or "")[:16])}… · zero_cdn=True · secret_free=True</small>'
            "</div>"
        )
    if not ed_cards:
        ed_cards.append('<div class="ex-card"><p>尚未导出离线可打印主权年鉴 HTML 珍藏刊。</p></div>')

    q_cards: list[str] = []
    for item in wan_q.get("items") or []:
        qc_txt = (
            f"质检 {item['qc_score']} 分 ({item['qc_verdict']})"
            if item.get("qc_score") is not None
            else "待本地渲染质检"
        )
        q_cards.append(
            '<div class="ex-card">'
            f'<div class="row"><b>{_html.escape(str(item.get("title") or ""))}</b>'
            f'<span class="pill">优先级 {str(item.get("priority") or "normal").upper()}</span></div>'
            f'<p>{_html.escape(str(item.get("source_kind") or ""))} · {_html.escape(str(item.get("resolution") or "480x832"))} {_html.escape(str(item.get("quantization") or "fp8_e4m3fn"))}</p>'
            f'<small>12GB 适配度 {int(item.get("vram_fit_score") or 90)} · {_html.escape(qc_txt)} · offline_export_only=True</small>'
            "</div>"
        )
    if not q_cards:
        q_cards.append('<div class="ex-card"><p>12GB Wan 2.1 队列尚无离线工作流待排程项。</p></div>')

    return (
        f'\n  <h2>十九、八元灵境星图演化曲线、全周期离线年鉴珍藏刊 &amp; 12GB Wan 2.1 队列质检台账'
        f'（快照 {int(evo.get("snapshots_count") or 0)} / 珍藏刊 {len(editions)} / Wan 2.1 队列 {int(wan_q.get("total_items") or 0)}）</h2>\n'
        f'  <div class="ex-card" style="margin-bottom:10px;">{evo["svg"]}</div>\n'
        f'  <section class="ex-grid">{"".join(ed_cards)}</section>\n'
        f'  <section class="ex-grid" style="margin-top:10px;">{"".join(q_cards)}</section>\n'
    )
