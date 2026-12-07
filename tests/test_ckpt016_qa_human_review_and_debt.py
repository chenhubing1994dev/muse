"""Checkpoint 016 regression & E2E tests:
1. Video Factory QA blocking + Human Review closure (all 7 unified states + 12 E2E scenarios).
2. Entrypoint registry DEBT_CEILING reduction (6 -> 4) via Commander-routed initiative performance & feedback.
"""
from __future__ import annotations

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
    record_initiative_feedback_core,
    record_initiative_performance_core,
)
from muse.initiative_engine import InitiativeStore
from muse.status_api import create_status_server
from muse.video_production_templates import (
    VIDEO_DELIVERY_STATUSES,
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
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = {"Origin": "tauri://localhost"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if extra_headers:
        headers.update(extra_headers)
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


def _make_video_run(ws: Path, plan_id: str, *, video_ok: bool = True, audio_ok: bool = True) -> Path:
    rdir = ws / "data" / "one_click_video" / plan_id
    (rdir / "render").mkdir(parents=True, exist_ok=True)
    (rdir / "package_reports").mkdir(parents=True, exist_ok=True)
    # Minimal deterministic bytes for media/shots (non-empty for Range & SHA-256 tests)
    (rdir / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"MUSEVID0" * 512))
    (rdir / "render" / "scene_01.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + (b"SHOT1" * 128))
    (rdir / "plan_script.json").write_text(
        json.dumps(
            {
                "plan_id": plan_id,
                "topic": "Checkpoint 016 QA 闭环验证",
                "platform": "bilibili",
                "created_at": "2026-12-07T09:00:00+00:00",
                "scenes": [
                    {"id": "scene_hook", "title": "开场镜头", "visual_prompt": "neon night"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (rdir / "compose_video.json").write_text(
        json.dumps(
            {
                "width": 1280,
                "height": 720,
                "fps": 24,
                "duration_seconds": 6.0,
                "scene_count": 1,
                "shot_source_requested": "pil",
                "final_mp4_sha256": hashlib.sha256((rdir / "final.mp4").read_bytes()).hexdigest(),
                "scene_sources": [{"scene_id": "scene_hook", "actual_source": "pil", "actual_frames": 1}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (rdir / "quality_gate.json").write_text(
        json.dumps(
            {
                "passed": video_ok and audio_ok,
                "checked_at": "2026-12-07T09:01:00+00:00",
                "warnings": [] if (video_ok and audio_ok) else ["qa_failed"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (rdir / "package_reports" / "video_quality_report.json").write_text(
        json.dumps(
            {
                "passed": video_ok,
                "checked_at": "2026-12-07T09:01:05+00:00",
                "failed_checks": [] if video_ok else ["black_frame_ratio_exceeded"],
                "affected_scenes": [] if video_ok else ["scene_hook"],
                "human_review": {"visual_review_status": "VISUAL_REVIEW_PENDING"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (rdir / "package_reports" / "audio_quality_report.json").write_text(
        json.dumps(
            {
                "passed": audio_ok,
                "checked_at": "2026-12-07T09:01:10+00:00",
                "failed_checks": [] if audio_ok else ["voiceover_clipping_detected"],
                "affected_scenes": [] if audio_ok else ["scene_hook"],
                "listening_review_status": "LISTENING_REVIEW_PENDING",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return rdir


def test_video_delivery_status_state_machine_and_human_review(tmp_path: Path) -> None:
    assert set(VIDEO_DELIVERY_STATUSES) >= {
        "QA_PASSED",
        "QA_FAILED",
        "PENDING_HUMAN_REVIEW",
        "HUMAN_REVIEW_REJECTED",
        "HUMAN_REVIEW_APPROVED",
        "FINAL_QUALIFIED",
        "BLOCKED",
    }

    # 1. QA passed -> PENDING_HUMAN_REVIEW (never FINAL_QUALIFIED before human review)
    r_ok = _make_video_run(tmp_path, "vid-ok000001", video_ok=True, audio_ok=True)
    st_pending = compute_video_delivery_status(r_ok)
    assert st_pending["overall_status"] == "PENDING_HUMAN_REVIEW"
    assert st_pending["qa_status"] == "QA_PASSED"
    assert st_pending["video_qa_passed"] is True
    assert st_pending["audio_qa_passed"] is True
    assert st_pending["visual_review_status"] == "VISUAL_REVIEW_PENDING"
    assert st_pending["listening_review_status"] == "LISTENING_REVIEW_PENDING"
    assert st_pending["human_review_completed"] is False
    assert st_pending["final_qualified_product"] is False
    assert st_pending["can_download_final_product"] is False

    # 2. Video QA failed -> QA_FAILED + blocker with affected scene
    r_vfail = _make_video_run(tmp_path, "vid-vfail001", video_ok=False, audio_ok=True)
    st_vfail = compute_video_delivery_status(r_vfail)
    assert st_vfail["overall_status"] == "QA_FAILED"
    assert st_vfail["has_blockers"] is True
    assert st_vfail["can_build_final_package"] is False
    assert st_vfail["can_download_final_product"] is False
    assert any(b["scene_id"] == "scene_hook" for b in st_vfail["blocking_reasons"])

    # 3. Audio QA failed -> QA_FAILED
    r_afail = _make_video_run(tmp_path, "vid-afail001", video_ok=True, audio_ok=False)
    st_afail = compute_video_delivery_status(r_afail)
    assert st_afail["overall_status"] == "QA_FAILED"
    assert st_afail["audio_qa_passed"] is False

    # 4. Both failed -> QA_FAILED with both video and audio blockers
    r_both = _make_video_run(tmp_path, "vid-both0001", video_ok=False, audio_ok=False)
    st_both = compute_video_delivery_status(r_both)
    assert st_both["overall_status"] == "QA_FAILED"
    cats = {b["category"] for b in st_both["blocking_reasons"]}
    assert {"video_qa", "audio_qa"}.issubset(cats)

    # 5. Human review rejected -> HUMAN_REVIEW_REJECTED & hard-blocks package build
    record_video_human_review(
        r_ok,
        reviewer="user:owner",
        visual_decision="rejected",
        listening_decision="approved",
        notes="开场镜头色彩偏差",
    )
    st_rej = compute_video_delivery_status(r_ok)
    assert st_rej["overall_status"] == "HUMAN_REVIEW_REJECTED"
    assert st_rej["can_build_final_package"] is False
    with pytest.raises(ValueError, match="HUMAN_REVIEW_REJECTED"):
        build_video_product_package(r_ok)

    # 6. Human review approved -> HUMAN_REVIEW_APPROVED -> build package -> FINAL_QUALIFIED
    record_video_human_review(
        r_ok,
        reviewer="user:owner",
        visual_decision="approved",
        listening_decision="approved",
        notes="视听复核均通过",
    )
    st_app = compute_video_delivery_status(r_ok)
    assert st_app["overall_status"] == "HUMAN_REVIEW_APPROVED"
    assert st_app["human_review_completed"] is True
    assert st_app["can_build_final_package"] is True

    pkg = build_video_product_package(r_ok, require_human_approval=True)
    assert pkg["ok"] is True
    assert pkg["manifest"]["review_status"] == "FINAL_QUALIFIED"
    assert pkg["manifest"]["human_review_completed"] is True
    assert pkg["manifest"]["final_qualified_product"] is True

    ver = verify_video_product_package(pkg["zip_path"])
    assert ver["ok"] is True
    assert ver["review_status"] == "FINAL_QUALIFIED"
    assert ver["final_qualified_product"] is True

    st_final = compute_video_delivery_status(r_ok)
    assert st_final["overall_status"] == "FINAL_QUALIFIED"
    assert st_final["can_download_final_product"] is True
    assert st_final["final_qualified_product"] is True


def test_dashboard_http_e2e_all_12_qa_review_and_download_scenarios(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "e2e-ws"
    for sub in ("tasks", "progress", "capabilities", "improvements", "commander"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    r_ok = _make_video_run(ws, "vid-e2eok001", video_ok=True, audio_ok=True)
    r_vfail = _make_video_run(ws, "vid-e2evf001", video_ok=False, audio_ok=True)
    # Plant a stale ZIP on the QA-failed run to verify backend download hard-blocks bypass!
    (r_vfail / "product_package.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)

    server, token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "progress" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities" / "muse.sqlite3",
        improvement_db=ws / "data" / "improvements" / "muse.sqlite3",
        port=0,
    )
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"

        # Unauthorized download -> 401
        code, _, _ = _http_req(f"{base}/api/v1/commander/video-media?plan_id=vid-e2eok001&version=0")
        assert code == 401

        # Path traversal -> 400
        code, _, _ = _http_req(f"{base}/api/v1/commander/video-media?plan_id=../../etc/passwd&version=0", token=token)
        assert code == 400

        # HTTP Range download -> 206
        code, body_bytes, hdrs = _http_req(
            f"{base}/api/v1/commander/video-media?plan_id=vid-e2eok001&version=0",
            token=token,
            extra_headers={"Range": "bytes=0-1023"},
        )
        assert code == 206
        assert len(body_bytes) == 1024
        assert hdrs.get("content-range", "").startswith("bytes 0-1023/")

        # Telemetry surfaces qa_review_summary accurately for both runs
        code, raw, _ = _http_req(f"{base}/api/v1/commander/video-telemetry", token=token)
        assert code == 200
        runs = {r["plan_id"]: r for r in json.loads(raw)["telemetry"]["video_runs"]}
        assert runs["vid-e2eok001"]["qa_review_summary"]["overall_status"] == "PENDING_HUMAN_REVIEW"
        assert runs["vid-e2evf001"]["qa_review_summary"]["overall_status"] == "QA_FAILED"

        # QA-failed run: package build -> 409; stale ZIP download -> 409; human approval bypass -> 409
        code, _, _ = _http_req(
            f"{base}/api/v1/commander/video-package",
            method="POST",
            token=token,
            body={"plan_id": "vid-e2evf001", "confirmation": "BUILD-VIDEO-PACKAGE"},
        )
        assert code == 409

        code, _, _ = _http_req(
            f"{base}/api/v1/commander/video-media?plan_id=vid-e2evf001&artifact=package&download=1",
            token=token,
        )
        assert code == 409

        code, _, _ = _http_req(
            f"{base}/api/v1/commander/video-human-review",
            method="POST",
            token=token,
            body={
                "plan_id": "vid-e2evf001",
                "reviewed_by": "user:owner",
                "visual_decision": "approved",
                "listening_decision": "approved",
                "confirmation": "RECORD-VIDEO-HUMAN-REVIEW",
            },
        )
        assert code == 409

        # Non-human reviewer identity -> 403
        code, _, _ = _http_req(
            f"{base}/api/v1/commander/video-human-review",
            method="POST",
            token=token,
            body={
                "plan_id": "vid-e2eok001",
                "reviewed_by": "agent:bot",
                "visual_decision": "approved",
                "listening_decision": "approved",
                "confirmation": "RECORD-VIDEO-HUMAN-REVIEW",
            },
        )
        assert code == 403

        # Approve human review -> 200 -> build FINAL_QUALIFIED package -> 200 -> ZIP download SHA-256 match
        code, raw, _ = _http_req(
            f"{base}/api/v1/commander/video-human-review",
            method="POST",
            token=token,
            body={
                "plan_id": "vid-e2eok001",
                "reviewed_by": "user:owner",
                "visual_decision": "approved",
                "listening_decision": "approved",
                "notes": "视听质量合格",
                "confirmation": "RECORD-VIDEO-HUMAN-REVIEW",
            },
        )
        assert code == 200
        assert json.loads(raw)["qa_review_summary"]["overall_status"] == "HUMAN_REVIEW_APPROVED"

        code, raw, _ = _http_req(
            f"{base}/api/v1/commander/video-package",
            method="POST",
            token=token,
            body={
                "plan_id": "vid-e2eok001",
                "require_human_approval": True,
                "confirmation": "BUILD-VIDEO-PACKAGE",
            },
        )
        assert code == 200
        pkg_resp = json.loads(raw)
        assert pkg_resp["package"]["manifest"]["review_status"] == "FINAL_QUALIFIED"
        assert pkg_resp["qa_review_summary"]["overall_status"] == "FINAL_QUALIFIED"

        code, zip_bytes, hdrs = _http_req(
            f"{base}/api/v1/commander/video-media?plan_id=vid-e2eok001&artifact=package&download=1",
            token=token,
        )
        assert code == 200
        assert hdrs.get("x-muse-delivery-status") == "FINAL_QUALIFIED"
        assert hdrs.get("x-muse-final-qualified") == "true"
        disk_sha = hashlib.sha256((r_ok / "product_package.zip").read_bytes()).hexdigest()
        assert hashlib.sha256(zip_bytes).hexdigest() == disk_sha
    finally:
        server.shutdown()
        server.server_close()


def test_debt_ceiling_lowered_to_4_and_initiative_routes_use_commander_tickets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert reg.DEBT_CEILING <= 4
    debt_entries = [k for k, (cls, _) in reg.all_entries().items() if cls == "debt"]
    assert len(debt_entries) <= 4

    ws = tmp_path / "debt-ws"
    for sub in ("tasks", "progress", "capabilities", "improvements", "initiatives", "commander"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    init_db = ws / "data" / "initiatives" / "muse.sqlite3"
    with InitiativeStore(init_db) as store:
        init = store.propose(
            "Checkpoint 016 Debt Reduction Initiative",
            kind="creative_output",
            creator_value="Verify Commander ticket routing",
            concept="Track performance and feedback through MuseCommander",
            first_step="record",
            expected_output="receipt",
        )
    init_id = init["id"]

    # Direct bypass MUST fail closed and record hash-chained audit
    with pytest.raises(BypassCommanderError):
        record_initiative_performance_core(
            ws,
            init_db,
            initiative_id=init_id,
            payload={"idempotency_key": "k1", "platform": "youtube", "source": "official_analytics", "metrics": {"views": 10}},
            commander_ctx={},
        )
    with pytest.raises(BypassCommanderError):
        record_initiative_feedback_core(
            ws,
            init_db,
            initiative_id=init_id,
            payload={"feedback": "good", "decision": "approve"},
            commander_ctx={},
        )

    products_dir = ws / "data" / "products"
    products_dir.mkdir(parents=True, exist_ok=True)
    server, token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "progress" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities" / "muse.sqlite3",
        improvement_db=ws / "data" / "improvements" / "muse.sqlite3",
        products_dir=products_dir,
        port=0,
    )
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        code, raw, _ = _http_req(
            f"{base}/api/v1/initiatives/{init_id}/performance",
            method="POST",
            token=token,
            body={
                "idempotency_key": "perf-ckpt016-001",
                "platform": "youtube",
                "source": "official_analytics",
                "metrics": {"views": 1200},
            },
        )
        assert code == 201, raw.decode("utf-8", errors="replace")
        perf_body = json.loads(raw)
        assert perf_body["commander"]["status"] == "succeeded"
        assert perf_body["commander"]["receipt_sha256"]

        code, raw, _ = _http_req(
            f"{base}/api/v1/initiatives/{init_id}/feedback",
            method="POST",
            token=token,
            body={"feedback": "结构清晰，继续保留", "decision": "accept", "reviewer": "user:owner"},
        )
        assert code == 201, raw.decode("utf-8", errors="replace")
        fb_body = json.loads(raw)
        assert fb_body["commander"]["status"] == "succeeded"
        assert fb_body["commander"]["receipt_sha256"]
    finally:
        server.shutdown()
        server.server_close()
