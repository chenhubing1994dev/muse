"""Unit tests for scripts/verify_windows_release_artifacts.py."""
from __future__ import annotations

import hashlib
import importlib.util
import zipfile
from pathlib import Path


def _load_verifier():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "verify_windows_release_artifacts.py"
    spec = importlib.util.spec_from_file_location("verify_windows_release_artifacts", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_verify_release_directory_pass_and_tamper_detection(tmp_path: Path) -> None:
    mod = _load_verifier()
    exe_file = tmp_path / "Muse_setup.exe"
    exe_file.write_bytes(b"MZ-fake-installer-payload")
    zip_file = tmp_path / "Muse_portable.zip"
    with zipfile.ZipFile(zip_file, "w") as zf:
        zf.writestr("Muse/muse.exe", b"binary-content")
        zf.writestr("Muse/README.txt", b"hello")

    exe_hash = hashlib.sha256(exe_file.read_bytes()).hexdigest()
    zip_hash = hashlib.sha256(zip_file.read_bytes()).hexdigest()
    (tmp_path / "SHA256SUMS.txt").write_text(
        f"{exe_hash}  {exe_file.name}\n{zip_hash}  {zip_file.name}\n",
        encoding="utf-8",
    )

    ok_report = mod.verify_release_directory(tmp_path)
    assert ok_report["ok"] is True
    assert ok_report["verified_count"] == 2
    assert ok_report["artifacts"][1]["zip_integrity"]["member_count"] == 2

    # Tamper installer bytes -> must fail closed
    exe_file.write_bytes(b"MZ-tampered-payload")
    bad_report = mod.verify_release_directory(tmp_path)
    assert bad_report["ok"] is False
    assert bad_report["artifacts"][0]["hash_match"] is False


def test_verify_release_directory_blocks_zip_path_traversal(tmp_path: Path) -> None:
    mod = _load_verifier()
    zip_file = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_file, "w") as zf:
        zf.writestr("../escape.txt", b"boom")
    zip_hash = hashlib.sha256(zip_file.read_bytes()).hexdigest()
    (tmp_path / "SHA256SUMS.txt").write_text(f"{zip_hash}  {zip_file.name}\n", encoding="utf-8")

    report = mod.verify_release_directory(tmp_path)
    assert report["ok"] is False
    assert any("unsafe_zip_member_path" in e for e in report["artifacts"][0]["zip_integrity"]["errors"])
