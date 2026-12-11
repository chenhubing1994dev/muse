"""V27 tests: One-Stop Offline Client Handover Portal & Unified Studio Executive Cockpit."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_client_portal import build_client_handover_portal
from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_rights_clearance import audit_delivery_rights
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_workbench import create_workbench_server


def _seed_full_project(root: Path, name: str, *, topic: str) -> Path:
    proj = root / name
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "creative_pack.json").write_text(
        json.dumps({"topic": topic, "style": "editorial", "quality_audit": {"compliant": True}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (proj / "studio_preview.html").write_text("<html><body>preview</body></html>", encoding="utf-8")
    (proj / "master.mp4").write_bytes(b"\x00" * 2048)
    rg = proj / "release_gate"
    rg.mkdir()
    (rg / "release_gate.json").write_text(json.dumps({"verdict": "GO", "readiness_score": 100}), encoding="utf-8")
    (rg / "RELEASE_GATE_REPORT.html").write_text("<html>gate</html>", encoding="utf-8")

    issue_delivery_certificate(proj, issuer="Muse Lab", client="Apex Brand")
    audit_delivery_rights(proj, rights_holder="Muse Lab")
    record_publish_receipt(proj, platform="bilibili", post_url="https://b23.tv/v27full", views=35000, likes=2900, completion_rate_pct=56.0)
    build_sponsor_settlement(proj, sponsor_name="Apex Brand", base_fee=9000.0, cpm_rate=20.0, currency="CNY", min_views_kpi=20000)
    return proj


def test_client_handover_portal_full_completeness_links_and_verify(tmp_path: Path) -> None:
    proj = _seed_full_project(tmp_path, "proj_portal", topic="全栈商单交付验收")
    portal = build_client_handover_portal(proj, client="Apex Brand", issuer="Muse Lab")

    assert portal["schema"] == "muse_client_portal_v27"
    assert portal["summary"]["pillars_total"] == 6
    assert portal["summary"]["pillars_ready"] == 6
    assert portal["summary"]["completeness_score"] == 100.0
    assert portal["summary"]["certificate_root_fingerprint"]

    # Every relative link in every pillar must resolve to a real file on disk
    out_dir = Path(portal["output_dir"])
    for pillar in portal["pillars"]:
        assert pillar["links"], f"Expected links for {pillar['pillar_id']}"
        for lnk in pillar["links"]:
            target = (out_dir / lnk["href"]).resolve()
            assert target.is_file(), f"Broken relative link: {lnk['href']}"

    ver = verify_delivery_directory(out_dir)
    assert ver["sha256_all_ok"] is True


def test_studio_cockpit_aggregates_all_pillars_readonly_and_verify(tmp_path: Path) -> None:
    proj = _seed_full_project(tmp_path, "proj_exec", topic="驾驶舱总控聚合测试")
    build_client_handover_portal(proj, client="Apex Brand")
    before_proj = sorted(p.relative_to(proj).as_posix() for p in proj.rglob("*"))

    out_dir = tmp_path / "studio_cockpit"
    cockpit = build_studio_cockpit(tmp_path, output_dir=out_dir)

    assert cockpit["schema"] == "muse_studio_cockpit_v27"
    assert 0.0 <= cockpit["studio_health_index"] <= 100.0
    assert cockpit["pillars"]["production"]["creative_packs"] == 1
    assert cockpit["pillars"]["roi"]["receipts_count"] == 1
    assert cockpit["pillars"]["revenue"]["summary"]["ready_for_invoice_count"] == 1
    assert any(d["filename"] == "CLIENT_HANDOVER_PORTAL.html" for d in cockpit["dashboards"])

    # Scanned project stays untouched
    assert sorted(p.relative_to(proj).as_posix() for p in proj.rglob("*")) == before_proj
    ver = verify_delivery_directory(out_dir)
    assert ver["sha256_all_ok"] is True


def test_v27_workbench_cockpit_portal_api_traversal_and_digest(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    _seed_full_project(art_root, "proj_wb27", topic="工作台 V27 闭环验证")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"

        req_cp = urllib.request.Request(
            f"{base}/api/client-portal",
            data=json.dumps({"rel_dir": "proj_wb27", "client": "Apex Brand"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_cp, timeout=10) as resp:
            cp_data = json.loads(resp.read().decode("utf-8"))
        assert cp_data["summary"]["completeness_score"] == 100.0
        assert cp_data["portal_url"].endswith("CLIENT_HANDOVER_PORTAL.html")

        with urllib.request.urlopen(f"{base}/api/cockpit", timeout=10) as resp:
            ck_get = json.loads(resp.read().decode("utf-8"))
        assert ck_get["studio_health_index"] > 0

        req_ck = urllib.request.Request(f"{base}/api/cockpit", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req_ck, timeout=10) as resp:
            ck_post = json.loads(resp.read().decode("utf-8"))
        assert ck_post["cockpit_url"].endswith("STUDIO_COCKPIT.html")

        req_bad = urllib.request.Request(
            f"{base}/api/client-portal",
            data=json.dumps({"rel_dir": "../outside"}).encode("utf-8"),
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
    assert digest["kpis"]["client_portals"] == 1
    assert digest["kpis"]["studio_cockpits"] == 1
