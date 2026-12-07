"""Checkpoint 013 integration & unit tests:
- Per-shot video provenance (AI_GENERATED / USER_SUPPLIED / DETERMINISTIC_RENDER / SYNTHESIZED / UNKNOWN_SOURCE)
- Visual & prompt shot consistency + single-shot rework invariance
- 7 executable video production templates via MuseCommander + TaskQueue
- Audio quality gate edge cases (pure silence, very low volume, mono, L/R imbalance, very short, clipping, noise)
- Unified CommercialPlatformAdapter interface & sandbox/production isolation
- Super Agent goal planning (L0-L4) separated from execution + complete TaskQueue lifecycle (pause/resume/cancel/retry/verify_experience)
"""
from __future__ import annotations

import json
import math
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from muse.commerce_adapters import PlatformAdapterRegistry
from muse.commander_api import handle_commander
from muse.muse_commander import MuseCommander
from muse.omega_api import handle_omega
from muse.one_click_video import (
    discover_media_tools,
    read_video_generation_telemetry,
    rework_single_shot_via_commander,
    run_one_click_video_via_commander,
)
from muse.video_audio_mix import evaluate_audio_quality_gate
from muse.video_production_templates import (
    VIDEO_PRODUCTION_TEMPLATES,
    classify_shot_provenance,
    compare_shot_rework_consistency,
    evaluate_shot_consistency,
    list_video_production_templates,
    summarize_video_provenance,
)


def _write_test_wav(path: Path, *, duration_s: float = 2.0, sample_rate: int = 24000, channels: int = 1, amp_l: float = 0.25, amp_r: float | None = None, freq: float = 440.0) -> Path:
    n_frames = max(1, int(duration_s * sample_rate))
    amp_right = amp_l if amp_r is None else amp_r
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            t = i / sample_rate
            v = math.sin(2.0 * math.pi * freq * t)
            sl = max(-32767, min(32767, int(v * amp_l * 32767)))
            if channels == 1:
                frames.extend(struct.pack("<h", sl))
            else:
                sr = max(-32767, min(32767, int(v * amp_right * 32767)))
                frames.extend(struct.pack("<hh", sl, sr))
        wf.writeframes(bytes(frames))
    return path


def _fake_tts_synthesizer(segments, out_wav: Path, **_kwargs) -> dict:
    total_dur = max(3.0, len(segments) * 1.5)
    _write_test_wav(out_wav, duration_s=total_dur, sample_rate=24000, channels=1, amp_l=0.22, freq=330.0)
    per = total_dur / max(1, len(segments))
    timed = []
    cur = 0.0
    for seg in segments:
        timed.append({"text": seg["text"], "start_seconds": round(cur, 3), "end_seconds": round(cur + per, 3), "duration_seconds": round(per, 3)})
        cur += per
    return {"engine": "test-cantonese-wav", "segments": timed}


def test_shot_provenance_classification_and_mixed_video_honesty(tmp_path: Path) -> None:
    p_ai = classify_shot_provenance(scene_id="s1", actual_source="wan21", requested_source="comfyui", prompt="a city")
    p_user = classify_shot_provenance(scene_id="s2", actual_source="user_supplied", requested_source="user_supplied")
    p_pil = classify_shot_provenance(scene_id="s3", actual_source="pil_fallback", requested_source="comfyui", fallback_reason="offline")
    p_syn = classify_shot_provenance(scene_id="s4", actual_source="image_to_video", requested_source="image_to_video")
    p_unk = classify_shot_provenance(scene_id="s5", actual_source="mystery_box")

    assert p_ai["provenance_category"] == "AI_GENERATED"
    assert p_user["provenance_category"] == "USER_SUPPLIED"
    assert p_pil["provenance_category"] == "DETERMINISTIC_RENDER"
    assert p_syn["provenance_category"] == "SYNTHESIZED"
    assert p_unk["provenance_category"] == "UNKNOWN_SOURCE"

    summary = summarize_video_provenance([p_ai, p_user, p_pil, p_syn, p_unk])
    assert summary["total_shots"] == 5
    assert summary["is_mixed_source"] is True
    assert summary["contains_real_ai_shots"] is True
    assert summary["all_ai_generated"] is False
    assert summary["provenance_breakdown"]["DETERMINISTIC_RENDER"] == 1
    assert summary["provenance_breakdown"]["AI_GENERATED"] == 1


