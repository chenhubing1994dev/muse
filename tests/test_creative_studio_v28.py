"""V28 tests: Turnkey Commercial Closeout Pipeline & Safe Studio Memory Cold Backup/Restore."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from muse.creative_delivery_closeout import run_delivery_closeout
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_studio_backup import (
    export_studio_backup,
    restore_studio_backup,
    verify_studio_backup,
)
from muse.creative_studio_workbench import create_workbench_server


def _seed_closeout_project(root: Path, name: str, *, external_bgm: bool = False) -> Path:
    proj = root / name
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "creative_pack.json").write_text(
        json.dumps({"topic": "一键商业交钥匙测试", "style": "editorial", "quality_audit": {"compliant": True}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (proj / "studio_preview.html").write_text("<html>preview</html>", encoding="utf-8")
    (proj / "master.mp4").write_bytes(b"\x00" * 8192)
    (proj / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nMuse\n", encoding="utf-8")
    (proj / "cover_main.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    am = proj / "audio_master"
    am.mkdir()
    (am / "audio_master_report.json").write_text(json.dumps({"after_metrics": {"integrated_lufs": -14.0}}), encoding="utf-8")
    if external_bgm:
        bm = proj / "bgm_mixed"
        bm.mkdir()
        (bm / "bgm_mix_manifest.json").write_text(json.dumps({"bgm_track": "unlicensed_pop.mp3"}), encoding="utf-8")
    return proj


def test_delivery_closeout_full_resume_and_strict_block(tmp_path: Path) -> None:
    proj = _seed_closeout_project(tmp_path, "proj_close")
    record_publish_receipt(proj, platform="bilibili", post_url="https://b23.tv/v28close", views=30000, likes=2400)

    # Pass 1: executes all 6 stages including Sponsor Settlement + Verified Archive
    r1 = run_delivery_closeout(
        proj,
        client="Brand X",
        issuer="Muse Tech Lab",
        sponsor_name="Brand X",
        base_fee=7500.0,
        cpm_rate=20.0,
        tax_rate_pct=6.0,
        create_archive=True,
        resume=True,
    )
    assert r1["schema"] == "muse_delivery_closeout_v28"
    assert r1["overall_status"] == "COMPLETED"
    assert r1["executed_stages"] == 6
    assert r1["resumed_stages"] == 0
    assert r1["certificate_root_fingerprint"]
    assert r1["portal_completeness_score"] >= 80.0
    ver = verify_delivery_directory(proj / "closeout_report")
    assert ver["sha256_all_ok"] is True

    # Pass 2: idempotent resume -> 0 executed, 6 resumed!
    r2 = run_delivery_closeout(
        proj,
        client="Brand X",
        issuer="Muse Tech Lab",
        sponsor_name="Brand X",
        base_fee=7500.0,
        cpm_rate=20.0,
        tax_rate_pct=6.0,
        create_archive=True,
        resume=True,
    )
    assert r2["overall_status"] == "COMPLETED"
    assert r2["executed_stages"] == 0
    assert r2["resumed_stages"] == 6

    # Strict mode blocks cleanly on unverified third-party BGM at rights_clearance stage
    proj_bad = _seed_closeout_project(tmp_path, "proj_bad_bgm", external_bgm=True)
    r_blk = run_delivery_closeout(proj_bad, strict=True, resume=False)
    assert r_blk["overall_status"] == "BLOCKED"
    assert r_blk["blocked_at_stage"] == "rights_clearance"
    assert not (proj_bad / "delivery_certificate" / "delivery_certificate.json").exists()


def test_studio_backup_export_verify_restore_and_security_guards(tmp_path: Path) -> None:
    src_art = tmp_path / "machine_a"
    mem = src_art / "studio_memory"
    mem.mkdir(parents=True)
    (mem / "brand_glossary.json").write_text(json.dumps({"canonical_terms": {"Muse": ["muse"]}}), encoding="utf-8")
    (mem / "channel_profiles.json").write_text(json.dumps({"profiles": {"main": {"lang": "zh-HK"}}}), encoding="utf-8")
    # Secret file placed in studio_memory MUST NEVER be included in backup!
    (mem / ".env").write_text("SECRET_TOKEN=never_leak\n", encoding="utf-8")

    proj = src_art / "proj_ledger" / "publish_receipts"
    proj.mkdir(parents=True)
    (proj / "publish_receipts.json").write_text(json.dumps({"receipts": [{"platform": "douyin", "views": 9000}]}), encoding="utf-8")

    exp = export_studio_backup(src_art, label="pre_migration")
    assert exp["schema"] == "muse_studio_backup_v28"
    assert exp["files_count"] == 3
    backed_paths = {m["path"] for m in exp["members"]}
    assert "studio_memory/.env" not in backed_paths
    assert "studio_memory/brand_glossary.json" in backed_paths
    assert "proj_ledger/publish_receipts/publish_receipts.json" in backed_paths

    zp = Path(exp["backup_path"])
    ver = verify_studio_backup(zp)
    assert ver["valid"] is True
    assert ver["checked_members"] == 3

    # Restore to fresh machine_b
    dst_art = tmp_path / "machine_b"
    res1 = restore_studio_backup(zp, dst_art, overwrite=False)
    assert res1["verified_ok"] is True
    assert res1["restored_files"] == 3
    assert (dst_art / "studio_memory" / "brand_glossary.json").is_file()

    # Re-restore without overwrite skips existing files cleanly
    res2 = restore_studio_backup(zp, dst_art, overwrite=False)
    assert res2["restored_files"] == 0
    assert res2["skipped_existing_files"] == 3

    # Zip-slip malicious archive must fail verification and refuse restore
    evil_zip = tmp_path / "evil_slip.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", "pwned")
        zf.writestr("BACKUP_MANIFEST.json", json.dumps({"members": [{"path": "../escape.txt", "bytes": 5, "sha256": "00"}], "root_fingerprint_sha256": "00"}))
    ver_evil = verify_studio_backup(evil_zip)
    assert ver_evil["valid"] is False
    assert ver_evil["unsafe_paths"]
    with pytest.raises(ValueError):
        restore_studio_backup(evil_zip, tmp_path / "machine_c")


def test_v28_workbench_closeout_backup_api_traversal_and_digest(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    (art_root / "studio_memory").mkdir(parents=True)
    (art_root / "studio_memory" / "brand_glossary.json").write_text(json.dumps({"canonical_terms": {}}), encoding="utf-8")
    _seed_closeout_project(art_root, "proj_wb28")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"

        req_co = urllib.request.Request(
            f"{base}/api/closeout",
            data=json.dumps({"rel_dir": "proj_wb28", "client": "Partner 28"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_co, timeout=10) as resp:
            co_data = json.loads(resp.read().decode("utf-8"))
        assert co_data["overall_status"] == "COMPLETED"
        assert co_data["closeout_url"].endswith("CLOSEOUT_SUMMARY.html")

        req_bk = urllib.request.Request(
            f"{base}/api/studio-backup-export",
            data=json.dumps({"label": "wb"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_bk, timeout=10) as resp:
            bk_data = json.loads(resp.read().decode("utf-8"))
        assert bk_data["files_count"] >= 1
        assert bk_data["backup_url"].endswith(".zip")

        with urllib.request.urlopen(f"{base}/api/studio-backups", timeout=10) as resp:
            ls_data = json.loads(resp.read().decode("utf-8"))
        assert ls_data["backups_count"] == 1

        req_bad = urllib.request.Request(
            f"{base}/api/closeout",
            data=json.dumps({"rel_dir": "../escape"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req_bad, timeout=10)
            raise AssertionError("Expected 403 for path traversal")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
    finally:
        server.shutdown()
        server.server_close()

    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["closeout_runs"] == 1
    assert digest["kpis"]["studio_backups"] == 1
