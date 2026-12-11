"""Tests for V23 Muse Creator Studio: Studio-Wide Batch Audit Matrix & Tamper-Proof Delivery Signer."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_delivery_signer import issue_delivery_certificate, verify_delivery_certificate
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_audit_all import audit_all_deliveries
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


def _make_delivery(root: Path, name: str, *, include_media: bool = True, include_lufs: bool = True) -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    if include_media:
        (d / "landscape_720p").mkdir(exist_ok=True)
        (d / "covers").mkdir(exist_ok=True)
        ffmpeg = _resolve_ffmpeg()
        mp4 = d / "landscape_720p" / "cantonese_master.mp4"
        subprocess.run(
            [
                ffmpeg, "-y",
                "-f", "lavfi", "-i", "color=c=0x162238:s=320x180:r=24:d=1.5",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "96k", str(mp4),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        (d / "landscape_720p" / "subtitles.srt").write_text(
            "1\n00:00:00,100 --> 00:00:01,200\nV23 交付审计与防篡改证书测试\n",
            encoding="utf-8",
        )
        (d / "covers" / "cover_16x9.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"1" * 512)
    if include_lufs:
        (d / "audio_master").mkdir(exist_ok=True)
        (d / "audio_master" / "audio_master_report.json").write_text(
            json.dumps({"after_metrics": {"integrated_lufs": -14.0}}, ensure_ascii=False),
            encoding="utf-8",
        )
    pack_p = d / "creative_pack.json"
    pack_p.write_text(
        json.dumps(
            {
                "topic": f"测试项目 {name}",
                "title_card": f"标题 {name}",
                "narration_script": "本地创作者全链路交付核验与防篡改证书实测。",
                "platform_copy": {
                    "bilibili": {"title": f"实测 {name}"},
                    "douyin": {"title": f"实测 {name}"},
                    "xiaohongshu": {"title": f"实测 {name}"},
                    "youtube_shorts": {"title": f"Demo {name}"},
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


def test_batch_audit_all_readonly_ranking_and_verify(tmp_path: Path) -> None:
    _make_delivery(tmp_path, "proj_go", include_media=True, include_lufs=True)
    _make_delivery(tmp_path, "proj_hold", include_media=True, include_lufs=False)
    _make_delivery(tmp_path, "proj_nogo", include_media=False, include_lufs=False)

    out_dir = tmp_path / "audit_out"
    res = audit_all_deliveries(tmp_path, output_dir=out_dir)
    assert res["projects_audited"] == 3
    assert res["go_count"] == 1
    assert res["hold_count"] == 1
    assert res["nogo_count"] == 1
    # Priority ordering: NO-GO first, then HOLD, then GO
    assert [p["verdict"] for p in res["projects"]] == ["NO-GO", "HOLD", "GO"]
    # Read-only guarantee: scanned projects must NOT have release_gate/ created inside them
    assert not (tmp_path / "proj_go" / "release_gate").exists()
    assert (out_dir / "STUDIO_READINESS_MATRIX.html").is_file()
    assert verify_delivery_directory(out_dir)["passed"] is True
    assert muse_main(["audit-all", str(tmp_path), "--output-dir", str(out_dir)]) == 0


def test_delivery_signer_hmac_tamper_detection_and_verify(tmp_path: Path) -> None:
    delivery = _make_delivery(tmp_path, "signed_proj", include_media=True, include_lufs=True)
    cert = issue_delivery_certificate(
        delivery,
        issuer="Muse Tech Lab",
        client="Acme Brand",
        project_code="ACME-2026-01",
        secret_key="top-secret-hmac-key",
    )
    assert cert["signing_mode"] == "hmac-sha256"
    assert cert["hmac_signature"]
    assert cert["files_count"] >= 5
    assert "ACME-2026-01" in (delivery / "delivery_certificate" / "DELIVERY_CERTIFICATE.html").read_text(encoding="utf-8")
    assert verify_delivery_directory(delivery / "delivery_certificate")["passed"] is True

    # Valid verification with matching secret key
    ok = verify_delivery_certificate(delivery, secret_key="top-secret-hmac-key")
    assert ok["valid"] is True
    assert ok["hmac_verified"] is True
    assert ok["tampered_files"] == []
    assert muse_main(["sign", "verify", str(delivery), "--secret-key", "top-secret-hmac-key"]) == 0

    # Wrong HMAC key MUST fail
    bad_key = verify_delivery_certificate(delivery, secret_key="wrong-key")
    assert bad_key["valid"] is False
    assert bad_key["hmac_verified"] is False
    assert muse_main(["sign", "verify", str(delivery), "--secret-key", "wrong-key"]) == 2

    # Single-byte tamper in deliverable MUST fail
    srt = delivery / "landscape_720p" / "subtitles.srt"
    srt.write_text(srt.read_text(encoding="utf-8") + " ", encoding="utf-8")
    tampered = verify_delivery_certificate(delivery, secret_key="top-secret-hmac-key")
    assert tampered["valid"] is False
    assert "landscape_720p/subtitles.srt" in tampered["tampered_files"]


def test_v23_workbench_audit_all_sign_api_and_digest(tmp_path: Path) -> None:
    artifacts_root = tmp_path / "artifacts"
    delivery = _make_delivery(artifacts_root, "wb_v23_run", include_media=True, include_lufs=True)

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(f"{base}/api/audit-all", timeout=10) as r:
            aud_get = json.loads(r.read().decode("utf-8"))
        assert aud_get["projects_audited"] == 1
        assert aud_get["go_count"] == 1

        req_aud = urllib.request.Request(
            f"{base}/api/audit-all",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_aud, timeout=10) as r:
            aud_post = json.loads(r.read().decode("utf-8"))
        assert aud_post["matrix_url"].endswith("STUDIO_READINESS_MATRIX.html")
        with urllib.request.urlopen(f"{base}{aud_post['matrix_url']}", timeout=10) as r:
            assert "Muse 全库发布就绪矩阵总览" in r.read().decode("utf-8")

        req_issue = urllib.request.Request(
            f"{base}/api/sign-issue",
            data=json.dumps({"rel_dir": delivery.name, "client": "Studio QA"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_issue, timeout=10) as r:
            issued = json.loads(r.read().decode("utf-8"))
        assert issued["certificate_url"].endswith("DELIVERY_CERTIFICATE.html")

        req_ver = urllib.request.Request(
            f"{base}/api/sign-verify",
            data=json.dumps({"rel_dir": delivery.name}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ver, timeout=10) as r:
            ver = json.loads(r.read().decode("utf-8"))
        assert ver["valid"] is True

        for ep in ("/api/sign-issue", "/api/sign-verify"):
            bad = urllib.request.Request(
                f"{base}{ep}",
                data=json.dumps({"rel_dir": "../escape"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urllib.request.urlopen(bad, timeout=5)
                assert False, f"Expected 403 on {ep}"
            except urllib.error.HTTPError as exc:
                assert exc.code == 403

        digest = build_studio_ops_digest(artifacts_root)
        assert digest["kpis"]["readiness_audits"] >= 1
        assert digest["kpis"]["signed_certificates"] >= 1
    finally:
        server.shutdown()
        server.server_close()