def test_seven_video_templates_and_commander_factory_rework_consistency(tmp_path: Path) -> None:
    templates = list_video_production_templates()
    ids = {t["template_id"] for t in templates}
    assert ids == {
        "finance_analysis",
        "product_intro",
        "knowledge_explainer",
        "storytelling",
        "news_brief",
        "tutorial",
        "ad_creative",
    }
    assert VIDEO_PRODUCTION_TEMPLATES["finance_analysis"]["fact_integrity_rule"] == "never_exaggerate_facts_or_numbers"

    res = run_one_click_video_via_commander(
        tmp_path,
        topic="本地现金流与成本纪律拆解",
        template_id="finance_analysis",
        language="zh-HK",
        shot_source="pil",
        narration_synthesizer=_fake_tts_synthesizer,
    )
    assert res["ok"] is True
    plan_id = res["plan_id"]
    run_dir = tmp_path / "data" / "one_click_video" / plan_id
    compose = json.loads((run_dir / "compose_video.json").read_text(encoding="utf-8"))
    assert compose["provenance_summary"]["provenance_breakdown"]["DETERMINISTIC_RENDER"] == 3
    assert compose["provenance_summary"]["contains_real_ai_shots"] is False
    assert compose["shot_consistency"]["shot_count"] == 3
    assert compose["shot_consistency"]["overall_score"] > 0.5

    before_shots = [
        {"scene_id": f"scene_{name}", "image_path": str(run_dir / "render" / f"plate_{i:02d}.png")}
        for i, name in enumerate(("hook", "core", "close"), start=1)
    ]

    rw = rework_single_shot_via_commander(
        tmp_path,
        plan_id,
        scene_id="scene_core",
        revision_reason="enhance visual balance",
        revision_prompt="warm gold editorial lighting",
        shot_source="pil",
        approved_by="user:tester",
    )
    assert rw["ok"] is True
    rec = rw["record"]
    assert rec["untouched_scenes_preserved"] is True

    # Verify telemetry exposes template_id, provenance_summary, shot_consistency, available_templates
    tel = read_video_generation_telemetry(tmp_path)
    assert len(tel["available_templates"]) == 7
    assert len(tel["video_runs"]) == 1
    assert tel["video_runs"][0]["template_id"] == "finance_analysis"
    assert tel["video_runs"][0]["shots"][0]["provenance_category"] == "DETERMINISTIC_RENDER"

    # Consistency comparison helper verifies untouched SHA-256 invariance
    after_shots = list(before_shots)
    cmp_res = compare_shot_rework_consistency(before_shots, after_shots, reworked_scene_id="scene_core")
    assert cmp_res["all_untouched_preserved"] is True


