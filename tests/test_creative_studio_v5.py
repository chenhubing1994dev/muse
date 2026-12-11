"""Tests for V5 studio ops: shot library matching, 12GB-VRAM Wan 2.1 queue planner/runner, FCPXML/chapters, portable ZIP, and copy --persona/--cover-ab."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from muse import creative_publish_studio as cps
from muse import creative_studio_ops as cso
from muse import main as muse_main


def test_copy_studio_persona_ab_fcpxml_chapters_and_portable_zip(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    copy_dir = tmp_path / "copy_v5"
    rc = muse_main.main([
        "copy",
        "--topic", "本地工作流雙倍提速",
        "--persona", "cantonese_tech_lab",
        "--cover-ab",
        "--publish-kit",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(copy_dir),
    ])
    assert rc == 0
    capsys.readouterr()

    pack = json.loads((copy_dir / "creative_pack.json").read_text(encoding="utf-8"))
    assert pack["brand_tag"] == "MUSE TECH LAB"
    assert pack["persona_applied"]["brand_tag"] == "MUSE TECH LAB"
    assert (copy_dir / "cover_16x9.jpg").is_file()
    assert (copy_dir / "cover_ab_sheet.jpg").is_file()
    assert (copy_dir / "DELIVERY_README.md").is_file()
    assert (copy_dir / "studio_preview.html").is_file()

    # Verify chapters.txt + well-formed FCPXML 1.10 timeline
    chapters_path = copy_dir / "publish_kit" / "chapters.txt"
    fcpxml_path = copy_dir / "publish_kit" / "timeline_edit.fcpxml"
    assert chapters_path.is_file() and "00:00 " in chapters_path.read_text(encoding="utf-8")
    tree = ET.parse(fcpxml_path)
    root_el = tree.getroot()
    assert root_el.tag == "fcpxml" and root_el.attrib.get("version") == "1.10"
    assert len(root_el.findall(".//chapter-marker")) >= 3

    # Verify portable delivery ZIP packaging + SHA-256 receipt via CLI
    zip_out = tmp_path / "portable_delivery.zip"
    (copy_dir / "._temp_junk.jpg").write_bytes(b"ignore")
    rc_pub = muse_main.main(["publish", str(copy_dir), "--zip", "--zip-output", str(zip_out)])
    assert rc_pub == 0
    pub_res = json.loads(capsys.readouterr().out)
    assert zip_out.is_file()
    assert Path(pub_res["portable_zip"]["sha256_receipt"]).is_file()
    with zipfile.ZipFile(zip_out) as zf:
        names = zf.namelist()
    assert any(n.endswith("studio_preview.html") for n in names)
    assert any(n.endswith("publish_kit/timeline_edit.fcpxml") for n in names)
    assert any(n.endswith("cover_ab_sheet.jpg") for n in names)
    assert not any("._temp_junk.jpg" in n for n in names)


def test_wan21_queue_vram_planning_resume_and_auto_compose(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Prepare delivery folder with wan21_shots_queue.json
    deliv = tmp_path / "wan_delivery"
    muse_main.main([
        "copy",
        "--topic", "香港夜市煙火氣實拍",
        "--publish-kit",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(deliv),
    ])
    capsys.readouterr()

    # 1. Dry-run via CLI (`wan-queue`) validates 12GB VRAM ceilings and exports ComfyUI workflow JSONs
    rc_dry = muse_main.main(["wan-queue", str(deliv), "--aspect", "9:16"])
    assert rc_dry == 0
    dry_res = json.loads(capsys.readouterr().out)
    assert dry_res["status"] == "planned_dry_run"
    assert dry_res["plan"]["all_vram_safe"] is True
    assert dry_res["plan"]["aspect"] == "9:16"
    for shot in dry_res["plan"]["shots"]:
        assert shot["width"] == 480 and shot["height"] == 832
        assert shot["frames"] <= 81 and (shot["frames"] - 1) % 4 == 0
        assert (deliv / shot["workflow_file"]).is_file()

    # 2. Live execution with injected submit_fn + resume + auto_compose
    submitted: list[str] = []
    composed_shots: list[int] = []

    def _fake_submit(endpoint: str, wf: Path, target_mp4: Path) -> Path:
        submitted.append(wf.name)
        target_mp4.write_bytes(b"0" * 2048)
        return target_mp4

    def _fake_bundle(**kwargs: object) -> dict[str, object]:
        shots = kwargs["shot_paths"]
        assert isinstance(shots, list)
        composed_shots.append(len(shots))
        return {"all_qa_passed": True, "variants": {}}

    exec_res1 = cso.execute_wan21_queue(
        deliv,
        aspect="16:9",
        execute=True,
        auto_compose=True,
        submit_fn=_fake_submit,
        bundle_fn=_fake_bundle,
    )
    assert exec_res1["status"] == "executed"
    assert exec_res1["submitted_shots"] == len(dry_res["plan"]["shots"])
    assert exec_res1["auto_composed"] is True
    assert composed_shots == [len(dry_res["plan"]["shots"])]

    # Second run with resume=True skips every already-rendered MP4 (0 new submissions!)
    exec_res2 = cso.execute_wan21_queue(
        deliv,
        aspect="16:9",
        execute=True,
        resume=True,
        submit_fn=_fake_submit,
    )
    assert exec_res2["submitted_shots"] == 0
    assert exec_res2["plan"]["skipped_existing"] == len(dry_res["plan"]["shots"])


def test_shot_library_topic_selector_ranking() -> None:
    catalog = {
        "clips": [
            {"path": "/shots/hk_night_market_neon.mp4", "name": "香港夜市霓虹街拍.mp4", "parent": "hk", "aspect": "landscape", "duration": 8.0, "quality_score": 85.0, "probed": True},
            {"path": "/shots/office_desk.mp4", "name": "辦公桌打字特寫.mp4", "parent": "office", "aspect": "portrait", "duration": 6.0, "quality_score": 85.0, "probed": True},
            {"path": "/shots/street_food.mp4", "name": "夜市大排檔煙火氣.mp4", "parent": "hk", "aspect": "landscape", "duration": 9.0, "quality_score": 82.0, "probed": True},
        ]
    }
    picks = cso.select_shots_for_topic(catalog, "香港夜市煙火氣美食", count=2, prefer_aspect="landscape")
    assert len(picks) == 2
    assert {p["name"] for p in picks} == {"香港夜市霓虹街拍.mp4", "夜市大排檔煙火氣.mp4"}
    assert picks[0]["token_hits"] >= 1
