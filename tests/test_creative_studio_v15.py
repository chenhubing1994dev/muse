from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_workbench import create_workbench_server
from muse.main import main


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, "ffmpeg.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _make_video(path: Path, duration_sec: int = 6) -> None:
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg not installed")
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={duration_sec}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_sec},volume=-20dB",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k",
            str(path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )


def _write_pack(target: Path, *, score: int = 92, topic: str = "本地AI长文与视频一鱼六吃") -> None:
    pack = {
        "topic": topic,
        "audience": "自媒体与独立创作者",
        "style": "editorial",
        "language": "zh-CN",
        "brand_tag": "MUSE LAB",
        "title_card": topic,
        "outro_card": "欢迎点赞收藏",
        "narration_script": "一套选题同时产出视频和公众号长文。第一步先定核心提纲。第二步自动抓取视频配图。第三步输出即发HTML和Markdown。",
        "hook_variants": {"pain_point": "写完视频脚本还要重新排版公众号长文？一条命令全部搞定。"},
        "visual_storyboard": [
            {"scene_id": "s1", "beat": "hook", "start_sec": 0.0, "end_sec": 3.0, "narration_line": "写完视频脚本还要重新排版公众号长文？其实一步就能搞定。", "on_screen_overlay": "视频秒变图文长文"},
            {"scene_id": "s2", "beat": "point_1", "start_sec": 3.0, "end_sec": 6.0, "narration_line": "自动截取关键帧配图并输出即粘公众号HTML和知乎Markdown。", "on_screen_overlay": "实景配图一键排版"},
        ],
        "platforms": {
            "bilibili": {"selected_title": f"【实测】{topic}", "hashtags": ["#AI创作", "#效率"], "pinned_comment": "欢迎评论区交流！"},
            "xiaohongshu": {"selected_title": topic[:18], "hashtags": ["#效率工具"], "pinned_comment": "收藏备用！"},
        },
        "quality_audit": {"score": score, "risk_words_found": []},
    }
    (target / "creative_pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")


def test_v15_longform_article_with_video_stills_and_sha256_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    delivery = tmp_path / "art_run"
    (delivery / "landscape_720p").mkdir(parents=True)
    _write_pack(delivery)
    _make_video(delivery / "landscape_720p" / "master.mp4", duration_sec=6)

    out_dir = delivery / "article_kit"
    assert main(["article", str(delivery), "--output-dir", str(out_dir)]) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["sections_count"] == 2
    assert res["stills_generated"] == 2
    assert (out_dir / "fig_01.jpg").is_file()
    assert (out_dir / "fig_02.jpg").is_file()

    wechat_html = (out_dir / "ARTICLE_WECHAT.html").read_text(encoding="utf-8")
    md_text = (out_dir / "ARTICLE_MARKDOWN.md").read_text(encoding="utf-8")
    assert "公众号编辑器" in wechat_html
    assert "https://" not in wechat_html
    assert "http://" not in wechat_html
    assert md_text.startswith("---")
    assert "![视频秒变图文长文](fig_01.jpg)" in md_text

    vrep = verify_delivery_directory(out_dir)
    assert vrep["passed"] is True
    assert vrep["sha256_all_ok"] is True


def test_v15_ab_compare_scores_and_picks_stronger_delivery(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_a = tmp_path / "run_a_baseline"
    run_b = tmp_path / "run_b_upgraded"
    run_a.mkdir()
    run_b.mkdir()

    _write_pack(run_a, score=84, topic="基线版")
    _write_pack(run_b, score=95, topic="实景回填升级版")
    (run_b / "delivery_manifest.json").write_text(json.dumps({"all_qa_passed": True}), encoding="utf-8")
    (run_b / "shot_backfill_plan.json").write_text(json.dumps({"real_coverage_pct": 75.0}), encoding="utf-8")
    (run_b / "article_kit").mkdir()
    (run_b / "article_kit" / "article_manifest.json").write_text(json.dumps({"sections_count": 3}), encoding="utf-8")

    cmp_out = tmp_path / "cmp_out"
    assert main(["compare", str(run_a), str(run_b), "--output-dir", str(cmp_out)]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["winner"] == "B"
    assert rep["score_delta"] > 10.0
    assert (cmp_out / "AB_COMPARE_REPORT.html").is_file()
    assert (cmp_out / "AB_COMPARE_REPORT.md").is_file()
    assert (cmp_out / "ab_compare.json").is_file()
    html_text = (cmp_out / "AB_COMPARE_REPORT.html").read_text(encoding="utf-8")
    assert "https://" not in html_text
    assert "http://" not in html_text


def test_v15_workbench_article_compare_and_digest_kpi(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run_a = art_root / "cand_a"
    run_b = art_root / "cand_b"
    run_a.mkdir(parents=True)
    run_b.mkdir(parents=True)
    _write_pack(run_a, score=85)
    _write_pack(run_b, score=96)

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        # 1. Path traversal rejected on /api/article and /api/compare
        for ep, payload in (
            ("/api/article", {"rel_dir": "../../etc"}),
            ("/api/compare", {"rel_dir_a": "cand_a", "rel_dir_b": "../../etc"}),
        ):
            bad = urllib.request.Request(
                f"http://127.0.0.1:{port}{ep}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with pytest.raises(urllib.error.HTTPError) as exc:
                opener.open(bad, timeout=10)
            assert exc.value.code == 403

        # 2. POST /api/article works and serves ARTICLE_WECHAT.html
        a_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/article",
            data=json.dumps({"rel_dir": "cand_b", "include_video_stills": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(a_req, timeout=15) as resp:
            assert resp.status == 200
            adata = json.loads(resp.read().decode("utf-8"))
            assert adata["wechat_url"].endswith("ARTICLE_WECHAT.html")

        with opener.open(f"http://127.0.0.1:{port}{adata['wechat_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert "公众号编辑器" in resp.read().decode("utf-8")

        # 3. POST /api/compare works and serves AB_COMPARE_REPORT.html
        c_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/compare",
            data=json.dumps({"rel_dir_a": "cand_a", "rel_dir_b": "cand_b"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(c_req, timeout=15) as resp:
            assert resp.status == 200
            cdata = json.loads(resp.read().decode("utf-8"))
            assert cdata["winner"] == "B"
            assert cdata["compare_url"].endswith("AB_COMPARE_REPORT.html")

        with opener.open(f"http://127.0.0.1:{port}{cdata['compare_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert "A/B 交付对比" in resp.read().decode("utf-8")

        # 4. Digest counts articles
        digest = build_studio_ops_digest(art_root)
        assert digest["kpis"]["articles"] == 1
    finally:
        server.shutdown()
        server.server_close()
