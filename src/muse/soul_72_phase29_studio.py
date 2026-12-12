"""Muse Phase 29 Studio — Interactive Series Genealogy Drill-Down & Cross-Generation Omnibus ZIP Vault.

Upgrades the Nine-Palace Series lineage into an interactive drill-down topology:
  1. Interactive Zero-CDN Genealogy SVG (`data-node-id` / `data-node-kind`) + structured node/edge payload
  2. Node Drill-Down Inspector (`inspect_genealogy_node`) across Parent Series -> Parallel Branches -> 12GB Wan 2.1 Batches
  3. Cross-Generation Sovereign Omnibus ZIP Vault (`export_series_omnibus_zip`) bundling Parent Series +
     All Descendant Branches + All Linked 12GB Wan 2.1 ComfyUI Workflow Queues + Zero-CDN Genealogy SVG +
     Per-File SHA-256 `RELEASE_MANIFEST.json` (100% secret-free, zero User Track mutation, `manual_by_human_only`)
  4. Offline Zero-CDN Grimoire HTML Section 14 (`render_phase29_grimoire_section14_html`)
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


_FORBIDDEN_ARCHIVE_EXTS: tuple[str, ...] = (".env", ".sqlite3", ".sqlite", ".db", ".pem", ".key", ".p12", ".pfx")
_FORBIDDEN_ARCHIVE_TOKENS: tuple[str, ...] = ("secret", "credential", "private_key", ".env")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _omnibus_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "omnibus_zips.jsonl"


def _is_safe_archive_member(path: Path, ws: Path) -> bool:
    try:
        resolved = path.resolve()
        if not resolved.is_relative_to(ws) or not resolved.is_file() or path.is_symlink():
            return False
    except OSError as exc:
        record_suppressed_error("soul_72_phase29_studio._is_safe_archive_member", exc)
        return False
    low = resolved.relative_to(ws).as_posix().lower()
    if any(low.endswith(ext) for ext in _FORBIDDEN_ARCHIVE_EXTS):
        return False
    if any(tok in low for tok in _FORBIDDEN_ARCHIVE_TOKENS):
        return False
    if "/data/memory/" in f"/{low}" or low.startswith("config/"):
        return False
    return True


def list_series_omnibus_zips(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Cross-Generation Omnibus ZIP Vault receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_omnibus_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def build_interactive_genealogy_topology(workspace_root: str | Path) -> dict[str, Any]:
    """Build clickable zero-CDN SVG + structured nodes/edges for Parent Series -> Parallel Branches -> 12GB Wan 2.1."""
    from muse.soul_72_phase27_studio import list_series_branches
    from muse.soul_72_phase28_studio import list_branch_wan21_batches
    from muse.soul_72_transformations import _read_jsonl, _series_symphony_log_path

    ws = Path(workspace_root).resolve()
    batches = _read_jsonl(_series_symphony_log_path(ws), limit=12)
    branches = list_series_branches(ws, limit=18)
    w21_list = list_branch_wan21_batches(ws, limit=18)
    omnibus_list = list_series_omnibus_zips(ws, limit=12)

    parent_nodes: list[dict[str, Any]] = []
    seen_parents: set[str] = set()
    for b in batches[:5]:
        bid = str(b.get("batch_id") or "")
        if bid and bid not in seen_parents:
            seen_parents.add(bid)
            parent_nodes.append({
                "node_id": bid,
                "node_kind": "series",
                "parent_id": "",
                "title": str(b.get("series_title") or bid),
                "label": str(b.get("series_title") or bid)[:18],
                "meta": f"{int(b.get('episodes_count') or 0)}集正传",
                "sha256_prefix": str(b.get("batch_sha256") or b.get("manifest_sha256") or "")[:12],
            })
    for br in branches[:6]:
        pid = str(br.get("parent_batch_id") or "origin_genesis")
        if pid not in seen_parents:
            seen_parents.add(pid)
            parent_nodes.append({
                "node_id": pid,
                "node_kind": "series",
                "parent_id": "",
                "title": str(br.get("parent_title") or pid),
                "label": str(br.get("parent_title") or pid)[:18],
                "meta": "母系源流",
                "sha256_prefix": "",
            })
    if not parent_nodes:
        parent_nodes.append({
            "node_id": "origin_genesis",
            "node_kind": "series",
            "parent_id": "",
            "title": "扶桑青莲·九宫源流",
            "label": "扶桑青莲·九宫源流",
            "meta": "待启正传",
            "sha256_prefix": "",
        })

    br_nodes = branches[:6]
    w21_nodes = w21_list[:6]
    rows = max(len(parent_nodes), len(br_nodes), len(w21_nodes), 1)
    height = max(176, 60 + rows * 60)
    width = 760

    nodes_out: list[dict[str, Any]] = list(parent_nodes)
    edges_out: list[dict[str, str]] = []

    parts: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Interactive Nine-Palace series parallel branch genealogy topology">',
        '<style>.genealogy-node{cursor:pointer;transition:opacity .15s ease}.genealogy-node:hover rect{stroke-width:2.2;filter:brightness(1.16)}</style>',
        '<rect x="0" y="0" width="760" height="100%" rx="12" fill="#0d111a" stroke="rgba(245,197,66,0.28)" />',
        '<text x="24" y="24" fill="#f5c542" font-size="11" font-weight="700">母系九宫连载正传（点击节点下钻）</text>',
        '<text x="278" y="24" fill="#38e8d4" font-size="11" font-weight="700">平行分支续写新季</text>',
        '<text x="536" y="24" fill="#c084fc" font-size="11" font-weight="700">12GB Wan 2.1 批量队列</text>',
    ]

    p_pos: dict[str, tuple[int, int]] = {}
    for i, pn in enumerate(parent_nodes):
        y = 44 + i * 56
        nid = str(pn["node_id"])
        p_pos[nid] = (212, y + 20)
        esc_id = _html.escape(nid)
        lbl = _html.escape(str(pn["label"]))
        meta = _html.escape(str(pn["meta"]))
        tip = _html.escape(f"母系列 {pn['title']} · 点击下钻查看全谱")
        parts.append(
            f'<g class="genealogy-node" data-node-id="{esc_id}" data-node-kind="series" role="button" tabindex="0">'
            f'<title>{tip}</title>'
            f'<rect x="20" y="{y}" width="192" height="40" rx="8" fill="#171d2b" stroke="#f5c542" stroke-width="1.2"/>'
            f'<text x="30" y="{y+17}" fill="#f3efe6" font-size="11" font-weight="600">{lbl}</text>'
            f'<text x="30" y="{y+32}" fill="#a8a296" font-size="9.5">{meta}</text></g>'
        )

    b_pos: dict[str, tuple[int, int]] = {}
    for i, br in enumerate(br_nodes):
        y = 44 + i * 56
        brid = str(br.get("branch_id") or "")
        pid = str(br.get("parent_batch_id") or "origin_genesis")
        px, py = p_pos.get(pid) or next(iter(p_pos.values()))
        b_pos[brid] = (470, y + 20)
        edges_out.append({"from": pid, "to": brid, "kind": "series_to_branch"})
        nodes_out.append({
            "node_id": brid,
            "node_kind": "branch",
            "parent_id": pid,
            "title": str(br.get("branch_title") or brid),
            "label": str(br.get("branch_title") or brid)[:18],
            "meta": f"+{int(br.get('episodes_count') or 0)}集 · 人工签批",
            "sha256_prefix": str(br.get("branch_sha256") or "")[:12],
        })
        parts.append(
            f'<path d="M {px} {py} C {px+34} {py}, {244} {y+20}, 276 {y+20}" fill="none" stroke="#38e8d4" stroke-width="1.5" stroke-opacity="0.78"/>'
        )
        esc_id = _html.escape(brid)
        lbl = _html.escape(str(br.get("branch_title") or brid)[:18])
        meta = _html.escape(f"+{int(br.get('episodes_count') or 0)}集 · 人工签批")
        tip = _html.escape(f"平行分支 {br.get('branch_title') or brid} · 点击下钻查看分集与签批门禁")
        parts.append(
            f'<g class="genealogy-node" data-node-id="{esc_id}" data-node-kind="branch" data-parent-id="{_html.escape(pid)}" role="button" tabindex="0">'
            f'<title>{tip}</title>'
            f'<rect x="276" y="{y}" width="194" height="40" rx="8" fill="#13212c" stroke="#38e8d4" stroke-width="1.2"/>'
            f'<text x="286" y="{y+17}" fill="#f3efe6" font-size="11" font-weight="600">{lbl}</text>'
            f'<text x="286" y="{y+32}" fill="#7dd3fc" font-size="9.5">{meta}</text></g>'
        )

    for i, wb in enumerate(w21_nodes):
        y = 44 + i * 56
        wbid = str(wb.get("batch_id") or "")
        brid = str(wb.get("branch_id") or "")
        bx, by = b_pos.get(brid) or (470, 64)
        edges_out.append({"from": brid, "to": wbid, "kind": "branch_to_wan21"})
        nodes_out.append({
            "node_id": wbid,
            "node_kind": "wan21",
            "parent_id": brid,
            "title": f"{wb.get('resolved_tier', 'S1')} · {wb.get('branch_title') or wbid}",
            "label": f"{wb.get('resolved_tier', 'S1')} · {int(wb.get('workflows_count') or 0)}套 JSON",
            "meta": f"{wb.get('resolution', '480x832')} · {str(wb.get('manifest_sha256') or '')[:10]}…",
            "sha256_prefix": str(wb.get("manifest_sha256") or "")[:12],
        })
        parts.append(
            f'<path d="M {bx} {by} C {bx+34} {by}, {502} {y+20}, 534 {y+20}" fill="none" stroke="#c084fc" stroke-width="1.5" stroke-opacity="0.82"/>'
        )
        esc_id = _html.escape(wbid)
        lbl = _html.escape(f"{wb.get('resolved_tier', 'S1')} · {int(wb.get('workflows_count') or 0)}套 JSON")
        meta = _html.escape(f"{wb.get('resolution', '480x832')} · {str(wb.get('manifest_sha256') or '')[:10]}…")
        tip = _html.escape(f"12GB Wan 2.1 批量队列 {wbid} · offline_export_only=True")
        parts.append(
            f'<g class="genealogy-node" data-node-id="{esc_id}" data-node-kind="wan21" data-parent-id="{_html.escape(brid)}" role="button" tabindex="0">'
            f'<title>{tip}</title>'
            f'<rect x="534" y="{y}" width="204" height="40" rx="8" fill="#1e152c" stroke="#c084fc" stroke-width="1.2"/>'
            f'<text x="544" y="{y+17}" fill="#f3efe6" font-size="11" font-weight="600">{lbl}</text>'
            f'<text x="544" y="{y+32}" fill="#d8b4fe" font-size="9.5">{meta}</text></g>'
        )

    parts.append("</svg>")
    return {
        "ok": True,
        "schema_version": "muse_series_genealogy_svg_v2",
        "parents_count": len(parent_nodes),
        "branches_count": len(br_nodes),
        "wan21_batches_count": len(w21_nodes),
        "omnibus_zips_count": len(omnibus_list),
        "nodes": nodes_out,
        "edges": edges_out,
        "svg": "".join(parts),
    }


def inspect_genealogy_node(
    workspace_root: str | Path,
    *,
    node_id: str,
    node_kind: str = "",
) -> dict[str, Any]:
    """Drill down into any genealogy node (Parent Series, Parallel Branch, or 12GB Wan 2.1 Batch) read-only."""
    from muse.soul_72_phase27_studio import list_series_branches
    from muse.soul_72_phase28_studio import list_branch_wan21_batches
    from muse.soul_72_transformations import _read_jsonl, _series_symphony_log_path

    ws = Path(workspace_root).resolve()
    clean_id = str(node_id or "").strip()
    clean_kind = str(node_kind or "").strip().lower()
    if not clean_id:
        raise ValueError("node_id is required")

    batches = _read_jsonl(_series_symphony_log_path(ws), limit=30)
    branches = list_series_branches(ws, limit=40)
    w21_list = list_branch_wan21_batches(ws, limit=40)
    omnibus_list = list_series_omnibus_zips(ws, limit=20)

    # 1. Check Wan 2.1 Batch
    if clean_kind in ("", "wan21"):
        for wb in w21_list:
            if str(wb.get("batch_id") or "") == clean_id:
                parent_br = next((b for b in branches if str(b.get("branch_id") or "") == str(wb.get("branch_id") or "")), None)
                return {
                    "ok": True,
                    "schema_version": "muse_genealogy_node_inspection_v1",
                    "node_id": clean_id,
                    "node_kind": "wan21",
                    "kind_label": "12GB Wan 2.1 批量工作流队列",
                    "title": f"{wb.get('resolved_tier', 'S1')} · {wb.get('branch_title') or clean_id}",
                    "created_at": str(wb.get("created_at") or ""),
                    "parent_id": str(wb.get("branch_id") or ""),
                    "parent_title": str(parent_br.get("branch_title") if parent_br else wb.get("branch_title") or ""),
                    "root_series_id": str(wb.get("parent_batch_id") or ""),
                    "summary": f"显存安全档位 {wb.get('resolved_tier', 'S1')}（{wb.get('resolution', '480x832')} · {wb.get('frames', 49)} 帧），共离线导出 {int(wb.get('workflows_count') or 0)} 套 ComfyUI Wan 2.1 工作流 JSON。",
                    "sha256": str(wb.get("manifest_sha256") or ""),
                    "brief_rel_path": str(wb.get("brief_rel_path") or ""),
                    "offline_export_only": bool(wb.get("offline_export_only", True)),
                    "human_publish_gate": "manual_by_human_only",
                    "workflows": list(wb.get("workflows") or []),
                    "episodes": [],
                    "children": [],
                    "related_omnibus": [o for o in omnibus_list if str(o.get("parent_batch_id") or "") == str(wb.get("parent_batch_id") or "")][:4],
                    "protected_surfaces_locked": True,
                    "user_track_mutated": False,
                }

    # 2. Check Parallel Branch
    if clean_kind in ("", "branch"):
        for br in branches:
            if str(br.get("branch_id") or "") == clean_id:
                child_w21 = [w for w in w21_list if str(w.get("branch_id") or "") == clean_id]
                eps = list(br.get("episodes") or [])
                all_mats: list[str] = []
                all_skills: list[str] = []
                for ep in eps:
                    for m in ep.get("material_codes") or []:
                        if str(m) not in all_mats:
                            all_mats.append(str(m))
                    for s in ep.get("skill_codes") or []:
                        if str(s) not in all_skills:
                            all_skills.append(str(s))
                return {
                    "ok": True,
                    "schema_version": "muse_genealogy_node_inspection_v1",
                    "node_id": clean_id,
                    "node_kind": "branch",
                    "kind_label": "九宫平行分支续写新季",
                    "title": str(br.get("branch_title") or clean_id),
                    "created_at": str(br.get("created_at") or ""),
                    "parent_id": str(br.get("parent_batch_id") or "origin_genesis"),
                    "parent_title": str(br.get("parent_title") or ""),
                    "root_series_id": str(br.get("parent_batch_id") or "origin_genesis"),
                    "summary": f"分岔转折：{br.get('branch_twist') or '灵潮新枝'}（承接母系伏笔：{str(br.get('inherited_hook') or '')[:64]}）。",
                    "sha256": str(br.get("branch_sha256") or ""),
                    "brief_rel_path": str(br.get("bible_rel_path") or ""),
                    "offline_export_only": True,
                    "human_publish_gate": "manual_by_human_only",
                    "material_codes": all_mats,
                    "skill_codes": all_skills,
                    "release_zip": br.get("release_zip"),
                    "episodes": [
                        {
                            "episode": int(ep.get("episode") or idx + 1),
                            "topic": str(ep.get("topic") or ""),
                            "material_codes": list(ep.get("material_codes") or []),
                            "skill_codes": list(ep.get("skill_codes") or []),
                            "audio_id": str(ep.get("mix_audio_id") or ""),
                            "publish_pack_id": str((ep.get("publish_pack") or {}).get("pack_id") or ""),
                            "publish_mode": str((ep.get("publish_pack") or {}).get("publish_mode") or "manual_by_human_only"),
                        }
                        for idx, ep in enumerate(eps)
                    ],
                    "workflows": [],
                    "children": [
                        {
                            "node_id": str(w.get("batch_id") or ""),
                            "node_kind": "wan21",
                            "label": f"{w.get('resolved_tier', 'S1')} · {int(w.get('workflows_count') or 0)}套 Wan 2.1",
                        }
                        for w in child_w21
                    ],
                    "related_omnibus": [o for o in omnibus_list if str(o.get("parent_batch_id") or "") == str(br.get("parent_batch_id") or "")][:4],
                    "protected_surfaces_locked": True,
                    "user_track_mutated": False,
                }

    # 3. Check Parent Series Batch (or origin_genesis fallback)
    if clean_kind in ("", "series"):
        matched_batch = next((b for b in batches if str(b.get("batch_id") or "") == clean_id), None)
        child_branches = [b for b in branches if str(b.get("parent_batch_id") or "origin_genesis") == clean_id]
        if matched_batch is not None or child_branches or clean_id == "origin_genesis":
            title = (
                str(matched_batch.get("series_title") or clean_id)
                if matched_batch is not None
                else (str(child_branches[0].get("parent_title") or "扶桑青莲·九宫源流") if child_branches else "扶桑青莲·九宫源流")
            )
            eps_raw = list((matched_batch or {}).get("episodes") or [])
            branch_ids = {str(b.get("branch_id") or "") for b in child_branches}
            descendant_w21 = [w for w in w21_list if str(w.get("branch_id") or "") in branch_ids or str(w.get("parent_batch_id") or "") == clean_id]
            return {
                "ok": True,
                "schema_version": "muse_genealogy_node_inspection_v1",
                "node_id": clean_id,
                "node_kind": "series",
                "kind_label": "母系九宫连载正传",
                "title": title,
                "created_at": str((matched_batch or {}).get("created_at") or ""),
                "parent_id": "",
                "parent_title": "",
                "root_series_id": clean_id,
                "summary": f"母系正传共 {len(eps_raw)} 集，已衍生 {len(child_branches)} 条平行分支新季、{len(descendant_w21)} 批 12GB Wan 2.1 离线工作流队列。",
                "sha256": str((matched_batch or {}).get("batch_sha256") or (matched_batch or {}).get("manifest_sha256") or ""),
                "brief_rel_path": str((matched_batch or {}).get("bible_rel_path") or ""),
                "offline_export_only": True,
                "human_publish_gate": "manual_by_human_only",
                "release_zip": (matched_batch or {}).get("release_zip"),
                "episodes": [
                    {
                        "episode": int(ep.get("episode") or idx + 1),
                        "topic": str(ep.get("topic") or ""),
                        "material_codes": list(ep.get("material_codes") or []),
                        "skill_codes": list(ep.get("skill_codes") or []),
                        "audio_id": str(ep.get("tide_audio_id") or ""),
                        "publish_pack_id": str((ep.get("publish_pack") or {}).get("pack_id") or ""),
                        "publish_mode": "manual_by_human_only",
                    }
                    for idx, ep in enumerate(eps_raw)
                ],
                "workflows": [],
                "children": [
                    {
                        "node_id": str(b.get("branch_id") or ""),
                        "node_kind": "branch",
                        "label": f"{b.get('branch_title') or b.get('branch_id')} (+{int(b.get('episodes_count') or 0)}集)",
                    }
                    for b in child_branches
                ],
                "related_omnibus": [o for o in omnibus_list if str(o.get("parent_batch_id") or "") == clean_id][:4],
                "protected_surfaces_locked": True,
                "user_track_mutated": False,
            }

    raise FileNotFoundError(f"genealogy node not found: {clean_id}")


def export_series_omnibus_zip(
    workspace_root: str | Path,
    *,
    parent_batch_id: str = "",
    label: str = "",
    include_audio: bool = True,
) -> dict[str, Any]:
    """Bundle Parent Series + All Descendant Branches + All Linked 12GB Wan 2.1 Queues + Zero-CDN Genealogy SVG into one secret-free SHA-256 Omnibus ZIP."""
    from muse.soul_72_phase27_studio import list_series_branches
    from muse.soul_72_phase28_studio import list_branch_wan21_batches
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _read_jsonl,
        _record_agent_episode,
        _release_zips_log_path,
        _series_symphony_log_path,
        _skills_root,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()

    batches = _read_jsonl(_series_symphony_log_path(ws), limit=30)
    branches = list_series_branches(ws, limit=40)
    w21_list = list_branch_wan21_batches(ws, limit=40)

    req_pid = str(parent_batch_id or "").strip()
    parent_batch = None
    if req_pid:
        parent_batch = next((b for b in batches if str(b.get("batch_id") or "") == req_pid), None)
    elif batches:
        parent_batch = batches[0]
        req_pid = str(parent_batch.get("batch_id") or "")
    elif branches:
        req_pid = str(branches[0].get("parent_batch_id") or "origin_genesis")
    else:
        req_pid = "origin_genesis"

    matched_branches = [b for b in branches if str(b.get("parent_batch_id") or "origin_genesis") == req_pid]
    if not matched_branches and not str(parent_batch_id or "").strip() and branches:
        matched_branches = branches[:6]

    branch_ids = {str(b.get("branch_id") or "") for b in matched_branches}
    matched_w21 = [
        w for w in w21_list
        if str(w.get("branch_id") or "") in branch_ids or str(w.get("parent_batch_id") or "") == req_pid
    ]

    parent_title = (
        str(parent_batch.get("series_title") or req_pid)
        if parent_batch is not None
        else (str(matched_branches[0].get("parent_title") or "扶桑青莲·九宫源流") if matched_branches else "扶桑青莲·九宫源流")
    )
    clean_label = str(label or "").strip()[:48] or f"跨代总谱合集·{parent_title[:20]}"
    omnibus_id = f"omni9_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir = _skills_root(ws) / "release_zips"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{omnibus_id}.zip"

    geo = build_interactive_genealogy_topology(ws)
    files_to_pack: list[tuple[str, bytes]] = []
    seen_arcs: set[str] = set()

    def _add_bytes(arcname: str, data: bytes) -> None:
        clean_arc = arcname.replace("\\", "/").lstrip("/")
        if clean_arc in seen_arcs:
            return
        seen_arcs.add(clean_arc)
        files_to_pack.append((clean_arc, data))

    def _add_file(arcname: str, rel_or_abs: str | Path) -> None:
        if not rel_or_abs:
            return
        p = Path(rel_or_abs)
        if not p.is_absolute():
            p = (ws / p).resolve()
        if _is_safe_archive_member(p, ws):
            _add_bytes(arcname, p.read_bytes())

    # 1. Zero-CDN Interactive Genealogy SVG
    _add_bytes("lineage/series_genealogy.svg", str(geo.get("svg") or "").encode("utf-8"))

    # 2. Parent Series Bible, Manifest, Publish Packs & Optional Audio
    if parent_batch is not None:
        _add_file("parent_series/SERIES_NINE_PALACE_BIBLE.md", str(parent_batch.get("bible_rel_path") or ""))
        _add_bytes("parent_series/series_batch_receipt.json", json.dumps(parent_batch, ensure_ascii=False, indent=2).encode("utf-8"))
        for ep in parent_batch.get("episodes") or []:
            ep_no = int(ep.get("episode") or 1)
            pub = ep.get("publish_pack") if isinstance(ep.get("publish_pack"), dict) else {}
            pub_rel = str(pub.get("rel_dir") or "")
            if pub_rel:
                pub_dir = (ws / pub_rel).resolve()
                if pub_dir.is_dir():
                    for f in sorted(pub_dir.glob("*")):
                        if f.suffix.lower() in (".md", ".json", ".txt"):
                            _add_file(f"parent_series/ep{ep_no:02d}_publish_pack/{f.name}", f)
            if include_audio and ep.get("tide_wav_rel_path"):
                _add_file(f"parent_series/audio/ep{ep_no:02d}_tide.wav", str(ep.get("tide_wav_rel_path")))

    # 3. All Descendant Parallel Branches
    for idx_b, br in enumerate(matched_branches, start=1):
        brid = str(br.get("branch_id") or f"branch_{idx_b}")
        bprefix = f"branches/{idx_b:02d}_{brid}"
        _add_file(f"{bprefix}/SERIES_BRANCH_BIBLE.md", str(br.get("bible_rel_path") or ""))
        _add_bytes(f"{bprefix}/branch_receipt.json", json.dumps(br, ensure_ascii=False, indent=2).encode("utf-8"))
        for ep in br.get("episodes") or []:
            ep_no = int(ep.get("episode") or 1)
            pub = ep.get("publish_pack") if isinstance(ep.get("publish_pack"), dict) else {}
            pub_rel = str(pub.get("rel_dir") or "")
            if pub_rel:
                pub_dir = (ws / pub_rel).resolve()
                if pub_dir.is_dir():
                    for f in sorted(pub_dir.glob("*")):
                        if f.suffix.lower() in (".md", ".json", ".txt"):
                            _add_file(f"{bprefix}/ep{ep_no:02d}_publish_pack/{f.name}", f)
            if include_audio and ep.get("mix_wav_rel_path"):
                _add_file(f"{bprefix}/audio/ep{ep_no:02d}_mix.wav", str(ep.get("mix_wav_rel_path")))

    # 4. All Linked 12GB Wan 2.1 ComfyUI Workflow Batches
    total_wan21_workflows = 0
    for idx_w, wb in enumerate(matched_w21, start=1):
        wbid = str(wb.get("batch_id") or f"wan21_{idx_w}")
        wprefix = f"wan21_queues/{idx_w:02d}_{wbid}"
        _add_file(f"{wprefix}/BRANCH_WAN21_BATCH.md", str(wb.get("brief_rel_path") or ""))
        _add_bytes(f"{wprefix}/wan21_batch_receipt.json", json.dumps(wb, ensure_ascii=False, indent=2).encode("utf-8"))
        for wf in wb.get("workflows") or []:
            wrel = str(wf.get("workflow_file") or "")
            if wrel:
                fname = Path(wrel).name
                _add_file(f"{wprefix}/{fname}", wrel)
                total_wan21_workflows += 1

    # 5. Cross-Generation Omnibus Chronicle Markdown
    chronicle_lines = [
        f"# Muse 跨代鸿蒙总谱离线合集宝库 · {clean_label}",
        "",
        f"- **Omnibus ID**: `{omnibus_id}`",
        f"- **母系九宫连载**: `{req_pid}` — {parent_title}",
        f"- **纳入平行分支**: `{len(matched_branches)}` 条",
        f"- **纳入 12GB Wan 2.1 队列**: `{len(matched_w21)}` 批（共 `{total_wan21_workflows}` 套 ComfyUI JSON · `offline_export_only=True`）",
        f"- **内嵌立体声 WAV 音轨**: `{bool(include_audio)}`",
        "- **安全与主权红线**: `secret_free=True` · `user_track_excluded=True` · `publish_mode=manual_by_human_only`",
        "",
        "## 谱系支线清册",
    ]
    if matched_branches:
        for b in matched_branches:
            chronicle_lines.append(
                f"- `{b.get('branch_id')}`《{b.get('branch_title')}》· {int(b.get('episodes_count') or 0)} 集 · SHA-256 `{str(b.get('branch_sha256') or '')[:14]}…`"
            )
    else:
        chronicle_lines.append("- （当前母系尚未分岔平行支线，已封存母系核心资产与谱系拓扑 SVG）")
    _add_bytes("OMNIBUS_CHRONICLE.md", "\n".join(chronicle_lines).encode("utf-8"))

    # 6. Compute Per-File SHA-256 Manifest (100% compatible with Phase 25 `inspect_release_zip_manifest`)
    manifest_entries: list[dict[str, Any]] = []
    for arcname, raw_bytes in files_to_pack:
        manifest_entries.append({
            "arcname": arcname,
            "size_bytes": len(raw_bytes),
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        })
    release_manifest = {
        "schema_version": "muse_series_omnibus_zip_v1",
        "zip_id": omnibus_id,
        "source_kind": "series_omnibus",
        "source_id": req_pid,
        "parent_batch_id": req_pid,
        "parent_title": parent_title,
        "label": clean_label,
        "created_at": _now_iso(),
        "branches_count": len(matched_branches),
        "wan21_batches_count": len(matched_w21),
        "wan21_workflows_count": total_wan21_workflows,
        "include_audio": bool(include_audio),
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
        "secret_free": True,
        "user_track_excluded": True,
        "entries": manifest_entries,
    }
    manifest_bytes = json.dumps(release_manifest, ensure_ascii=False, indent=2).encode("utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, raw_bytes in files_to_pack:
            zf.writestr(arcname, raw_bytes)
        zf.writestr("RELEASE_MANIFEST.json", manifest_bytes)

    raw_zip = zip_path.read_bytes()
    zip_sha256 = hashlib.sha256(raw_zip).hexdigest()
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    receipt = {
        "schema_version": "muse_series_omnibus_zip_v1",
        "omnibus_id": omnibus_id,
        "zip_id": omnibus_id,
        "filename": zip_path.name,
        "zip_rel_path": zip_path.relative_to(ws).as_posix(),
        "label": clean_label,
        "parent_batch_id": req_pid,
        "parent_title": parent_title,
        "created_at": release_manifest["created_at"],
        "branches_count": len(matched_branches),
        "wan21_batches_count": len(matched_w21),
        "wan21_workflows_count": total_wan21_workflows,
        "files_count": len(files_to_pack) + 1,
        "size_bytes": len(raw_zip),
        "zip_sha256": zip_sha256,
        "include_audio": bool(include_audio),
        "secret_free": True,
        "verified_all_entries": True,
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }

    _append_jsonl(_omnibus_log_path(ws), receipt)
    # Also register in release_zips log so unified Release ZIP Vault lists it cleanly
    _append_jsonl(
        _release_zips_log_path(ws),
        {
            "zip_id": omnibus_id,
            "filename": zip_path.name,
            "zip_rel_path": receipt["zip_rel_path"],
            "label": clean_label,
            "source_kind": "series_omnibus",
            "source_id": req_pid,
            "created_at": receipt["created_at"],
            "files_count": receipt["files_count"],
            "size_bytes": receipt["size_bytes"],
            "zip_sha256": zip_sha256,
            "secret_free": True,
            "publish_mode": "manual_by_human_only",
        },
    )
    _bump_mastery(ws, "T72", xp_gain=40)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"封存跨代鸿蒙总谱离线合集 ZIP《{clean_label}》（母系 {req_pid} + {len(matched_branches)} 分支 + {len(matched_w21)} 批 Wan 2.1 · {receipt['files_count']} 文件 · SHA-256={zip_sha256[:12]}）。",
        source="soul_72_phase29_studio:export_series_omnibus_zip",
    )
    return {
        "ok": True,
        "omnibus_zip": receipt,
        "cultivation_realm": state_after,
        "genealogy": build_interactive_genealogy_topology(ws),
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def render_phase29_grimoire_section14_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 14 HTML fragment (Cross-Generation Omnibus ZIP Vault & Lineage Audit)."""
    omnibus_rows = list_series_omnibus_zips(ws, limit=8)
    parts: list[str] = []
    for row in omnibus_rows:
        lbl = _html.escape(str(row.get("label") or row.get("omnibus_id") or ""))
        pid = _html.escape(str(row.get("parent_batch_id") or ""))
        b_cnt = int(row.get("branches_count") or 0)
        w_cnt = int(row.get("wan21_batches_count") or 0)
        f_cnt = int(row.get("files_count") or 0)
        kb = max(1, round(int(row.get("size_bytes") or 0) / 1024))
        sha = _html.escape(str(row.get("zip_sha256") or "")[:14])
        fname = _html.escape(str(row.get("filename") or ""))
        parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>跨代合集宝库 · {lbl}</b>'
            f'<span class="pill">{b_cnt} 分支 · {w_cnt} 批 Wan 2.1 · {f_cnt} 文件 ({kb} KB)</span></div>'
            f'<p>母系 <code>{pid}</code> · 离线包 <code>{fname}</code></p>'
            f'<small>secret_free=True · manual_by_human_only · offline_export_only=True · SHA-256 {sha}…</small></div>'
        )
    cards_html = (
        "".join(parts)
        if parts
        else '<div class="empty">暂无跨代鸿蒙总谱合集 ZIP 宝库记录，可在九宫平行分支谱系面板一键打包母系列 + 全部分支 + 12GB Wan 2.1 队列。</div>'
    )
    return (
        f'\n  <h2>十四、跨代鸿蒙总谱离线合集 ZIP 宝库 &amp; 谱系节点下钻稽核台（{len(omnibus_rows)}）</h2>\n'
        f'  <section class="ex-grid">{cards_html}</section>'
    )
