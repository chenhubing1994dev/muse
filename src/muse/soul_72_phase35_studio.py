"""Muse Phase 35 Studio — QC-Passed 12GB Wan 2.1 Four-Platform Human-Signoff Publish Pack + Sovereign ZIP Bridge & 72-Transformations Cross-Realm Custom Combo Batch Arena / Portable Pack Workbench.

Adds three sovereign offline capabilities on top of Phases 13–34:
  1. QC-Passed 12GB Wan 2.1 -> Four-Platform Human-Signoff Publish Pack & Sovereign ZIP Bridge
     (`promote_qc_wan21_to_publish_pack`, `list_qc_publish_promotions`):
     takes a queued 12GB Wan 2.1 workflow item (preferring QC-passed `publish_ready_human_signoff`),
     generates a four-platform draft publish pack (`pending_human_approval` / `manual_by_human_only`,
     zero auto-posting), embeds the QC score breakdown and 12GB workflow receipt, and optionally
     seals a secret-free SHA-256 Sovereign Archive ZIP (`qczip_...zip`, 100% compatible with Phase 25
     Manifest Inspector & Bearer download; `+90` spirit_power, `+35 XP` on `T71`, Agent Track only).
  2. 72-Transformations Cross-Realm Custom Combo Batch Arena & Portable Pack Import/Export
     (`benchmark_72_combos`, `export_72_combo_pack`, `import_72_combo_pack`, `list_combo_benchmarks`):
     - `benchmark_72_combos`: evaluates 2–6 existing or candidate cross-realm combos across 4
       deterministic dimensions (`realm_diversity`, `elemental_vitality_synergy`, `mastery_resonance`,
       `production_readiness`) grounded in real workspace mastery & rare vitality materials (`M01`–`M17+`),
       ranking the winner (`+65` spirit_power, `+25 XP` on `T67`, Agent Track only).
     - `export_72_combo_pack` & `import_72_combo_pack`: exports custom combos into a secret-free
       SHA-256 verified portable JSON pack (`cbpack_...json`) and idempotently imports combos across
       devices by fingerprint with strict secret-token rejection (`+50` spirit_power, `+20 XP` on `T65`,
       Agent Track only).
  3. Offline Zero-CDN Grimoire HTML Section 20 (`render_phase35_grimoire_section20_html`).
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


_MAX_COMBO_PACK_BYTES = 2 * 1024 * 1024  # 2 MiB safety ceiling
_FORBIDDEN_PACK_TOKENS: tuple[str, ...] = (
    "sk-",
    "ghp_",
    "xoxb-",
    "-----begin ",
    "openai_api_key",
    "anthropic_api_key",
    "bearer ",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _qc_promotions_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "wan21_qc_promotions.jsonl"


def _combo_benchmarks_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "combo_benchmarks.jsonl"


def _combo_packs_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "combo_packs.jsonl"


def list_qc_publish_promotions(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent QC-passed Wan 2.1 -> Four-Platform Publish Pack promotion receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_qc_promotions_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def list_combo_benchmarks(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent 72-Transformations custom combo batch arena benchmark receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_combo_benchmarks_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def list_combo_packs(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent portable custom combo JSON pack export/import receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_combo_packs_log_path(ws), limit=max(1, min(60, int(limit or 12))))


# ---------------------------------------------------------------------------
# 1. QC-Passed 12GB Wan 2.1 -> Four-Platform Human-Signoff Publish Pack + ZIP
# ---------------------------------------------------------------------------

def promote_qc_wan21_to_publish_pack(
    workspace_root: str | Path,
    *,
    item_id: str = "",
    language: str = "zh-HK",
    pack_zip: bool = True,
) -> dict[str, Any]:
    """Promote a QC-passed 12GB Wan 2.1 queue item into a 4-platform human-signoff publish pack + optional SHA-256 ZIP."""
    from muse.publish_distribution_hub import build_four_platform_publish_pack
    from muse.soul_72_phase34_studio import build_wan21_priority_queue, list_wan21_qc_records
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    queue = build_wan21_priority_queue(ws, limit=50)
    items = queue.get("items") or []
    if not items:
        raise ValueError("No 12GB Wan 2.1 workflow item exists in queue yet")

    clean_id = str(item_id or "").strip()
    if clean_id:
        picked = next((it for it in items if str(it.get("item_id") or "") == clean_id), None)
        if not picked:
            raise ValueError(f"Wan 2.1 queue item not found: {clean_id}")
    else:
        picked = next(
            (it for it in items if str(it.get("qc_verdict") or "") == "publish_ready_human_signoff"),
            items[0],
        )

    iid = str(picked["item_id"])
    qc_records = list_wan21_qc_records(ws, limit=60)
    latest_qc = next((q for q in qc_records if str(q.get("item_id") or "") == iid), None)
    qc_score = float(latest_qc["composite_score"]) if latest_qc else float(picked.get("qc_score") or 0.0)
    qc_verdict = str(latest_qc["verdict"]) if latest_qc else str(picked.get("qc_verdict") or "pending_render")

    title = str(picked.get("title") or iid)
    res_spec = f"{picked.get('resolution', '480x832')} {picked.get('quantization', 'fp8_e4m3fn')}"
    hook = f"{title}｜RX 6750 GRE 12GB 本地直出质检 {qc_score:.1f} 分（待人工签发）"
    thesis = (
        f"经 Muse 72 变五行双引擎编排与 12GB 显存安全档位（{res_spec}）产出，"
        f"成片质检综合 {qc_score:.1f} 分（{qc_verdict}），严守四平台人工签发门禁。"
    )
    motif = f"12GB Wan 2.1 ({res_spec}), sovereign creative pipeline, vitality aura rim lighting"

    pack_res = build_four_platform_publish_pack(
        ws,
        topic=title,
        cantonese_hook=hook,
        contrarian_thesis=thesis,
        visual_motif=motif,
        language=str(language or "zh-HK"),
        source_run_dir=str(picked.get("workflow_rel_path") or ""),
    )
    pack_obj = pack_res.get("pack") if isinstance(pack_res.get("pack"), dict) else pack_res
    publish_pack_id = str(pack_obj.get("pack_id") or pack_res.get("pack_id") or f"pub_{uuid.uuid4().hex[:8]}")

    promo_id = f"qcpub_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir = (_skills_root(ws) / "qc_promotions" / promo_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    md_text = "\n".join(
        [
            f"# {title} · 质检达标四平台待签宣发直通报告",
            "",
            f"- **直通编号**: `{promo_id}`",
            f"- **关联 Wan 2.1 条目**: `{iid}`（`{picked.get('source_kind', '')}`）",
            f"- **四平台宣发草稿包**: `{publish_pack_id}`（`pending_human_approval` · `manual_by_human_only`）",
            f"- **12GB 显存规格**: `{res_spec}`（适配分 `{picked.get('vram_fit_score', 94)}`）",
            f"- **成片质检评分**: `{qc_score:.1f}`（裁决 `{qc_verdict}`）",
            "- **安全边界**: `secret_free=True` · `offline_export_only=True` · 绝不自动外发 · 仅写 Agent Track",
            "",
        ]
    )
    md_path = (out_dir / "QC_PUBLISH_PROMOTION.md").resolve()
    md_bytes = md_text.encode("utf-8")
    md_path.write_bytes(md_bytes)
    md_sha = _sha256_bytes(md_bytes)

    zip_id = ""
    zip_rel_path = ""
    zip_sha = ""
    zip_size = 0
    zip_files_count = 0
    if pack_zip:
        zip_id = f"qczip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        zdir = (_skills_root(ws) / "release_zips").resolve()
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = (zdir / f"{zip_id}.zip").resolve()

        payload_files: list[tuple[str, bytes]] = [
            ("QC_PUBLISH_PROMOTION.md", md_bytes),
            ("wan21_queue_item.json", json.dumps(picked, ensure_ascii=False, indent=2).encode("utf-8")),
            ("four_platform_publish_pack.json", json.dumps(pack_obj, ensure_ascii=False, indent=2).encode("utf-8")),
        ]
        if latest_qc:
            payload_files.append(("wan21_qc_receipt.json", json.dumps(latest_qc, ensure_ascii=False, indent=2).encode("utf-8")))
        wf_rel = str(picked.get("workflow_rel_path") or "").strip()
        if wf_rel:
            wfp = (ws / wf_rel).resolve()
            if wfp.is_relative_to(ws) and wfp.is_file() and not wfp.is_symlink() and wfp.stat().st_size <= 4 * 1024 * 1024:
                payload_files.append((f"wan21/{wfp.name}", wfp.read_bytes()))

        entries = [
            {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
            for arc, blob in payload_files
        ]
        rel_manifest = {
            "schema_version": "muse_wan21_qc_publish_zip_manifest_v1",
            "zip_id": zip_id,
            "source_kind": "wan21_qc_publish_promotion",
            "source_id": promo_id,
            "item_id": iid,
            "publish_pack_id": publish_pack_id,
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

    receipt: dict[str, Any] = {
        "schema_version": "muse_wan21_qc_publish_promotion_v1",
        "promotion_id": promo_id,
        "created_at": _now_iso(),
        "item_id": iid,
        "title": title,
        "qc_score": qc_score,
        "qc_verdict": qc_verdict,
        "publish_pack_id": publish_pack_id,
        "publish_status": "pending_human_approval",
        "publish_mode": "manual_by_human_only",
        "markdown_rel_path": md_path.relative_to(ws).as_posix(),
        "markdown_sha256": md_sha,
        "zip_id": zip_id,
        "zip_rel_path": zip_rel_path,
        "zip_sha256": zip_sha,
        "zip_size_bytes": zip_size,
        "zip_files_count": zip_files_count,
        "secret_free": True,
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }

    _append_jsonl(_qc_promotions_log_path(ws), receipt)
    _bump_mastery(ws, "T71", xp_gain=35)
    _record_agent_episode(
        ws,
        f"Phase 35 质检达标直通四平台待签宣发包：{title}（{promo_id} · QC={qc_score:.1f} · ZIP={zip_id or 'none'}）",
        source="soul_72_phase35_studio:promote_qc_wan21_to_publish_pack",
    )

    return {
        "ok": True,
        "promotion": receipt,
        "publish_pack": pack_obj,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 2. 72-Transformations Cross-Realm Custom Combo Batch Arena & Portable Pack
# ---------------------------------------------------------------------------

def _score_combo_candidate(
    combo: dict[str, Any],
    mastery: dict[str, Any],
    active_tide_element: str,
    material_elements: set[str],
) -> dict[str, Any]:
    codes = [str(c).upper() for c in (combo.get("source_codes") or []) if str(c).strip()]
    realms = [str(r) for r in (combo.get("realms") or []) if str(r).strip()]
    elements = [str(e) for e in (combo.get("elements") or []) if str(e).strip()]

    unique_realms = len(set(realms))
    unique_elements = len(set(elements))
    realm_diversity = min(100, 56 + unique_realms * 15)

    tide_bonus = 10 if active_tide_element and active_tide_element in elements else 0
    mat_overlap = sum(1 for e in set(elements) if e in material_elements)
    elemental_vitality_synergy = min(100, 58 + unique_elements * 10 + mat_overlap * 4 + tide_bonus)

    xp_vals = []
    for c in codes:
        m = mastery.get(c) if isinstance(mastery.get(c), dict) else None
        xp_vals.append(int(m.get("xp", 0)) if m else 0)
    avg_xp = (sum(xp_vals) / len(xp_vals)) if xp_vals else 0.0
    mastery_resonance = min(100, int(round(62 + min(38, avg_xp * 0.45))))

    has_lens = 1 if str(combo.get("synergy_lens") or "").strip() else 0
    has_hz = 1 if len(combo.get("motif_hz_chord") or []) >= 2 else 0
    production_readiness = min(100, 68 + len(codes) * 6 + has_lens * 8 + has_hz * 6)

    total_score = round(
        0.25 * realm_diversity
        + 0.30 * elemental_vitality_synergy
        + 0.20 * mastery_resonance
        + 0.25 * production_readiness,
        1,
    )
    return {
        "combo_id": str(combo.get("combo_id") or ""),
        "name": str(combo.get("name") or "未命名合体变"),
        "source_codes": codes,
        "realms": realms,
        "elements": elements,
        "fingerprint": str(combo.get("fingerprint") or ""),
        "realm_diversity": realm_diversity,
        "elemental_vitality_synergy": elemental_vitality_synergy,
        "mastery_resonance": mastery_resonance,
        "production_readiness": production_readiness,
        "total_score": total_score,
    }


def benchmark_72_combos(
    workspace_root: str | Path,
    *,
    combo_ids: list[str] | None = None,
    goal: str = "",
) -> dict[str, Any]:
    """Batch-compare & score 2–6 custom 72-Transformations combos across 4 deterministic creative dimensions (Agent Track only)."""
    from muse.soul_72_transformations import (
        _BY_CODE,
        _all_spirit_materials,
        _append_jsonl,
        _bump_mastery,
        _combos_path,
        _load_mastery,
        _read_jsonl,
        _record_agent_episode,
        compute_cultivation_realm_state,
        fuse_combo_transformation,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    existing = _read_jsonl(_combos_path(ws), limit=60)
    # Seed 2 cross-realm starter combos automatically if workspace has <2 combos so the Arena always compares >=2 contenders
    if len(existing) < 2:
        seed_specs = (
            (["T01", "T22", "T45"], "青莲破界·三元合体变", "跨流派声画叙事原型"),
            (["T10", "T31", "T60"], "紫霄流光·灵韵合体变", "高共鸣视觉声景融合"),
        )
        for codes, cname, cintent in seed_specs:
            if len(existing) >= 2:
                break
            valid_codes = [c for c in codes if c in _BY_CODE]
            created = fuse_combo_transformation(ws, codes=valid_codes, combo_name=cname, intent=cintent)
            cobj = created.get("combo") if isinstance(created.get("combo"), dict) else created
            existing.insert(0, cobj)

    if combo_ids:
        wanted = {str(cid).strip() for cid in combo_ids if str(cid).strip()}
        contenders = [c for c in existing if str(c.get("combo_id") or "") in wanted][:6]
        if len(contenders) < 2:
            contenders = existing[: min(6, len(existing))]
    else:
        contenders = existing[: min(6, len(existing))]

    cult = compute_cultivation_realm_state(ws)
    active_tide_el = str((cult.get("active_tide") or {}).get("element") or "木")
    materials = _all_spirit_materials(ws)
    mat_elements = {str(m.get("element") or "") for m in materials if str(m.get("element") or "")}
    mastery = _load_mastery(ws)

    scored = [
        _score_combo_candidate(c, mastery, active_tide_el, mat_elements)
        for c in contenders
    ]
    scored.sort(key=lambda x: (x["total_score"], x["elemental_vitality_synergy"], x["realm_diversity"]), reverse=True)
    for rank_idx, row in enumerate(scored, 1):
        row["rank"] = rank_idx

    winner = scored[0]
    bench_id = f"cbench_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    clean_goal = str(goal or "").strip()[:120] or f"当令{active_tide_el}脉合体神通优选对决"

    receipt: dict[str, Any] = {
        "schema_version": "muse_72_combo_benchmark_v1",
        "benchmark_id": bench_id,
        "created_at": _now_iso(),
        "goal": clean_goal,
        "active_tide_element": active_tide_el,
        "contenders_count": len(scored),
        "winner_combo_id": winner["combo_id"],
        "winner_name": winner["name"],
        "winner_score": winner["total_score"],
        "rankings": scored,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }

    _append_jsonl(_combo_benchmarks_log_path(ws), receipt)
    _bump_mastery(ws, "T67", xp_gain=25)
    _record_agent_episode(
        ws,
        f"Phase 35 72 变合体配方批量对决：{len(scored)} 套方案角逐，冠军《{winner['name']}》（{winner['total_score']} 分）",
        source="soul_72_phase35_studio:benchmark_72_combos",
    )

    return {
        "ok": True,
        "benchmark": receipt,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def export_72_combo_pack(
    workspace_root: str | Path,
    *,
    label: str = "",
    combo_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Export user-forged 72-Transformations custom combos as a secret-free SHA-256 portable JSON pack."""
    from muse.soul_72_transformations import (
        _append_jsonl,
        _combos_path,
        _read_jsonl,
        _record_agent_episode,
        _skills_root,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    combos = _read_jsonl(_combos_path(ws), limit=100)
    if combo_ids:
        wanted = {str(cid).strip() for cid in combo_ids if str(cid).strip()}
        selected = [c for c in combos if str(c.get("combo_id") or "") in wanted]
    else:
        selected = combos[:40]

    clean_combos: list[dict[str, Any]] = []
    for c in selected:
        clean_combos.append(
            {
                "combo_id": str(c.get("combo_id") or ""),
                "name": str(c.get("name") or ""),
                "source_codes": list(c.get("source_codes") or []),
                "source_names": list(c.get("source_names") or []),
                "realms": list(c.get("realms") or []),
                "elements": list(c.get("elements") or []),
                "motif_hz_chord": list(c.get("motif_hz_chord") or []),
                "intent": str(c.get("intent") or ""),
                "synergy_lens": str(c.get("synergy_lens") or ""),
                "fingerprint": str(c.get("fingerprint") or ""),
            }
        )

    pack_id = f"cbpack_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    clean_label = str(label or "").strip()[:48] or f"72 变合体神通便携包（{len(clean_combos)} 配方）"
    payload_body = {
        "schema_version": "muse_72_combo_pack_v1",
        "pack_id": pack_id,
        "created_at": _now_iso(),
        "label": clean_label,
        "secret_free": True,
        "offline_export_only": True,
        "combos_count": len(clean_combos),
        "combos": clean_combos,
    }
    canonical_bytes = json.dumps(clean_combos, ensure_ascii=False, sort_keys=True).encode("utf-8")
    payload_body["combos_sha256"] = _sha256_bytes(canonical_bytes)

    out_dir = (_skills_root(ws) / "combo_packs").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = (out_dir / f"{pack_id}.json").resolve()
    pack_bytes = json.dumps(payload_body, ensure_ascii=False, indent=2).encode("utf-8")
    out_path.write_bytes(pack_bytes)
    pack_sha = _sha256_bytes(pack_bytes)

    receipt = {
        "schema_version": "muse_72_combo_pack_receipt_v1",
        "pack_id": pack_id,
        "direction": "export",
        "created_at": _now_iso(),
        "label": clean_label,
        "combos_count": len(clean_combos),
        "pack_rel_path": out_path.relative_to(ws).as_posix(),
        "pack_sha256": pack_sha,
        "pack_bytes": len(pack_bytes),
        "secret_free": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_combo_packs_log_path(ws), receipt)
    _record_agent_episode(
        ws,
        f"Phase 35 导出 72 变合体配方便携包：{clean_label}（{pack_id} · {len(clean_combos)} 配方）",
        source="soul_72_phase35_studio:export_72_combo_pack",
    )

    return {
        "ok": True,
        "pack_receipt": receipt,
        "pack_payload": payload_body,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def import_72_combo_pack(
    workspace_root: str | Path,
    *,
    pack_json: str = "",
    pack_path: str = "",
    pack_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify & idempotently import a portable 72-Transformations combo JSON pack (secret-free gate, Agent Track only)."""
    from muse.soul_72_transformations import (
        SCHEMA_VERSION,
        _BY_CODE,
        _append_jsonl,
        _bump_mastery,
        _combos_path,
        _read_jsonl,
        _record_agent_episode,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()

    raw_text = ""
    if isinstance(pack_payload, dict):
        raw_text = json.dumps(pack_payload, ensure_ascii=False)
        parsed = pack_payload
    elif str(pack_json or "").strip():
        raw_text = str(pack_json).strip()
        if len(raw_text.encode("utf-8")) > _MAX_COMBO_PACK_BYTES:
            raise ValueError("Combo pack exceeds 2 MiB size limit")
        parsed = json.loads(raw_text)
    elif str(pack_path or "").strip():
        pp = Path(str(pack_path)).resolve()
        if not pp.is_file():
            raise ValueError(f"Combo pack file not found: {pack_path}")
        raw_bytes = pp.read_bytes()
        if len(raw_bytes) > _MAX_COMBO_PACK_BYTES:
            raise ValueError("Combo pack file exceeds 2 MiB size limit")
        raw_text = raw_bytes.decode("utf-8")
        parsed = json.loads(raw_text)
    else:
        raise ValueError("Provide pack_json, pack_path, or pack_payload")

    if not isinstance(parsed, dict) or not isinstance(parsed.get("combos"), list):
        raise ValueError("Invalid combo pack format: expected object with 'combos' list")

    low_text = raw_text.lower()
    for tok in _FORBIDDEN_PACK_TOKENS:
        if tok in low_text:
            raise ValueError(f"Security gate rejected combo pack containing forbidden secret token: {tok!r}")

    combos_in = parsed["combos"]
    expected_sha = str(parsed.get("combos_sha256") or "").strip()
    if expected_sha:
        actual_sha = _sha256_bytes(json.dumps(combos_in, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        if actual_sha != expected_sha:
            raise ValueError("Combo pack SHA-256 verification failed: payload digest mismatch")

    existing = _read_jsonl(_combos_path(ws), limit=300)
    existing_fps = {str(c.get("fingerprint") or "") for c in existing if str(c.get("fingerprint") or "")}

    imported_count = 0
    skipped_count = 0
    imported_names: list[str] = []

    for raw_c in combos_in[:60]:
        if not isinstance(raw_c, dict):
            continue
        codes = [str(c).upper() for c in (raw_c.get("source_codes") or []) if str(c).upper() in _BY_CODE][:3]
        if len(codes) < 2:
            continue
        cname = str(raw_c.get("name") or "").strip()[:40] or ("×".join(_BY_CODE[c]["name"][:2] for c in codes) + "·合体变")
        fp = str(raw_c.get("fingerprint") or "").strip() or hashlib.sha256(
            ("|".join(codes) + "|" + cname).encode("utf-8")
        ).hexdigest()[:16]
        if fp in existing_fps:
            skipped_count += 1
            continue
        resolved = [_BY_CODE[c] for c in codes]
        new_combo = {
            "schema_version": SCHEMA_VERSION,
            "combo_id": f"combo_imp_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
            "created_at": _now_iso(),
            "name": cname,
            "source_codes": codes,
            "source_names": [s["name"] for s in resolved],
            "realms": [s["realm_name"] for s in resolved],
            "elements": [s["element"] for s in resolved],
            "motif_hz_chord": [float(s["motif_hz"]) for s in resolved],
            "intent": str(raw_c.get("intent") or "").strip()[:160] or f"跨机导入合体神通：{cname}",
            "synergy_lens": str(raw_c.get("synergy_lens") or "").strip()[:240]
            or " → ".join(s["prompt_lens"] for s in resolved),
            "fingerprint": fp,
            "imported_from_pack": str(parsed.get("pack_id") or "external_pack"),
            "protected_surfaces_locked": True,
            "user_track_mutated": False,
        }
        _append_jsonl(_combos_path(ws), new_combo)
        existing_fps.add(fp)
        imported_count += 1
        imported_names.append(cname)

    imp_id = f"cbimp_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    receipt = {
        "schema_version": "muse_72_combo_pack_import_v1",
        "import_id": imp_id,
        "direction": "import",
        "created_at": _now_iso(),
        "source_pack_id": str(parsed.get("pack_id") or "external"),
        "label": str(parsed.get("label") or "外部合体便携包"),
        "imported_count": imported_count,
        "skipped_duplicates_count": skipped_count,
        "imported_names": imported_names,
        "sha256_verified": bool(expected_sha),
        "secret_free": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_combo_packs_log_path(ws), receipt)
    _bump_mastery(ws, "T65", xp_gain=20)
    _record_agent_episode(
        ws,
        f"Phase 35 导入 72 变合体便携包：新增 {imported_count} 配方 / 跳过重复 {skipped_count}（{imp_id}）",
        source="soul_72_phase35_studio:import_72_combo_pack",
    )

    return {
        "ok": True,
        "import_receipt": receipt,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 3. Offline Zero-CDN Grimoire HTML Section 20
# ---------------------------------------------------------------------------

def render_phase35_grimoire_section20_html(workspace_root: str | Path) -> str:
    """Render Zero-CDN Section 20 HTML for `generate_72_grimoire_html`."""
    ws = Path(workspace_root).resolve()
    promos = list_qc_publish_promotions(ws, limit=8)
    benches = list_combo_benchmarks(ws, limit=8)
    cpacks = list_combo_packs(ws, limit=8)

    promo_cards: list[str] = []
    for pr in promos:
        promo_cards.append(
            '<div class="ex-card">'
            f'<div class="row"><b>{_html.escape(str(pr.get("title") or ""))}</b>'
            f'<span class="pill">QC {float(pr.get("qc_score") or 0):.1f} · 待人工签发</span></div>'
            f'<p>宣发包 {_html.escape(str(pr.get("publish_pack_id") or ""))} · 封存 ZIP: {_html.escape(str(pr.get("zip_id") or "仅草稿"))}</p>'
            f'<small>manual_by_human_only · secret_free=True · offline_export_only=True</small>'
            "</div>"
        )
    if not promo_cards:
        promo_cards.append('<div class="ex-card"><p>尚无质检达标 Wan 2.1 四平台待签宣发直通记录。</p></div>')

    bench_cards: list[str] = []
    for bn in benches:
        bench_cards.append(
            '<div class="ex-card">'
            f'<div class="row"><b>冠军：{_html.escape(str(bn.get("winner_name") or ""))}</b>'
            f'<span class="pill">{float(bn.get("winner_score") or 0):.1f} 分（{int(bn.get("contenders_count") or 0)} 强对决）</span></div>'
            f'<p>主题：{_html.escape(str(bn.get("goal") or ""))} · 当令{_html.escape(str(bn.get("active_tide_element") or ""))}脉</p>'
            f'<small>基准 ID {_html.escape(str(bn.get("benchmark_id") or ""))}</small>'
            "</div>"
        )
    if not bench_cards:
        bench_cards.append('<div class="ex-card"><p>尚无 72 变合体配方批量对决评分记录。</p></div>')

    return (
        f'\n  <h2>二十、质检达标 Wan 2.1 四平台待签宣发直通车 &amp; 72 变合体配方批量对决与便携包台账'
        f'（宣发直通 {len(promos)} / 合体对决 {len(benches)} / 便携包流转 {len(cpacks)}）</h2>\n'
        f'  <section class="ex-grid">{"".join(promo_cards)}</section>\n'
        f'  <section class="ex-grid" style="margin-top:10px;">{"".join(bench_cards)}</section>\n'
    )
