"""Tests for V6: loopback-only Muse Local Studio Workbench, Qwen4/offline benchmark, and SHA-256 delivery verifier."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse import creative_llm_bench as clb
from muse import creative_studio_workbench as csw
from muse import main as muse_main


def test_creative_benchmark_and_delivery_verifier(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. Benchmark CLI across 3 built-in Cantonese/Mandarin topics (offline loopback fail-fast)
    bench_dir = tmp_path / "bench_out"
    rc = muse_main.main([
        "bench",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--persona", "cantonese_tech_lab",
        "--output-dir", str(bench_dir),
    ])
    assert rc == 0
    bench_data = json.loads(capsys.readouterr().out)
    assert bench_data["total_runs"] == 3
    assert bench_data["all_platform_limits_ok"] is True
    assert (bench_dir / "BENCHMARK_REPORT.md").is_file()
    assert (bench_dir / "benchmark_report.json").is_file()

    # 2. Delivery verifier checks SHA256SUMS + compliance + catches tampered files
    deliv = tmp_path / "deliv_verify"
    muse_main.main([
        "copy",
        "--topic", "本地工作流實測",
        "--cover-ab",
        "--publish-kit",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(deliv),
    ])
    capsys.readouterr()

    rc_ok = muse_main.main(["verify", str(deliv)])
    assert rc_ok == 0
    v_ok = json.loads(capsys.readouterr().out)
    assert v_ok["passed"] is True
    assert v_ok["handoff_assets"]["studio_preview_html"] is True
    assert v_ok["handoff_assets"]["timeline_edit_fcpxml"] is True

    # Write a fake SHA256SUMS.txt and verify tamper detection triggers failure
    (deliv / "SHA256SUMS.txt").write_text("0" * 64 + "  COPY_KIT.md\n", encoding="utf-8")
    v_bad = clb.verify_delivery_directory(deliv)
    assert v_bad["passed"] is False
    assert v_bad["sha256_all_ok"] is False


def test_local_studio_workbench_loopback_api_and_path_jail(tmp_path: Path) -> None:
    # Refuses non-loopback host binding
    with pytest.raises(ValueError, match="loopback"):
        csw.create_workbench_server(host="0.0.0.0", port=0, workspace_root=tmp_path)

    server = csw.create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # 1. HTML root UI
        with opener.open(f"{base}/", timeout=5.0) as resp:
            html_body = resp.read().decode("utf-8")
            assert resp.status == 200 and "Muse Local Studio Workbench" in html_body

        # 2. Personas & Doctor APIs
        with opener.open(f"{base}/api/personas", timeout=5.0) as resp:
            personas = json.loads(resp.read().decode("utf-8"))
            assert len(personas) == 4

        # 3. POST /api/generate (single mode, offline fail-fast endpoint)
        gen_req = urllib.request.Request(
            f"{base}/api/generate",
            data=json.dumps({
                "topic": "港風茶餐廳夜拍技巧",
                "mode": "single",
                "persona": "cantonese_city_story",
                "cover_ab": True,
                "llm_endpoint": "http://127.0.0.1:19999/v1",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(gen_req, timeout=15.0) as resp:
            gen_data = json.loads(resp.read().decode("utf-8"))
            assert gen_data["status"] == "ok"
            rel_dir = gen_data["rel_dir"]
            preview_url = gen_data["preview_url"]

        # 4. Serve generated preview HTML from jailed /files/ route
        with opener.open(f"{base}{preview_url}", timeout=5.0) as resp:
            assert resp.status == 200
            assert "Muse Studio 离线交付预览看板" in resp.read().decode("utf-8")

        # 5. Runs listing + verify + zip APIs
        with opener.open(f"{base}/api/runs", timeout=5.0) as resp:
            runs = json.loads(resp.read().decode("utf-8"))
            assert any(r["rel_dir"] == rel_dir for r in runs)

        ver_req = urllib.request.Request(
            f"{base}/api/verify",
            data=json.dumps({"rel_dir": rel_dir}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(ver_req, timeout=5.0) as resp:
            vdata = json.loads(resp.read().decode("utf-8"))
            assert vdata["passed"] is True

        # 6. Path traversal strictly rejected (403)
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(f"{base}/files/..%2F..%2Fconfig%2Fmuse.toml", timeout=5.0)
        assert exc_info.value.code == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
