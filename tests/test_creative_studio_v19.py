"""Tests for V19: Multi-Channel Profile Matrix, Verified Portable Archive & Extended CLI Router."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from muse.creative_archive_bundle import restore_verified_archive, verify_archive_bundle
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_workbench import create_workbench_server
from muse.main import main as muse_main


def test_channel_profiles_cli_lifecycle_and_matrix_export(tmp_path: Path, capsys) -> None:
    reg = tmp_path / "channel_profiles.json"

    assert muse_main(["profile", "list", "--registry", str(reg)]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["profiles_count"] == 3
    assert listed["active_profile_id"] == "cantonese_tech_main"

    assert muse_main([
        "profile", "save",
        "--registry", str(reg),
        "--id", "cantonese_podcast_night",
        "--name", "深夜粤语播客频道",
        "--brand-tag", "MUSE NIGHT",
        "--theme", "ivory_minimal",
        "--bgm-mood", "story",
        "--activate",
    ]) == 0
    saved = json.loads(capsys.readouterr().out)
    assert saved["profiles_count"] == 4
    assert saved["active_profile_id"] == "cantonese_podcast_night"

    assert muse_main(["profile", "use", "mandarin_tutorial_fast", "--registry", str(reg)]) == 0
    switched = json.loads(capsys.readouterr().out)
    assert switched["active_profile_id"] == "mandarin_tutorial_fast"

    exp_dir = tmp_path / "matrix_out"
    assert muse_main(["profile", "export", "--registry", str(reg), "--output-dir", str(exp_dir)]) == 0
    exp = json.loads(capsys.readouterr().out)
    assert exp["profiles_count"] == 4
    assert (exp_dir / "CHANNEL_PROFILES_MATRIX.md").is_file()
    v = verify_delivery_directory(exp_dir)
    assert v["passed"] is True, v


def test_verified_archive_export_verify_restore_and_security_gates(tmp_path: Path, capsys) -> None:
    src = tmp_path / "delivery_v19"
    (src / "covers").mkdir(parents=True)
    (src / "creative_pack.json").write_text(json.dumps({"topic": "归档测试"}, ensure_ascii=False), encoding="utf-8")
    (src / "covers" / "hero.bin").write_bytes(b"MUSE_HERO_DATA" * 200)
    (src / "._orphan.tmp").write_bytes(b"temp_noise")

    arc_dir = tmp_path / "arc_out"
    assert muse_main(["archive", "export", str(src), "--output-dir", str(arc_dir)]) == 0
    exp = json.loads(capsys.readouterr().out)
    assert exp["files_count"] == 2  # skipped ._orphan.tmp
    zip_path = Path(exp["bundle_path"])
    assert zip_path.is_file()
    assert verify_delivery_directory(arc_dir)["passed"] is True

    assert muse_main(["archive", "verify", str(zip_path)]) == 0
    ver = json.loads(capsys.readouterr().out)
    assert ver["passed"] is True
    assert ver["checked_members"] == 2

    restored_dir = tmp_path / "restored"
    assert muse_main(["archive", "restore", str(zip_path), "--dest", str(restored_dir)]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["passed"] is True
    assert res["restored_files"] == 2
    assert (restored_dir / "covers" / "hero.bin").read_bytes() == b"MUSE_HERO_DATA" * 200

    # Security test 1: tampered content rejected
    tampered_zip = tmp_path / "tampered.zip"
    with zipfile.ZipFile(zip_path, "r") as zin, zipfile.ZipFile(tampered_zip, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "creative_pack.json":
                data = b'{"topic":"tampered"}'
            zout.writestr(item, data)
    tv = verify_archive_bundle(tampered_zip)
    assert tv["passed"] is False
    assert "creative_pack.json" in tv["hash_mismatches"]
    with pytest.raises(ValueError):
        restore_verified_archive(tampered_zip, tmp_path / "bad_dest")

    # Security test 2: zip-slip path rejected
    slip_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip_zip, "w") as zf:
        zf.writestr("../escape.txt", "boom")
        zf.writestr("ARCHIVE_MANIFEST.json", json.dumps({"members": []}))
    sv = verify_archive_bundle(slip_zip)
    assert sv["passed"] is False
    assert "../escape.txt" in sv["unsafe_paths"]


def test_workbench_v19_profiles_archive_and_digest_kpi(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run = art_root / "wb_v19"
    run.mkdir(parents=True)
    (run / "creative_pack.json").write_text(json.dumps({"topic": "V19工作台归档"}, ensure_ascii=False), encoding="utf-8")
    (run / "COPY_KIT.md").write_text("# 文案包\n实测正文\n", encoding="utf-8")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # 1. GET & POST /api/profiles
        with urllib.request.urlopen(f"{base}/api/profiles", timeout=10) as resp:
            assert resp.status == 200
            p0 = json.loads(resp.read().decode("utf-8"))
            assert p0["profiles_count"] == 3

        p_req = urllib.request.Request(
            f"{base}/api/profiles",
            data=json.dumps({"profile_id": "custom_lab", "display_name": "实验室副号", "activate": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(p_req, timeout=10) as resp:
            assert resp.status == 200
            p1 = json.loads(resp.read().decode("utf-8"))
            assert p1["active_profile_id"] == "custom_lab"

        # 2. Path traversal 403 on archive endpoints
        for ep in ("/api/archive-export", "/api/archive-verify"):
            bad = urllib.request.Request(
                f"{base}{ep}",
                data=json.dumps({"rel_dir": "../escape"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urllib.request.urlopen(bad, timeout=10)
                raise AssertionError(f"Expected 403 for {ep}")
            except urllib.error.HTTPError as exc:
                assert exc.code == 403

        # 3. Export & verify archive via Workbench API
        exp_req = urllib.request.Request(
            f"{base}/api/archive-export",
            data=json.dumps({"rel_dir": "wb_v19"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(exp_req, timeout=20) as resp:
            assert resp.status == 200
            exp_res = json.loads(resp.read().decode("utf-8"))
            assert exp_res["files_count"] == 2
            assert exp_res["archive_url"].endswith("_verified_bundle.zip")

        ver_req = urllib.request.Request(
            f"{base}/api/archive-verify",
            data=json.dumps({"rel_dir": f"wb_v19/verified_archive/{exp_res['bundle_file']}"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(ver_req, timeout=20) as resp:
            assert resp.status == 200
            ver_res = json.loads(resp.read().decode("utf-8"))
            assert ver_res["passed"] is True
            assert ver_res["checked_members"] == 2
    finally:
        server.shutdown()
        server.server_close()

    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["verified_archives"] == 1
