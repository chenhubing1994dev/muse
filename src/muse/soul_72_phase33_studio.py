"""Muse Phase 33 Studio — Dual-Engine Bridge ZIP Cross-Device Diff/Restore Workbench & Full-Cycle Spirit Creative Almanac Exporter.

Adds three sovereign workflows on top of Phases 13–32:
  1. Dual-Engine Bridge ZIP Cross-Device Pre-Import Read-Only Diff & Idempotent Restore
     (`diff_prescription_bridge_zip`, `import_prescription_bridge_zip`, `list_bridge_zip_imports`):
     verifies Zip-Slip / allowlist / secret-free / per-file SHA-256 gates on `rxzip_*.zip`
     (via `zip_id`, `zip_path`, or browser-uploaded `zip_base64 <= 24 MiB`), previews exact
     new-vs-duplicate counts without mutating state (`read_only=True`), and idempotently restores
     dual-engine bridges, source Five-Element prescriptions, and 9:16 film bridge records
     (`+75` spirit_power, `+30 XP` on `T72`, Agent Track only, `secret_free=True`,
     `offline_export_only=True`, `manual_by_human_only`).
  2. 72-Transformations × Five-Element Full-Cycle Sovereign Creative Almanac Exporter
     (`export_spirit_creative_almanac`, `list_spirit_almanacs`): compiles a publication-ready
     offline Markdown Almanac (`SPIRIT_CREATIVE_ALMANAC.md` + SHA-256 `almanac_manifest.json`)
     covering Cultivation Realm progression, awakened 72-Transformations skills, built-in & custom
     (M17+) rare vitality spirit materials, 8-element Star-Map energy rankings, Five-Element
     prescriptions, dual-engine bridges, series genealogy & 4-platform human sign-off ledger
     (`+60` spirit_power, `+25 XP` on `T66`, Agent Track only).
  3. Offline Zero-CDN Grimoire HTML Section 18 (`render_phase33_grimoire_section18_html`).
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


_ALLOWED_BRIDGE_ZIP_EXTS: frozenset[str] = frozenset({".json", ".md", ".txt", ".svg", ".wav", ".png"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _bridge_zip_imports_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "bridge_zip_imports.jsonl"


def _almanacs_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "spirit_almanacs.jsonl"


def list_bridge_zip_imports(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Dual-Engine Bridge ZIP cross-device restore receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_bridge_zip_imports_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def list_spirit_almanacs(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent Full-Cycle Spirit Creative Almanac export receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_almanacs_log_path(ws), limit=max(1, min(60, int(limit or 12))))


def _validate_bridge_zip_member(name: str) -> tuple[bool, str]:
    from muse.soul_72_phase30_studio import _FORBIDDEN_IMPORT_EXTS, _FORBIDDEN_IMPORT_TOKENS

    norm = name.replace("\\", "/")
    if norm.startswith("/") or ".." in Path(norm).parts or ":" in norm:
        return False, "unsafe_path"
    low = norm.lower()
    if any(low.endswith(ext) for ext in _FORBIDDEN_IMPORT_EXTS):
        return False, "forbidden_extension"
    if any(tok in low for tok in _FORBIDDEN_IMPORT_TOKENS):
        return False, "forbidden_secret_token"
    ext = Path(low).suffix
    if ext not in _ALLOWED_BRIDGE_ZIP_EXTS:
        return False, "unsupported_extension"
    return True, "ok"


def _load_bridge_zip_bytes(
    ws: Path,
    *,
    zip_id: str = "",
    zip_path: str = "",
    zip_base64: str = "",
    filename_hint: str = "",
) -> tuple[bytes, str]:
    from muse.soul_72_phase30_studio import _MAX_IMPORT_ZIP_BYTES
    from muse.soul_72_transformations import _skills_root

    source_name = str(filename_hint or "").strip() or "uploaded_bridge_bundle.zip"
    if str(zip_base64 or "").strip():
        b64_clean = str(zip_base64).strip()
        if "," in b64_clean and b64_clean.lower().startswith("data:"):
            b64_clean = b64_clean.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(b64_clean, validate=True)
        except Exception as exc:
            record_suppressed_error("soul_72_phase33_studio._load_bridge_zip_bytes.b64", exc)
            raise ValueError("invalid zip_base64 payload") from exc
    elif str(zip_id or "").strip():
        clean_zid = str(zip_id).strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", clean_zid):
            raise ValueError("invalid zip_id")
        out_root = (_skills_root(ws) / "release_zips").resolve()
        candidate = (out_root / f"{clean_zid}.zip").resolve()
        if not candidate.is_relative_to(out_root) or not candidate.is_file() or candidate.is_symlink():
            raise FileNotFoundError(f"bridge zip not found: {clean_zid}")
        raw_bytes = candidate.read_bytes()
        source_name = candidate.name
    elif str(zip_path or "").strip():
        p = Path(str(zip_path).strip())
        p = (ws / p).resolve() if not p.is_absolute() else p.resolve()
        if not p.is_file() or p.is_symlink():
            raise FileNotFoundError(f"bridge zip path not found: {zip_path}")
        raw_bytes = p.read_bytes()
        source_name = p.name
    else:
        raise ValueError("provide one of zip_id, zip_path, or zip_base64")

    if len(raw_bytes) == 0 or len(raw_bytes) > _MAX_IMPORT_ZIP_BYTES:
        raise ValueError("bridge zip size out of safe bounds (1B .. 24MiB)")
    return raw_bytes, source_name


def _scan_bridge_zip(raw_bytes: bytes, source_name: str) -> dict[str, Any]:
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
    verified_files: list[tuple[str, bytes]] = []
    found_bridges: list[dict[str, Any]] = []
    found_prescriptions: list[dict[str, Any]] = []
    found_films: list[dict[str, Any]] = []

    with zf:
        if "RELEASE_MANIFEST.json" not in zf.namelist():
            raise ValueError("bridge ZIP missing required RELEASE_MANIFEST.json")
        try:
            man = json.loads(zf.read("RELEASE_MANIFEST.json").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("corrupted RELEASE_MANIFEST.json inside bridge ZIP") from exc
        if not isinstance(man, dict):
            raise ValueError("RELEASE_MANIFEST.json must be a JSON object")
        manifest_meta = {
            "source_kind": str(man.get("source_kind") or ""),
            "source_id": str(man.get("source_id") or ""),
            "prescription_id": str(man.get("prescription_id") or ""),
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
            ok_name, reason = _validate_bridge_zip_member(arc)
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
            verified_files.append((arc, data))
            if arc == "bridge_receipt.json":
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("bridge_id"):
                    found_bridges.append(obj)
            elif arc == "prescription_receipt.json":
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("prescription_id"):
                    found_prescriptions.append(obj)
            elif arc == "film_bridge_receipt.json":
                obj = json.loads(data.decode("utf-8"))
                if isinstance(obj, dict) and obj.get("bridge_id"):
                    found_films.append(obj)

    return {
        "secret_free": secret_free,
        "all_hashes_match": all_hashes_match,
        "verified_count": verified_count,
        "rejected_entries": rejected_entries,
        "manifest_meta": manifest_meta,
        "verified_files": verified_files,
        "found_bridges": found_bridges,
        "found_prescriptions": found_prescriptions,
        "found_films": found_films,
    }


def diff_prescription_bridge_zip(
    workspace_root: str | Path,
    *,
    zip_id: str = "",
    zip_path: str = "",
    zip_base64: str = "",
    filename_hint: str = "",
) -> dict[str, Any]:
    """Read-only cryptographic pre-import dry-run Diff auditor for Dual-Engine Bridge ZIPs (zero state mutation)."""
    from muse.soul_72_phase27_studio import list_mix_films
    from muse.soul_72_phase30_studio import list_element_prescriptions
    from muse.soul_72_phase31_studio import list_prescription_bridges

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    raw_bytes, source_name = _load_bridge_zip_bytes(
        ws, zip_id=zip_id, zip_path=zip_path, zip_base64=zip_base64, filename_hint=filename_hint
    )
    zip_sha = _sha256_bytes(raw_bytes)
    scan = _scan_bridge_zip(raw_bytes, source_name)

    existing_bridge_ids = {str(x.get("bridge_id") or "") for x in list_prescription_bridges(ws, limit=200)}
    existing_rx_ids = {str(x.get("prescription_id") or "") for x in list_element_prescriptions(ws, limit=200)}
    existing_film_ids = {str(x.get("bridge_id") or "") for x in list_mix_films(ws, limit=200)}

    new_bridges = [
        {"id": str(x["bridge_id"]), "title": str(x.get("title") or x["bridge_id"])}
        for x in scan["found_bridges"]
        if str(x["bridge_id"]) not in existing_bridge_ids
    ]
    dup_bridges = [
        {"id": str(x["bridge_id"]), "title": str(x.get("title") or x["bridge_id"])}
        for x in scan["found_bridges"]
        if str(x["bridge_id"]) in existing_bridge_ids
    ]
    new_prescriptions = [
        {"id": str(x["prescription_id"]), "title": str(x.get("element_cycle_narrative") or x["prescription_id"])}
        for x in scan["found_prescriptions"]
        if str(x["prescription_id"]) not in existing_rx_ids
    ]
    dup_prescriptions = [
        {"id": str(x["prescription_id"]), "title": str(x.get("element_cycle_narrative") or x["prescription_id"])}
        for x in scan["found_prescriptions"]
        if str(x["prescription_id"]) in existing_rx_ids
    ]
    new_films = [
        {"id": str(x["bridge_id"]), "title": str(x.get("title") or x["bridge_id"])}
        for x in scan["found_films"]
        if str(x["bridge_id"]) not in existing_film_ids
    ]
    dup_films = [
        {"id": str(x["bridge_id"]), "title": str(x.get("title") or x["bridge_id"])}
        for x in scan["found_films"]
        if str(x["bridge_id"]) in existing_film_ids
    ]

    safe_to_import = bool(scan["secret_free"] and scan["all_hashes_match"])
    would_restore = len(new_bridges) + len(new_prescriptions) + len(new_films)
    would_skip = len(dup_bridges) + len(dup_prescriptions) + len(dup_films)

    return {
        "ok": True,
        "schema_version": "muse_bridge_zip_diff_v1",
        "audited_at": _now_iso(),
        "read_only": True,
        "filename": source_name,
        "size_bytes": len(raw_bytes),
        "zip_sha256": zip_sha,
        "manifest_meta": scan["manifest_meta"],
        "safe_to_import": safe_to_import,
        "secret_free": scan["secret_free"],
        "verified_all_entries": scan["all_hashes_match"],
        "verified_entries_count": scan["verified_count"],
        "rejected_entries": scan["rejected_entries"][:12],
        "new_bridges": new_bridges,
        "duplicate_bridges": dup_bridges,
        "new_prescriptions": new_prescriptions,
        "duplicate_prescriptions": dup_prescriptions,
        "new_films": new_films,
        "duplicate_films": dup_films,
        "would_restore_total": would_restore,
        "would_skip_total": would_skip,
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def import_prescription_bridge_zip(
    workspace_root: str | Path,
    *,
    zip_id: str = "",
    zip_path: str = "",
    zip_base64: str = "",
    filename_hint: str = "",
) -> dict[str, Any]:
    """Cryptographically verify and idempotently import/restore a Dual-Engine Bridge ZIP (Agent Track only)."""
    from muse.soul_72_phase27_studio import _mix_films_log_path, list_mix_films
    from muse.soul_72_phase30_studio import _prescriptions_log_path, list_element_prescriptions
    from muse.soul_72_phase31_studio import _prescription_bridges_log_path, list_prescription_bridges
    from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    raw_bytes, source_name = _load_bridge_zip_bytes(
        ws, zip_id=zip_id, zip_path=zip_path, zip_base64=zip_base64, filename_hint=filename_hint
    )
    zip_sha = _sha256_bytes(raw_bytes)
    scan = _scan_bridge_zip(raw_bytes, source_name)
    if not scan["secret_free"] or not scan["all_hashes_match"]:
        raise ValueError(
            f"bridge ZIP failed security/integrity gate (secret_free={scan['secret_free']}, verified={scan['all_hashes_match']}, rejected={scan['rejected_entries'][:5]})"
        )

    import_id = f"impbr_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    restore_dir = (_skills_root(ws) / "imported_bridge_zips" / import_id).resolve()
    restore_dir.mkdir(parents=True, exist_ok=True)
    for arc, blob in scan["verified_files"]:
        dest = (restore_dir / arc).resolve()
        if not dest.is_relative_to(restore_dir):
            raise ValueError(f"bridge ZIP member escapes restore root: {arc}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)

    existing_bridge_ids = {str(x.get("bridge_id") or "") for x in list_prescription_bridges(ws, limit=200)}
    existing_rx_ids = {str(x.get("prescription_id") or "") for x in list_element_prescriptions(ws, limit=200)}
    existing_film_ids = {str(x.get("bridge_id") or "") for x in list_mix_films(ws, limit=200)}

    restored_bridges = 0
    restored_prescriptions = 0
    restored_films = 0
    skipped_duplicates = 0

    for item in scan["found_bridges"]:
        bid = str(item.get("bridge_id") or "")
        if bid and bid not in existing_bridge_ids:
            _append_jsonl(_prescription_bridges_log_path(ws), {**item, "restored_from_bridge_zip": import_id})
            existing_bridge_ids.add(bid)
            restored_bridges += 1
        else:
            skipped_duplicates += 1

    for item in scan["found_prescriptions"]:
        rid = str(item.get("prescription_id") or "")
        if rid and rid not in existing_rx_ids:
            _append_jsonl(_prescriptions_log_path(ws), {**item, "restored_from_bridge_zip": import_id})
            existing_rx_ids.add(rid)
            restored_prescriptions += 1
        else:
            skipped_duplicates += 1

    for item in scan["found_films"]:
        fid = str(item.get("bridge_id") or "")
        if fid and fid not in existing_film_ids:
            _append_jsonl(_mix_films_log_path(ws), {**item, "restored_from_bridge_zip": import_id})
            existing_film_ids.add(fid)
            restored_films += 1
        else:
            skipped_duplicates += 1

    receipt = {
        "schema_version": "muse_bridge_zip_import_v1",
        "import_id": import_id,
        "imported_at": _now_iso(),
        "filename": source_name,
        "size_bytes": len(raw_bytes),
        "zip_sha256": zip_sha,
        "restore_rel_dir": restore_dir.relative_to(ws).as_posix(),
        "manifest_meta": scan["manifest_meta"],
        "verified_entries_count": scan["verified_count"],
        "secret_free": True,
        "verified_all_entries": True,
        "restored_bridges_count": restored_bridges,
        "restored_prescriptions_count": restored_prescriptions,
        "restored_films_count": restored_films,
        "skipped_duplicates_count": skipped_duplicates,
        "publish_mode": "manual_by_human_only",
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_bridge_zip_imports_log_path(ws), receipt)
    _bump_mastery(ws, "T72", xp_gain=30)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"核验并还原五行双引擎主权成品 ZIP《{source_name}》（复算 {scan['verified_count']} 文件 SHA-256 全部通过 · 还原 双驱 {restored_bridges}/处方 {restored_prescriptions}/成片 {restored_films} · 去重跳过 {skipped_duplicates}）。",
        source="soul_72_phase33_studio:import_prescription_bridge_zip",
    )
    return {
        "ok": True,
        "bridge_zip_import": receipt,
        "cultivation_realm": state_after,
        "starmap": build_spirit_realm_starmap_svg(ws),
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def export_spirit_creative_almanac(
    workspace_root: str | Path,
    *,
    title: str = "",
) -> dict[str, Any]:
    """Export a full-cycle 72-Transformations × Five-Element Sovereign Creative Almanac (Markdown + SHA-256 manifest, Agent Track only)."""
    from muse.soul_72_phase27_studio import list_mix_films, list_series_branches
    from muse.soul_72_phase28_studio import list_branch_wan21_batches
    from muse.soul_72_phase29_studio import list_series_omnibus_zips
    from muse.soul_72_phase30_studio import list_element_prescriptions, list_omnibus_imports
    from muse.soul_72_phase31_studio import list_prescription_bridges
    from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg, list_prescription_bridge_zips
    from muse.soul_72_transformations import (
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
    materials = _all_spirit_materials(ws)
    custom_mats = [m for m in materials if m.get("custom")]
    mastery = _load_mastery(ws)

    top_skills: list[tuple[int, str, str]] = []
    for sk in SEVENTY_TWO_TRANSFORMATIONS:
        m = mastery.get(sk["code"]) if isinstance(mastery.get(sk["code"]), dict) else None
        xp = int(m.get("xp", 0)) if m else 0
        if xp > 0:
            top_skills.append((xp, str(sk["code"]), str(sk["name"])))
    top_skills.sort(reverse=True)

    rxs = list_element_prescriptions(ws, limit=30)
    bridges = list_prescription_bridges(ws, limit=30)
    bridge_zips = list_prescription_bridge_zips(ws, limit=30)
    bridge_imports = list_bridge_zip_imports(ws, limit=30)
    mix_films = list_mix_films(ws, limit=30)
    branches = list_series_branches(ws, limit=30)
    branch_w21 = list_branch_wan21_batches(ws, limit=30)
    omni_zips = list_series_omnibus_zips(ws, limit=30)
    omni_imports = list_omnibus_imports(ws, limit=30)
    signoff = build_four_platform_signoff_ledger(ws, limit=30)

    realm = cult.get("current_realm") or {}
    tide = cult.get("active_tide") or {}
    clean_title = str(title or "").strip()[:64] or f"Muse 72 变 × 五行灵材全周期主权创作年鉴 · {realm.get('name', '凡尘启灵')}"
    almanac_id = f"alm72_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir = (_skills_root(ws) / "almanacs" / almanac_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    elem_ranked = sorted(starmap.get("elements") or [], key=lambda x: int(x.get("energy") or 0), reverse=True)
    md_lines = [
        f"# {clean_title}",
        "",
        f"- **年鉴 ID**: `{almanac_id}`",
        f"- **生成时间 (UTC)**: `{_now_iso()}`",
        f"- **当前灵境阶段**: `{realm.get('name', '凡尘启灵')}`（总灵力 `{cult.get('spirit_power', 0)}` · 觉醒 72 变 `{cult.get('awakened_skills', 0)}/72`）",
        f"- **当令灵潮**: `{tide.get('name', '扶桑曙光灵潮')}`（五行 `{tide.get('element', '木')}` · 增幅灵材 `{tide.get('boost_material', 'M01')}`）",
        f"- **稀世灵材库**: 共 `{len(materials)}` 味（内置 16 味 `M01`–`M16` + 自炼 `{len(custom_mats)}` 味 `M17+`）",
        "- **主权与安全边界**: `secret_free=True` · `offline_export_only=True` · `manual_by_human_only` · 仅写入 Agent Track",
        "",
        "## 一、八大元素星图能量排行",
        "",
        "| 元素星宿 | 综合灵能 | 灵材数（自炼） | 处方数 | 双驱数 | 当令灵潮 |",
        "| :--- | ---: | ---: | ---: | ---: | :---: |",
    ]
    for el in elem_ranked:
        md_lines.append(
            f"| {el['label']} | {el['energy']} | {el['materials_count']} ({el['custom_materials_count']}) | {el['prescriptions_count']} | {el['bridges_count']} | {'★' if el.get('is_active_tide') else '—'} |"
        )

    md_lines.extend(
        [
            "",
            "## 二、核心产出与归档总账",
            "",
            f"- **五行自动配伍炼声处方**: `{len(rxs)}` 份",
            f"- **五行处方双引擎直驱（9:16 成片 + 12GB Wan 2.1）**: `{len(bridges)}` 组",
            f"- **双引擎主权成品 ZIP 宝库 / 跨机还原**: `{len(bridge_zips)}` 份 / `{len(bridge_imports)}` 次",
            f"- **多灵材混音直出 9:16 成片**: `{len(mix_films)}` 部",
            f"- **九宫平行分支续写 / 12GB Wan 2.1 批量队列**: `{len(branches)}` 支 / `{len(branch_w21)}` 批",
            f"- **跨代鸿蒙总谱合集 ZIP 宝库 / 跨机还原**: `{len(omni_zips)}` 份 / `{len(omni_imports)}` 次",
            f"- **四平台人工签发台账（严守 manual_by_human_only）**: 已人工签批 `{signoff.get('approved_count', 0)}` / 待签批 `{signoff.get('awaiting_count', 0)}`",
            "",
            "## 三、72 变熟练度领先技法（Top 10）",
            "",
        ]
    )
    if top_skills:
        for xp, code, name in top_skills[:10]:
            md_lines.append(f"- `{code}` **{name}** — 累计经验 `{xp} XP`")
    else:
        md_lines.append("- 尚未施展 72 变技法，可通过五行处方或九宫交响快速觉醒。")

    md_path = out_dir / "SPIRIT_CREATIVE_ALMANAC.md"
    md_bytes = "\n".join(md_lines).encode("utf-8")
    md_path.write_bytes(md_bytes)
    md_sha = _sha256_bytes(md_bytes)

    manifest_obj = {
        "schema_version": "muse_spirit_almanac_manifest_v1",
        "almanac_id": almanac_id,
        "created_at": _now_iso(),
        "title": clean_title,
        "secret_free": True,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "files": [{"name": "SPIRIT_CREATIVE_ALMANAC.md", "bytes": len(md_bytes), "sha256": md_sha}],
    }
    man_path = out_dir / "almanac_manifest.json"
    man_bytes = json.dumps(manifest_obj, ensure_ascii=False, indent=2).encode("utf-8")
    man_path.write_bytes(man_bytes)
    man_sha = _sha256_bytes(man_bytes)

    receipt = {
        "schema_version": "muse_spirit_almanac_v1",
        "almanac_id": almanac_id,
        "created_at": _now_iso(),
        "title": clean_title,
        "realm_name": str(realm.get("name") or "凡尘启灵"),
        "spirit_power_snapshot": int(cult.get("spirit_power") or 0),
        "awakened_skills": int(cult.get("awakened_skills") or 0),
        "materials_count": len(materials),
        "custom_materials_count": len(custom_mats),
        "bridges_count": len(bridges),
        "bridge_zips_count": len(bridge_zips),
        "omnibus_zips_count": len(omni_zips),
        "markdown_rel_path": md_path.relative_to(ws).as_posix(),
        "markdown_sha256": md_sha,
        "markdown_bytes": len(md_bytes),
        "manifest_rel_path": man_path.relative_to(ws).as_posix(),
        "manifest_sha256": man_sha,
        "secret_free": True,
        "offline_export_only": True,
        "publish_mode": "manual_by_human_only",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_almanacs_log_path(ws), receipt)
    _bump_mastery(ws, "T66", xp_gain=25)
    state_after = compute_cultivation_realm_state(ws)
    mem = _record_agent_episode(
        ws,
        f"编纂导出 72 变 × 五行灵材全周期主权创作年鉴《{clean_title}》（{almanac_id} · {len(md_bytes)} 字节 · SHA-256 {md_sha[:12]}…）。",
        source="soul_72_phase33_studio:export_spirit_creative_almanac",
    )
    return {
        "ok": True,
        "almanac": receipt,
        "cultivation_realm": state_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def render_phase33_grimoire_section18_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 18 HTML fragment (Bridge ZIP Restores & Full-Cycle Creative Almanacs)."""
    imps = list_bridge_zip_imports(ws, limit=6)
    alms = list_spirit_almanacs(ws, limit=6)

    parts: list[str] = []
    for row in alms:
        t = _html.escape(str(row.get("title") or row.get("almanac_id") or ""))
        rname = _html.escape(str(row.get("realm_name") or ""))
        sp = int(row.get("spirit_power_snapshot") or 0)
        sha = _html.escape(str(row.get("markdown_sha256") or "")[:14])
        parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>主权年鉴 · {t}</b>'
            f'<span class="pill">{rname} · 灵力 {sp} · 灵材 {int(row.get("materials_count") or 16)}</span></div>'
            f'<p>Markdown 归档：{int(row.get("markdown_bytes") or 0)} 字节 · 零密文 · 仅写入 Agent Track</p>'
            f'<small>SHA-256 {sha}… · offline_export_only=True · manual_by_human_only</small></div>'
        )
    for row in imps:
        fn = _html.escape(str(row.get("filename") or row.get("import_id") or ""))
        vc = int(row.get("verified_entries_count") or 0)
        rb = int(row.get("restored_bridges_count") or 0)
        rr = int(row.get("restored_prescriptions_count") or 0)
        rf = int(row.get("restored_films_count") or 0)
        sd = int(row.get("skipped_duplicates_count") or 0)
        sha = _html.escape(str(row.get("zip_sha256") or "")[:14])
        parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>双引擎 ZIP 跨机还原 · {fn}</b>'
            f'<span class="pill">核验 {vc} 文件 · 还原 {rb}/{rr}/{rf} · 跳过重复 {sd}</span></div>'
            f'<p>全量 SHA-256 匹配=PASS · 无密文=PASS · 仅写入 Agent Track</p>'
            f'<small>SHA-256 {sha}… · offline_export_only=True · manual_by_human_only</small></div>'
        )
    body = (
        "".join(parts)
        if parts
        else '<div class="empty">暂无双引擎 ZIP 跨机还原或主权创作年鉴导出记录，可在工作台一键编纂年鉴或验签导入 rxzip_*.zip。</div>'
    )
    return (
        f'\n  <h2>十八、双引擎主权 ZIP 跨机验签还原台账 &amp; 全周期灵境创作年鉴（还原 {len(imps)} / 年鉴 {len(alms)}）</h2>\n'
        f'  <section class="ex-grid">{body}</section>'
    )
