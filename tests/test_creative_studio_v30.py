"""V30 tests: Offline Client & Sponsor CRM Portfolio + Safety-First Storage Retention Engine."""
from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from muse.creative_archive_bundle import export_verified_archive
from muse.creative_client_crm import build_client_crm
from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_release_gate import evaluate_release_gate
from muse.creative_retention_policy import run_retention_policy
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_workbench import create_workbench_server


def _seed_client_project(root: Path, name: str, *, topic: str, style: str = "editorial") -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "creative_pack.json").write_text(
        json.dumps({"topic": topic, "style": style, "quality_audit": {"compliant": True, "score": 93.0}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (d / "studio_preview.html").write_text("<html>preview</html>", encoding="utf-8")
    (d / "master.mp4").write_bytes(b"\x00" * 8192)
    (d / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nMuse\n", encoding="utf-8")
    (d / "cover_main.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    am = d / "audio_master"
    am.mkdir(exist_ok=True)
    (am / "audio_master_report.json").write_text(json.dumps({"after_metrics": {"integrated_lufs": -14.0}}), encoding="utf-8")
    return d


def test_client_crm_multi_client_dossiers_csv_and_verify(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    p1 = _seed_client_project(art, "acme_ep1", topic="ACME 春季产品评测", style="editorial")
    p2 = _seed_client_project(art, "acme_ep2", topic="ACME 夏季工作流实测", style="tutorial")
    p3 = _seed_client_project(art, "beta_ep1", topic="Beta Cloud 对比体验", style="contrarian")

    for p, cname, views in ((p1, "ACME Corp", 18000), (p2, "ACME Corp", 15000)):
        evaluate_release_gate(p, write_files=True)
        issue_delivery_certificate(p, client=cname)
        record_publish_receipt(p, platform="bilibili", post_url=f"https://b23.tv/{p.name}", views=views, likes=1200)
        build_sponsor_settlement(p, sponsor_name=cname, base_fee=6000.0, cpm_rate=20.0, currency="CNY")

    # Beta has no certificate before receipt -> HOLD_DISCREPANCY -> ATTENTION health!
    evaluate_release_gate(p3, write_files=True)
    record_publish_receipt(p3, platform="youtube", post_url="https://youtu.be/beta1", views=5000, likes=300)
    build_sponsor_settlement(p3, sponsor_name="Beta Cloud", base_fee=1200.0, cpm_rate=10.0, currency="USD")

    crm_out = art / "studio_crm"
    crm = build_client_crm(art, output_dir=crm_out)
    assert crm["schema"] == "muse_client_crm_v30"
    assert crm["summary"]["clients_count"] == 2
    assert crm["summary"]["vip_clients_count"] == 1
    assert crm["summary"]["attention_clients_count"] == 1
    assert crm["summary"]["linked_projects_count"] == 3
    assert crm["summary"]["total_views"] == 38000

    by_name = {c["client_name"]: c for c in crm["clients"]}
    acme = by_name["ACME Corp"]
    assert acme["client_tier"] == "VIP"
    assert acme["account_health"] == "HEALTHY"
    assert acme["projects_count"] == 2
    assert acme["certified_projects_count"] == 2
    assert acme["revenue_by_currency"]["CNY"]["ready"] > 12000.0
    assert (crm_out / acme["dossier_href"]).is_file()

    beta = by_name["Beta Cloud"]
    assert beta["account_health"] == "ATTENTION"
    assert "USD" in beta["revenue_by_currency"]

    # CSV is UTF-8 BOM encoded and SHA256SUMS passes muse verify
    csv_raw = (crm_out / "client_crm.csv").read_bytes()
    assert csv_raw.startswith(b"\xef\xbb\xbf")
    ver = verify_delivery_directory(crm_out)
    assert ver["sha256_all_ok"] is True


def test_retention_policy_double_lock_dry_run_and_safe_apply(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    # Project 1: certified AND archived -> intermediates eligible for cleanup
    p_locked = _seed_client_project(art, "proj_archived", topic="已双锁归档项目")
    (p_locked / "intermediates").mkdir()
    scratch_a = p_locked / "intermediates" / "draft_frame.raw"
    scratch_a.write_bytes(b"X" * 4096)
    scratch_wav = p_locked / "raw_voice.wav"
    scratch_wav.write_bytes(b"W" * 4096)
    junk_tmp = p_locked / "orphan.tmp"
    junk_tmp.write_bytes(b"T" * 1024)
    issue_delivery_certificate(p_locked, client="Client L")
    export_verified_archive(p_locked, output_dir=p_locked / "verified_archive")

    # Project 2: NOT certified/archived -> intermediates MUST be protected!
    p_open = _seed_client_project(art, "proj_wip", topic="进行中项目")
    (p_open / "intermediates").mkdir()
    wip_scratch = p_open / "intermediates" / "wip_frame.raw"
    wip_scratch.write_bytes(b"Y" * 4096)

    # 3 studio backups, keep_backups=2 -> oldest 1 eligible
    bdir = art / "studio_backups"
    bdir.mkdir()
    b1 = bdir / "muse_studio_backup_20261201_000001_old.zip"
    b2 = bdir / "muse_studio_backup_20261205_000001_mid.zip"
    b3 = bdir / "muse_studio_backup_20261211_000001_new.zip"
    for idx, bp in enumerate((b1, b2, b3)):
        bp.write_bytes(b"PK" + bytes([idx]) * 1024)
        import os
        os.utime(bp, (1700000000 + idx * 1000, 1700000000 + idx * 1000))

    # Dry-run: identifies candidates, deletes NOTHING!
    plan_dry = run_retention_policy(art, apply=False, keep_backups=2, output_dir=art / "studio_retention")
    assert plan_dry["schema"] == "muse_retention_policy_v30"
    assert plan_dry["applied"] is False
    assert plan_dry["summary"]["double_locked_projects"] == 1
    assert plan_dry["summary"]["protected_projects_skipped"] == 1
    assert plan_dry["summary"]["deleted_count"] == 0
    cand_paths = {c["rel_path"] for c in plan_dry["candidates"]}
    assert "proj_archived/orphan.tmp" in cand_paths
    assert "proj_archived/intermediates/draft_frame.raw" in cand_paths
    assert "proj_archived/raw_voice.wav" in cand_paths
    assert "studio_backups/muse_studio_backup_20261201_000001_old.zip" in cand_paths
    assert "proj_wip/intermediates/wip_frame.raw" not in cand_paths
    assert "proj_archived/master.mp4" not in cand_paths
    assert scratch_a.exists() and b1.exists()

    # Apply: deletes ONLY eligible items; preserves masters, WIP intermediates, certs, archives & 2 newest backups!
    plan_app = run_retention_policy(art, apply=True, keep_backups=2, output_dir=art / "studio_retention")
    assert plan_app["applied"] is True
    assert plan_app["summary"]["deleted_count"] == 4
    assert not scratch_a.exists()
    assert not scratch_wav.exists()
    assert not junk_tmp.exists()
    assert not b1.exists()
    # Hard-shielded assets remain untouched
    assert (p_locked / "master.mp4").is_file()
    assert (p_locked / "creative_pack.json").is_file()
    assert (p_locked / "delivery_certificate" / "delivery_certificate.json").is_file()
    assert wip_scratch.is_file()
    assert b2.is_file() and b3.is_file()

    ver = verify_delivery_directory(art / "studio_retention")
    assert ver["sha256_all_ok"] is True


def test_v30_workbench_api_cockpit_and_digest(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    p1 = _seed_client_project(art, "wb_proj", topic="工作台 V30 测试")
    issue_delivery_certificate(p1, client="Workbench Brand")
    (p1 / "temp_cache.tmp").write_bytes(b"1234")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/client-crm") as r_get_crm:
            gc = json.loads(r_get_crm.read().decode("utf-8"))
            assert gc["summary"]["clients_count"] == 1

        req_crm = urllib.request.Request(
            f"{base}/api/client-crm",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_crm) as rc:
            dc = json.loads(rc.read().decode("utf-8"))
            assert dc["crm_url"].endswith("/CLIENT_CRM_HUB.html")

        with urllib.request.urlopen(f"{base}/api/retention") as r_get_ret:
            gr = json.loads(r_get_ret.read().decode("utf-8"))
            assert gr["applied"] is False
            assert gr["summary"]["candidates_count"] == 1

        req_ret = urllib.request.Request(
            f"{base}/api/retention",
            data=json.dumps({"apply": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ret) as rr:
            dr = json.loads(rr.read().decode("utf-8"))
            assert dr["applied"] is False
            assert dr["retention_url"].endswith("/RETENTION_AUDIT.html")
            assert (p1 / "temp_cache.tmp").exists()
    finally:
        server.shutdown()
        server.server_close()

    cockpit = build_studio_cockpit(art, output_dir=art / "studio_cockpit")
    dash_files = {d["filename"] for d in cockpit["dashboards"]}
    assert "CLIENT_CRM_HUB.html" in dash_files
    assert "RETENTION_AUDIT.html" in dash_files

    digest = build_studio_ops_digest(art)
    assert digest["kpis"]["client_crm_reports"] >= 1
    assert digest["kpis"]["retention_audits"] >= 1
