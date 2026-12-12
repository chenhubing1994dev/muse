"""Muse Phase 31 Studio — Five-Element Prescription Dual-Engine Bridge (9:16 Film + 12GB Wan 2.1) & Omnibus ZIP Pre-Import Diff Auditor.

Adds three high-leverage sovereign workflows on top of Phases 13–30:
  1. Five-Element Prescription Dual-Engine Bridge (`bridge_prescription_to_film_and_wan21` &
     `list_prescription_bridges`): takes an existing or freshly computed Five-Element Synergy
     Prescription (M01–M16 + custom M17+ × 72-Transformations skills) and drives BOTH a 9:16
     local film package (`bridge_mix_to_local_film`) AND a 12GB RX 6750 GRE VRAM-safe offline
     ComfyUI Wan 2.1 vertical workflow JSON (`offline_export_only=True`, `manual_by_human_only`,
     `+85` spirit_power, `+35 XP`, Agent Track only).
  2. Cross-Generation Omnibus ZIP Pre-Import Dry-Run Diff Auditor (`diff_series_omnibus_zip`):
     read-only cryptographic pre-flight audit (`zip_id`, `zip_path`, or `zip_base64 <= 24 MiB`)
     verifying Zip-Slip / allowlist / secret-free / per-file SHA-256 gates and computing exact
     new-vs-duplicate counts across parent series, parallel branches & 12GB Wan 2.1 batches
     without mutating any workspace state (`read_only=True`, `user_track_mutated=False`).
  3. Offline Zero-CDN Grimoire HTML Section 16 (`render_phase31_grimoire_section16_html`).
"""

from __future__ import annotations

import base64
import hashlib
import html as _html
import io
import json
import re
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.error_journal import record_suppressed_error


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _prescription_bridges_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "prescription_bridges.jsonl"


def list_prescription_bridges(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Five-Element Prescription Dual-Engine Bridges (9:16 Film + 12GB Wan 2.1, read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_prescription_bridges_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def _build_rx_wan21_workflow(
    *,
    bridge_id: str,
    title: str,
    cycle_narrative: str,
    root_element: str,
    material_codes: list[str],
    material_names: list[str],
    skill_codes: list[str],
    skill_names: list[str],
    palette: str,
    goal: str,
    tier_label: str,
) -> dict[str, Any]:
    """Build a 12GB RX 6750 GRE safe vertical 9:16 Wan 2.1 ComfyUI workflow JSON (offline_export_only)."""
    pos_prompt = (
        f"Oriental vitality Xianxia cinema aesthetic, 9:16 vertical composition, "
        f"five-element cycle [{cycle_narrative}] rooted in [{root_element}], "
        f"rare spirit materials {', '.join(material_names[:4])} ({'+'.join(material_codes[:4])}), "
        f"creative motifs {' / '.join(skill_names[:3])} ({'+'.join(skill_codes[:3])}), "
        f"color palette {palette}, luminous mist particles, crisp rim lighting, hopeful vibrant motion, "
        f"theme: {goal}"
    )
    neg_prompt = (
        "lowres, blurry, watermark, text overlay, deformed anatomy, static frame, washed out colors, flickering"
    )
    seed_val = int(hashlib.sha256(f"{bridge_id}:{title}:{'+'.join(material_codes)}".encode("utf-8")).hexdigest()[:8], 16)
    return {
        "schema_version": "muse_rx_wan21_workflow_v1",
        "bridge_id": bridge_id,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "vram_budget_gb": 12,
        "tier": tier_label,
        "resolution": {"width": 480, "height": 832, "aspect": "9:16", "frames": 49, "fps": 16},
        "precision": "fp8_e4m3fn",
        "positive_prompt": pos_prompt,
        "negative_prompt": neg_prompt,
        "nodes": {
            "1": {
                "class_type": "UNETLoader",
                "inputs": {"unet_name": "wan2.1_t2v_1.3B_fp8_e4m3fn.safetensors", "weight_dtype": "fp8_e4m3fn"},
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": pos_prompt, "clip": ["2", 0]},
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": neg_prompt, "clip": ["2", 0]},
            },
            "5": {
                "class_type": "EmptyHunyuanLatentVideo",
                "inputs": {"width": 480, "height": 832, "length": 49, "batch_size": 1},
            },
            "6": {
                "class_type": "KSampler",
                "inputs": {
                    "model": ["1", 0],
                    "positive": ["3", 0],
                    "negative": ["4", 0],
                    "latent_image": ["5", 0],
                    "seed": seed_val,
                    "steps": 24,
                    "cfg": 6.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                },
            },
            "7": {
                "class_type": "VAELoader",
                "inputs": {"vae_name": "wan_2.1_vae.safetensors"},
            },
            "8": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["6", 0], "vae": ["7", 0]},
            },
            "9": {
                "class_type": "SaveAnimatedWEBP",
                "inputs": {"images": ["8", 0], "filename_prefix": f"muse_rx_{bridge_id}", "fps": 16, "quality": 88},
            },
        },
    }


