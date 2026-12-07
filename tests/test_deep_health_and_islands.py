"""Live HTTP verification of GET /api/v1/health/deep (200 ok, 200 degraded on rust_verified=False,
503 unhealthy fail-closed on failed diagnostic or tampered audit chain) plus production wiring
tests for newly integrated local island modules (`mempalace_lifecycle`, `usage_observer`,
`social_content_kit`, and `island_registry` audit).
"""
from __future__ import annotations

import hashlib
import json
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from muse.audit import append_chained
from muse.island_registry import ISLANDS, audit_islands
from muse.mempalace_adapter import verify_or_backup_palace_offline
from muse.providers import ChatRequest, ChatResponse, ProviderDescriptor, ProviderRegistry
from muse.status_api import create_status_server
from muse.usage_ledger import UsageLedger
from muse.video_publish_package import build_social_draft_kit_for_publish_package


def _http_json(url: str, *, token: str) -> tuple[int, dict]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Origin": "tauri://localhost"},
        method="GET",
    )
    try:
        with opener.open(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_live_http_deep_health_ok_degraded_and_tamper_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "deep-health-ws"
    for sub in ("data/tasks", "data/progress", "data/capabilities", "data/commander", "reports", "docs"):
        (ws / sub).mkdir(parents=True, exist_ok=True)
    cmd_root = ws / "data" / "commander"
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(cmd_root))

    # Write a valid hash-chained audit record and a fresh passing diag_latest.json
    append_chained(cmd_root / "safety_actions.jsonl", {"action": "init_check", "outcome": "ok"})
    diag_path = ws / "reports" / "diag_latest.json"
    diag_path.write_text(
        json.dumps(
            {
                "overall": "PASS",
                "exit_code": 0,
                "rust_verified": True,
                "probe_summary": {"PASS": 56, "FAIL": 0, "ERROR": 0},
                "finished_at": "2026-12-07T02:00:00+08:00",
            }
        ),
        encoding="utf-8",
    )

    server, token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "progress" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities" / "muse.sqlite3",
        port=0,
    )
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/api/v1/health/deep"

        # 1. Fresh passing diagnostic + intact hash chain -> HTTP 200 status="ok"
        code_ok, body_ok = _http_json(url, token=token)
        assert code_ok == 200
        assert body_ok["status"] == "ok"
        assert body_ok["checks"]["audit_chain"]["status"] == "ok"
        assert body_ok["checks"]["last_diagnostic"]["status"] == "ok"

        # 2. rust_verified=False -> HTTP 200 status="degraded" (never silently "ok")
        diag_path.write_text(
            json.dumps({"overall": "PASS", "exit_code": 0, "rust_verified": False}),
            encoding="utf-8",
        )
        code_deg, body_deg = _http_json(url, token=token)
        assert code_deg == 200
        assert body_deg["status"] == "degraded"
        assert body_deg["checks"]["last_diagnostic"]["status"] == "warn"

        # 3. Tamper with hash-chained audit ledger -> HTTP 503 status="unhealthy" (fail-closed)
        (cmd_root / "safety_actions.jsonl").write_text('{"seq":1,"prev":"bad","hash":"tampered"}\n', encoding="utf-8")
        code_503, body_503 = _http_json(url, token=token)
        assert code_503 == 503
        assert body_503["status"] == "unhealthy"
        assert body_503["checks"]["audit_chain"]["status"] == "fail"
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=3)


