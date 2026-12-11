"""ZIP integrity, path-traversal safety, and SHA256SUMS verification for Muse video packages."""
from __future__ import annotations

import hashlib
import json as _json
import tempfile as _tempfile
import zipfile as _zipfile
from pathlib import Path
from typing import Any


def _sha256_file_optional(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_video_product_package(
    zip_path: str | Path,
    *,
    extract_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Verify ZIP CRC, required files, extraction, and SHA-256 parity with SHA256SUMS.txt."""
    zp = Path(zip_path).resolve()
    if not zp.is_file():
        raise FileNotFoundError(f"product package zip not found: {zp}")

    with _zipfile.ZipFile(zp, "r") as zf:
        bad_member = zf.testzip()
        names = zf.namelist()
        # Security audit: detect duplicate ZIP members (internal overwrite) and path traversal
        seen_names: set[str] = set()
        duplicate_members: list[str] = []
        unsafe_members: list[str] = []
        for member in names:
            norm_m = member.replace("\\", "/")
            if norm_m in seen_names:
                duplicate_members.append(member)
            seen_names.add(norm_m)
            parts = [p for p in norm_m.split("/") if p]
            if (
                norm_m.startswith("/")
                or norm_m.startswith("\\")
                or ":" in norm_m
                or ".." in parts
            ):
                unsafe_members.append(member)

        if unsafe_members or duplicate_members or bad_member is not None:
            return {
                "ok": False,
                "zip_name": zp.name,
                "zip_size_bytes": zp.stat().st_size,
                "zip_sha256": _sha256_file_optional(zp),
                "crc_ok": bad_member is None,
                "bad_member": bad_member,
                "path_traversal_detected": bool(unsafe_members),
                "unsafe_members": unsafe_members,
                "duplicate_members": duplicate_members,
                "has_final_mp4": "media/final.mp4" in names,
                "has_manifest": "package_manifest.json" in names,
                "has_sha256sums": "SHA256SUMS.txt" in names,
                "checked_files": 0,
                "matched_files": 0,
                "mismatched_files": [],
                "extracted_any_file": False,
                "review_status": "BLOCKED",
                "human_review_completed": False,
                "final_qualified_product": False,
            }

        has_mp4 = "media/final.mp4" in names
        has_manifest = "package_manifest.json" in names
        has_sums = "SHA256SUMS.txt" in names
        if not (has_mp4 and has_manifest and has_sums):
            return {
                "ok": False,
                "zip_name": zp.name,
                "zip_size_bytes": zp.stat().st_size,
                "zip_sha256": _sha256_file_optional(zp),
                "crc_ok": True,
                "bad_member": None,
                "path_traversal_detected": False,
                "unsafe_members": [],
                "duplicate_members": [],
                "has_final_mp4": has_mp4,
                "has_manifest": has_manifest,
                "has_sha256sums": has_sums,
                "checked_files": 0,
                "matched_files": 0,
                "mismatched_files": [],
                "extracted_any_file": False,
                "review_status": "BLOCKED",
                "human_review_completed": False,
                "final_qualified_product": False,
            }
        sums_text = zf.read("SHA256SUMS.txt").decode("utf-8") if has_sums else ""
        manifest_data = _json.loads(zf.read("package_manifest.json").decode("utf-8")) if has_manifest else {}

        tmp_ctx = None
        if extract_dir is None:
            tmp_ctx = _tempfile.TemporaryDirectory(prefix="muse_pkg_verify_")
            target_dir = Path(tmp_ctx.name)
        else:
            target_dir = Path(extract_dir).resolve()
            target_dir.mkdir(parents=True, exist_ok=True)

        try:
            target_resolved = target_dir.resolve()
            for info in zf.infolist():
                dest = (target_resolved / info.filename).resolve()
                if target_resolved not in dest.parents and dest != target_resolved:
                    raise ValueError(f"ZIP path traversal blocked: {info.filename}")
                zf.extract(info, target_resolved)
            checked = 0
            matched = 0
            mismatched: list[str] = []
            for line in sums_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split(None, 1)
                if len(parts) != 2:
                    continue
                expected_h, arc = parts[0].lower(), parts[1].strip()
                extracted = (target_resolved / arc).resolve()
                checked += 1
                actual_h = _sha256_file_optional(extracted) if extracted.is_file() else None
                if actual_h == expected_h:
                    matched += 1
                else:
                    mismatched.append(arc)
        finally:
            if tmp_ctx is not None:
                tmp_ctx.cleanup()

    ok = (bad_member is None) and has_mp4 and has_manifest and has_sums and checked > 0 and matched == checked
    return {
        "ok": ok,
        "zip_name": zp.name,
        "zip_size_bytes": zp.stat().st_size,
        "zip_sha256": _sha256_file_optional(zp),
        "crc_ok": bad_member is None,
        "bad_member": bad_member,
        "entry_count": len(names),
        "has_final_mp4": has_mp4,
        "has_manifest": has_manifest,
        "has_sha256sums": has_sums,
        "extracted_files_checked": checked,
        "extracted_files_matched": matched,
        "mismatched_files": mismatched,
        "plan_id": manifest_data.get("plan_id"),
        "review_status": manifest_data.get("review_status", "PENDING_HUMAN_REVIEW"),
        "human_review_completed": bool(manifest_data.get("human_review_completed", False)),
        "final_qualified_product": bool(manifest_data.get("final_qualified_product", False)),
    }
