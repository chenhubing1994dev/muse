"""P1 Slice 1: Entrypoint registry DEBT_CEILING 2 -> 0 & Commander-routed Creative Studio POST endpoints."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from muse import entrypoint_registry as reg
from muse.commander_gate import BypassCommanderError
from muse.commander_routes import studio_action_core
from muse.status_api import create_status_server


def _post_json(base: str, path: str, token: str, payload: dict) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8")
    req = Request(
        base + path,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Origin": "tauri://localhost",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        with exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))


def test_debt_ceiling_is_zero_and_no_debt_entries_remain() -> None:
    assert reg.DEBT_CEILING == 0
    debt_entries = sorted(k for k, (cls, _) in reg.all_entries().items() if cls == "debt")
    assert debt_entries == []


def test_studio_action_core_refuses_direct_bypass_and_audits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "studio-bypass-ws"
    (ws / "data" / "commander").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    with pytest.raises(BypassCommanderError):
        studio_action_core(
            ws,
            ws / "data" / "studio" / "muse.sqlite3",
            action="generate-script",
            request={"topic": "bypass test", "style": "hk-retro", "narration_style": "yujie_canto"},
            commander_ctx={},
        )

    audit_log = ws / "data" / "commander" / "bypass_audit.jsonl"
    assert audit_log.is_file()
    assert "studio_action_core" in audit_log.read_text(encoding="utf-8")


def test_studio_post_routes_go_through_commander_and_obey_kill_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "studio-http-ws"
    for sub in ("tasks", "progress", "capabilities", "products", "commander"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    server, token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "tasks" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities.sqlite3",
        products_dir=ws / "data" / "products",
    )
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        payload = {
            "topic": "港风技术短片",
            "style": "hk-retro",
            "narration_style": "yujie_canto",
            "duration_seconds": 30,
            "aspect_ratio": "9:16",
        }
        for ep in ("/api/v1/studio/generate-script", "/api/v1/studio/search-media", "/api/v1/studio/philosophy-inject"):
            code, data = _post_json(base, ep, token, payload)
            assert code == 200, f"{ep} returned {code}: {data}"
            assert "commander" in data
            assert data["commander"]["status"] == "succeeded"
            assert data["commander"]["ticket_id"]
            assert data["commander"]["receipt_sha256"]

        # Activate Kill Switch -> studio POST must fail closed (HTTP 409)
        (ws / "data" / "commander" / "KILL_SWITCH").write_text("engaged-by-test\n", encoding="utf-8")
        code, blocked = _post_json(base, "/api/v1/studio/generate-script", token, payload)
        assert code == 409, f"expected 409 under kill switch, got {code}: {blocked}"
        assert blocked.get("error") == "commander gate closed"
    finally:
        server.shutdown()
        server.server_close()
        th.join(timeout=5)
