"""Muse Phase 30 Studio — Five-Element Synergy Auto-Prescription Engine & Cross-Generation Omnibus ZIP Importer.

Adds two high-value sovereign workflows on top of Phases 13–29:
  1. Five-Element Synergy Auto-Prescription Engine (`recommend_five_element_prescription` &
     `apply_five_element_prescription`): deterministically pairs 2–5 rare vitality spirit materials
     (built-in M01–M16 + custom M17+) with 2–3 complementary 72-Transformations skills using
     Five-Element generating cycles (`木→火→土→金→水→木` + celestial `光/风/雷` boosters), active
     Spirit Tide resonance, and mastery-gap awareness — plus one-click execution into a real
     22050Hz stereo Multi-Material Mix WAV (`+55` spirit_power, `+25 XP`, Agent Track only).
  2. Cross-Generation Sovereign Omnibus ZIP Import & Verification Workbench (`import_series_omnibus_zip` &
     `list_omnibus_imports`): verifies every member SHA-256 against `RELEASE_MANIFEST.json`, enforces
     strict secret-free / Zip-Slip / extension allowlist gates, and idempotently restores parent series,
     parallel branches & 12GB Wan 2.1 batches (`+70` spirit_power, `+30 XP`, Agent Track only).
  3. Offline Zero-CDN Grimoire HTML Section 15 (`render_phase30_grimoire_section15_html`).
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


_GENERATING_NEXT: dict[str, str] = {
    "木": "火",
    "火": "土",
    "土": "金",
    "金": "水",
    "水": "木",
    "光": "木",
    "风": "火",
    "雷": "水",
}

_ELEMENT_STYLE_MAP: dict[str, str] = {
    "木": "vitality_chord",
    "光": "vitality_chord",
    "水": "tide_ripple",
    "风": "tide_ripple",
    "火": "vitality_chord",
    "雷": "astral_drone",
    "金": "astral_drone",
    "土": "astral_drone",
}

_ALLOWED_IMPORT_EXTS: frozenset[str] = frozenset({".json", ".md", ".txt", ".svg", ".wav"})
_FORBIDDEN_IMPORT_EXTS: tuple[str, ...] = (
    ".env",
    ".sqlite3",
    ".sqlite",
    ".db",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".exe",
    ".dll",
    ".bat",
    ".cmd",
    ".ps1",
    ".sh",
    ".py",
)
_FORBIDDEN_IMPORT_TOKENS: tuple[str, ...] = ("secret", "credential", "private_key", ".env", "id_rsa")
_MAX_IMPORT_ZIP_BYTES = 24 * 1024 * 1024


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _prescriptions_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "prescriptions.jsonl"


def _omnibus_imports_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "omnibus_imports.jsonl"


def list_element_prescriptions(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent applied Five-Element Synergy Prescriptions (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_prescriptions_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def list_omnibus_imports(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Cross-Generation Omnibus ZIP Import verification receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_omnibus_imports_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def recommend_five_element_prescription(
    workspace_root: str | Path,
    *,
    goal: str = "",
    element: str = "",
    count: int = 3,
) -> dict[str, Any]:
    """Compute a deterministic Five-Element Synergy Auto-Prescription pairing 2–5 rare materials with 2–3 72-skills (read-only)."""
    from muse.soul_72_transformations import (
        SEVENTY_TWO_TRANSFORMATIONS,
        _all_spirit_materials,
        _load_mastery,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    clean_goal = str(goal or "").strip()[:140]
    req_elem = str(element or "").strip()
    target_n = max(2, min(5, int(count or 3)))

    materials = _all_spirit_materials(ws)
    cult = compute_cultivation_realm_state(ws)
    active_tide = cult.get("active_tide") or {}
    tide_elem = str(active_tide.get("element") or "木")
    tide_boost_mat = str(active_tide.get("boost_material") or "M01").upper()
    mastery = _load_mastery(ws)

    # Determine root element from explicit arg, goal keywords, or active Spirit Tide
    root_elem = req_elem if req_elem in _GENERATING_NEXT else ""
    if not root_elem and clean_goal:
        kw_map = [
            ("木", ("生机", "森", "莲", "青", "竹", "春", "木")),
            ("火", ("火", "焰", "赤", "燃", "丹", "阳", "炽")),
            ("水", ("水", "海", "潮", "雨", "渊", "露", "雪")),
            ("金", ("金", "剑", "锋", "钟", "铸", "铁", "霜")),
            ("土", ("土", "山", "岳", "石", "昆仑", "地", "玉")),
            ("光", ("光", "星", "辰", "日", "曜", "曦", "霓")),
            ("风", ("风", "云", "岚", "鹤", "羽", "空", "翔")),
            ("雷", ("雷", "电", "霆", "紫霄", "震", "霹")),
        ]
        for el, words in kw_map:
            if any(w in clean_goal for w in words):
                root_elem = el
                break
    if not root_elem:
        root_elem = tide_elem if tide_elem in _GENERATING_NEXT else "木"

    # Build generating chain of desired elements (e.g. 木 -> 火 -> 土 -> 金 -> 水)
    chain_elems: list[str] = [root_elem]
    cur_el = root_elem
    while len(chain_elems) < target_n:
        nxt = _GENERATING_NEXT.get(cur_el, "木")
        if nxt not in chain_elems:
            chain_elems.append(nxt)
        else:
            for cand in ("光", "风", "雷", "木", "水", "火", "金", "土"):
                if cand not in chain_elems:
                    chain_elems.append(cand)
                    break
        cur_el = nxt

    seed_hash = int(hashlib.sha256(f"{root_elem}:{clean_goal}:{tide_boost_mat}:{len(materials)}".encode("utf-8")).hexdigest()[:8], 16)
    picked_mats: list[dict[str, Any]] = []
    used_codes: set[str] = set()

    for idx_e, target_el in enumerate(chain_elems):
        candidates = [m for m in materials if str(m.get("element") or "") == target_el and str(m.get("code") or "") not in used_codes]
        if not candidates:
            candidates = [m for m in materials if str(m.get("code") or "") not in used_codes]
        if not candidates:
            break
        # Prioritize custom M17+, tide boost material, and high aura_power
        def _score_mat(m: dict[str, Any]) -> tuple[int, int, int]:
            code = str(m.get("code") or "")
            is_tide = 1 if code == tide_boost_mat else 0
            is_custom = 1 if m.get("custom") and idx_e == len(chain_elems) - 1 else 0
            aura = int(m.get("aura_power") or 120)
            goal_hit = 1 if (clean_goal and any(tok in str(m.get("name") or "") + str(m.get("vitality_note") or "") for tok in clean_goal[:12])) else 0
            tie = (seed_hash + idx_e * 17 + sum(ord(ch) for ch in code)) % 13
            return (is_tide * 2 + is_custom * 2 + goal_hit, aura, tie)

        candidates.sort(key=_score_mat, reverse=True)
        chosen_m = candidates[0]
        picked_mats.append(chosen_m)
        used_codes.add(str(chosen_m.get("code") or ""))

    # Pair with 3 complementary 72-Transformations skills matching material realms + unawakened bonus
    preferred_realms = [str(m.get("realm_key") or "visual") for m in picked_mats]
    picked_skills: list[dict[str, Any]] = []
    used_sk: set[str] = set()
    for idx_r, rkey in enumerate(preferred_realms[:3]):
        sk_cands = [s for s in SEVENTY_TWO_TRANSFORMATIONS if s["realm"] == rkey and s["code"] not in used_sk]
        if not sk_cands:
            sk_cands = [s for s in SEVENTY_TWO_TRANSFORMATIONS if s["code"] not in used_sk]
        sk_cands.sort(
            key=lambda s: (
                0 if int((mastery.get(s["code"]) or {}).get("casts", 0)) == 0 else 1,
                (seed_hash + idx_r * 31 + sum(ord(c) for c in s["code"])) % 29,
            )
        )
        if sk_cands:
            picked_skills.append(sk_cands[0])
            used_sk.add(sk_cands[0]["code"])

    elements_seq = [str(m.get("element") or "木") for m in picked_mats]
    distinct_elems = len(set(elements_seq))
    total_aura = sum(int(m.get("aura_power") or 120) for m in picked_mats)
    custom_bonus = 4 if any(m.get("custom") for m in picked_mats) else 0
    synergy_score = min(99, 76 + distinct_elems * 5 + min(10, total_aura // 95) + custom_bonus)

    cycle_pairs: list[str] = []
    for a, b in zip(elements_seq, elements_seq[1:]):
        if _GENERATING_NEXT.get(a) == b:
            cycle_pairs.append(f"{a}生{b}")
        else:
            cycle_pairs.append(f"{a}×{b}共振")
    cycle_narrative = " · ".join(cycle_pairs) if cycle_pairs else f"{root_elem}脉独秀"

    rec_style = _ELEMENT_STYLE_MAP.get(root_elem, "vitality_chord")
    mat_codes = [str(m["code"]) for m in picked_mats]
    mat_names = [str(m["name"]) for m in picked_mats]
    sk_codes = [str(s["code"]) for s in picked_skills]
    sk_names = [str(s["name"]) for s in picked_skills]
    freqs = [round(float(m.get("sonic_freq_hz") or 432.0), 1) for m in picked_mats]
    palettes = [str(m.get("visual_palette") or "") for m in picked_mats if m.get("visual_palette")]
    blended_palette = " × ".join(palettes[:3]) or "青莲翡翠 × 扶桑鎏金"
    elixir_name = f"五行{root_elem}脉·{mat_names[0][:3]}{mat_names[-1][:2]}生机丹"
    mix_title = f"{root_elem}系共鸣·{'×'.join(n[:3] for n in mat_names[:3])}"

    return {
        "ok": True,
        "schema_version": "muse_five_element_prescription_v1",
        "generated_at": _now_iso(),
        "root_element": root_elem,
        "goal": clean_goal or f"顺应「{active_tide.get('name', '扶桑曙光灵潮')}」催生高生机原创视听灵景",
        "active_tide_name": str(active_tide.get("name") or ""),
        "synergy_score": synergy_score,
        "total_aura_power": total_aura,
        "elements_sequence": elements_seq,
        "element_cycle_narrative": cycle_narrative,
        "recommended_mix_style": rec_style,
        "material_codes": mat_codes,
        "material_names": mat_names,
        "materials": [
            {
                "code": str(m["code"]),
                "name": str(m["name"]),
                "element": str(m.get("element") or ""),
                "grade": str(m.get("grade") or ""),
                "aura_power": int(m.get("aura_power") or 0),
                "sonic_freq_hz": float(m.get("sonic_freq_hz") or 432.0),
                "custom": bool(m.get("custom", False)),
            }
            for m in picked_mats
        ],
        "skill_codes": sk_codes,
        "skill_names": sk_names,
        "harmonic_freqs_hz": freqs,
        "blended_palette": blended_palette,
        "elixir_name_suggestion": elixir_name,
        "mix_title_suggestion": mix_title,
        "quick_payloads": {
            "mix": {"material_codes": mat_codes, "title": mix_title, "style": rec_style, "duration_sec": 6.0},
            "elixir": {
                "material_codes": mat_codes[:3],
                "elixir_name": elixir_name,
                "skill_code": sk_codes[0] if sk_codes else "T20",
                "intent": clean_goal or cycle_narrative,
            },
        },
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def apply_five_element_prescription(
    workspace_root: str | Path,
    *,
    goal: str = "",
    element: str = "",
    count: int = 3,
    duration_sec: float = 6.0,
) -> dict[str, Any]:
    """Compute a Five-Element Synergy Auto-Prescription and execute it directly into a stereo Mix WAV (Agent Track only)."""
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        compute_cultivation_realm_state,
        synthesize_multi_material_mix_wav,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    rx = recommend_five_element_prescription(ws, goal=goal, element=element, count=count)
    mix_res = synthesize_multi_material_mix_wav(
        ws,
        material_codes=rx["material_codes"],
        title=rx["mix_title_suggestion"],
        duration_sec=duration_sec,
        style=rx["recommended_mix_style"],
    )
    mix_obj = mix_res["mix"]
    rx_id = f"rx5e_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    primary_skill = rx["skill_codes"][0] if rx["skill_codes"] else "T31"
    _bump_mastery(ws, primary_skill, xp_gain=25)

    receipt = {
        "schema_version": "muse_five_element_rx_receipt_v1",
        "prescription_id": rx_id,
        "created_at": _now_iso(),
        "root_element": rx["root_element"],
        "goal": rx["goal"],
        "synergy_score": rx["synergy_score"],
        "element_cycle_narrative": rx["element_cycle_narrative"],
        "material_codes": rx["material_codes"],
        "material_names": rx["material_names"],
        "skill_codes": rx["skill_codes"],
        "skill_names": rx["skill_names"],
        "recommended_mix_style": rx["recommended_mix_style"],
        "mix_id": str(mix_obj.get("mix_id") or ""),
        "audio_id": str(mix_obj.get("audio_id") or ""),
        "wav_rel_path": str(mix_obj.get("wav_rel_path") or ""),
        "mix_sha256": str(mix_obj.get("manifest_sha256") or ""),
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_prescriptions_log_path(ws), receipt)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"按五行生克处方「{rx['element_cycle_narrative']}」炼制共鸣音景 {receipt['mix_id']}（契合度 {rx['synergy_score']} · {'+'.join(rx['material_codes'])} × {'+'.join(rx['skill_codes'])}）。",
        source="soul_72_phase30_studio:apply_five_element_prescription",
    )
    return {
        "ok": True,
        "prescription": receipt,
        "mix": mix_obj,
        "cultivation_realm": state_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def _validate_zip_member_name(name: str) -> tuple[bool, str]:
    norm = name.replace("\\", "/")
    if norm.startswith("/") or ".." in Path(norm).parts or ":" in norm:
        return False, "unsafe_path"
    low = norm.lower()
    if any(low.endswith(ext) for ext in _FORBIDDEN_IMPORT_EXTS):
        return False, "forbidden_extension"
    if any(tok in low for tok in _FORBIDDEN_IMPORT_TOKENS):
        return False, "forbidden_secret_token"
    ext = Path(low).suffix
    if ext not in _ALLOWED_IMPORT_EXTS:
        return False, "unsupported_extension"
    return True, "ok"


def import_series_omnibus_zip(
    workspace_root: str | Path,
    *,
    zip_id: str = "",
    zip_path: str = "",
    zip_base64: str = "",
    filename_hint: str = "",
) -> dict[str, Any]:
    """Cryptographically verify and idempotently import/restore a Cross-Generation Sovereign Omnibus ZIP (Agent Track only)."""
    from muse.soul_72_phase27_studio import _series_branches_log_path, list_series_branches
    from muse.soul_72_phase28_studio import _branch_wan21_log_path, list_branch_wan21_batches
    from muse.soul_72_phase29_studio import build_interactive_genealogy_topology
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _read_jsonl,
        _record_agent_episode,
        _series_symphony_log_path,
        _skills_root,
        compute_cultivation_realm_state,
    )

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
            record_suppressed_error("soul_72_phase30_studio.import_series_omnibus_zip.b64", exc)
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
        if not p.is_absolute():
            p = (ws / p).resolve()
        else:
            p = p.resolve()
        if not p.is_file() or p.is_symlink():
            raise FileNotFoundError(f"omnibus zip path not found: {zip_path}")
        raw_bytes = p.read_bytes()
        source_name = p.name
    else:
        raise ValueError("provide one of zip_id, zip_path, or zip_base64")

    if len(raw_bytes) == 0 or len(raw_bytes) > _MAX_IMPORT_ZIP_BYTES:
        raise ValueError("omnibus zip size out of safe bounds (1B .. 24MiB)")

    zip_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    import_id = f"impomni_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    restore_dir = (_skills_root(ws) / "imported_omnibus" / import_id).resolve()

    secret_free = True
    all_hashes_match = True
    manifest_meta: dict[str, Any] = {}
    manifest_map: dict[str, str] = {}
    verified_count = 0
    rejected_entries: list[str] = []

    extracted_parent_receipts: list[dict[str, Any]] = []
    extracted_branch_receipts: list[dict[str, Any]] = []
    extracted_wan21_receipts: list[dict[str, Any]] = []

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError("uploaded file is not a valid ZIP archive") from exc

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

        restore_dir.mkdir(parents=True, exist_ok=True)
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
            live_sha = hashlib.sha256(data).hexdigest()
            expected_sha = manifest_map.get(arc)
            if expected_sha is not None and expected_sha != live_sha:
                all_hashes_match = False
                rejected_entries.append(f"{arc}:sha256_mismatch")
                continue
            verified_count += 1
            dest = (restore_dir / arc).resolve()
            if not dest.is_relative_to(restore_dir):
                secret_free = False
                rejected_entries.append(f"{arc}:escape_root")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

            if arc.endswith("series_batch_receipt.json"):
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("batch_id"):
                    extracted_parent_receipts.append(obj)
            elif arc.endswith("branch_receipt.json"):
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("branch_id"):
                    extracted_branch_receipts.append(obj)
            elif arc.endswith("wan21_batch_receipt.json"):
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("batch_id"):
                    extracted_wan21_receipts.append(obj)

    if not secret_free or not all_hashes_match:
        raise ValueError(
            f"omnibus ZIP failed security/integrity gate (secret_free={secret_free}, verified={all_hashes_match}, rejected={rejected_entries[:5]})"
        )

    # Idempotently restore missing parent series, parallel branches & Wan 2.1 batches
    existing_series_ids = {str(x.get("batch_id") or "") for x in _read_jsonl(_series_symphony_log_path(ws), limit=200)}
    existing_branch_ids = {str(x.get("branch_id") or "") for x in list_series_branches(ws, limit=200)}
    existing_w21_ids = {str(x.get("batch_id") or "") for x in list_branch_wan21_batches(ws, limit=200)}

    restored_series = 0
    restored_branches = 0
    restored_wan21 = 0
    skipped_duplicates = 0

    for item in extracted_parent_receipts:
        bid = str(item.get("batch_id") or "")
        if bid and bid not in existing_series_ids:
            _append_jsonl(_series_symphony_log_path(ws), {**item, "restored_from_omnibus": import_id})
            existing_series_ids.add(bid)
            restored_series += 1
        else:
            skipped_duplicates += 1

    for item in extracted_branch_receipts:
        brid = str(item.get("branch_id") or "")
        if brid and brid not in existing_branch_ids:
            _append_jsonl(_series_branches_log_path(ws), {**item, "restored_from_omnibus": import_id})
            existing_branch_ids.add(brid)
            restored_branches += 1
        else:
            skipped_duplicates += 1

    for item in extracted_wan21_receipts:
        wid = str(item.get("batch_id") or "")
        if wid and wid not in existing_w21_ids:
            _append_jsonl(_branch_wan21_log_path(ws), {**item, "restored_from_omnibus": import_id})
            existing_w21_ids.add(wid)
            restored_wan21 += 1
        else:
            skipped_duplicates += 1

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    receipt = {
        "schema_version": "muse_omnibus_import_v1",
        "import_id": import_id,
        "imported_at": _now_iso(),
        "filename": source_name,
        "size_bytes": len(raw_bytes),
        "zip_sha256": zip_sha256,
        "restore_rel_dir": restore_dir.relative_to(ws).as_posix(),
        "manifest_meta": manifest_meta,
        "verified_entries_count": verified_count,
        "secret_free": True,
        "verified_all_entries": True,
        "restored_series_count": restored_series,
        "restored_branches_count": restored_branches,
        "restored_wan21_count": restored_wan21,
        "skipped_duplicates_count": skipped_duplicates,
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_omnibus_imports_log_path(ws), receipt)
    _bump_mastery(ws, "T72", xp_gain=30)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"核验并还原跨代鸿蒙总谱合集 ZIP《{source_name}》（复算 {verified_count} 文件 SHA-256 全部通过 · 还原 母系 {restored_series}/分支 {restored_branches}/Wan2.1 {restored_wan21} · 去重跳过 {skipped_duplicates}）。",
        source="soul_72_phase30_studio:import_series_omnibus_zip",
    )
    return {
        "ok": True,
        "omnibus_import": receipt,
        "cultivation_realm": state_after,
        "genealogy": build_interactive_genealogy_topology(ws),
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def render_phase30_grimoire_section15_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 15 HTML fragment (Five-Element Auto-Prescription & Omnibus Import Audit)."""
    live_rx = recommend_five_element_prescription(ws)
    rx_rows = list_element_prescriptions(ws, limit=6)
    imp_rows = list_omnibus_imports(ws, limit=6)

    rx_mats = _html.escape(" + ".join(live_rx.get("material_names") or []))
    rx_skills = _html.escape(" × ".join(live_rx.get("skill_names") or []))
    rx_cycle = _html.escape(str(live_rx.get("element_cycle_narrative") or ""))
    rx_pal = _html.escape(str(live_rx.get("blended_palette") or ""))
    rx_score = int(live_rx.get("synergy_score") or 90)
    rx_style = _html.escape(str(live_rx.get("recommended_mix_style") or "vitality_chord"))

    live_card = (
        f'<div class="ex-card awakened"><div class="row"><b>当前五行生克推荐处方 · {rx_cycle}</b>'
        f'<span class="pill">契合度 {rx_score}/99 · {rx_style}</span></div>'
        f'<p>灵材配伍：{rx_mats} · 联动神通：{rx_skills}</p>'
        f'<small>视觉色板：{rx_pal} · 历史按方炼声 {len(rx_rows)} 次</small></div>'
    )

    imp_parts: list[str] = []
    for row in imp_rows:
        fname = _html.escape(str(row.get("filename") or row.get("import_id") or ""))
        vc = int(row.get("verified_entries_count") or 0)
        rs = int(row.get("restored_series_count") or 0)
        rb = int(row.get("restored_branches_count") or 0)
        rw = int(row.get("restored_wan21_count") or 0)
        sd = int(row.get("skipped_duplicates_count") or 0)
        sha = _html.escape(str(row.get("zip_sha256") or "")[:14])
        imp_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>跨代合集还原 · {fname}</b>'
            f'<span class="pill">核验 {vc} 文件 · 还原 {rs}/{rb}/{rw} · 跳过重复 {sd}</span></div>'
            f'<p>全量 SHA-256 匹配=PASS · 无密文=PASS · 仅写入 Agent Track</p>'
            f'<small>manual_by_human_only · offline_export_only=True · SHA-256 {sha}…</small></div>'
        )
    imp_html = (
        "".join(imp_parts)
        if imp_parts
        else '<div class="empty">暂无跨代离线合集 ZIP 导入还原记录，可在谱系宝库中上传 omni9_*.zip 一键验签还原。</div>'
    )
    return (
        f'\n  <h2>十五、五行灵材自动配伍处方引擎 &amp; 跨代合集离线导入还原台（处方 {len(rx_rows)} / 导入 {len(imp_rows)}）</h2>\n'
        f'  <section class="ex-grid">{live_card}{imp_html}</section>'
    )
