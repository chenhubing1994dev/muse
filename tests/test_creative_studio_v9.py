"""Tests for V9: progressive real-shot backfill, interactive storyboard/script editor, and Workbench V9 APIs."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import pytest

from muse import creative_llm_bench as clb
from muse import creative_shot_backfill as csb
from muse import creative_studio_editor as cse
from muse import creative_studio_ops as cso
from muse import creative_studio_workbench as csw
from muse import main as muse_main
from muse.hashing import sha256_file


def _make_dummy_mp4(path: Path, seed_byte: bytes = b"0") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + seed_byte * 2048)
    return path


def test_storyboard_editor_syncs_handoff_and_sha256(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    delivery = tmp_path / "edit_demo"
    rc = muse_main.main([
        "copy",
        "--topic", "本地AI剪片提速實測",
        "--persona", "cantonese_tech_lab",
        "--generate-covers",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(delivery),
    ])
    assert rc == 0
    capsys.readouterr()

    # Seed a SHA256SUMS.txt covering creative_pack.json, COPY_KIT.md, and cover_16x9.jpg
    tracked = ["creative_pack.json", "COPY_KIT.md", "cover_16x9.jpg"]
    (delivery / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sha256_file(delivery / name)}  {name}" for name in tracked) + "\n",
        encoding="utf-8",
    )

    inspected = cse.inspect_delivery_pack(delivery)
    assert inspected["has_creative_pack"] is True
    assert inspected["assets"]["cover_16x9"] is True

    # Edit title_card, narration_script, and storyboard via update_delivery_pack
    updated = cse.update_delivery_pack(
        delivery,
        {
            "title_card": "三分鐘睇明本地AI成片",
            "outro_card": "收藏跟住做",
            "narration_script": "今日帶大家實測本地工作流，點樣由腳本到雙畫幅成片一步到位，唔使等雲端排隊，畫面同字幕一次過自動校對好。",
            "visual_storyboard": [
                {
                    "beat": "opening_hook",
                    "duration_sec": 5.5,
                    "visual_prompt": "neon Hong Kong desk setup with dual monitors rendering local AI timeline",
                    "on_screen_text": "3步本地成片",
                },
                {
                    "beat": "workflow_demo",
                    "duration_sec": 7.0,
                    "visual_prompt": "close-up shot of clean audio waveform and crisp Chinese subtitles",
                    "on_screen_text": "自動對齊字幕",
                },
            ],
        },
        refresh_covers=True,
        cover_ab=True,
    )
    assert updated["status"] == "updated"
    assert updated["storyboard_count"] == 2
    assert updated["sha256_refreshed"] is not None

    # Verify synchronized handoff files reflect the edits
    wan_q = json.loads((delivery / "publish_kit" / "wan21_shots_queue.json").read_text(encoding="utf-8"))
    assert len(wan_q["shots"]) == 2
    assert "dual monitors rendering local AI timeline" in wan_q["shots"][0]["positive_prompt"]
    assert "三分鐘睇明本地AI成片" in (delivery / "COPY_KIT.md").read_text(encoding="utf-8")
    assert (delivery / "cover_ab_sheet.jpg").is_file()

    # SHA-256 verification must pass cleanly after in-place edits + cover regeneration
    vrep = clb.verify_delivery_directory(delivery)
    assert vrep["passed"] is True
    assert vrep["sha256_all_ok"] is True


def test_progressive_shot_backfill_hybrid_and_wav_reuse(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    delivery = tmp_path / "backfill_demo"
    rc = muse_main.main([
        "copy",
        "--topic", "港風實景鏡頭回填測試",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(delivery),
    ])
    assert rc == 0
    capsys.readouterr()

    # Create 4 kinetic placeholders + 2 Wan 2.1 real shots (slots 1 & 3) + 1 custom real shot (slot 4)
    for i in range(1, 5):
        _make_dummy_mp4(delivery / "kinetic_shots" / f"shot_{i:02d}_kinetic.mp4", seed_byte=b"k")
    _make_dummy_mp4(delivery / "wan21_shots" / "shot_01_hook.mp4", seed_byte=b"w")
    _make_dummy_mp4(delivery / "wan21_shots" / "shot_03_detail.mp4", seed_byte=b"w")
    extra_real = tmp_path / "extra_real"
    _make_dummy_mp4(extra_real / "shot_04_outro.mp4", seed_byte=b"c")
    # Existing 48k WAV for fast recomposition reuse
    wav_file = delivery / "landscape_720p" / "cantonese_narration_48k.wav"
    wav_file.parent.mkdir(parents=True, exist_ok=True)
    wav_file.write_bytes(b"RIFF" + b"\x00" * 2048)

    # 1. Dry-run CLI `muse backfill`
    rc_bf = muse_main.main(["backfill", str(delivery), "--real-shots-dir", str(extra_real)])
    assert rc_bf == 0
    bf_out = json.loads(capsys.readouterr().out)
    assert bf_out["status"] == "planned"
    plan = bf_out["plan"]
    assert plan["total_slots"] == 4
    assert plan["real_slots"] == 3
    assert plan["kinetic_slots"] == 1
    assert plan["real_coverage_pct"] == 75.0
    assert [s["source_kind"] for s in plan["slots"]] == [
        "wan21_real",
        "kinetic_placeholder",
        "wan21_real",
        "custom_real",
    ]
    assert (delivery / "shot_backfill_plan.json").is_file()

    # 2. Recompose with stub bundle_fn verifies WAV reuse and exact upgraded shot order
    captured: dict[str, Any] = {}

    def _fake_bundle(**kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        return {"all_qa_passed": True, "variants": {"landscape_720p": {}, "portrait_720p": {}}}

    re_res = csb.execute_shot_backfill(
        delivery,
        real_shots_dir=extra_real,
        recompose=True,
        cover_ab=True,
        bundle_fn=_fake_bundle,
    )
    assert re_res["status"] == "recomposed"
    assert re_res["wav_reused"] is True
    assert Path(captured["existing_wav"]).resolve() == wav_file.resolve()
    assert len(captured["shot_paths"]) == 4
    assert Path(captured["shot_paths"][0]).name == "shot_01_hook.mp4"
    assert Path(captured["shot_paths"][1]).name == "shot_02_kinetic.mp4"
    assert Path(captured["shot_paths"][2]).name == "shot_03_detail.mp4"
    assert Path(captured["shot_paths"][3]).name == "shot_04_outro.mp4"

    # 3. ZIP packager includes shot_backfill_plan.json
    zres = cso.package_delivery_zip(delivery)
    with zipfile.ZipFile(zres["zip_file"], "r") as zf:
        names = zf.namelist()
    assert any(n.endswith("shot_backfill_plan.json") for n in names)


def test_workbench_v9_inspect_save_backfill_campaign_and_jail(tmp_path: Path) -> None:
    server = csw.create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # 1. Generate a campaign and confirm /api/runs classifies it as kind="campaign"
        req_camp = urllib.request.Request(
            f"{base}/api/generate",
            data=json.dumps({
                "topic": "V9系列企劃看板驗證",
                "mode": "campaign",
                "angles": 2,
                "llm_endpoint": "http://127.0.0.1:19999/v1",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req_camp, timeout=20.0) as resp:
            camp_out = json.loads(resp.read().decode("utf-8"))
            assert camp_out["status"] == "ok"

        with opener.open(f"{base}/api/runs", timeout=10.0) as resp:
            runs = json.loads(resp.read().decode("utf-8"))
        assert any(r["kind"] == "campaign" and r.get("calendar_url") for r in runs)

        # 2. Generate a single delivery, inspect it, edit storyboard via /api/save-pack, and check /api/backfill
        req_single = urllib.request.Request(
            f"{base}/api/generate",
            data=json.dumps({
                "topic": "V9工作台分鏡直編測試",
                "mode": "single",
                "llm_endpoint": "http://127.0.0.1:19999/v1",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req_single, timeout=20.0) as resp:
            single_out = json.loads(resp.read().decode("utf-8"))
        rel_dir = single_out["rel_dir"]

        qs = urllib.parse.urlencode({"rel_dir": rel_dir})
        with opener.open(f"{base}/api/inspect?{qs}", timeout=10.0) as resp:
            insp = json.loads(resp.read().decode("utf-8"))
        assert insp["has_creative_pack"] is True

        req_save = urllib.request.Request(
            f"{base}/api/save-pack",
            data=json.dumps({
                "rel_dir": rel_dir,
                "patch": {"title_card": "V9直編新標題卡"},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req_save, timeout=15.0) as resp:
            saved = json.loads(resp.read().decode("utf-8"))
        assert saved["status"] == "updated"

        req_bf = urllib.request.Request(
            f"{base}/api/backfill",
            data=json.dumps({"rel_dir": rel_dir, "recompose": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req_bf, timeout=10.0) as resp:
            bf = json.loads(resp.read().decode("utf-8"))
        assert bf["status"] == "planned"

        # 3. Verify path-traversal jail rejects escaping artifacts/
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(f"{base}/api/inspect?rel_dir=../../Windows", timeout=5.0)
        assert exc_info.value.code == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
