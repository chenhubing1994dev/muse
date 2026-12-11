"""Tests for V22 Muse Creator Studio: Podcast RSS Feed, Unified Release Gate & Workbench Route Split."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_podcast_rss import build_podcast_rss_feed
from muse.creative_release_gate import evaluate_release_gate
from muse.creative_review_pack import import_review_notes
from muse.creative_studio_workbench import create_workbench_server
from muse.hashing import sha256_file
from muse.main import main as muse_main


def _resolve_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
        if os.path.isfile(cand):
            return cand
    raise RuntimeError("FFmpeg not found")


def _make_full_delivery(root: Path, name: str = "ep_v22_ready") -> Path:
    d = root / name
    (d / "landscape_720p").mkdir(parents=True, exist_ok=True)
    (d / "audio_master").mkdir(parents=True, exist_ok=True)
    (d / "covers").mkdir(parents=True, exist_ok=True)
    ffmpeg = _resolve_ffmpeg()

    mp4 = d / "landscape_720p" / "cantonese_master.mp4"
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "color=c=0x162238:s=640x360:r=24:d=2.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2.5",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", str(mp4),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    mp3 = d / "audio_master" / "podcast_master.mp3"
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "sine=frequency=520:sample_rate=48000:duration=2.5",
            "-c:a", "libmp3lame", "-b:a", "128k", str(mp3),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    (d / "audio_master" / "audio_master_report.json").write_text(
        json.dumps({"duration_sec": 2.5, "measured_lufs": -14.1}, ensure_ascii=False),
        encoding="utf-8",
    )
    (d / "landscape_720p" / "subtitles.srt").write_text(
        "1\n00:00:00,200 --> 00:00:02,000\nMuse 本地播客与总闸门实测\n",
        encoding="utf-8",
    )
    (d / "covers" / "cover_16x9.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 512)
    pack_p = d / "creative_pack.json"
    pack_p.write_text(
        json.dumps(
            {
                "topic": "本地创作者播客与发片闸门",
                "title_card": "V22 发片总闸门",
                "narration_script": "通过 Muse 播客 RSS 与发布前六维闸门确保每条成片零事故上线。",
                "platform_copy": {
                    "bilibili": {"title": "本地创作者播客与发片闸门实测"},
                    "douyin": {"title": "本地发片总闸门实测"},
                    "xiaohongshu": {"title": "创作者发片前6步闸门"},
                    "youtube_shorts": {"title": "Local Creator Release Gate"},
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (d / "SHA256SUMS.txt").write_text(
        f"{sha256_file(pack_p)}  creative_pack.json\n",
        encoding="utf-8",
    )
    return d


def test_podcast_rss_feed_xml_and_verify(tmp_path: Path) -> None:
    _make_full_delivery(tmp_path, "ep_01_podcast")
    _make_full_delivery(tmp_path, "ep_02_podcast")
    out_dir = tmp_path / "rss_out"

    res = build_podcast_rss_feed(
        tmp_path,
        output_dir=out_dir,
        channel_title="Muse 粤语硬核播客",
        author="Muse Tech Lab",
        base_url="https://cdn.muse.local/podcasts",
    )
    assert res["episodes_count"] == 2
    assert res["total_duration_sec"] >= 4.0

    xml_path = out_dir / "podcast_feed.xml"
    root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    assert root.tag == "rss"
    channel = root.find("channel")
    assert channel is not None
    items = channel.findall("item")
    assert len(items) == 2
    enc = items[0].find("enclosure")
    assert enc is not None
    assert enc.attrib["type"] == "audio/mpeg"
    assert enc.attrib["url"].startswith("https://cdn.muse.local/podcasts/")

    assert "Muse 粤语硬核播客" in (out_dir / "PODCAST_HUB.html").read_text(encoding="utf-8")
    ver = verify_delivery_directory(out_dir)
    assert ver["passed"] is True, ver
    assert ver["sha256_all_ok"] is True
    assert muse_main(["rss", str(tmp_path), "--output-dir", str(out_dir)]) == 0


def test_release_gate_go_and_review_blocker_nogo(tmp_path: Path) -> None:
    delivery = _make_full_delivery(tmp_path, "gate_run")
    res_go = evaluate_release_gate(delivery)
    assert res_go["verdict"] == "GO", res_go
    assert res_go["readiness_score"] == 100
    assert res_go["blocker_checks"] == 0
    assert (delivery / "release_gate" / "RELEASE_GATE_REPORT.html").is_file()
    assert verify_delivery_directory(delivery / "release_gate")["passed"] is True

    # Import a blocking client review note -> release gate MUST flip to NO-GO (exit code 2 on CLI)
    import_review_notes(
        {
            "title": "gate_run",
            "fps": 24.0,
            "comments": [
                {"time_sec": 1.0, "severity": "必改", "category": "画面", "comment": "片头品牌标需微调"},
            ],
        },
        output_dir=delivery / "review_pack",
    )
    res_nogo = evaluate_release_gate(delivery)
    assert res_nogo["verdict"] == "NO-GO"
    assert res_nogo["blocker_checks"] == 1
    assert muse_main(["gate", str(delivery)]) == 2


def test_v22_workbench_extracted_routes_rss_gate_and_digest(tmp_path: Path) -> None:
    artifacts_root = tmp_path / "artifacts"
    delivery = _make_full_delivery(artifacts_root, "wb_v22_run")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # Extracted GET /api/profiles & /api/rss
        with urllib.request.urlopen(f"{base}/api/profiles", timeout=10) as r:
            assert json.loads(r.read().decode("utf-8"))["profiles_count"] == 3
        with urllib.request.urlopen(f"{base}/api/rss", timeout=10) as r:
            rss_get = json.loads(r.read().decode("utf-8"))
        assert rss_get["episodes_count"] == 1

        req_rss = urllib.request.Request(
            f"{base}/api/rss",
            data=json.dumps({"title": "Muse Workbench Podcast"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_rss, timeout=10) as r:
            rss_post = json.loads(r.read().decode("utf-8"))
        assert rss_post["hub_url"].endswith("PODCAST_HUB.html")
        assert rss_post["feed_url"].endswith("podcast_feed.xml")
        with urllib.request.urlopen(f"{base}{rss_post['hub_url']}", timeout=10) as r:
            assert "Muse Workbench Podcast" in r.read().decode("utf-8")

        req_gate = urllib.request.Request(
            f"{base}/api/gate",
            data=json.dumps({"rel_dir": delivery.name}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_gate, timeout=10) as r:
            gate = json.loads(r.read().decode("utf-8"))
        assert gate["verdict"] == "GO"
        assert gate["gate_url"].endswith("RELEASE_GATE_REPORT.html")

        bad = urllib.request.Request(
            f"{base}/api/gate",
            data=json.dumps({"rel_dir": "../outside"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad, timeout=5)
            assert False, "Expected 403 for path traversal"
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        digest = build_studio_ops_digest(artifacts_root)
        assert digest["kpis"]["podcast_feeds"] >= 1
        assert digest["kpis"]["release_gates"] >= 1
    finally:
        server.shutdown()
        server.server_close()
