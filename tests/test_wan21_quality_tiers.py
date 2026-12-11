"""Unit tests for hardware-verified Wan 2.1 S0-S3 quality tier presets."""
from __future__ import annotations

import pytest

from muse.one_click_video import (
    WAN21_QUALITY_TIERS,
    build_wan21_workflow,
    build_wan21_workflow_for_tier,
    resolve_wan21_tier_spec,
    validate_wan21_workflow,
)


def test_wan21_quality_tiers_cover_s0_to_s3() -> None:
    assert set(WAN21_QUALITY_TIERS.keys()) == {"S0", "S1", "S2", "S3"}
    assert WAN21_QUALITY_TIERS["S0"]["num_frames"] == 5
    assert WAN21_QUALITY_TIERS["S1"]["num_frames"] == 17
    assert WAN21_QUALITY_TIERS["S2"]["num_frames"] == 33
    assert WAN21_QUALITY_TIERS["S3"]["width"] == 832
    assert WAN21_QUALITY_TIERS["S3"]["height"] == 480
    assert WAN21_QUALITY_TIERS["S3"]["num_frames"] == 17
    assert WAN21_QUALITY_TIERS["S3"]["fps"] == 16
    for spec in WAN21_QUALITY_TIERS.values():
        assert spec["cpu_vae_recommended"] is True
        assert spec["timeout_seconds"] >= 240.0


def test_resolve_wan21_tier_spec_orientation_and_validation() -> None:
    s3_landscape = resolve_wan21_tier_spec("s3")
    assert (s3_landscape["width"], s3_landscape["height"]) == (832, 480)
    assert s3_landscape["orientation"] == "landscape"

    s3_portrait = resolve_wan21_tier_spec("S3", portrait=True)
    assert (s3_portrait["width"], s3_portrait["height"]) == (480, 832)
    assert s3_portrait["orientation"] == "portrait"

    s2_portrait_inferred = resolve_wan21_tier_spec("S2", width=720, height=1280)
    assert (s2_portrait_inferred["width"], s2_portrait_inferred["height"]) == (320, 480)
    assert s2_portrait_inferred["orientation"] == "portrait"

    with pytest.raises(ValueError, match="Unknown Wan 2.1 tier"):
        resolve_wan21_tier_spec("S9")


@pytest.mark.parametrize("tier", ["S0", "S1", "S2", "S3"])
def test_build_wan21_workflow_for_tier_validates_cleanly(tier: str) -> None:
    workflow, allowlist, spec = build_wan21_workflow_for_tier(
        tier,
        prompt="Cinematic sunlit harbor waves",
        negative_prompt="blurry, watermark",
        diffusion_model="wan2.1_t2v_1.3B_fp16.safetensors",
        text_encoder="umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        vae="wan_2.1_vae.safetensors",
        seed=20261209,
    )
    check = validate_wan21_workflow(workflow, target_frames=spec["num_frames"], allowed_nodes=allowlist)
    assert check["valid"] is True
    assert check["vae_node"] == "VAEDecodeTiled"
    assert workflow["7"]["inputs"]["width"] == spec["width"]
    assert workflow["7"]["inputs"]["height"] == spec["height"]
    assert workflow["7"]["inputs"]["length"] == spec["num_frames"]
    assert workflow["8"]["inputs"]["seed"] == 20261209
    assert workflow["10"]["inputs"]["filename_prefix"] == f"muse_wan21_{tier.lower()}"


def test_build_wan21_workflow_backward_compatible_without_tier() -> None:
    wf1, allow1 = build_wan21_workflow(
        prompt="Single frame test",
        negative_prompt="",
        width=1280,
        height=720,
        num_frames=1,
        diffusion_model="wan.safetensors",
        text_encoder="clip.safetensors",
        vae="vae.safetensors",
    )
    assert wf1["7"]["inputs"]["width"] == 480
    assert wf1["7"]["inputs"]["height"] == 320
    assert wf1["9"]["class_type"] == "VAEDecode"
    assert validate_wan21_workflow(wf1, target_frames=1, allowed_nodes=allow1)["valid"] is True


def test_one_click_video_cli_forwards_wan21_tier_and_rejects_invalid(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from muse import one_click_video as ocv

    captured: dict[str, object] = {}

    def _fake_run(workspace: str, **kwargs: object) -> dict[str, object]:
        captured.clear()
        captured.update(kwargs)
        return {"ok": True, "plan_id": "vid-tier-test", "product": {}, "qa": {"passed": True}}

    monkeypatch.setattr(ocv, "run_one_click_video_via_commander", _fake_run)
    rc = ocv.main(["produce", "--topic", "demo", "--shot-source", "wan21", "--wan21-tier", "S3", "--json"])
    assert rc == 0
    assert captured["wan21_tier"] == "S3"
    capsys.readouterr()

    with pytest.raises(ValueError, match="Unknown Wan 2.1 tier"):
        ocv.build_one_click_video_handlers(tmp_path, wan21_tier="S9")


def test_select_one_click_video_encoder_respects_active_gpu_lease(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from muse import one_click_video as ocv
    from muse.gpu_resources import GpuResourceCoordinator

    monkeypatch.setitem(ocv._ENCODER_PROBE_CACHE, ("fake_ffmpeg", "fake_ffprobe"), True)
    idle = ocv.select_one_click_video_encoder("fake_ffmpeg", "fake_ffprobe", workspace=tmp_path)
    assert idle["encoder"] == "h264_amf"
    assert "-rc" in idle["vcodec_args"] and "cqp" in idle["vcodec_args"]
    assert "-qp_i" in idle["vcodec_args"] and "-qp_p" in idle["vcodec_args"]
    assert "probe_gpu_busy" not in capsys.readouterr().err

    coord = GpuResourceCoordinator(tmp_path / "data" / "gpu-resources.sqlite3")
    lease_id = coord.acquire("video_generation", "wan21-test", ttl_seconds=60)
    try:
        busy = ocv.select_one_click_video_encoder("fake_ffmpeg", "fake_ffprobe", workspace=tmp_path)
        assert busy["encoder"] == "libx264"
        assert "probe_gpu_busy" not in capsys.readouterr().err
    finally:
        coord.release(lease_id)
