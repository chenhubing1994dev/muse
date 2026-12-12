"""Phase 28 modular engines for Muse 72 Transformations:
- Real-Time SSE Nine-Palace Parallel Branch Continuation Stream (`iter_series_branch_stream_events`, `stream_series_branch_sse`)
- Branch Multi-Episode 12GB Wan 2.1 ComfyUI Workflow Batch Exporter (`export_branch_wan21_batch`, `list_branch_wan21_batches`)
- Zero-CDN Interactive Series Genealogy Topology SVG & Offline Grimoire Section 13 Renderer (`build_series_genealogy_svg`, `render_phase28_grimoire_section13_html`)
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from muse.error_journal import record_suppressed_error


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _branch_wan21_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root
    return _skills_root(ws) / "branch_wan21_batches.jsonl"


def list_branch_wan21_batches(workspace_root: str | Path, *, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent Nine-Palace Parallel Branch -> 12GB Wan 2.1 Workflow batch exports (read-only)."""
    from muse.soul_72_transformations import _read_jsonl
    ws = Path(workspace_root).resolve()
    return _read_jsonl(_branch_wan21_log_path(ws), limit=max(1, min(100, int(limit or 20))))


def _tier_specs(tier: str) -> tuple[str, int, int, int]:
    t = str(tier or "S1").strip().upper()
    if t == "S3":
        return "S3", 720, 1280, 81
    if t == "S2":
        return "S2", 576, 1024, 65
    if t == "S0":
        return "S0", 480, 832, 33
    return "S1", 480, 832, 49


