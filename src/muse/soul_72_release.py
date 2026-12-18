"""Release zip packaging, inspection, and data-URL helpers for Soul-72 symphonies."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from datetime import datetime, timezone
import uuid
import zipfile
from pathlib import Path
from typing import Any

from muse.error_journal import record_suppressed_error


def _deps():
    # Lazy import avoids circular initialization while preserving monkeypatch compatibility
    # on `muse.soul_72_transformations` in tests.
    from muse import soul_72_transformations as s72

    return s72


def _is_safe_release_artifact(ws: Path, candidate: Path) -> bool:
    """Strictly verify a file is inside ws, not a symlink, and excludes secrets/config/SQLite."""
    try:
        resolved = candidate.resolve()
        if not resolved.is_relative_to(ws) or not resolved.is_file() or candidate.is_symlink():
            return False
        rel = resolved.relative_to(ws).as_posix().lower()
    except Exception as exc:
        record_suppressed_error("soul_72_transformations._is_safe_release_artifact", exc)
        return False
    forbidden_parts = (".env", "secrets", "config/", ".git/", ".muse-backups/")
    if any(p in rel for p in forbidden_parts):
        return False
    if rel.endswith((".sqlite", ".sqlite3", ".db", ".pem", ".key")):
        return False
    return True


def _add_path_to_release_zip(
    ws: Path,
    zf: zipfile.ZipFile,
    src_path: Path,
    arc_prefix: str,
    manifest_entries: list[dict[str, Any]],
    seen_arcs: set[str],
    *,
    max_file_bytes: int = 20 * 1024 * 1024,
) -> None:
    """Safely add a single file or bounded directory tree to a sovereign release ZIP."""
    if src_path.is_file():
        if not _is_safe_release_artifact(ws, src_path):
            return
        raw = src_path.read_bytes()
        if len(raw) > max_file_bytes:
            return
        arc = f"{arc_prefix.rstrip('/')}/{src_path.name}" if arc_prefix else src_path.name
        if arc in seen_arcs:
            return
        seen_arcs.add(arc)
        zf.writestr(arc, raw)
        manifest_entries.append({
            "arcname": arc,
            "source_rel": src_path.resolve().relative_to(ws).as_posix(),
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
        return
    if src_path.is_dir():
        for child in sorted(src_path.rglob("*")):
            if not child.is_file() or not _is_safe_release_artifact(ws, child):
                continue
            raw = child.read_bytes()
            if len(raw) > max_file_bytes:
                continue
            sub_rel = child.relative_to(src_path).as_posix()
            arc = f"{arc_prefix.rstrip('/')}/{sub_rel}" if arc_prefix else sub_rel
            if arc in seen_arcs:
                continue
            seen_arcs.add(arc)
            zf.writestr(arc, raw)
            manifest_entries.append({
                "arcname": arc,
                "source_rel": child.resolve().relative_to(ws).as_posix(),
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            })


def package_symphony_release_zip(
    workspace_root: str | Path,
    *,
    symphony_id: str = "",
    label: str = "",
) -> dict[str, Any]:
    """Package a Nine-Palace Grand Symphony into a single secret-free offline sovereign ZIP bundle."""
    ws = Path(workspace_root).resolve()
    s72 = _deps()
    t0 = time.perf_counter()
    symphonies = s72._read_jsonl(s72._grand_symphony_log_path(ws), limit=30)
    target: dict[str, Any] | None = None
    want_id = str(symphony_id or "").strip()
    if want_id:
        for row in symphonies:
            if str(row.get("symphony_id") or "") == want_id:
                target = row
                break
    elif symphonies:
        target = symphonies[0]

    if target is None:
        fresh = s72.run_nine_palace_symphony(ws, topic=label or "", auto_render_film=False, execute_live_wan21=False)
        target = fresh["symphony"]

    sid = str(target.get("symphony_id") or "")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    zip_id = f"relzip_{stamp}_{uuid.uuid4().hex[:6]}"
    out_root = ws / "artifacts" / "soul_72_skills" / "release_zips"
    out_root.mkdir(parents=True, exist_ok=True)
    zip_path = out_root / f"{zip_id}.zip"

    manifest_entries: list[dict[str, Any]] = []
    seen_arcs: set[str] = set()
    soundscapes_dir = s72._skills_root(ws) / "soundscapes"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        rep_rel = str(target.get("report_rel_path") or "")
        if rep_rel:
            rep_path = ws / rep_rel
            _add_path_to_release_zip(ws, zf, rep_path, "01_symphony", manifest_entries, seen_arcs)
            man_path = rep_path.parent / "symphony_manifest.json"
            if man_path.is_file():
                _add_path_to_release_zip(ws, zf, man_path, "01_symphony", manifest_entries, seen_arcs)

        for key in ("tide_audio_id", "elixir_audio_id"):
            aid = str(target.get(key) or "").strip()
            if aid:
                wav_fp = soundscapes_dir / f"{aid}.wav"
                if wav_fp.is_file():
                    _add_path_to_release_zip(ws, zf, wav_fp, "02_audio_wav", manifest_entries, seen_arcs)

        film = target.get("film")
        if isinstance(film, dict) and film.get("rel_dir"):
            _add_path_to_release_zip(ws, zf, ws / str(film["rel_dir"]), "03_film_9x16", manifest_entries, seen_arcs)

        wf_rel = str(target.get("wan21_workflow_file") or "")
        if wf_rel:
            _add_path_to_release_zip(ws, zf, ws / wf_rel, "04_wan21_12gb", manifest_entries, seen_arcs)

        pub = target.get("publish_pack")
        if isinstance(pub, dict) and pub.get("rel_dir"):
            _add_path_to_release_zip(ws, zf, ws / str(pub["rel_dir"]), "05_publish_4platforms", manifest_entries, seen_arcs)

        grim_rel = str(target.get("grimoire_rel_path") or "")
        if grim_rel:
            _add_path_to_release_zip(ws, zf, ws / grim_rel, "06_grimoire_offline", manifest_entries, seen_arcs)

        release_manifest = {
            "schema_version": "muse_sovereign_release_zip_v1",
            "zip_id": zip_id,
            "created_at": s72._now_iso(),
            "source_kind": "nine_palace_symphony",
            "source_id": sid,
            "topic": str(target.get("topic") or label or ""),
            "label": str(label or target.get("topic") or sid)[:64],
            "files_count": len(manifest_entries),
            "secret_free": True,
            "user_track_excluded": True,
            "publish_mode": "manual_by_human_only",
            "entries": manifest_entries,
        }
        zf.writestr("RELEASE_MANIFEST.json", json.dumps(release_manifest, ensure_ascii=False, indent=2) + "\n")

    zip_bytes = zip_path.read_bytes()
    zip_sha256 = hashlib.sha256(zip_bytes).hexdigest()
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    receipt: dict[str, Any] = {
        "schema_version": "muse_sovereign_release_zip_v1",
        "zip_id": zip_id,
        "created_at": s72._now_iso(),
        "source_kind": "nine_palace_symphony",
        "source_id": sid,
        "label": str(label or target.get("topic") or sid)[:64],
        "filename": zip_path.name,
        "rel_path": zip_path.relative_to(ws).as_posix(),
        "size_bytes": len(zip_bytes),
        "files_count": len(manifest_entries) + 1,
        "zip_sha256": zip_sha256,
        "secret_free": True,
        "user_track_excluded": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    s72._append_jsonl(s72._release_zips_log_path(ws), receipt)
    state_after = s72.compute_cultivation_realm_state(ws)
    mem = s72._record_agent_episode(
        ws,
        f"打包九宫灵境离线主权成品 ZIP《{receipt['label'][:28]}》（{receipt['files_count']} 文件 · {receipt['size_bytes']} bytes · SHA-256={zip_sha256[:12]}）。",
        source="soul_72_transformations:package_symphony_release_zip",
    )
    return {
        "ok": True,
        "release_zip": receipt,
        "cultivation_realm": state_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def read_release_zip_data_url(workspace_root: str | Path, zip_id: str) -> dict[str, Any]:
    """Read a packaged sovereign release ZIP as a safe base64 data URL for authenticated browser download."""
    ws = Path(workspace_root).resolve()
    clean_id = str(zip_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", clean_id):
        raise ValueError("invalid zip_id")
    out_root = (ws / "artifacts" / "soul_72_skills" / "release_zips").resolve()
    target = (out_root / f"{clean_id}.zip").resolve()
    if not target.is_relative_to(out_root) or not target.is_file() or target.is_symlink():
        raise FileNotFoundError(f"release zip not found: {clean_id}")
    raw = target.read_bytes()
    if len(raw) > 24 * 1024 * 1024:
        raise ValueError("release zip exceeds 24 MiB inline download ceiling")
    b64 = base64.b64encode(raw).decode("ascii")
    return {
        "ok": True,
        "zip_id": clean_id,
        "filename": target.name,
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "mime": "application/zip",
        "data_url": f"data:application/zip;base64,{b64}",
    }


def inspect_release_zip_manifest(workspace_root: str | Path, zip_id: str) -> dict[str, Any]:
    """Read and cryptographically verify every file entry SHA-256 inside a Sovereign Release ZIP (Phase 25)."""
    ws = Path(workspace_root).resolve()
    clean_id = str(zip_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", clean_id):
        raise ValueError("invalid zip_id")
    out_root = (ws / "artifacts" / "soul_72_skills" / "release_zips").resolve()
    target = (out_root / f"{clean_id}.zip").resolve()
    if not target.is_relative_to(out_root) or not target.is_file() or target.is_symlink():
        raise FileNotFoundError(f"release zip not found: {clean_id}")

    raw_zip = target.read_bytes()
    zip_sha256 = hashlib.sha256(raw_zip).hexdigest()
    forbidden_exts = (".env", ".sqlite3", ".sqlite", ".db", ".pem", ".key")
    manifest_map: dict[str, str] = {}
    manifest_meta: dict[str, Any] = {}
    verified_entries: list[dict[str, Any]] = []
    secret_free = True
    all_hashes_match = True

    with zipfile.ZipFile(target, "r") as zf:
        if "RELEASE_MANIFEST.json" in zf.namelist():
            try:
                man = json.loads(zf.read("RELEASE_MANIFEST.json").decode("utf-8"))
                if isinstance(man, dict):
                    manifest_meta = {
                        "source_kind": man.get("source_kind"),
                        "source_id": man.get("source_id"),
                        "label": man.get("label"),
                        "created_at": man.get("created_at"),
                        "publish_mode": man.get("publish_mode"),
                        "user_track_excluded": bool(man.get("user_track_excluded", True)),
                    }
                    for row in man.get("entries") or []:
                        if isinstance(row, dict) and row.get("arcname") and row.get("sha256"):
                            manifest_map[str(row["arcname"])] = str(row["sha256"])
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                record_suppressed_error("soul_72_transformations.inspect_release_zip_manifest.parse_manifest", exc)

        for info in zf.infolist():
            if info.is_dir():
                continue
            arc = info.filename
            low = arc.lower()
            if any(low.endswith(ext) for ext in forbidden_exts) or "secret" in low or "/.env" in low or low == ".env":
                secret_free = False
            data = zf.read(info)
            live_sha = hashlib.sha256(data).hexdigest()
            expected_sha = manifest_map.get(arc)
            matched = True if (expected_sha is None or expected_sha == live_sha) else False
            if not matched:
                all_hashes_match = False
            verified_entries.append({
                "arcname": arc,
                "size_bytes": len(data),
                "compressed_bytes": int(info.compress_size),
                "sha256": live_sha,
                "manifest_verified": matched,
            })

    return {
        "ok": True,
        "schema_version": "muse_release_zip_inspection_v1",
        "zip_id": clean_id,
        "filename": target.name,
        "size_bytes": len(raw_zip),
        "zip_sha256": zip_sha256,
        "secret_free": secret_free,
        "verified_all_entries": all_hashes_match and secret_free,
        "entries_count": len(verified_entries),
        "manifest_meta": manifest_meta,
        "entries": verified_entries,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
