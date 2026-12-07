"""Checkpoint 018 regression & E2E tests:
1. Omega per-route governance (OMEGA_POST_ROUTES AST completeness, COMMANDER_REQUIRED migration for
   feedback/upload, research/investigate, film/retention with BypassCommanderError & receipt chain,
   STATELESS_ALLOWED zero-side-effect proof, HUMAN_APPROVAL_REQUIRED auth/confirmation guards).
2. Video Factory plan_id / project_id approval binding & TOCTOU packaging guard.
"""
from __future__ import annotations

import ast
import base64
import hashlib
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse import entrypoint_registry as reg
from muse.commander_gate import BypassCommanderError
from muse.commander_routes import (
    omega_feedback_upload_core,
    omega_film_retention_core,
    omega_research_investigate_core,
)
from muse.omega_api import handle_omega
from muse.status_api import create_status_server
from muse.video_production_templates import (
    build_video_product_package,
    compute_video_delivery_status,
    record_video_human_review,
)


def _http_req(
    url: str,
    *,
    method: str = "GET",
    token: str | None = None,
    body: dict | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = {"Origin": "tauri://localhost"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=20) as resp:
            return resp.status, resp.read(), {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as err:
        return err.code, err.read(), {k.lower(): v for k, v in err.headers.items()}


def test_omega_post_routes_ast_completeness_and_valid_classes() -> None:
    omega_src = (Path(__file__).resolve().parents[1] / "src" / "muse" / "omega_api.py").read_text(encoding="utf-8")
    tree = ast.parse(omega_src)
    post_fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_post")
    discovered: set[str] = set()
    for node in ast.walk(post_fn):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("/api/v1/omega/"):
            discovered.add(node.value)

    registered = set(reg.OMEGA_POST_ROUTES.keys())
    assert discovered == registered, f"missing={discovered - registered}, stale={registered - discovered}"
    allowed_classes = {"COMMANDER_REQUIRED", "STATELESS_ALLOWED", "HUMAN_APPROVAL_REQUIRED", "BLOCKED"}
    for route, (cls, reason) in reg.OMEGA_POST_ROUTES.items():
        assert cls in allowed_classes, f"invalid class {cls} for {route}"
        assert reason.strip(), f"empty rationale for {route}"


def test_omega_commander_required_routes_enforce_ticket_and_bypass_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "omega-cmd-ws"
    for sub in ("tasks", "progress", "capabilities", "improvements", "commander", "products"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    # 1. Direct bypass MUST raise BypassCommanderError & append hash-chained audit
    with pytest.raises(BypassCommanderError):
        omega_feedback_upload_core(ws, {"filename": "a.txt", "content_base64": "", "declared_sha256": ""}, commander_ctx={})
    with pytest.raises(BypassCommanderError):
        omega_research_investigate_core(ws, {"claim_id": "c1", "claim": "test"}, commander_ctx={})
    with pytest.raises(BypassCommanderError):
        omega_film_retention_core(ws, {"csv_text": "sec,pct\n0,100\n3,70\n"}, commander_ctx={})

    audit_file = ws / "data" / "commander" / "bypass_audit.jsonl"
    assert audit_file.is_file()
    assert len([l for l in audit_file.read_text(encoding="utf-8").splitlines() if l.strip()]) == 3

    # 2. Live HTTP E2E for all 3 COMMANDER_REQUIRED write routes
    server, token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "progress" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities" / "muse.sqlite3",
        improvement_db=ws / "data" / "improvements" / "muse.sqlite3",
        products_dir=ws / "data" / "products",
        port=0,
    )
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"

        # A. /api/v1/omega/research/investigate (idempotent via idempotency_key)
        inv_body = {
            "idempotency_key": "inv-ckpt018-001",
            "claim_id": "claim-c18",
            "claim": "VAEDecodeTiled reduces VRAM spikes on 12GB GPUs",
            "support_sources": [{"url": "https://example.com/s1", "title": "Tiled VAE", "text": "reduces peak vram"}],
            "counter_sources": [],
        }
        c1, r1, _ = _http_req(f"{base}/api/v1/omega/research/investigate", method="POST", token=token, body=inv_body)
        assert c1 == 201, r1.decode("utf-8", errors="replace")
        j1 = json.loads(r1)
        assert j1["commander"]["status"] == "succeeded"
        assert j1["commander"]["receipt_sha256"]

        # Replay with same idempotency_key returns same ticket_id
        c1b, r1b, _ = _http_req(f"{base}/api/v1/omega/research/investigate", method="POST", token=token, body=inv_body)
        assert c1b == 201
        j1b = json.loads(r1b)
        assert j1b["commander"]["ticket_id"] == j1["commander"]["ticket_id"]

        # B. /api/v1/omega/feedback/upload
        fb_raw = json.dumps({"schema": "muse.feedback.v1", "claim_id": "claim-c18", "results": [{"metric": "r3", "value": 0.8}]}).encode("utf-8")
        fb_sha = hashlib.sha256(fb_raw).hexdigest()
        c2, r2, _ = _http_req(
            f"{base}/api/v1/omega/feedback/upload",
            method="POST",
            token=token,
            body={
                "filename": "feedback_c18.json",
                "content_base64": base64.b64encode(fb_raw).decode("ascii"),
                "declared_sha256": fb_sha,
            },
        )
        assert c2 in (200, 201), r2.decode("utf-8", errors="replace")
        j2 = json.loads(r2)
        assert j2["commander"]["status"] == "succeeded"
        assert j2["commander"]["receipt_sha256"]

        # C. /api/v1/omega/film/retention
        c3, r3, _ = _http_req(
            f"{base}/api/v1/omega/film/retention",
            method="POST",
            token=token,
            body={"csv_text": "second,retention\n0,100\n3,68\n10,45\n", "hook_id": "h1", "video_id": "v1"},
        )
        assert c3 == 201, r3.decode("utf-8", errors="replace")
        j3 = json.loads(r3)
        assert j3["commander"]["status"] == "succeeded"
        assert j3["commander"]["receipt_sha256"]

        # D. HUMAN_APPROVAL_REQUIRED auth / confirmation guards
        c_rw_bad, _, _ = _http_req(
            f"{base}/api/v1/omega/film/rework-shot",
            method="POST",
            token=token,
            body={"confirmation": "REWORK-SINGLE-SHOT", "approved_by": "user:", "plan_id": "vid-000000000001", "scene_id": "s1", "revision_reason": "fix"},
        )
        assert c_rw_bad == 409

        c_rb_bad, _, _ = _http_req(
            f"{base}/api/v1/omega/evolution/rollback",
            method="POST",
            token=token,
            body={"version": 1, "confirmation": "WRONG"},
        )
        assert c_rb_bad == 400
    finally:
        server.shutdown()
        server.server_close()


def test_omega_stateless_allowed_routes_produce_zero_persistent_side_effects(tmp_path: Path) -> None:
    ws = tmp_path / "stateless-ws"
    ws.mkdir(parents=True, exist_ok=True)

    csv_b64 = base64.b64encode(b"description,quantity,unit_price\nVideo Edit,2,100.00\n").decode("ascii")
    calls = [
        ("/api/v1/omega/xuanshu/fuse", {"question": "灵感测试", "seed": "s1"}),
        ("/api/v1/omega/unit-economics/simulate", {"hypothesis": {
            "title": "测试课程",
            "currency": "USD",
            "price_hypothesis": "29.00",
            "payment_fee_rate": "0.029",
            "payment_fee_fixed": "0.30",
            "platform_fee_rate": "0.05",
            "refund_rate": "0.03",
            "compute_cost_per_unit": "0.50",
            "build_hours": "10",
            "hourly_cost": "50",
            "fixed_costs": "100",
            "scenario_units": [10, 50, 100],
            "counter_evidence": {
                "free_alternatives": "YouTube free tutorials",
                "switching_friction": "Manual workflow setup",
                "distribution_difficulty": "Cold start organic traffic",
                "compliance_risk": "Standard digital goods tax",
            },
            "kill_criteria": [{"metric": "settled_orders", "operator": "<", "threshold": "5", "by_day": 30}],
        }}),
        ("/api/v1/omega/quotes/extract", {"filename": "q.csv", "content_base64": csv_b64}),
        ("/api/v1/omega/film/plan", {"topic": "港式夜景"}),
    ]
    for path, body in calls:
        status, resp = handle_omega("POST", path, "", json.dumps(body).encode("utf-8"), ws)
        assert status == 200, f"{path} returned {status}: {resp}"

    # Zero files or databases created anywhere in ws!
    created = list(ws.rglob("*"))
    assert created == [], f"STATELESS_ALLOWED route wrote persistent files: {created}"


def test_video_review_plan_id_project_id_binding_and_toctou_guard(tmp_path: Path) -> None:
    rdir = tmp_path / "vid-toctou01"
    (rdir / "render").mkdir(parents=True, exist_ok=True)
    (rdir / "package_reports").mkdir(parents=True, exist_ok=True)
    (rdir / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"OKDATA!!" * 128))
    (rdir / "plan_script.json").write_text(
        json.dumps({"plan_id": "vid-toctou01", "project_id": "proj-alpha", "topic": "TOCTOU", "scenes": [{"id": "s1"}]}),
        encoding="utf-8",
    )
    (rdir / "quality_gate.json").write_text(json.dumps({"passed": True}), encoding="utf-8")
    (rdir / "package_reports" / "video_quality_report.json").write_text(json.dumps({"passed": True, "failed_checks": []}), encoding="utf-8")
    (rdir / "package_reports" / "audio_quality_report.json").write_text(json.dumps({"passed": True, "failed_checks": []}), encoding="utf-8")

    record_video_human_review(
        rdir,
        reviewer="user:owner",
        visual_decision="approved",
        listening_decision="approved",
        project_id="proj-alpha",
    )
    assert compute_video_delivery_status(rdir)["overall_status"] == "HUMAN_REVIEW_APPROVED"

    # 1. Change project_id in plan_script.json -> invalidates old approval!
    (rdir / "plan_script.json").write_text(
        json.dumps({"plan_id": "vid-toctou01", "project_id": "proj-beta", "topic": "TOCTOU", "scenes": [{"id": "s1"}]}),
        encoding="utf-8",
    )
    st_proj = compute_video_delivery_status(rdir)
    assert st_proj["stale_human_review"] is True
    assert st_proj["human_review_stale_reason"] == "project_id_mismatch"
    assert st_proj["overall_status"] == "PENDING_HUMAN_REVIEW"

    # 2. Tamper plan_id in human_review.json -> invalidates old approval!
    (rdir / "plan_script.json").write_text(
        json.dumps({"plan_id": "vid-toctou01", "project_id": "proj-alpha", "topic": "TOCTOU", "scenes": [{"id": "s1"}]}),
        encoding="utf-8",
    )
    hr_obj = json.loads((rdir / "human_review.json").read_text(encoding="utf-8"))
    hr_obj["plan_id"] = "vid-other999"
    (rdir / "human_review.json").write_text(json.dumps(hr_obj), encoding="utf-8")
    st_plan = compute_video_delivery_status(rdir)
    assert st_plan["stale_human_review"] is True
    assert st_plan["human_review_stale_reason"] == "plan_id_mismatch"
    assert st_plan["overall_status"] == "PENDING_HUMAN_REVIEW"

    # 3. Restore valid approval & verify TOCTOU hook catches mid-packaging MP4 mutation!
    record_video_human_review(
        rdir,
        reviewer="user:owner",
        visual_decision="approved",
        listening_decision="approved",
        project_id="proj-alpha",
    )
    with pytest.raises(ValueError, match="TOCTOU_DETECTED"):
        build_video_product_package(
            rdir,
            require_human_approval=True,
            _before_commit_hook=lambda: (rdir / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"MUTATED!" * 128)),
        )
    assert not (rdir / "product_package.zip").exists()