class _DummyLocalProvider:
    @property
    def descriptor(self) -> ProviderDescriptor:
        return ProviderDescriptor(
            provider_id="dummy-local",
            display_name="Dummy Local",
            is_local=True,
            supports_chat=True,
            supports_streaming=False,
            requires_verified_free_quota=False,
            capabilities=frozenset({"chat", "local_inference"}),
            data_policy="local_only",
        )

    def chat(self, request: ChatRequest) -> ChatResponse:
        return ChatResponse(
            provider_id="dummy-local",
            model="qwen-local-test",
            content=f"echo:{len(request.messages)}",
            usage={"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
        )


def test_wired_islands_audit_and_end_to_end_behavior(tmp_path: Path) -> None:
    repo_src = Path(__file__).resolve().parents[1] / "src" / "muse"
    audit = audit_islands(repo_src)
    assert audit == {"missing": [], "undecided": [], "wired_without_caller": []}
    wired_names = {k for k, v in ISLANDS.items() if v["decision"] == "wired"}
    assert {"jyutping", "prosodic_boundary", "mempalace_lifecycle", "usage_observer", "social_content_kit"} <= wired_names

    # 1. mempalace_adapter -> mempalace_lifecycle offline verified backup
    palace = tmp_path / "palace"
    palace.mkdir()
    (palace / "room.json").write_text('{"wing":"alpha"}\n', encoding="utf-8")
    backup_dir = tmp_path / "palace-backup"
    with pytest.raises(PermissionError):
        verify_or_backup_palace_offline(palace, backup_dir, quiesced=False)
    bk = verify_or_backup_palace_offline(palace, backup_dir, quiesced=True)
    assert bk["verified"] is True
    chk = verify_or_backup_palace_offline(palace, backup_dir, verify_only=True)
    assert chk["verified"] is True

    # 2. ProviderRegistry -> UsageRecordingAdapter -> UsageLedger metering without prompt leakage
    with UsageLedger(tmp_path / "usage.sqlite3") as ledger:
        reg = ProviderRegistry(usage_ledger=ledger)
        try:
            reg.register(_DummyLocalProvider())
            resp, _ = reg.chat("dummy-local", ChatRequest(messages=[{"role": "user", "content": "TOP_SECRET_PROMPT"}]))
            assert resp.usage_recorded is True
            events = ledger.list_events(provider_id="dummy-local")
            assert len(events) == 1
            ev = events[0]
            assert (ev["provider_id"], ev["model"], ev["input_tokens"], ev["output_tokens"], ev["total_tokens"]) == (
                "dummy-local",
                "qwen-local-test",
                11,
                7,
                18,
            )
            assert "TOP_SECRET_PROMPT" not in json.dumps(ev, ensure_ascii=False)
        finally:
            reg.close()

    # 3. video_publish_package -> social_content_kit draft-only kit generation
    ws = tmp_path / "social-ws"
    pack = ws / "publish-pack"
    (pack / "platform-drafts").mkdir(parents=True)
    mp4_bytes = b"verified-mp4-stream"
    (pack / "video.mp4").write_bytes(mp4_bytes)
    mp4_sha = hashlib.sha256(mp4_bytes).hexdigest()
    (pack / "generation.json").write_text(
        json.dumps({"status": "completed", "mp4": {"sha256": mp4_sha, "duration_seconds": 18.0}, "voiceover": {"status": "not_used"}}),
        encoding="utf-8",
    )
    (pack / "release-quality-report.json").write_text(
        json.dumps({"can_publish": False, "overall_status": "blocked_pending_human_review", "blocking_items": ["human_editorial_review"]}),
        encoding="utf-8",
    )
    draft = {
        "release_state": "draft_only",
        "publish_api_called": False,
        "title": "Muse 多平台核验草稿",
        "title_variants": ["Muse 核验清单"],
        "caption": "先核验来源与反证，再人工发布。",
        "description": "离线草稿说明。",
        "hashtags": ["#AI", "#事实核验"],
        "tags": ["AI"],
        "source_citations": [{"title": "Local Verified Source"}],
        "compliance_review": {"visual_and_model_rights": {"status": "review_required"}},
    }
    file_names = [
        "video.mp4",
        "generation.json",
        "release-quality-report.json",
        "platform-drafts/youtube_shorts.json",
        "platform-drafts/tiktok.json",
        "platform-drafts/instagram_reels.json",
        "platform-drafts/bilibili.json",
    ]
    for p in ("youtube_shorts", "tiktok", "instagram_reels", "bilibili"):
        (pack / "platform-drafts" / f"{p}.json").write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")
    files_map = {n: hashlib.sha256((pack / n).read_bytes()).hexdigest() for n in file_names}
    (pack / "manifest.json").write_text(
        json.dumps(
            {
                "package_type": "muse_manual_platform_publish_pack",
                "release_state": "draft_only",
                "can_publish": False,
                "initiative_id": "a" * 32,
                "version_id": "b" * 32,
                "evolution_cycle_id": "cycle_" + "c" * 32,
                "source_video_sha256": mp4_sha,
                "release_quality_status": "blocked_pending_human_review",
                "platforms": ["youtube_shorts", "tiktok", "instagram_reels", "bilibili"],
                "files": files_map,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    with zipfile.ZipFile(pack / "publish-package.zip", "w") as zf:
        for n in (*file_names, "manifest.json"):
            zf.write(pack / n, n)

    kit = build_social_draft_kit_for_publish_package(ws, "publish-pack", campaign="ckpt013-draft")
    assert kit["status"] == "completed"
    assert kit["can_publish"] is False
    assert kit["release_state"] == "draft_only"
    assert kit["revenue_state"] == "not_observed"
