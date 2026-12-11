"""V32 tests: Client Commercial Proposal & SOW Generator + Sanitized Project Scaffold Templates."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_project_template import (
    apply_project_template,
    list_project_templates,
    save_project_template,
)
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_release_gate import evaluate_release_gate
from muse.creative_sponsor_proposal import build_sponsor_proposal
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_workbench import create_workbench_server


def _seed_v32_project(root: Path, name: str, *, client: str = "Nova Robotics") -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": f"{client} 旗舰评测",
                "style": "tutorial",
                "language": "zh-HK",
                "persona": "tech_mentor",
                "visual_theme": "emerald_tech",
                "brand_tag": "MUSE LAB",
                "storyboard": [
                    {"role": "hook", "duration_sec": 3.5, "camera_motion": "push_in"},
                    {"role": "demo", "duration_sec": 15.0, "camera_motion": "pan_slow"},
                    {"role": "cta", "duration_sec": 5.0, "camera_motion": "static_clean"},
                ],
                "quality_audit": {"compliant": True, "score": 94.0},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (d / "studio_preview.html").write_text("<html>preview</html>", encoding="utf-8")
    (d / "master.mp4").write_bytes(b"\x00" * 8192)
    (d / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nMuse\n", encoding="utf-8")
    (d / "cover_main.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    (d / ".env").write_text("SHOULD_NEVER_COPY=secret\n", encoding="utf-8")
    am = d / "audio_master"
    am.mkdir(exist_ok=True)
    (am / "audio_master_report.json").write_text(json.dumps({"after_metrics": {"integrated_lufs": -14.0}}), encoding="utf-8")
    evaluate_release_gate(d, write_files=True)
    issue_delivery_certificate(d, client=client)
    record_publish_receipt(d, platform="bilibili", post_url=f"https://b23.tv/{name}", views=30000, likes=2400)
    build_sponsor_settlement(d, sponsor_name=client, base_fee=8000.0, cpm_rate=20.0, currency="CNY")
    return d


def test_sponsor_proposal_math_loyalty_history_and_verify(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_v32_project(art, "nova_ep1", client="Nova Robotics")

    prop_out = art / "studio_proposals" / "prop_nova"
    prop = build_sponsor_proposal(
        art,
        client_name="Nova Robotics",
        campaign_title="2027 Q1 深度系列合作",
        tier="tier3",
        addons=["multilingual_pack", "rush_48h"],
        episodes=2,
        discount_pct=10.0,
        tax_rate_pct=6.0,
        currency="CNY",
        start_date="2026-12-20",
        output_dir=prop_out,
    )
    assert prop["schema"] == "muse_sponsor_proposal_v32"
    assert prop["client_history"]["returning_client"] is True
    assert prop["client_history"]["prior_projects"] == 1
    assert prop["client_history"]["client_tier"] == "VIP"
    fin = prop["financials"]
    assert fin["gross_subtotal"] == round(fin["package_subtotal"] + fin["addons_subtotal"], 2)
    assert fin["discount_amount"] == round(fin["gross_subtotal"] * 0.10, 2)
    assert fin["net_subtotal"] == round(fin["gross_subtotal"] - fin["discount_amount"], 2)
    assert fin["tax_amount"] == round(fin["net_subtotal"] * 0.06, 2)
    assert fin["grand_total"] == round(fin["net_subtotal"] + fin["tax_amount"], 2)
    assert round(fin["deposit_amount"] + fin["balance_amount"], 2) == fin["grand_total"]
    assert len(prop["milestones"]) == 4

    ver = verify_delivery_directory(prop_out)
    assert ver["sha256_all_ok"] is True


def test_project_template_sanitization_save_list_apply_and_guard(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    src = _seed_v32_project(art, "nova_master", client="Nova Robotics")

    mf = save_project_template(src, template_name="cantonese_tech_v1", artifacts_root=art)
    assert mf["schema"] == "muse_project_template_v32"
    assert mf["style"] == "tutorial"
    assert mf["language"] == "zh-HK"
    assert mf["shot_count"] == 3

    t_dir = Path(mf["template_dir"])
    # Strict sanitization: zero MP4s, zero secrets, zero sponsor settlement files copied!
    saved_names = {p.name for p in t_dir.rglob("*") if p.is_file()}
    assert "master.mp4" not in saved_names
    assert ".env" not in saved_names
    assert "sponsor_settlement.json" not in saved_names
    ver = verify_delivery_directory(t_dir)
    assert ver["sha256_all_ok"] is True

    cat = list_project_templates(art)
    assert cat["templates_count"] == 1

    new_proj = art / "next_ep_scaffold"
    app = apply_project_template("cantonese_tech_v1", new_proj, topic="全新本地AI效率实测", artifacts_root=art, client="Client B")
    assert app["style"] == "tutorial"
    assert app["language"] == "zh-HK"
    assert app["shot_count"] == 3
    pack = json.loads((new_proj / "creative_pack.json").read_text(encoding="utf-8"))
    assert pack["topic"] == "全新本地AI效率实测"
    assert pack["visual_theme"] == "emerald_tech"

    # Non-destructive guard refuses overwriting existing project without force=True
    with pytest.raises(FileExistsError):
        apply_project_template("cantonese_tech_v1", new_proj, topic="覆盖测试", artifacts_root=art)


def test_v32_workbench_api_traversal_cockpit_and_digest(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_v32_project(art, "wb_v32", client="Vertex Labs")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # 1. POST /api/proposal
        req_p = urllib.request.Request(
            f"{base}/api/proposal",
            data=json.dumps({"client_name": "Vertex Labs", "tier": "tier4", "episodes": 1}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_p) as rp:
            dp = json.loads(rp.read().decode("utf-8"))
            assert dp["schema"] == "muse_sponsor_proposal_v32"
            assert dp["proposal_url"].endswith("/SPONSOR_PROPOSAL.html")

        # 2. POST /api/template-save + GET /api/templates + POST /api/template-apply
        req_ts = urllib.request.Request(
            f"{base}/api/template-save",
            data=json.dumps({"rel_dir": "wb_v32", "template_name": "wb_tpl"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ts) as rts:
            dts = json.loads(rts.read().decode("utf-8"))
            assert dts["template_id"] == "wb_tpl"

        with urllib.request.urlopen(f"{base}/api/templates") as r_lt:
            lt = json.loads(r_lt.read().decode("utf-8"))
            assert lt["templates_count"] == 1

        req_ta = urllib.request.Request(
            f"{base}/api/template-apply",
            data=json.dumps({"template_id": "wb_tpl", "target_rel_dir": "new_from_wb", "topic": "工作台脚手架测试"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ta) as rta:
            dta = json.loads(rta.read().decode("utf-8"))
            assert dta["template_id"] == "wb_tpl"

        # 3. Path traversal guard -> 403
        req_bad = urllib.request.Request(
            f"{base}/api/template-apply",
            data=json.dumps({"template_id": "wb_tpl", "target_rel_dir": "../escape_dir", "topic": "bad"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_bad)
        assert exc_info.value.code == 403
    finally:
        server.shutdown()
        server.server_close()

    cockpit = build_studio_cockpit(art, output_dir=art / "studio_cockpit")
    dash_files = {d["filename"] for d in cockpit["dashboards"]}
    assert "SPONSOR_PROPOSAL.html" in dash_files

    digest = build_studio_ops_digest(art)
    assert digest["kpis"]["sponsor_proposals"] >= 1
    assert digest["kpis"]["project_templates"] >= 1
