"""Portable Soul-72 skill-pack export/import helpers (lazy-bound to core for circular-import safety)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
import hashlib
import json
import uuid
import zipfile


def _deps():
    from muse import soul_72_transformations as s72
    return s72


def export_72_skill_pack(
    workspace_root: str | Path,
    *,
    label: str = "",
    include_combos: bool = True,
    include_templates: bool = True,
    include_custom_materials: bool = True,
    include_elixirs: bool = True,
    include_mixes: bool = True,
    selected_material_codes: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Export selected Custom Combos, Chain Templates, Custom Materials (M17+), Elixirs & Spirit Mixes into a secret-free JSON + ZIP pack with SHA-256."""
    s72 = _deps()
    ws = Path(workspace_root).resolve()
    combos = s72._read_jsonl(s72._combos_path(ws), limit=100) if include_combos else []
    templates = s72.list_chain_templates(ws, limit=100) if include_templates else []
    mastery = s72._load_mastery(ws)

    clean_label = str(label or "").strip()[:36] or "muse-72-pack"
    pack_id = f"pack72_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    pack_dir = s72._skills_root(ws) / "packs" / pack_id
    pack_dir.mkdir(parents=True, exist_ok=True)

    portable_combos = [
        {
            "name": str(c.get("name") or ""),
            "source_codes": [str(x) for x in (c.get("source_codes") or []) if str(x) in s72._BY_CODE],
            "intent": str(c.get("intent") or ""),
            "fingerprint": str(c.get("fingerprint") or ""),
        }
        for c in combos
        if c.get("source_codes")
    ]
    portable_templates = [
        {
            "name": str(t.get("name") or ""),
            "codes": [str(x) for x in (t.get("codes") or []) if str(x) in s72._BY_CODE],
            "default_goal": str(t.get("default_goal") or ""),
            "language": str(t.get("language") or "zh-HK"),
            "auto_wan21_stage": bool(t.get("auto_wan21_stage", False)),
            "fingerprint": str(t.get("fingerprint") or ""),
        }
        for t in templates
        if t.get("codes")
    ]
    mat_lookup = s72._material_lookup(ws)
    allowed_mat_set = (
        {str(x).strip().upper() for x in selected_material_codes if str(x).strip()}
        if selected_material_codes
        else None
    )
    portable_custom_materials = (
        [
            {
                "code": str(m.get("code") or ""),
                "name": str(m.get("name") or ""),
                "grade": str(m.get("grade") or "仙品"),
                "element": str(m.get("element") or "木"),
                "realm_key": str(m.get("realm_key") or "visual"),
                "aura_power": int(m.get("aura_power") or 185),
                "sonic_freq_hz": float(m.get("sonic_freq_hz") or 528.0),
                "visual_palette": str(m.get("visual_palette") or ""),
                "vitality_note": str(m.get("vitality_note") or ""),
                "creative_hook": str(m.get("creative_hook") or ""),
                "fingerprint": str(m.get("fingerprint") or ""),
            }
            for m in s72._all_spirit_materials(ws)
            if m.get("custom") and (allowed_mat_set is None or str(m.get("code") or "").upper() in allowed_mat_set)
        ]
        if include_custom_materials
        else []
    )
    portable_elixirs = (
        [
            {
                "name": str(e.get("name") or ""),
                "material_codes": [str(x).upper() for x in (e.get("material_codes") or []) if str(x).upper() in mat_lookup],
                "skill_code": str(e.get("skill_code") or "T20"),
                "intent": str(e.get("intent") or ""),
                "fingerprint": str(e.get("fingerprint") or ""),
            }
            for e in s72._read_jsonl(s72._elixirs_log_path(ws), limit=100)
            if e.get("material_codes")
        ]
        if include_elixirs
        else []
    )
    portable_mixes = (
        [
            {
                "title": str(mx.get("title") or ""),
                "material_codes": [str(x).upper() for x in (mx.get("material_codes") or []) if str(x).upper() in mat_lookup],
                "style": str(mx.get("style") or "vitality_chord"),
                "fingerprint": str(mx.get("fingerprint") or ""),
            }
            for mx in s72._read_jsonl(s72._spirit_mixes_log_path(ws), limit=100)
            if len(mx.get("material_codes") or []) >= 2
        ]
        if include_mixes
        else []
    )
    milestones_snap = s72.compute_spirit_milestones(ws)
    pack_doc = {
        "schema_version": "muse_72_portable_pack_v1",
        "pack_id": pack_id,
        "label": clean_label,
        "exported_at": s72._now_iso(),
        "secrets_excluded": True,
        "user_track_excluded": True,
        "combos_count": len(portable_combos),
        "templates_count": len(portable_templates),
        "custom_materials_count": len(portable_custom_materials),
        "elixirs_count": len(portable_elixirs),
        "mixes_count": len(portable_mixes),
        "wan21_dispatches_count": int(milestones_snap.get("wan21_dispatches_count") or 0),
        "milestones_unlocked": int(milestones_snap.get("unlocked_count") or 0),
        "milestones_total": int(milestones_snap.get("total_count") or len(s72.SPIRIT_MILESTONES_CATALOG)),
        "awakened_skills_count": sum(1 for v in mastery.values() if isinstance(v, dict) and int(v.get("casts", 0)) > 0),
        "combos": portable_combos,
        "templates": portable_templates,
        "custom_materials": portable_custom_materials,
        "spirit_elixirs": portable_elixirs,
        "spirit_mixes": portable_mixes,
    }
    json_bytes = json.dumps(pack_doc, ensure_ascii=False, indent=2).encode("utf-8")
    pack_sha256 = hashlib.sha256(json_bytes).hexdigest()
    pack_doc["pack_sha256"] = pack_sha256

    json_path = pack_dir / "muse_72_skill_pack.json"
    json_path.write_text(json.dumps(pack_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    zip_path = pack_dir / f"{pack_id}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("muse_72_skill_pack.json", json_path.read_bytes())

    zip_sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    receipt = {
        "schema_version": "muse_72_portable_pack_v1",
        "pack_id": pack_id,
        "label": clean_label,
        "created_at": s72._now_iso(),
        "combos_count": len(portable_combos),
        "templates_count": len(portable_templates),
        "custom_materials_count": len(portable_custom_materials),
        "elixirs_count": len(portable_elixirs),
        "mixes_count": len(portable_mixes),
        "selection": {
            "include_combos": bool(include_combos),
            "include_templates": bool(include_templates),
            "include_custom_materials": bool(include_custom_materials),
            "include_elixirs": bool(include_elixirs),
            "include_mixes": bool(include_mixes),
        },
        "json_rel_path": str(json_path.relative_to(ws)).replace("\\", "/"),
        "zip_rel_path": str(zip_path.relative_to(ws)).replace("\\", "/"),
        "zip_bytes": zip_path.stat().st_size,
        "pack_sha256": pack_sha256,
        "zip_sha256": zip_sha256,
        "secrets_excluded": True,
        "user_track_excluded": True,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    s72._append_jsonl(s72._packs_log_path(ws), receipt)
    mem = s72._record_agent_episode(
        ws,
        f"导出无密文七十二变便携技能包《{clean_label}》（合体变 {len(portable_combos)} 个 · 模板 {len(portable_templates)} 套 · SHA-256={zip_sha256[:12]}）。",
        source="soul_72_transformations:export_72_skill_pack",
    )
    return {
        "ok": True,
        "pack": receipt,
        "pack_document": pack_doc,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def import_72_skill_pack(
    workspace_root: str | Path,
    *,
    pack_data: dict[str, Any] | None = None,
    pack_path: str = "",
) -> dict[str, Any]:
    """Validate and import a secret-free portable 72-Skill Pack (deduplicating combos & templates by fingerprint)."""
    s72 = _deps()
    ws = Path(workspace_root).resolve()
    doc: dict[str, Any] = {}
    if isinstance(pack_data, dict) and pack_data:
        doc = dict(pack_data)
    elif pack_path:
        src = Path(pack_path)
        if not src.is_absolute():
            src = (ws / src).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"skill pack not found: {pack_path}")
        if src.suffix.lower() == ".zip":
            with zipfile.ZipFile(src, "r") as zf:
                doc = json.loads(zf.read("muse_72_skill_pack.json").decode("utf-8"))
        else:
            doc = json.loads(src.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema_version") != "muse_72_portable_pack_v1":
        raise ValueError("invalid 72-skill portable pack schema_version")

    existing_combo_fps = {str(c.get("fingerprint") or "") for c in s72._read_jsonl(s72._combos_path(ws), limit=200)}
    existing_tpl_fps = {str(t.get("fingerprint") or "") for t in s72.list_chain_templates(ws, limit=200)}

    imported_combos = 0
    skipped_combos = 0
    for c in doc.get("combos") or []:
        if not isinstance(c, dict):
            continue
        valid_codes = [str(x).upper() for x in (c.get("source_codes") or []) if str(x).upper() in s72._BY_CODE]
        if len(valid_codes) < 2:
            skipped_combos += 1
            continue
        fp = str(c.get("fingerprint") or "")
        if fp and fp in existing_combo_fps:
            skipped_combos += 1
            continue
        res = s72.fuse_combo_transformation(ws, codes=valid_codes[:3], combo_name=str(c.get("name") or ""), intent=str(c.get("intent") or ""))
        existing_combo_fps.add(str(res["combo"]["fingerprint"]))
        imported_combos += 1

    imported_templates = 0
    skipped_templates = 0
    for t in doc.get("templates") or []:
        if not isinstance(t, dict):
            continue
        valid_codes = [str(x).upper() for x in (t.get("codes") or []) if str(x).upper() in s72._BY_CODE]
        if len(valid_codes) < 2:
            skipped_templates += 1
            continue
        fp = str(t.get("fingerprint") or "")
        if fp and fp in existing_tpl_fps:
            skipped_templates += 1
            continue
        res = s72.save_chain_template(
            ws,
            name=str(t.get("name") or ""),
            codes=valid_codes[:6],
            goal=str(t.get("default_goal") or ""),
            language=str(t.get("language") or "zh-HK"),
            auto_wan21_stage=bool(t.get("auto_wan21_stage", False)),
        )
        existing_tpl_fps.add(str(res["template"]["fingerprint"]))
        imported_templates += 1

    existing_custom_fps = {
        str(m.get("fingerprint") or "")
        for m in s72._all_spirit_materials(ws)
        if m.get("custom") and m.get("fingerprint")
    }
    imported_custom_materials = 0
    skipped_custom_materials = 0
    for cm in doc.get("custom_materials") or []:
        if not isinstance(cm, dict) or not str(cm.get("name") or "").strip():
            skipped_custom_materials += 1
            continue
        fp = str(cm.get("fingerprint") or "")
        if fp and fp in existing_custom_fps:
            skipped_custom_materials += 1
            continue
        cm_res = s72.forge_custom_spirit_material(
            ws,
            name=str(cm.get("name") or ""),
            grade=str(cm.get("grade") or "仙品"),
            element=str(cm.get("element") or "木"),
            realm_key=str(cm.get("realm_key") or "visual"),
            aura_power=int(cm.get("aura_power") or 185),
            sonic_freq_hz=float(cm.get("sonic_freq_hz") or 528.0),
            visual_palette=str(cm.get("visual_palette") or ""),
            vitality_note=str(cm.get("vitality_note") or ""),
            creative_hook=str(cm.get("creative_hook") or ""),
        )
        existing_custom_fps.add(str(cm_res["material"]["fingerprint"]))
        imported_custom_materials += 1

    mat_lookup = s72._material_lookup(ws)
    existing_elixir_fps = {str(e.get("fingerprint") or "") for e in s72._read_jsonl(s72._elixirs_log_path(ws), limit=200)}
    imported_elixirs = 0
    skipped_elixirs = 0
    for ex in doc.get("spirit_elixirs") or []:
        if not isinstance(ex, dict):
            continue
        valid_mats = [str(x).upper() for x in (ex.get("material_codes") or []) if str(x).upper() in mat_lookup]
        if len(valid_mats) < 2:
            skipped_elixirs += 1
            continue
        fp = str(ex.get("fingerprint") or "")
        if fp and fp in existing_elixir_fps:
            skipped_elixirs += 1
            continue
        res = s72.refine_spirit_elixir(
            ws,
            material_codes=valid_mats[:3],
            elixir_name=str(ex.get("name") or ""),
            skill_code=str(ex.get("skill_code") or "T20"),
            intent=str(ex.get("intent") or ""),
            auto_render_film=False,
        )
        existing_elixir_fps.add(str(res["elixir"]["fingerprint"]))
        imported_elixirs += 1

    existing_mix_fps = {str(mx.get("fingerprint") or "") for mx in s72._read_jsonl(s72._spirit_mixes_log_path(ws), limit=200)}
    imported_mixes = 0
    skipped_mixes = 0
    for mx in doc.get("spirit_mixes") or []:
        if not isinstance(mx, dict):
            continue
        valid_mats = [str(x).upper() for x in (mx.get("material_codes") or []) if str(x).upper() in mat_lookup]
        if len(valid_mats) < 2:
            skipped_mixes += 1
            continue
        fp = str(mx.get("fingerprint") or "")
        if fp and fp in existing_mix_fps:
            skipped_mixes += 1
            continue
        mx_res = s72.synthesize_multi_material_mix_wav(
            ws,
            material_codes=valid_mats[:5],
            title=str(mx.get("title") or ""),
            duration_sec=4.0,
            style=str(mx.get("style") or "vitality_chord"),
        )
        existing_mix_fps.add(str(mx_res["mix"]["fingerprint"]))
        imported_mixes += 1

    mem = s72._record_agent_episode(
        ws,
        f"导入便携七十二变技能包：新增合体变 {imported_combos} 个（跳过 {skipped_combos}），新增模板 {imported_templates} 套（跳过 {skipped_templates}），新增自炼灵材 {imported_custom_materials} 味（跳过 {skipped_custom_materials}），新增灵丹配方 {imported_elixirs} 枚（跳过 {skipped_elixirs}），新增混音共鸣 {imported_mixes} 首（跳过 {skipped_mixes}）。",
        source="soul_72_transformations:import_72_skill_pack",
    )
    return {
        "ok": True,
        "imported_combos": imported_combos,
        "skipped_combos": skipped_combos,
        "imported_templates": imported_templates,
        "imported_custom_materials": imported_custom_materials,
        "skipped_custom_materials": skipped_custom_materials,
        "skipped_templates": skipped_templates,
        "imported_elixirs": imported_elixirs,
        "skipped_elixirs": skipped_elixirs,
        "imported_mixes": imported_mixes,
        "skipped_mixes": skipped_mixes,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


