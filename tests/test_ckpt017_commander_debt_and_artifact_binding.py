"""Checkpoint 017 regression & E2E tests:
1. DEBT_CEILING reduced from 4 -> 2 via Commander-routed /api/v1/pipelines/submit and /api/v1/video-products.
2. BypassCommanderError audit protection on submit_pipeline_core & admit_video_product_core.
3. Video Factory human review <-> artifact SHA-256 & QA report SHA-256 binding:
   - Mutating final.mp4 or QA report after approval invalidates old approval & blocks stale ZIP download (HTTP 409).
   - Concurrent packaging produces atomic, CRC-valid ZIPs.
"""
from __future__ import annotations

import concurrent.futures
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
    admit_video_product_core,
    submit_pipeline_core,
)
from muse.status_api import create_status_server
from muse.video_production_templates import (
    build_video_product_package,
    compute_video_delivery_status,
    record_video_human_review,
    verify_video_product_package,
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


def _seed_video_run(ws: Path, plan_id: str) -> Path:
    rdir = ws / "data" / "one_click_video" / plan_id
    (rdir / "render").mkdir(parents=True, exist_ok=True)
    (rdir / "package_reports").mkdir(parents=True, exist_ok=True)
    (rdir / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"V1DATA!!" * 256))
    (rdir / "render" / "scene_01.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"S1DATA!!" * 64))
    (rdir / "plan_script.json").write_text(
        json.dumps({"plan_id": plan_id, "topic": "Ckpt017 Binding", "platform": "bilibili", "scenes": [{"id": "scene_hook"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (rdir / "compose_video.json").write_text(
        json.dumps({"width": 640, "height": 360, "fps": 24, "duration_seconds": 2.0, "scene_count": 1}, ensure_ascii=False),
        encoding="utf-8",
    )
    (rdir / "quality_gate.json").write_text(json.dumps({"passed": True, "checked_at": "2026-12-07T10:00:00+00:00"}), encoding="utf-8")
    (rdir / "package_reports" / "video_quality_report.json").write_text(
        json.dumps({"passed": True, "checked_at": "2026-12-07T10:00:01+00:00", "failed_checks": []}),
        encoding="utf-8",
    )
    (rdir / "package_reports" / "audio_quality_report.json").write_text(
        json.dumps({"passed": True, "checked_at": "2026-12-07T10:00:02+00:00", "failed_checks": []}),
        encoding="utf-8",
    )
    return rdir


def test_debt_ceiling_lowered_to_2_and_cores_refuse_bypass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert reg.DEBT_CEILING == 2
    debt_entries = sorted(k for k, (cls, _) in reg.all_entries().items() if cls == "debt")
    assert len(debt_entries) <= 2

    ws = tmp_path / "debt2-ws"
    for sub in ("tasks", "progress", "capabilities", "improvements", "initiatives", "commander", "products"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    with pytest.raises(BypassCommanderError):
        submit_pipeline_core(ws, ws / "data" / "tasks" / "muse.sqlite3", recipe_id="nonexistent", commander_ctx={})
    with pytest.raises(BypassCommanderError):
        admit_video_product_core(
            ws,
            ws / "data" / "initiatives" / "muse.sqlite3",
            job_id="a" * 32,
            mode="local_assets",
            commander_ctx={},
        )

    audit_file = ws / "data" / "commander" / "bypass_audit.jsonl"
    assert audit_file.is_file()
    assert len([l for l in audit_file.read_text(encoding="utf-8").splitlines() if l.strip()]) == 2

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
        # Unauthorized -> 401
        code, _, _ = _http_req(f"{base}/api/v1/pipelines/submit", method="POST", body={"recipe_id": "cantonese_flagship"})
        assert code == 401
        # Routed through Commander -> fail-closed 409 with commander receipt
        code, raw, _ = _http_req(
            f"{base}/api/v1/pipelines/submit",
            method="POST",
            token=token,
            body={"recipe_id": "cantonese_flagship", "title": "ckpt017 test"},
        )
        assert code == 409
        body = json.loads(raw)
        assert body["commander"]["status"] == "succeeded"
        assert body["commander"]["receipt_sha256"]

        # /api/v1/video-products unauthorized -> 401
        code, _, _ = _http_req(f"{base}/api/v1/video-products", method="POST", body={"title": "x"})
        assert code == 401
    finally:
        server.shutdown()
        server.server_close()


def test_human_review_artifact_and_qa_binding_invalidates_stale_approval_and_zip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "binding-ws"
    for sub in ("tasks", "progress", "capabilities", "improvements", "commander", "products"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    rdir = _seed_video_run(ws, "vid-bind0001")
    orig_sha = hashlib.sha256((rdir / "final.mp4").read_bytes()).hexdigest()

    # 1. Approve v1 artifact -> binds artifact_sha256 & qa_report_sha256
    hr = record_video_human_review(
        rdir,
        reviewer="user:owner",
        visual_decision="approved",
        listening_decision="approved",
        notes="v1 approved",
        project_id="proj-muse-017",
    )
    assert hr["human_review"]["project_id"] == "proj-muse-017"
    assert hr["human_review"]["artifact_sha256"] == orig_sha
    assert len(hr["human_review"]["qa_report_sha256"]) == 64

    pkg1 = build_video_product_package(rdir, require_human_approval=True)
    assert pkg1["manifest"]["review_status"] == "FINAL_QUALIFIED"
    assert pkg1["manifest"]["artifact_sha256"] == orig_sha
    assert compute_video_delivery_status(rdir)["overall_status"] == "FINAL_QUALIFIED"

    # 2. Replace final.mp4 AFTER approval -> old approval MUST NOT apply to new artifact!
    (rdir / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"V2TAMPER" * 256))
    st_after_mp4 = compute_video_delivery_status(rdir)
    assert st_after_mp4["stale_human_review"] is True
    assert st_after_mp4["human_review_stale_reason"] == "artifact_sha256_mismatch"
    assert st_after_mp4["overall_status"] == "PENDING_HUMAN_REVIEW"
    assert st_after_mp4["final_qualified_product"] is False
    assert st_after_mp4["can_build_final_package"] is False
    assert st_after_mp4["can_download_final_product"] is False

    # Old stale ZIP download via HTTP MUST be blocked with 409!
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
        code, raw, _ = _http_req(
            f"{base}/api/v1/commander/video-media?plan_id=vid-bind0001&artifact=package&download=1",
            token=token,
        )
        assert code == 409, raw.decode("utf-8", errors="replace")

        code, _, _ = _http_req(
            f"{base}/api/v1/commander/video-package",
            method="POST",
            token=token,
            body={"plan_id": "vid-bind0001", "require_human_approval": True, "confirmation": "BUILD-VIDEO-PACKAGE"},
        )
        assert code == 409
    finally:
        server.shutdown()
        server.server_close()

    # 3. Re-approve v2, then mutate QA report -> invalidates approval with qa_report_sha256_mismatch!
    record_video_human_review(
        rdir,
        reviewer="user:owner",
        visual_decision="approved",
        listening_decision="approved",
        notes="v2 approved",
    )
    assert compute_video_delivery_status(rdir)["overall_status"] == "HUMAN_REVIEW_APPROVED"
    (rdir / "package_reports" / "video_quality_report.json").write_text(
        json.dumps({"passed": True, "checked_at": "2026-12-07T10:55:00+00:00", "failed_checks": [], "note": "mutated"}),
        encoding="utf-8",
    )
    st_after_qa = compute_video_delivery_status(rdir)
    assert st_after_qa["stale_human_review"] is True
    assert st_after_qa["human_review_stale_reason"] == "qa_report_sha256_mismatch"
    assert st_after_qa["overall_status"] == "PENDING_HUMAN_REVIEW"

    # 4. Re-approve & test concurrent atomic packaging
    record_video_human_review(
        rdir,
        reviewer="user:owner",
        visual_decision="approved",
        listening_decision="approved",
        notes="v2 final approved",
    )
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(build_video_product_package, rdir, require_human_approval=True) for _ in range(2)]
        results = [f.result() for f in futs]
    assert all(r["ok"] for r in results)
    ver = verify_video_product_package(rdir / "product_package.zip")
    assert ver["ok"] is True
    assert ver["final_qualified_product"] is True