def export_branch_wan21_batch(
    workspace_root: str | Path,
    *,
    branch_id: str = "",
    tier: str = "",
    prompt_note: str = "",
) -> dict[str, Any]:
    """Export safe 12GB RX 6750 GRE ComfyUI Wan 2.1 workflow JSON files for every episode in a Nine-Palace parallel branch (Phase 28)."""
    from muse.soul_72_phase27_studio import branch_series_nine_palace, list_series_branches
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _material_lookup,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )
    from muse.vram_pipeline_orchestrator import probe_vram_ecosystem

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    branches = list_series_branches(ws, limit=30)
    req_id = str(branch_id or "").strip()
    target_br = next((b for b in branches if str(b.get("branch_id") or "") == req_id), None) if req_id else (branches[0] if branches else None)
    if target_br is None:
        fresh = branch_series_nine_palace(ws, episodes=2, auto_package_zip=False)
        target_br = fresh["series_branch"]

    vram_probe = probe_vram_ecosystem(ws)
    rec_tier = str(tier or vram_probe.get("recommended_tier") or "S1").strip().upper()
    resolved_tier, width, height, frames = _tier_specs(rec_tier)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_id = f"bwan21_{stamp}_{uuid.uuid4().hex[:6]}"
    bdir = _skills_root(ws) / "branch_wan21" / batch_id
    bdir.mkdir(parents=True, exist_ok=True)

    mat_lookup = _material_lookup(ws)
    clean_note = str(prompt_note or "").strip()[:140]
    br_title = str(target_br.get("branch_title") or "九宫平行分支")
    br_twist = str(target_br.get("branch_twist") or "")
    episodes = list(target_br.get("episodes") or [])

    ep_workflows: list[dict[str, Any]] = []
    md_lines = [
        f"# 九宫平行分支 12GB Wan 2.1 工作流批量导出包 · 《{br_title}》",
        "",
        f"- **批量编号**：`{batch_id}` · **源分支**：`{target_br.get('branch_id')}`",
        f"- **12GB 显存安全档位**：`{resolved_tier}`（`{width}×{height}` · `{frames}` 帧 · 离线安全导出，不启停本机服务）",
        f"- **平行分岔转折**：{br_twist}",
        "",
    ]

    for idx, ep in enumerate(episodes, start=1):
        ep_num = int(ep.get("episode") or ep.get("absolute_episode") or idx)
        ep_topic = str(ep.get("topic") or f"{br_title} 第{ep_num}集")
        ep_mats = [str(c) for c in (ep.get("material_codes") or ["M01", "M05"])]
        ep_skills = [str(c) for c in (ep.get("skill_codes") or ["T20", "T22"])]
        palettes = [str((mat_lookup.get(c) or {}).get("visual_palette") or "") for c in ep_mats]
        palette_str = " | ".join(p for p in palettes if p) or "obsidian emerald gold luminous silk"
        prompt_text = (
            f"Cinematic 9:16 vertical Eastern vitality cyber-mythology shot, {ep_topic}. "
            f"Palette: {palette_str}. Twist: {br_twist[:80]}. "
            f"72-Transformation motifs: {' + '.join(ep_skills)}. "
            f"{clean_note or 'Fluid slow orbital dolly, volumetric morning mist, high-contrast luminous textures, 24fps film grain.'}"
        )
        wf_filename = f"ep{ep_num:02d}_wan21_{resolved_tier.lower()}.json"
        wf_path = bdir / wf_filename
        workflow_payload = {
            "schema_version": "muse_wan21_branch_workflow_v1",
            "batch_id": batch_id,
            "branch_id": str(target_br.get("branch_id") or ""),
            "episode": ep_num,
            "topic": ep_topic,
            "safe_vram_tier": resolved_tier,
            "resolution": f"{width}x{height}",
            "frames": frames,
            "fps": 16,
            "material_codes": ep_mats,
            "skill_codes": ep_skills,
            "positive_prompt": prompt_text,
            "negative_prompt": "blurry, watermark, lowres, oversaturated noise, distorted hands, static slideshow",
            "comfy_graph_stub": {
                "1": {"class_type": "Wan21Loader", "inputs": {"precision": "fp8_e4m3fn", "vram_budget_gb": 12}},
                "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt_text}},
                "3": {"class_type": "EmptyWanLatentVideo", "inputs": {"width": width, "height": height, "length": frames, "batch_size": 1}},
                "4": {"class_type": "KSampler", "inputs": {"steps": 24, "cfg": 6.0, "sampler_name": "uni_pc"}},
            },
            "offline_export_only": True,
        }
        wf_raw = (json.dumps(workflow_payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        wf_path.write_bytes(wf_raw)
        wf_sha = hashlib.sha256(wf_raw).hexdigest()
        wf_rel = wf_path.relative_to(ws).as_posix()
        ep_workflows.append({
            "episode": ep_num,
            "topic": ep_topic,
            "material_codes": ep_mats,
            "skill_codes": ep_skills,
            "workflow_file": wf_rel,
            "bytes": len(wf_raw),
            "sha256": wf_sha,
        })
        md_lines.extend([
            f"## EP{ep_num:02d} · {ep_topic}",
            f"- **工作流文件**：`{wf_rel}`（`{len(wf_raw)} bytes` · SHA-256 `{wf_sha[:14]}…`）",
            f"- **灵材 × 72 变**：`{'+'.join(ep_mats)}` × `{'+'.join(ep_skills)}`",
            "",
        ])

    brief_path = bdir / "BRANCH_WAN21_BATCH.md"
    brief_path.write_text("\n".join(md_lines), encoding="utf-8")

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    batch_rec: dict[str, Any] = {
        "schema_version": "muse_branch_wan21_batch_v1",
        "batch_id": batch_id,
        "created_at": _now_iso(),
        "branch_id": str(target_br.get("branch_id") or ""),
        "branch_title": br_title,
        "parent_batch_id": str(target_br.get("parent_batch_id") or ""),
        "resolved_tier": resolved_tier,
        "resolution": f"{width}x{height}",
        "frames": frames,
        "workflows_count": len(ep_workflows),
        "workflows": ep_workflows,
        "brief_rel_path": brief_path.relative_to(ws).as_posix(),
        "offline_export_only": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    batch_rec["manifest_sha256"] = hashlib.sha256(
        json.dumps(batch_rec, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    (bdir / "branch_wan21_manifest.json").write_text(json.dumps(batch_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _append_jsonl(_branch_wan21_log_path(ws), batch_rec)
    _bump_mastery(ws, "T27", xp_gain=30)
    _record_agent_episode(
        ws,
        f"九宫分支《{br_title[:24]}》批量导出 {len(ep_workflows)} 套 12GB Wan 2.1 安全工作流 JSON（档位 {resolved_tier} {width}×{height} · SHA-256={batch_rec['manifest_sha256'][:12]}）。",
        source="soul_72_phase28_studio:export_branch_wan21_batch",
    )
    return {
        "ok": True,
        "wan21_batch": batch_rec,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def iter_series_branch_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Stream Nine-Palace Series Parallel Branch Continuation via MuseCommander as SSE events."""
    from muse.soul_spark_engine import handle_soul_api

    ws = Path(workspace_root).resolve()
    ep_req = max(2, min(4, int(payload.get("episodes") or 2)))
    yield (
        "meta",
        {
            "parent_batch_id": str(payload.get("parent_batch_id") or "").strip(),
            "branch_title": str(payload.get("branch_title") or payload.get("title") or "").strip(),
            "branch_twist": str(payload.get("branch_twist") or payload.get("twist") or "").strip(),
            "episodes": ep_req,
            "auto_package_zip": bool(payload.get("auto_package_zip", True)),
        },
    )
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/72-series-branch", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "72-series-branch failed"})
        return

    res = body.get("result") or {}
    br = res.get("series_branch") or {}
    for ep_rec in br.get("episodes") or []:
        yield ("episode", {"episode": ep_rec})
    yield (
        "done",
        {
            "ok": True,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
            "series_branch": br,
            "release_zip": res.get("release_zip"),
            "cultivation_realm": res.get("cultivation_realm"),
        },
    )


def stream_series_branch_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a true Server-Sent Events (`text/event-stream`) Nine-Palace Parallel Branch Continuation stream."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for ev_name, data in iter_series_branch_stream_events(workspace_root, payload):
        frame = f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_72_phase28_studio.stream_series_branch_sse.write", exc)
            break
        if ev_name == "episode":
            time.sleep(0.04)


def build_series_genealogy_svg(workspace_root: str | Path) -> dict[str, Any]:
    """Build a deterministic zero-CDN vector SVG genealogy tree linking Series Batches -> Parallel Branches -> 12GB Wan 2.1 Batches."""
    from muse.soul_72_phase27_studio import list_series_branches
    from muse.soul_72_transformations import _read_jsonl, _series_symphony_log_path

    ws = Path(workspace_root).resolve()
    batches = _read_jsonl(_series_symphony_log_path(ws), limit=6)
    branches = list_series_branches(ws, limit=8)
    w21_list = list_branch_wan21_batches(ws, limit=8)

    parent_nodes: list[dict[str, Any]] = []
    seen_parents: set[str] = set()
    for b in batches[:5]:
        bid = str(b.get("batch_id") or "")
        if bid and bid not in seen_parents:
            seen_parents.add(bid)
            parent_nodes.append({
                "id": bid,
                "label": str(b.get("series_title") or bid)[:18],
                "meta": f"{int(b.get('episodes_count') or 0)}集正传",
            })
    for br in branches[:6]:
        pid = str(br.get("parent_batch_id") or "origin_genesis")
        if pid not in seen_parents:
            seen_parents.add(pid)
            parent_nodes.append({
                "id": pid,
                "label": str(br.get("parent_title") or pid)[:18],
                "meta": "母系源流",
            })
    if not parent_nodes:
        parent_nodes.append({"id": "origin_genesis", "label": "扶桑青莲·九宫源流", "meta": "待启正传"})

    br_nodes = branches[:6]
    w21_nodes = w21_list[:6]
    rows = max(len(parent_nodes), len(br_nodes), len(w21_nodes), 1)
    height = max(168, 56 + rows * 60)
    width = 760

    parts: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Nine-Palace series parallel branch genealogy topology">',
        '<rect x="0" y="0" width="760" height="100%" rx="12" fill="#0d111a" stroke="rgba(245,197,66,0.28)" />',
        '<text x="24" y="24" fill="#f5c542" font-size="11" font-weight="700">母系九宫连载正传</text>',
        '<text x="278" y="24" fill="#38e8d4" font-size="11" font-weight="700">平行分支续写新季</text>',
        '<text x="536" y="24" fill="#c084fc" font-size="11" font-weight="700">12GB Wan 2.1 批量队列</text>',
    ]

    p_pos: dict[str, tuple[int, int]] = {}
    for i, pn in enumerate(parent_nodes):
        y = 42 + i * 56
        p_pos[pn["id"]] = (212, y + 20)
        lbl = _html.escape(pn["label"])
        meta = _html.escape(pn["meta"])
        parts.append(
            f'<g><rect x="20" y="{y}" width="192" height="40" rx="8" fill="#171d2b" stroke="#f5c542" stroke-width="1.2"/>'
            f'<text x="30" y="{y+17}" fill="#f3efe6" font-size="11" font-weight="600">{lbl}</text>'
            f'<text x="30" y="{y+32}" fill="#a8a296" font-size="9.5">{meta}</text></g>'
        )

    b_pos: dict[str, tuple[int, int]] = {}
    for i, br in enumerate(br_nodes):
        y = 42 + i * 56
        brid = str(br.get("branch_id") or "")
        pid = str(br.get("parent_batch_id") or "origin_genesis")
        px, py = p_pos.get(pid) or next(iter(p_pos.values()))
        b_pos[brid] = (470, y + 20)
        parts.append(
            f'<path d="M {px} {py} C {px+34} {py}, {244} {y+20}, 276 {y+20}" fill="none" stroke="#38e8d4" stroke-width="1.5" stroke-opacity="0.78"/>'
        )
        lbl = _html.escape(str(br.get("branch_title") or brid)[:18])
        meta = _html.escape(f"+{int(br.get('episodes_count') or 0)}集 · 人工签批")
        parts.append(
            f'<g><rect x="276" y="{y}" width="194" height="40" rx="8" fill="#13212c" stroke="#38e8d4" stroke-width="1.2"/>'
            f'<text x="286" y="{y+17}" fill="#f3efe6" font-size="11" font-weight="600">{lbl}</text>'
            f'<text x="286" y="{y+32}" fill="#7dd3fc" font-size="9.5">{meta}</text></g>'
        )

    for i, wb in enumerate(w21_nodes):
        y = 42 + i * 56
        brid = str(wb.get("branch_id") or "")
        bx, by = b_pos.get(brid) or (470, 62)
        parts.append(
            f'<path d="M {bx} {by} C {bx+34} {by}, {502} {y+20}, 534 {y+20}" fill="none" stroke="#c084fc" stroke-width="1.5" stroke-opacity="0.82"/>'
        )
        lbl = _html.escape(f"{wb.get('resolved_tier', 'S1')} · {int(wb.get('workflows_count') or 0)}套 JSON")
        meta = _html.escape(f"{wb.get('resolution', '480x832')} · {str(wb.get('manifest_sha256') or '')[:10]}…")
        parts.append(
            f'<g><rect x="534" y="{y}" width="204" height="40" rx="8" fill="#1e152c" stroke="#c084fc" stroke-width="1.2"/>'
            f'<text x="544" y="{y+17}" fill="#f3efe6" font-size="11" font-weight="600">{lbl}</text>'
            f'<text x="544" y="{y+32}" fill="#d8b4fe" font-size="9.5">{meta}</text></g>'
        )

    parts.append("</svg>")
    return {
        "ok": True,
        "schema_version": "muse_series_genealogy_svg_v1",
        "parents_count": len(parent_nodes),
        "branches_count": len(br_nodes),
        "wan21_batches_count": len(w21_nodes),
        "svg": "".join(parts),
    }


def render_phase28_grimoire_section13_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 13 HTML fragment (Genealogy SVG Topology & Branch 12GB Wan 2.1 Queue)."""
    geo = build_series_genealogy_svg(ws)
    w21_rows = list_branch_wan21_batches(ws, limit=8)
    w21_parts: list[str] = []
    for wb in w21_rows:
        wt = _html.escape(str(wb.get("branch_title") or ""))
        tier = _html.escape(str(wb.get("resolved_tier") or "S1"))
        res = _html.escape(str(wb.get("resolution") or "480x832"))
        cnt = int(wb.get("workflows_count") or 0)
        sha = _html.escape(str(wb.get("manifest_sha256") or "")[:14])
        brief = _html.escape(str(wb.get("brief_rel_path") or ""))
        w21_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>Wan 2.1 批量 · {wt}</b><span class="pill">{tier} {res} · {cnt}套</span></div>'
            f'<p>离线工作流清单：<code>{brief}</code></p><small>offline_export_only=True · SHA-256 {sha}…</small></div>'
        )
    w21_html = "".join(w21_parts) if w21_parts else '<div class="empty">暂无九宫分支 12GB Wan 2.1 批量工作流记录，可在分支续写工坊一键批量导出。</div>'
    return (
        f'\n  <h2>十三、九宫平行分支谱系拓扑图 &amp; 分支 12GB Wan 2.1 批量工作流队列（{len(w21_rows)}）</h2>\n'
        f'  <section class="ex-card" style="overflow-x:auto;">{geo["svg"]}</section>\n'
        f'  <section class="ex-grid" style="margin-top:10px;">{w21_html}</section>'
    )