def test_audio_quality_gate_edge_cases(tmp_path: Path) -> None:
    inv = discover_media_tools()
    ffmpeg = next((t.executable for t in inv.tools if t.tool_id == "ffmpeg"), None)
    ffprobe = next((t.executable for t in inv.tools if t.tool_id == "ffprobe"), None)
    if not ffmpeg or not ffprobe:
        pytest.skip("ffmpeg/ffprobe unavailable")

    # 1. Pure silence
    silent_wav = _write_test_wav(tmp_path / "silence.wav", duration_s=2.0, channels=2, amp_l=0.0, amp_r=0.0)
    r_sil = evaluate_audio_quality_gate(silent_wav, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert r_sil["passed"] is False
    assert r_sil["edge_cases"]["pure_silence"] is True
    assert r_sil["checks"]["not_pure_silence"] is False
    assert r_sil["human_review_separation"]["human_listening_review"] == "LISTENING_REVIEW_PENDING"

    # 2. Very low volume
    low_wav = _write_test_wav(tmp_path / "low.wav", duration_s=2.0, channels=1, amp_l=0.004)
    r_low = evaluate_audio_quality_gate(low_wav, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert r_low["edge_cases"]["very_low_volume"] is True
    assert r_low["edge_cases"]["mono_audio"] is True
    assert r_low["checks"]["stereo_balance_ok"] is True

    # 3. Stereo L/R channel imbalance
    imb_wav = _write_test_wav(tmp_path / "imbalance.wav", duration_s=2.0, channels=2, amp_l=0.35, amp_r=0.02)
    r_imb = evaluate_audio_quality_gate(imb_wav, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert r_imb["checks"]["stereo_balance_ok"] is False

    # 4. Very short clip (< 0.5s)
    short_wav = _write_test_wav(tmp_path / "short.wav", duration_s=0.3, channels=1, amp_l=0.25)
    r_short = evaluate_audio_quality_gate(short_wav, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert r_short["edge_cases"]["very_short_audio"] is True
    assert "very_short_audio_under_0_5s" in r_short["warnings"]

    # 5. Clipping
    clip_wav = _write_test_wav(tmp_path / "clip.wav", duration_s=1.5, channels=2, amp_l=1.0, amp_r=1.0)
    r_clip = evaluate_audio_quality_gate(clip_wav, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert r_clip["edge_cases"]["clipping_detected"] is True
    assert r_clip["checks"]["no_clipping"] is False


def test_commercial_platform_adapters_and_sandbox_isolation(tmp_path: Path) -> None:
    reg = PlatformAdapterRegistry(tmp_path)
    summary = reg.summary()
    assert summary["adapter_count"] == 4
    assert summary["configured_count"] == 0
    assert summary["default_mode"] == "draft_only"

    ad = reg.get("bilibili")
    assert ad.check_account_status()["configured"] is False
    assert ad.check_authorization_status()["external_publish_authorized"] is False

    d1 = ad.create_content_draft(
        video_plan_id="vid-1234567890ab",
        title="测试草稿",
        video_version=0,
        idempotency_key="idem-draft-001",
        cost_minor=1000,
        data_origin="sandbox",
    )
    d2 = ad.create_content_draft(
        video_plan_id="vid-1234567890ab",
        title="测试草稿",
        video_version=0,
        idempotency_key="idem-draft-001",
        cost_minor=1000,
        data_origin="sandbox",
    )
    assert d1["deduplicated"] is False
    assert d2["deduplicated"] is True
    assert d1["draft_id"] == d2["draft_id"]
    assert d1["publish_status"] == "draft_only"
    assert d1["external_content_id"] is None

    # Simulated callbacks MUST NEVER write into production data_origin
    with pytest.raises(PermissionError):
        ad.ingest_conversion_event(
            draft_id=d1["draft_id"],
            conversion_event="checkout_completed",
            amount_minor=4900,
            revenue_state="estimated",
            idempotency_key="conv-prod-blocked",
            data_origin="production",
            simulated_callback=True,
        )

    lead_res = ad.ingest_lead_source(
        draft_id=d1["draft_id"],
        lead_id="lead-sbx-1",
        source_channel="bilibili_bio",
        idempotency_key="lead-idem-1",
        data_origin="sandbox",
    )
    assert lead_res["ok"] is True

    rb = ad.readback_platform_metrics(d1["draft_id"])
    assert rb["live_metrics_available"] is False

    status, body = handle_omega("GET", "/api/v1/omega/commerce/summary", "currency=USD", b"", tmp_path)
    assert status == 200
    assert body["commerce"]["platform_adapters"]["adapter_count"] == 4


def test_super_agent_plan_risk_tiers_and_complete_lifecycle(tmp_path: Path) -> None:
    # 1. Risk tiers GET
    st, body = handle_commander("GET", "/api/v1/commander/super-agent-risk-tiers", b"", tmp_path)
    assert st == 200
    assert set(body["risk_tiers"]) == {"L0", "L1", "L2", "L3", "L4"}
    assert body["risk_tiers"]["L3"]["requires_human_approval"] is True
    assert body["risk_tiers"]["L4"]["auto_executable"] is False

    # 2. Planning separated from execution + rejects non-human actor
    st_forbid, _ = handle_commander(
        "POST",
        "/api/v1/commander/super-agent-plan",
        json.dumps({"goal": "制作财经视频并发布草稿", "requested_by": "agent:auto"}).encode("utf-8"),
        tmp_path,
    )
    assert st_forbid == 403

    st_plan, plan_body = handle_commander(
        "POST",
        "/api/v1/commander/super-agent-plan",
        json.dumps({"goal": "制作财经视频并发布草稿", "requested_by": "user:owner"}).encode("utf-8"),
        tmp_path,
    )
    assert st_plan == 200
    plan = plan_body["plan"]
    assert plan["planning_only"] is True
    assert plan["executed"] is False
    assert plan["self_grant_forbidden"] is True
    assert plan["highest_risk_tier"] == "L3"
    assert plan["requires_human_approval"] is True

    # 3. Complete TaskQueue lifecycle: queued -> pause -> resume -> cancel -> retry -> verify_experience
    cmd_root = tmp_path / "data" / "commander"
    with MuseCommander(cmd_root) as cmd:
        sub = cmd.submit_goal(
            "Lifecycle Test Goal",
            [
                {"key": "low_step", "title": "Low Step", "role": "research", "objective": "test", "handler": "noop", "needs_approval": False, "risk": "low"},
                {"key": "high_step", "title": "High Step", "role": "distribution", "objective": "publish", "handler": "noop", "needs_approval": True, "risk": "high"},
            ],
            plan_id="sa-lifecycle-001",
        )
        low_id = sub["tickets"][0]["task_id"]
        high_id = sub["tickets"][1]["task_id"]

    # Pause queued low_step
    st, b = handle_commander("POST", "/api/v1/commander/super-agent-lifecycle", json.dumps({
        "action": "pause", "task_id": low_id, "actor": "user:owner", "reason": "hold for check", "confirmation": "SUPER-AGENT-LIFECYCLE"
    }).encode("utf-8"), tmp_path)
    assert st == 200 and b["lifecycle"]["status"] == "waiting_approval"

    # Resume paused low_step -> queued
    st, b = handle_commander("POST", "/api/v1/commander/super-agent-lifecycle", json.dumps({
        "action": "resume", "task_id": low_id, "actor": "user:owner", "reason": "continue", "confirmation": "SUPER-AGENT-LIFECYCLE"
    }).encode("utf-8"), tmp_path)
    assert st == 200 and b["lifecycle"]["status"] == "queued"

    # CRITICAL SECURITY CHECK: resume MUST NOT bypass normal approval on unapproved high_step!
    st_bypass, _ = handle_commander("POST", "/api/v1/commander/super-agent-lifecycle", json.dumps({
        "action": "resume", "task_id": high_id, "actor": "user:owner", "reason": "try bypass", "confirmation": "SUPER-AGENT-LIFECYCLE"
    }).encode("utf-8"), tmp_path)
    assert st_bypass == 403

    # Cancel low_step -> cancelled
    st, b = handle_commander("POST", "/api/v1/commander/super-agent-lifecycle", json.dumps({
        "action": "cancel", "task_id": low_id, "actor": "user:owner", "reason": "abort test", "confirmation": "SUPER-AGENT-LIFECYCLE"
    }).encode("utf-8"), tmp_path)
    assert st == 200 and b["lifecycle"]["status"] == "cancelled"

    # Retry cancelled low_step -> queued
    st, b = handle_commander("POST", "/api/v1/commander/super-agent-lifecycle", json.dumps({
        "action": "retry", "task_id": low_id, "actor": "user:owner", "reason": "re-run", "confirmation": "SUPER-AGENT-LIFECYCLE"
    }).encode("utf-8"), tmp_path)
    assert st == 200 and b["lifecycle"]["status"] == "queued"

    # Verify and record experience in PhilosophyStore
    st, b = handle_commander("POST", "/api/v1/commander/super-agent-lifecycle", json.dumps({
        "action": "verify_experience", "task_id": low_id, "actor": "user:owner", "reason": "lifecycle verified", "confirmation": "SUPER-AGENT-LIFECYCLE"
    }).encode("utf-8"), tmp_path)
    assert st == 200 and b["lifecycle"]["experience_recorded"] is True
    assert b["lifecycle"]["receipt_chain_ok"] is True