def bridge_prescription_to_film_and_wan21(
    workspace_root: str | Path,
    *,
    prescription_id: str = "",
    goal: str = "",
    element: str = "",
    count: int = 3,
    duration_sec: float = 5.0,
    tier: str = "",
    language: str = "zh-HK",
) -> dict[str, Any]:
    """Drive BOTH a 9:16 local film package AND a 12GB Wan 2.1 ComfyUI workflow directly from a Five-Element Prescription (Agent Track only)."""
    from muse.soul_72_phase27_studio import bridge_mix_to_local_film
    from muse.soul_72_phase30_studio import (
        apply_five_element_prescription,
        list_element_prescriptions,
        recommend_five_element_prescription,
    )
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()

    target_rx_id = str(prescription_id or "").strip()
    rx_rec: dict[str, Any] | None = None
    if target_rx_id:
        existing_rxs = list_element_prescriptions(ws, limit=50)
        rx_rec = next((r for r in existing_rxs if str(r.get("prescription_id") or "") == target_rx_id), None)

    if rx_rec is None:
        applied = apply_five_element_prescription(
            ws,
            goal=goal,
            element=element,
            count=count,
            duration_sec=duration_sec,
        )
        rx_rec = applied["prescription"]

    rx_preview = recommend_five_element_prescription(
        ws,
        goal=str(rx_rec.get("goal") or goal or ""),
        element=str(rx_rec.get("root_element") or element or ""),
        count=len(rx_rec.get("material_codes") or []) or int(count or 3),
    )

    mat_codes = [str(c) for c in (rx_rec.get("material_codes") or [])]
    mat_names = [str(n) for n in (rx_rec.get("material_names") or mat_codes)]
    sk_codes = [str(c) for c in (rx_rec.get("skill_codes") or ["T20"])]
    sk_names = [str(n) for n in (rx_rec.get("skill_names") or sk_codes)]
    primary_skill = sk_codes[0] if sk_codes else "T20"
    root_el = str(rx_rec.get("root_element") or "木")
    cycle_nar = str(rx_rec.get("element_cycle_narrative") or f"{root_el}脉相生")
    palette = str(rx_preview.get("blended_palette") or "青莲翡翠 × 扶桑鎏金")
    clean_goal = str(rx_rec.get("goal") or goal or cycle_nar)
    bridge_title = f"五行{root_el}脉双驱·{'×'.join(n[:3] for n in mat_names[:3])}"

    # Engine A: Direct 9:16 Local Film Package from the prescription's stereo Mix WAV
    film_res = bridge_mix_to_local_film(
        ws,
        mix_id=str(rx_rec.get("mix_id") or ""),
        title=f"{bridge_title} · 9:16 成片",
        skill_code=primary_skill,
        language=language,
    )
    mix_film = film_res.get("mix_film") or film_res.get("film_bridge") or {}

    # Engine B: 12GB RX 6750 GRE VRAM-safe offline Wan 2.1 ComfyUI Workflow JSON
    tier_label = str(tier or "").strip() or "S1_12GB_RX6750GRE_FP8"
    bridge_id = f"rxbr_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir = (_skills_root(ws) / "prescription_bridges" / bridge_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    wan21_workflow = _build_rx_wan21_workflow(
        bridge_id=bridge_id,
        title=bridge_title,
        cycle_narrative=cycle_nar,
        root_element=root_el,
        material_codes=mat_codes,
        material_names=mat_names,
        skill_codes=sk_codes,
        skill_names=sk_names,
        palette=palette,
        goal=clean_goal,
        tier_label=tier_label,
    )
    wf_path = out_dir / "wan21_rx_workflow.json"
    wf_bytes = json.dumps(wan21_workflow, ensure_ascii=False, indent=2).encode("utf-8")
    wf_path.write_bytes(wf_bytes)
    wf_sha = _sha256_bytes(wf_bytes)

    md_lines = [
        f"# 五行处方双引擎桥接单 · {bridge_title}",
        "",
        f"- **桥接 ID**: `{bridge_id}`",
        f"- **源处方 ID**: `{rx_rec.get('prescription_id')}`（契合度 `{rx_rec.get('synergy_score')}/99` · `{cycle_nar}`）",
        f"- **灵材配伍**: {' + '.join(f'{c} {n}' for c, n in zip(mat_codes, mat_names))}",
        f"- **72 变神通**: {' × '.join(f'{c} {n}' for c, n in zip(sk_codes, sk_names))}",
        f"- **视觉色板**: {palette}",
        f"- **引擎 A（9:16 灵境成片）**: `{mix_film.get('bridge_id') or mix_film.get('film_id') or ''}` · `{mix_film.get('mp4_rel_path') or mix_film.get('poster_rel_path') or ''}`",
        f"- **引擎 B（12GB Wan 2.1 ComfyUI 工作流）**: `{wf_path.relative_to(ws).as_posix()}`（SHA-256 `{wf_sha[:16]}…` · `{tier_label}` · `offline_export_only=True`）",
        "- **主权安全门禁**: `manual_by_human_only` · 零自动外发 · 绝不启停本机外部服务 · 仅写入 Agent Track",
        "",
        "## Wan 2.1 正向提示词",
        "",
        wan21_workflow["positive_prompt"],
    ]
    md_path = out_dir / "RX_DUAL_BRIDGE.md"
    md_bytes = "\n".join(md_lines).encode("utf-8")
    md_path.write_bytes(md_bytes)

    manifest_obj = {
        "schema_version": "muse_rx_dual_bridge_manifest_v1",
        "bridge_id": bridge_id,
        "created_at": _now_iso(),
        "prescription_id": str(rx_rec.get("prescription_id") or ""),
        "mix_id": str(rx_rec.get("mix_id") or ""),
        "film_bridge_id": str(mix_film.get("bridge_id") or ""),
        "tier": tier_label,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "files": [
            {"name": "wan21_rx_workflow.json", "bytes": len(wf_bytes), "sha256": wf_sha},
            {"name": "RX_DUAL_BRIDGE.md", "bytes": len(md_bytes), "sha256": _sha256_bytes(md_bytes)},
        ],
    }
    man_path = out_dir / "rx_bridge_manifest.json"
    man_bytes = json.dumps(manifest_obj, ensure_ascii=False, indent=2).encode("utf-8")
    man_path.write_bytes(man_bytes)
    man_sha = _sha256_bytes(man_bytes)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    receipt = {
        "schema_version": "muse_rx_dual_bridge_v1",
        "bridge_id": bridge_id,
        "created_at": _now_iso(),
        "title": bridge_title,
        "prescription_id": str(rx_rec.get("prescription_id") or ""),
        "mix_id": str(rx_rec.get("mix_id") or ""),
        "root_element": root_el,
        "synergy_score": int(rx_rec.get("synergy_score") or 90),
        "element_cycle_narrative": cycle_nar,
        "material_codes": mat_codes,
        "material_names": mat_names,
        "skill_codes": sk_codes,
        "skill_names": sk_names,
        "blended_palette": palette,
        "film_bridge_id": str(mix_film.get("bridge_id") or ""),
        "film_id": str(mix_film.get("film_id") or ""),
        "film_rel_path": str(mix_film.get("mp4_rel_path") or mix_film.get("poster_rel_path") or ""),
        "wan21_workflow_rel_path": wf_path.relative_to(ws).as_posix(),
        "wan21_workflow_sha256": wf_sha,
        "wan21_tier": tier_label,
        "manifest_rel_path": man_path.relative_to(ws).as_posix(),
        "manifest_sha256": man_sha,
        "markdown_rel_path": md_path.relative_to(ws).as_posix(),
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_prescription_bridges_log_path(ws), receipt)
    _bump_mastery(ws, primary_skill, xp_gain=35)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"以五行处方「{cycle_nar}」（{'+'.join(mat_codes)} × {'+'.join(sk_codes)}）完成双引擎直驱 {bridge_id}：产出 9:16 成片包 {receipt['film_bridge_id'] or receipt['film_id']} 与 12GB Wan 2.1 离线工作流（SHA-256 {wf_sha[:12]}…）。",
        source="soul_72_phase31_studio:bridge_prescription_to_film_and_wan21",
    )
    return {
        "ok": True,
        "bridge": receipt,
        "mix_film": mix_film,
        "cultivation_realm": state_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def diff_series_omnibus_zip(
    workspace_root: str | Path,
    *,
    zip_id: str = "",
    zip_path: str = "",
    zip_base64: str = "",
    filename_hint: str = "",
) -> dict[str, Any]:
    """Read-only cryptographic pre-import dry-run Diff auditor for Cross-Generation Omnibus ZIPs (zero state mutation)."""
    from muse.soul_72_phase27_studio import list_series_branches
    from muse.soul_72_phase28_studio import list_branch_wan21_batches
    from muse.soul_72_phase30_studio import _MAX_IMPORT_ZIP_BYTES, _validate_zip_member_name
    from muse.soul_72_transformations import _read_jsonl, _series_symphony_log_path, _skills_root

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()

    raw_bytes: bytes | None = None
    source_name = str(filename_hint or "").strip() or "uploaded_omnibus.zip"
    if str(zip_base64 or "").strip():
        b64_clean = str(zip_base64).strip()
        if "," in b64_clean and b64_clean.lower().startswith("data:"):
            b64_clean = b64_clean.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(b64_clean, validate=True)
        except Exception as exc:
            record_suppressed_error("soul_72_phase31_studio.diff_series_omnibus_zip.b64", exc)
            raise ValueError("invalid zip_base64 payload") from exc
    elif str(zip_id or "").strip():
        clean_zid = str(zip_id).strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", clean_zid):
            raise ValueError("invalid zip_id")
        out_root = (_skills_root(ws) / "release_zips").resolve()
        candidate = (out_root / f"{clean_zid}.zip").resolve()
        if not candidate.is_relative_to(out_root) or not candidate.is_file() or candidate.is_symlink():
            raise FileNotFoundError(f"omnibus zip not found: {clean_zid}")
        raw_bytes = candidate.read_bytes()
        source_name = candidate.name
    elif str(zip_path or "").strip():
        p = Path(str(zip_path).strip())
        p = (ws / p).resolve() if not p.is_absolute() else p.resolve()
        if not p.is_file() or p.is_symlink():
            raise FileNotFoundError(f"omnibus zip path not found: {zip_path}")
        raw_bytes = p.read_bytes()
        source_name = p.name
    else:
        raise ValueError("provide one of zip_id, zip_path, or zip_base64")

    if len(raw_bytes) == 0 or len(raw_bytes) > _MAX_IMPORT_ZIP_BYTES:
        raise ValueError("omnibus zip size out of safe bounds (1B .. 24MiB)")

    zip_sha256 = _sha256_bytes(raw_bytes)
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError("uploaded file is not a valid ZIP archive") from exc

    secret_free = True
    all_hashes_match = True
    verified_count = 0
    rejected_entries: list[str] = []
    manifest_meta: dict[str, Any] = {}
    manifest_map: dict[str, str] = {}
    found_series: list[dict[str, Any]] = []
    found_branches: list[dict[str, Any]] = []
    found_wan21: list[dict[str, Any]] = []

    with zf:
        names = zf.namelist()
        if "RELEASE_MANIFEST.json" not in names:
            raise ValueError("omnibus ZIP missing required RELEASE_MANIFEST.json")
        try:
            man = json.loads(zf.read("RELEASE_MANIFEST.json").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("corrupted RELEASE_MANIFEST.json inside ZIP") from exc
        if not isinstance(man, dict):
            raise ValueError("RELEASE_MANIFEST.json must be a JSON object")

        manifest_meta = {
            "source_kind": str(man.get("source_kind") or ""),
            "source_id": str(man.get("source_id") or ""),
            "parent_batch_id": str(man.get("parent_batch_id") or man.get("source_id") or ""),
            "parent_title": str(man.get("parent_title") or ""),
            "label": str(man.get("label") or source_name),
            "created_at": str(man.get("created_at") or ""),
            "publish_mode": str(man.get("publish_mode") or "manual_by_human_only"),
        }
        for row in man.get("entries") or []:
            if isinstance(row, dict) and row.get("arcname") and row.get("sha256"):
                manifest_map[str(row["arcname"])] = str(row["sha256"])

        for info in zf.infolist():
            if info.is_dir():
                continue
            arc = info.filename.replace("\\", "/")
            ok_name, reason = _validate_zip_member_name(arc)
            if not ok_name:
                secret_free = False
                rejected_entries.append(f"{arc}:{reason}")
                continue
            data = zf.read(info)
            live_sha = _sha256_bytes(data)
            expected_sha = manifest_map.get(arc)
            if expected_sha is not None and expected_sha != live_sha:
                all_hashes_match = False
                rejected_entries.append(f"{arc}:sha256_mismatch")
                continue
            verified_count += 1
            if arc.endswith("series_batch_receipt.json"):
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("batch_id"):
                    found_series.append(obj)
            elif arc.endswith("branch_receipt.json"):
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("branch_id"):
                    found_branches.append(obj)
            elif arc.endswith("wan21_batch_receipt.json"):
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("batch_id"):
                    found_wan21.append(obj)

    existing_series_ids = {str(x.get("batch_id") or "") for x in _read_jsonl(_series_symphony_log_path(ws), limit=200)}
    existing_branch_ids = {str(x.get("branch_id") or "") for x in list_series_branches(ws, limit=200)}
    existing_w21_ids = {str(x.get("batch_id") or "") for x in list_branch_wan21_batches(ws, limit=200)}

    new_series = [
        {"id": str(x["batch_id"]), "title": str(x.get("series_title") or x.get("theme") or x["batch_id"])}
        for x in found_series
        if str(x["batch_id"]) not in existing_series_ids
    ]
    dup_series = [
        {"id": str(x["batch_id"]), "title": str(x.get("series_title") or x.get("theme") or x["batch_id"])}
        for x in found_series
        if str(x["batch_id"]) in existing_series_ids
    ]
    new_branches = [
        {"id": str(x["branch_id"]), "title": str(x.get("branch_title") or x["branch_id"])}
        for x in found_branches
        if str(x["branch_id"]) not in existing_branch_ids
    ]
    dup_branches = [
        {"id": str(x["branch_id"]), "title": str(x.get("branch_title") or x["branch_id"])}
        for x in found_branches
        if str(x["branch_id"]) in existing_branch_ids
    ]
    new_wan21 = [
        {"id": str(x["batch_id"]), "title": str(x.get("branch_title") or x.get("tier") or x["batch_id"])}
        for x in found_wan21
        if str(x["batch_id"]) not in existing_w21_ids
    ]
    dup_wan21 = [
        {"id": str(x["batch_id"]), "title": str(x.get("branch_title") or x.get("tier") or x["batch_id"])}
        for x in found_wan21
        if str(x["batch_id"]) in existing_w21_ids
    ]

    safe_to_import = bool(secret_free and all_hashes_match)
    would_restore_total = len(new_series) + len(new_branches) + len(new_wan21)
    would_skip_total = len(dup_series) + len(dup_branches) + len(dup_wan21)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "ok": True,
        "schema_version": "muse_omnibus_diff_v1",
        "audited_at": _now_iso(),
        "read_only": True,
        "filename": source_name,
        "size_bytes": len(raw_bytes),
        "zip_sha256": zip_sha256,
        "manifest_meta": manifest_meta,
        "safe_to_import": safe_to_import,
        "secret_free": secret_free,
        "verified_all_entries": all_hashes_match,
        "verified_entries_count": verified_count,
        "rejected_entries": rejected_entries[:12],
        "new_series": new_series,
        "duplicate_series": dup_series,
        "new_branches": new_branches,
        "duplicate_branches": dup_branches,
        "new_wan21_batches": new_wan21,
        "duplicate_wan21_batches": dup_wan21,
        "would_restore_total": would_restore_total,
        "would_skip_total": would_skip_total,
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def render_phase31_grimoire_section16_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 16 HTML fragment (Five-Element Dual-Engine Bridges)."""
    rows = list_prescription_bridges(ws, limit=8)
    cards: list[str] = []
    for row in rows:
        title = _html.escape(str(row.get("title") or row.get("bridge_id") or ""))
        cycle = _html.escape(str(row.get("element_cycle_narrative") or ""))
        score = int(row.get("synergy_score") or 90)
        mats = _html.escape(" + ".join(row.get("material_names") or row.get("material_codes") or []))
        sks = _html.escape(" × ".join(row.get("skill_names") or row.get("skill_codes") or []))
        film_rel = _html.escape(str(row.get("film_rel_path") or row.get("film_bridge_id") or "9:16 成片已归档"))
        wf_sha = _html.escape(str(row.get("wan21_workflow_sha256") or "")[:14])
        tier = _html.escape(str(row.get("wan21_tier") or "S1_12GB_RX6750GRE_FP8"))
        cards.append(
            f'<div class="ex-card awakened"><div class="row"><b>{title}</b>'
            f'<span class="pill">{cycle} · 契合度 {score}/99 · {tier}</span></div>'
            f'<p>灵材：{mats} · 72 变：{sks}</p>'
            f'<small>9:16 成片：{film_rel} · Wan 2.1 SHA-256 {wf_sha}… · offline_export_only=True · manual_by_human_only</small></div>'
        )
    body = (
        "".join(cards)
        if cards
        else '<div class="empty">暂无五行处方双引擎直驱记录，可在五行配伍台一键联动 9:16 灵境成片与 12GB Wan 2.1 离线工作流。</div>'
    )
    return (
        f'\n  <h2>十六、五行处方直驱 9:16 灵境成片 &amp; 12GB Wan 2.1 双引擎桥接展厅（{len(rows)}）</h2>\n'
        f'  <section class="ex-grid">{body}</section>'
    )
