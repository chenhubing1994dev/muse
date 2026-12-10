"""Pure scene-template, QA failure classification, and verified product bundling helpers.

Extracted from one_click_video.py to keep the orchestration module compact and modular.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from muse.video_review_crypto import verify_human_review_binding


def build_default_scenes(
    topic: str,
    *,
    platform: str = "douyin",
    language: str = "zh-HK",
    template_id: str | None = None,
) -> list[dict[str, Any]]:
    """Build a deterministic 3-scene Cantonese or Mandarin short-video script (optionally from a production template)."""
    if template_id:
        from muse.video_production_templates import build_template_scenes
        return build_template_scenes(template_id, topic, language=language)
    clean_topic = topic.strip()[:120]
    if language == "zh-HK":
        return [
            {
                "id": "scene_hook",
                "title": "開篇提問",
                "narration": f"今日同大家拆解一個關鍵主題：{clean_topic}。點解愈來愈多創作者開始重視本地自主流程？",
                "visual_prompt": f"Obsidian and warm gold editorial title card introducing {clean_topic}",
                "accent_hex": "#D4A359",
            },
            {
                "id": "scene_core",
                "title": "核心方法",
                "narration": "第一步先由統一指揮官規劃分鏡同腳本，第二步用本地粵語引擎配音，再由自動質檢逐幀驗證。",
                "visual_prompt": "Clean architectural flow diagram showing Commander, local TTS, FFmpeg and QA gate",
                "accent_hex": "#3FA88C",
            },
            {
                "id": "scene_close",
                "title": "驗證交付",
                "narration": "每一條成片都有完整解碼、響度核對同校驗碼，確認合格先至交付，將經驗沉澱返知識庫。",
                "visual_prompt": "Verified delivery badge with checksum, audio loudness meter and knowledge feedback loop",
                "accent_hex": "#5E8BFF",
            },
        ]
    return [
        {
            "id": "scene_hook",
            "title": "开篇提问",
            "narration": f"今天带你拆解一个关键主题：{clean_topic}。为什么越来越多创作者开始重视本地自主工作流？",
            "visual_prompt": f"Obsidian and warm gold editorial title card introducing {clean_topic}",
            "accent_hex": "#D4A359",
        },
        {
            "id": "scene_core",
            "title": "核心方法",
            "narration": "第一步由统一指挥官规划分镜与脚本，第二步本地语音合成配音，再通过自动质检逐帧验证。",
            "visual_prompt": "Clean architectural flow diagram showing Commander, local TTS, FFmpeg and QA gate",
            "accent_hex": "#3FA88C",
        },
        {
            "id": "scene_close",
            "title": "验证交付",
            "narration": "每条成片都经过完整解码、响度核对与哈希校验，合格后才交付，并将经验回流知识库。",
            "visual_prompt": "Verified delivery badge with checksum, audio loudness meter and knowledge feedback loop",
            "accent_hex": "#5E8BFF",
        },
    ]


def classify_qa_failure(qa_report: dict[str, Any]) -> dict[str, Any]:
    """Classify a failed video QA report into a targeted rework stage (Roadmap Scenario B).

    Prefers deterministic Rust `skill.video.qa_classify` when `muse_skill_cli` is built,
    and falls back to pure-Python classification when unavailable.
    """
    audio_q = qa_report.get("audio_quality") if isinstance(qa_report.get("audio_quality"), dict) else {}
    checks = qa_report.get("checks") if isinstance(qa_report.get("checks"), dict) else {}
    passed = bool(qa_report.get("passed") is True or qa_report.get("status") == "passed")
    decode_ok: bool | None = None
    if isinstance(qa_report.get("decode_ok"), bool):
        decode_ok = qa_report["decode_ok"]
    elif isinstance(checks.get("full_decode_passed"), bool):
        decode_ok = checks["full_decode_passed"]

    def _opt_float(val: Any) -> float | None:
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
            return float(val)
        return None

    rust_payload = {
        "passed": passed,
        "decode_ok": decode_ok,
        "integrated_lufs": _opt_float(qa_report.get("integrated_lufs", audio_q.get("integrated_lufs"))),
        "true_peak_dbfs": _opt_float(qa_report.get("true_peak_dbfs", audio_q.get("true_peak_dbfs"))),
        "black_frame_ratio": _opt_float(qa_report.get("black_frame_ratio")),
        "subtitle_cue_count": (
            int(qa_report["subtitle_cue_count"])
            if isinstance(qa_report.get("subtitle_cue_count"), int) and not isinstance(qa_report.get("subtitle_cue_count"), bool)
            else None
        ),
        "errors": [str(x) for x in (qa_report.get("errors") or [])] if isinstance(qa_report.get("errors"), list) else [],
        "warnings": [str(x) for x in (qa_report.get("warnings") or [])] if isinstance(qa_report.get("warnings"), list) else [],
        "issues": [str(x) for x in (qa_report.get("issues") or [])] if isinstance(qa_report.get("issues"), list) else [],
        "reason": str(qa_report["reason"]) if qa_report.get("reason") else None,
        "affected_scene_ids": [
            str(s)
            for s in (qa_report.get("affected_scene_ids") or [])
            if isinstance(s, str) and s.strip()
        ],
    }
    try:
        from muse.rust_skill_bridge import rust_classify_video_qa

        rust_res = rust_classify_video_qa(rust_payload)
        if rust_res.get("ok") is True and isinstance(rust_res.get("output"), dict):
            out = rust_res["output"]
            return {
                "failure_stage": str(out.get("failure_stage", "container_decode")),
                "rework_required": bool(out.get("rework_required", False)),
                "recommended_handler": out.get("recommended_handler"),
                "quality_score": float(out.get("quality_score", 0.0)),
                "affected_scene_ids": list(out.get("affected_scene_ids") or []),
                "reasons": list(out.get("reasons") or []),
                "backend": "rust_muse_skill_core",
                "skill_id": "skill.video.qa_classify",
                "skill_version": str(rust_res.get("version", "0.1.0")),
            }
    except Exception as exc:
        from muse.error_journal import record_suppressed_error
        record_suppressed_error("one_click_video.rust_classify_qa_fallback", exc)

    messages: list[str] = [
        *rust_payload["errors"],
        *rust_payload["warnings"],
        *rust_payload["issues"],
    ]
    if rust_payload["reason"]:
        messages.append(rust_payload["reason"])
    metric_fault: str | None = None
    if rust_payload["decode_ok"] is False:
        metric_fault = "container_decode"
        messages.append("full_decode_failed")
    elif rust_payload["subtitle_cue_count"] == 0:
        metric_fault = "subtitle_timing"
        messages.append("subtitle_cue_count_zero")
    elif (
        rust_payload["integrated_lufs"] is not None
        and (rust_payload["integrated_lufs"] < -24.0 or rust_payload["integrated_lufs"] > -14.0)
    ) or (
        rust_payload["true_peak_dbfs"] is not None and rust_payload["true_peak_dbfs"] > -1.0
    ):
        metric_fault = "audio_loudness"
        messages.append("loudness_out_of_bounds")
    elif rust_payload["black_frame_ratio"] is not None and rust_payload["black_frame_ratio"] > 0.15:
        metric_fault = "visual_shot"
        messages.append("black_frame_ratio_exceeded")

    if passed and not messages and metric_fault is None:
        return {
            "failure_stage": "none",
            "rework_required": False,
            "recommended_handler": None,
            "quality_score": 1.0,
            "affected_scene_ids": [],
            "reasons": [],
            "backend": "python_fallback",
            "skill_id": "skill.video.qa_classify",
        }
    joined = " ".join(messages).casefold()
    affected = rust_payload["affected_scene_ids"]
    if any(k in joined for k in ("subtitle", "srt", "caption", "字幕")):
        stage = "subtitle_timing"
    elif any(k in joined for k in ("loudness", "lufs", "true_peak", "audio", "silence", "clipping", "响度", "音频", "削波")):
        stage = "audio_loudness"
    elif any(k in joined for k in ("black", "freeze", "blur", "shot", "frame", "scene", "画面", "黑帧", "冻结")):
        stage = "visual_shot"
    elif metric_fault is not None:
        stage = metric_fault
    else:
        stage = "container_decode"
    rec_handler = (
        "video_p0.synthesize_narration"
        if stage == "subtitle_timing"
        else "video_p0.compose_video"
    )
    return {
        "failure_stage": stage,
        "rework_required": True,
        "recommended_handler": rec_handler,
        "quality_score": 0.7,
        "affected_scene_ids": affected,
        "reasons": messages[:10],
        "backend": "python_fallback",
        "skill_id": "skill.video.qa_classify",
    }


def bundle_verified_product_for_workflow_c(
    workspace: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    passphrase: str,
    products_root: str | Path | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Fail-closed bridge from an R4 HMAC-verified video product into a Workflow C local publish bundle."""
    ws = Path(workspace).resolve()
    prod_root = Path(products_root).resolve() if products_root is not None else (ws / "data" / "products")
    binding = verify_human_review_binding(
        prod_root,
        initiative_id,
        version_id,
        passphrase=passphrase,
        passphrase_store_path=passphrase_store_path,
        expected_passphrase_fingerprint=expected_passphrase_fingerprint,
        require_hmac=True,
    )
    if not binding.get("valid") or not binding.get("hmac_verified") or binding.get("is_test_fixture"):
        raise PermissionError(
            f"cannot bundle product for Workflow C: human review binding rejected "
            f"(reason={binding.get('reason')}, fixture={binding.get('is_test_fixture')})"
        )

    from muse.publish_gate import build_publish_bundle

    product_dir = prod_root / initiative_id / version_id
    artifacts = [
        product_dir / "video.mp4",
        product_dir / "subtitles.srt",
        product_dir / "manifest.json",
    ]
    bundle_dir = ws / "data" / "workflow_c" / f"video-{initiative_id[:8]}-{version_id[:8]}" / "bundle"
    manifest = build_publish_bundle(
        bundle_dir,
        artifacts,
        title=(title or f"Video Product {initiative_id[:8]}/{version_id[:8]}")[:120],
        channel="manual_upload",
    )
    return {
        "ok": bool(manifest.get("all_artifacts_valid")) and manifest.get("publish_allowed") is False,
        "bundle_dir": str(bundle_dir),
        "manifest_path": manifest.get("manifest_path"),
        "publish_allowed": manifest.get("publish_allowed"),
        "human_review_binding": binding,
    }
