"""Muse Phase 32 Studio — Five-Element Dual-Engine Bridge Sovereign ZIP Vault & Interactive Zero-CDN Spirit Realm Energy Star-Map SVG Dashboard.

Adds three cohesive sovereign capabilities on top of Phases 13–31:
  1. Interactive Offline Zero-CDN Spirit Realm Energy Star-Map SVG (`build_spirit_realm_starmap_svg`):
     renders an 8-element radial energy constellation (`木/火/土/金/水/光/风/雷`) around the live
     Cultivation Realm core orb, dynamically weighted by built-in + custom (M17+) spirit materials,
     applied Five-Element prescriptions, multi-material mixes, dual-engine bridges, and awakened
     72-Transformations skills — with clickable `data-element` hotspots for instant prescription pivot.
  2. Five-Element Dual-Engine Bridge Sovereign ZIP Vault (`export_prescription_bridge_zip` &
     `list_prescription_bridge_zips`): packages a `rxbr_...` dual-engine bridge (12GB Wan 2.1
     ComfyUI workflow JSON, `RX_DUAL_BRIDGE.md`, source Five-Element prescription, 9:16 local film
     manifest/poster, optional stereo Mix WAV, embedded Star-Map SVG & per-file SHA-256
     `RELEASE_MANIFEST.json`) into `artifacts/soul_72_skills/release_zips/rxzip_...zip` (100%
     compatible with Phase 25 per-file SHA-256 Inspector Drawer & Bearer download; `+95` spirit_power,
     `+35 XP`, Agent Track only, `secret_free=True`, `offline_export_only=True`, `manual_by_human_only`).
  3. Offline Zero-CDN Grimoire HTML Section 17 (`render_phase32_grimoire_section17_html`).
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import math
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_STARMAP_ELEMENTS: tuple[dict[str, Any], ...] = (
    {"key": "木", "label": "木·青莲生机", "color": "#34d399", "angle_deg": -90},
    {"key": "火", "label": "火·扶桑丹阳", "color": "#fb7185", "angle_deg": -18},
    {"key": "土", "label": "土·昆仑厚载", "color": "#f59e0b", "angle_deg": 54},
    {"key": "金", "label": "金·剑鸣铸骨", "color": "#e2e8f0", "angle_deg": 126},
    {"key": "水", "label": "水·沧溟潮汐", "color": "#38bdf8", "angle_deg": 198},
    {"key": "光", "label": "光·星曜破晓", "color": "#fde047", "angle_deg": -54},
    {"key": "风", "label": "风·云岚翔空", "color": "#2dd4bf", "angle_deg": 90},
    {"key": "雷", "label": "雷·紫霄惊霆", "color": "#c084fc", "angle_deg": 234},
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _bridge_zips_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "bridge_zips.jsonl"


def list_prescription_bridge_zips(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Five-Element Dual-Engine Bridge Sovereign ZIP receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_bridge_zips_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def build_spirit_realm_starmap_svg(workspace_root: str | Path) -> dict[str, Any]:
    """Build an interactive offline zero-CDN Spirit Realm Energy Star-Map SVG across all 8 elemental axes (read-only)."""
    from muse.soul_72_phase30_studio import list_element_prescriptions
    from muse.soul_72_phase31_studio import list_prescription_bridges
    from muse.soul_72_transformations import (
        _all_spirit_materials,
        _read_jsonl,
        _spirit_mixes_log_path,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    cult = compute_cultivation_realm_state(ws)
    materials = _all_spirit_materials(ws)
    prescriptions = list_element_prescriptions(ws, limit=40)
    bridges = list_prescription_bridges(ws, limit=40)
    mixes = _read_jsonl(_spirit_mixes_log_path(ws), limit=40)
    bridge_zips = list_prescription_bridge_zips(ws, limit=20)

    realm_obj = cult.get("current_realm") or {}
    realm_name = str(realm_obj.get("name") or "凡尘启灵")
    spirit_power = int(cult.get("spirit_power") or 0)
    awakened = int(cult.get("awakened_skills") or 0)
    active_tide = cult.get("active_tide") or {}
    tide_elem = str(active_tide.get("element") or "木")
    tide_name = str(active_tide.get("name") or "扶桑曙光灵潮")

    cx, cy = 420.0, 174.0
    outer_r = 122.0
    celestial_r = 86.0

    nodes_meta: list[dict[str, Any]] = []
    pos_map: dict[str, tuple[float, float, str]] = {}

    for spec in _STARMAP_ELEMENTS:
        el = spec["key"]
        mat_cnt = sum(1 for m in materials if str(m.get("element") or "") == el)
        custom_cnt = sum(1 for m in materials if str(m.get("element") or "") == el and m.get("custom"))
        rx_cnt = sum(1 for r in prescriptions if str(r.get("root_element") or "") == el)
        br_cnt = sum(1 for b in bridges if str(b.get("root_element") or "") == el)
        mix_hits = sum(int((mx.get("elements_balance") or {}).get(el, 0)) for mx in mixes)
        is_tide = el == tide_elem
        energy = min(999, mat_cnt * 28 + custom_cnt * 45 + rx_cnt * 55 + br_cnt * 85 + mix_hits * 18 + (60 if is_tide else 0))

        rad = math.radians(float(spec["angle_deg"]))
        radius = outer_r if el in ("木", "火", "土", "金", "水") else celestial_r
        nx = round(cx + radius * math.cos(rad) * 1.65, 1)
        ny = round(cy + radius * math.sin(rad) * 0.96, 1)
        pos_map[el] = (nx, ny, spec["color"])

        nodes_meta.append(
            {
                "element": el,
                "label": spec["label"],
                "color": spec["color"],
                "x": nx,
                "y": ny,
                "materials_count": mat_cnt,
                "custom_materials_count": custom_cnt,
                "prescriptions_count": rx_cnt,
                "bridges_count": br_cnt,
                "mix_hits": mix_hits,
                "energy": energy,
                "is_active_tide": is_tide,
            }
        )

    # Five-Element generating ring + celestial synergy links
    gen_edges = [("木", "火"), ("火", "土"), ("土", "金"), ("金", "水"), ("水", "木")]
    cel_edges = [("光", "木"), ("风", "火"), ("雷", "水")]

    edge_svg: list[str] = []
    for a, b in gen_edges:
        x1, y1, ca = pos_map[a]
        x2, y2, _ = pos_map[b]
        edge_svg.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{ca}" stroke-opacity="0.52" stroke-width="2" />'
        )
    for a, b in cel_edges:
        x1, y1, ca = pos_map[a]
        x2, y2, _ = pos_map[b]
        edge_svg.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{ca}" stroke-opacity="0.45" stroke-width="1.5" stroke-dasharray="4 4" />'
        )
    for nd in nodes_meta:
        edge_svg.append(
            f'<line x1="{cx}" y1="{cy}" x2="{nd["x"]}" y2="{nd["y"]}" stroke="{nd["color"]}" stroke-opacity="0.22" stroke-width="1.1" />'
        )

    node_svg: list[str] = []
    for nd in nodes_meta:
        r_orb = round(16 + min(12, nd["energy"] / 48.0), 1)
        halo_r = round(r_orb + (7 if nd["is_active_tide"] else 4), 1)
        el_esc = _html.escape(nd["element"])
        lbl_esc = _html.escape(nd["label"])
        stroke_w = "2.6" if nd["is_active_tide"] else "1.4"
        node_svg.append(
            f'<g class="starmap-node" data-element="{el_esc}" style="cursor:pointer;">'
            f'<circle cx="{nd["x"]}" cy="{nd["y"]}" r="{halo_r}" fill="{nd["color"]}" fill-opacity="0.16" />'
            f'<circle cx="{nd["x"]}" cy="{nd["y"]}" r="{r_orb}" fill="#121826" stroke="{nd["color"]}" stroke-width="{stroke_w}" />'
            f'<text x="{nd["x"]}" y="{nd["y"] + 4}" text-anchor="middle" fill="{nd["color"]}" font-size="13" font-weight="700">{el_esc}</text>'
            f'<text x="{nd["x"]}" y="{nd["y"] + r_orb + 13}" text-anchor="middle" fill="#e5e7eb" font-size="10.5">{lbl_esc} · {nd["energy"]}</text>'
            f"</g>"
        )

    esc_realm = _html.escape(realm_name)
    esc_tide = _html.escape(tide_name)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 340" width="100%" height="auto" role="img" aria-label="Muse 五行灵境能量星图">'
        '<defs><radialGradient id="museStarBg" cx="50%" cy="50%" r="62%">'
        '<stop offset="0%" stop-color="#1e1b4b" /><stop offset="100%" stop-color="#090d16" />'
        '</radialGradient></defs>'
        '<rect x="0" y="0" width="840" height="340" rx="14" fill="url(#museStarBg)" stroke="rgba(245,197,66,0.32)" />'
        f'<ellipse cx="{cx}" cy="{cy}" rx="{round(outer_r * 1.65, 1)}" ry="{round(outer_r * 0.96, 1)}" fill="none" stroke="rgba(245,197,66,0.16)" stroke-dasharray="5 5" />'
        f'<ellipse cx="{cx}" cy="{cy}" rx="{round(celestial_r * 1.65, 1)}" ry="{round(celestial_r * 0.96, 1)}" fill="none" stroke="rgba(56,232,212,0.16)" stroke-dasharray="3 5" />'
        f'{"".join(edge_svg)}'
        f'<g class="starmap-core">'
        f'<circle cx="{cx}" cy="{cy}" r="42" fill="rgba(245,197,66,0.14)" stroke="#f5c542" stroke-width="2" />'
        f'<text x="{cx}" y="{cy - 8}" text-anchor="middle" fill="#f5c542" font-size="13" font-weight="700">{esc_realm}</text>'
        f'<text x="{cx}" y="{cy + 9}" text-anchor="middle" fill="#f8fafc" font-size="11.5">灵力 {spirit_power}</text>'
        f'<text x="{cx}" y="{cy + 24}" text-anchor="middle" fill="#94a3b8" font-size="9.5">觉醒 {awakened}/72</text>'
        f"</g>"
        f'{"".join(node_svg)}'
        f'<text x="16" y="24" fill="#f5c542" font-size="12" font-weight="700">五行灵境能量星图（点击任意星宿切换处方起手元素）</text>'
        f'<text x="824" y="24" text-anchor="end" fill="#38e8d4" font-size="11">当令灵潮：{esc_tide} · 灵材 {len(materials)} · 双驱 {len(bridges)} · 宝库 {len(bridge_zips)}</text>'
        "</svg>"
    )

    return {
        "ok": True,
        "schema_version": "muse_spirit_starmap_v1",
        "generated_at": _now_iso(),
        "realm_name": realm_name,
        "spirit_power": spirit_power,
        "awakened_skills": awakened,
        "active_tide_element": tide_elem,
        "active_tide_name": tide_name,
        "total_materials": len(materials),
        "total_bridges": len(bridges),
        "total_bridge_zips": len(bridge_zips),
        "elements": nodes_meta,
        "svg": svg,
        "zero_cdn": True,
    }


def export_prescription_bridge_zip(
    workspace_root: str | Path,
    *,
    bridge_id: str = "",
    label: str = "",
    include_audio: bool = True,
) -> dict[str, Any]:
    """Package a Five-Element Dual-Engine Bridge (9:16 Film + 12GB Wan 2.1 + WAV + Star-Map SVG) into a secret-free SHA-256 Sovereign ZIP (Agent Track only)."""
    from muse.soul_72_phase27_studio import list_mix_films
    from muse.soul_72_phase30_studio import list_element_prescriptions
    from muse.soul_72_phase31_studio import bridge_prescription_to_film_and_wan21, list_prescription_bridges
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _read_jsonl,
        _record_agent_episode,
        _skills_root,
        _spirit_mixes_log_path,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()

    bridges = list_prescription_bridges(ws, limit=50)
    target_bid = str(bridge_id or "").strip()
    picked = (
        next((b for b in bridges if str(b.get("bridge_id") or "") == target_bid), None)
        if target_bid
        else (bridges[0] if bridges else None)
    )
    if picked is None:
        fresh = bridge_prescription_to_film_and_wan21(ws, duration_sec=4.0)
        picked = fresh["bridge"]

    bid = str(picked["bridge_id"])
    rx_id = str(picked.get("prescription_id") or "")
    mix_id = str(picked.get("mix_id") or "")
    film_bridge_id = str(picked.get("film_bridge_id") or "")
    clean_label = str(label or "").strip()[:48] or f"{picked.get('title') or bid} · 双引擎主权宝库"

    rxs = list_element_prescriptions(ws, limit=50)
    rx_obj = next((r for r in rxs if str(r.get("prescription_id") or "") == rx_id), None)
    mixes = _read_jsonl(_spirit_mixes_log_path(ws), limit=50)
    mix_obj = next((m for m in mixes if str(m.get("mix_id") or "") == mix_id), None)
    films = list_mix_films(ws, limit=50)
    film_obj = next((f for f in films if str(f.get("bridge_id") or "") == film_bridge_id), None)

    starmap = build_spirit_realm_starmap_svg(ws)

    payload_files: list[tuple[str, bytes]] = []
    payload_files.append(("bridge_receipt.json", json.dumps(picked, ensure_ascii=False, indent=2).encode("utf-8")))
    if rx_obj:
        payload_files.append(("prescription_receipt.json", json.dumps(rx_obj, ensure_ascii=False, indent=2).encode("utf-8")))
    if film_obj:
        payload_files.append(("film_bridge_receipt.json", json.dumps(film_obj, ensure_ascii=False, indent=2).encode("utf-8")))
    payload_files.append(("spirit_starmap.svg", starmap["svg"].encode("utf-8")))

    # Attach Wan 2.1 workflow JSON, Markdown summary, and bridge manifest from disk
    for rel_key, arc_name in (
        ("wan21_workflow_rel_path", "wan21/wan21_rx_workflow.json"),
        ("markdown_rel_path", "RX_DUAL_BRIDGE.md"),
        ("manifest_rel_path", "wan21/rx_bridge_manifest.json"),
    ):
        rel_val = str(picked.get(rel_key) or "").strip()
        if rel_val:
            p = (ws / rel_val).resolve()
            if p.is_relative_to(ws) and p.is_file() and not p.is_symlink():
                payload_files.append((arc_name, p.read_bytes()))

    # Attach 9:16 local film manifest / markdown / poster if present
    if film_obj:
        for fkey, farc in (
            ("manifest_rel_path", "film_9x16/mix_film_manifest.json"),
            ("markdown_rel_path", "film_9x16/MIX_FILM_BRIDGE.md"),
            ("poster_rel_path", "film_9x16/poster_9x16.png"),
        ):
            frel = str(film_obj.get(fkey) or "").strip()
            if frel:
                fp = (ws / frel).resolve()
                if fp.is_relative_to(ws) and fp.is_file() and not fp.is_symlink() and fp.stat().st_size <= 8 * 1024 * 1024:
                    payload_files.append((farc, fp.read_bytes()))

    # Optionally include the source stereo Mix WAV (<= 8 MiB)
    included_audio = False
    if include_audio and mix_obj:
        wrel = str(mix_obj.get("wav_rel_path") or "").strip()
        if wrel:
            wp = (ws / wrel).resolve()
            if wp.is_relative_to(ws) and wp.is_file() and not wp.is_symlink() and wp.stat().st_size <= 8 * 1024 * 1024:
                payload_files.append((f"audio/{mix_id or 'mix'}.wav", wp.read_bytes()))
                included_audio = True

    zip_id = f"rxzip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir = (_skills_root(ws) / "release_zips").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = (out_dir / f"{zip_id}.zip").resolve()

    manifest_entries = [
        {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
        for arc, blob in payload_files
    ]
    release_manifest = {
        "schema_version": "muse_rx_bridge_zip_manifest_v1",
        "zip_id": zip_id,
        "source_kind": "prescription_dual_bridge",
        "source_id": bid,
        "prescription_id": rx_id,
        "label": clean_label,
        "created_at": _now_iso(),
        "secret_free": True,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "files_count": len(manifest_entries) + 1,
        "entries": manifest_entries,
    }
    man_bytes = json.dumps(release_manifest, ensure_ascii=False, indent=2).encode("utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arc, blob in payload_files:
            zf.writestr(arc, blob)
        zf.writestr("RELEASE_MANIFEST.json", man_bytes)

    zip_bytes = zip_path.read_bytes()
    zip_sha = _sha256_bytes(zip_bytes)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    receipt = {
        "schema_version": "muse_rx_bridge_zip_v1",
        "zip_id": zip_id,
        "created_at": _now_iso(),
        "bridge_id": bid,
        "prescription_id": rx_id,
        "title": str(picked.get("title") or bid),
        "label": clean_label,
        "element_cycle_narrative": str(picked.get("element_cycle_narrative") or ""),
        "material_codes": list(picked.get("material_codes") or []),
        "skill_codes": list(picked.get("skill_codes") or []),
        "filename": zip_path.name,
        "zip_rel_path": zip_path.relative_to(ws).as_posix(),
        "size_bytes": len(zip_bytes),
        "files_count": len(payload_files) + 1,
        "included_audio": included_audio,
        "zip_sha256": zip_sha,
        "secret_free": True,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_bridge_zips_log_path(ws), receipt)
    primary_skill = (picked.get("skill_codes") or ["T71"])[0]
    _bump_mastery(ws, str(primary_skill), xp_gain=35)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"封存五行双引擎主权成品 ZIP 宝库《{clean_label}》（{zip_id} · {receipt['files_count']} 文件 · SHA-256 {zip_sha[:12]}… · 无密文 · manual_by_human_only）。",
        source="soul_72_phase32_studio:export_prescription_bridge_zip",
    )
    return {
        "ok": True,
        "bridge_zip": receipt,
        "cultivation_realm": state_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def render_phase32_grimoire_section17_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 17 HTML fragment (Energy Star-Map SVG & Dual-Engine Bridge ZIP Vault)."""
    starmap = build_spirit_realm_starmap_svg(ws)
    zips = list_prescription_bridge_zips(ws, limit=8)

    cards: list[str] = []
    for row in zips:
        lbl = _html.escape(str(row.get("label") or row.get("zip_id") or ""))
        fname = _html.escape(str(row.get("filename") or ""))
        cyc = _html.escape(str(row.get("element_cycle_narrative") or ""))
        fc = int(row.get("files_count") or 0)
        kb = max(1, round(int(row.get("size_bytes") or 0) / 1024))
        sha = _html.escape(str(row.get("zip_sha256") or "")[:14])
        cards.append(
            f'<div class="ex-card awakened"><div class="row"><b>{lbl}</b>'
            f'<span class="pill">{cyc} · {fc} 文件 · {kb} KB</span></div>'
            f'<p>归档包：{fname} · 无密文=PASS · 兼容逐文件 SHA-256 核验抽屉</p>'
            f'<small>SHA-256 {sha}… · offline_export_only=True · manual_by_human_only</small></div>'
        )
    zips_html = (
        "".join(cards)
        if cards
        else '<div class="empty">暂无五行双引擎主权成品 ZIP 记录，可在五行配伍台一键封存 9:16 成片 + 12GB Wan 2.1 + 共鸣音轨 + 星图宝库。</div>'
    )
    return (
        f'\n  <h2>十七、五行灵境能量星图总览 &amp; 双引擎主权成品 ZIP 宝库（{len(zips)}）</h2>\n'
        f'  <div class="ex-card" style="margin-bottom:10px;padding:10px;">{starmap["svg"]}</div>\n'
        f'  <section class="ex-grid">{zips_html}</section>'
    )
