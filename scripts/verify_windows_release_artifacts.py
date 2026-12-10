#!/usr/bin/env python3
"""Verify Windows release artifacts against SHA256SUMS.txt with zero-extraction ZIP checks."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_sha256sums(sums_path: Path) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    for lineno, raw in enumerate(sums_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ValueError(f"Malformed SHA256SUMS line {lineno}: {raw!r}")
        expected_hex, rel_name = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        if len(expected_hex) != 64 or any(c not in "0123456789abcdef" for c in expected_hex):
            raise ValueError(f"Invalid SHA-256 hex on line {lineno}: {expected_hex!r}")
        entries.append((expected_hex, rel_name))
    return entries


def _verify_zip_without_extracting(zip_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    member_count = 0
    seen: set[str] = set()
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            member_count = len(infos)
            for info in infos:
                name = info.filename
                norm = PurePosixPath(name.replace("\\", "/"))
                if norm.is_absolute() or ".." in norm.parts or ":" in (norm.parts[0] if norm.parts else ""):
                    errors.append(f"unsafe_zip_member_path:{name}")
                if name in seen:
                    errors.append(f"duplicate_zip_member:{name}")
                seen.add(name)
            bad_member = zf.testzip()
            if bad_member is not None:
                errors.append(f"corrupt_zip_crc:{bad_member}")
    except (zipfile.BadZipFile, OSError) as exc:
        errors.append(f"bad_zip:{type(exc).__name__}:{exc}")
    return {"checked": True, "member_count": member_count, "ok": len(errors) == 0, "errors": errors}


def verify_release_directory(release_dir: Path) -> dict[str, Any]:
    release_dir = Path(release_dir)
    sums_path = release_dir / "SHA256SUMS.txt"
    if not sums_path.is_file():
        return {
            "ok": False,
            "release_dir": str(release_dir),
            "error": "missing_sha256sums",
            "artifacts": [],
        }
    entries = _parse_sha256sums(sums_path)
    if not entries:
        return {
            "ok": False,
            "release_dir": str(release_dir),
            "error": "empty_sha256sums",
            "artifacts": [],
        }

    artifacts: list[dict[str, Any]] = []
    all_ok = True
    for expected_hex, rel_name in entries:
        target = (release_dir / rel_name).resolve()
        try:
            target.relative_to(release_dir.resolve())
        except ValueError:
            all_ok = False
            artifacts.append({
                "file": rel_name,
                "ok": False,
                "error": "path_escapes_release_dir",
            })
            continue

        if not target.is_file():
            all_ok = False
            artifacts.append({
                "file": rel_name,
                "ok": False,
                "expected_sha256": expected_hex,
                "error": "missing_file",
            })
            continue

        actual_hex = _sha256_file(target)
        hash_ok = actual_hex == expected_hex
        zip_report: dict[str, Any] | None = None
        if target.suffix.lower() == ".zip":
            zip_report = _verify_zip_without_extracting(target)
        item_ok = hash_ok and (zip_report["ok"] if zip_report is not None else True)
        if not item_ok:
            all_ok = False
        artifacts.append({
            "file": rel_name,
            "bytes": target.stat().st_size,
            "expected_sha256": expected_hex,
            "actual_sha256": actual_hex,
            "hash_match": hash_ok,
            "zip_integrity": zip_report,
            "ok": item_ok,
        })

    return {
        "ok": all_ok,
        "release_dir": str(release_dir),
        "verified_count": sum(1 for item in artifacts if item["ok"]),
        "total_count": len(artifacts),
        "artifacts": artifacts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Muse Windows release artifacts via SHA256SUMS.txt.")
    parser.add_argument(
        "--dir",
        default="开箱即用安装包",
        help="Release directory containing SHA256SUMS.txt (default: 开箱即用安装包)",
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output.")
    args = parser.parse_args(argv)

    report = verify_release_directory(Path(args.dir))
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        status = "PASS" if report["ok"] else "FAIL"
        print(
            f"[verify_windows_release_artifacts] {status} "
            f"verified={report.get('verified_count', 0)}/{report.get('total_count', 0)}"
        )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
