"""Tests for autonomous Cantonese script, title-card, and multi-platform copy director."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from muse import cantonese_copy_director as ccd
from muse import cantonese_wan21_composer as composer


def test_offline_creative_pack_is_topic_grounded_without_hardcoded_ai_boilerplate() -> None:
    pack = ccd.compose_autonomous_creative_pack(
        "香港週末行山防曬與補給攻略",
        audience="都市行山新手",
        style="tutorial",
        key_points=["出發前查天文台紫外線指數", "帶夠電解質水同能量膠", "揀有樹蔭嘅入門路線"],
        llm_endpoint="http://127.0.0.1:19999/v1",
    )
    assert pack["generation"]["source"] == "offline_topic_engine"
    assert "雲端 AI 訂閱" not in pack["narration_script"]
    assert "FFprobe" not in pack["narration_script"]
    assert "天文台紫外線指數" in pack["narration_script"]
    assert "電解質水" in pack["narration_script"]
    assert len(pack["title_card"]) <= 14
    assert ccd._compact_title_card("創作者點樣用本地工作流雙倍提速") == "本地工作流雙倍提速"
    assert set(pack["platforms"].keys()) == {"douyin", "xiaohongshu", "bilibili", "youtube_shorts"}
    for title in pack["platforms"]["xiaohongshu"]["title_candidates"]:
        assert len(title) <= 20
    assert "#Shorts" in pack["platforms"]["youtube_shorts"]["hashtags"]


def test_local_llm_creative_pack_validation_and_platform_caps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ccd, "probe_local_chat_model", lambda endpoint, probe_timeout=0.5: ("qwen3-14b-instruct", "loaded_v0"))
    monkeypatch.setattr(
        ccd,
        "_request_llm_creative_pack",
        lambda **kwargs: {
            "narration_script": "大家好！今日實測用本地電腦三步剪完一條片，嘅確慳返好多時間，仲唔使擔心私隱外洩，即刻睇下點做。",
            "title_card": "本地剪片三步法",
            "outro_card": "MUSE · 收藏即用",
            "hook_variants": {
                "pain_point": "仲喺度逐條手動上字幕？",
                "contrarian": "其實唔使買雲端會員都做到專業成片。",
                "result_first": "三步由主題直接出雙畫幅影片。",
            },
            "platforms": {
                "xiaohongshu": {
                    "title_candidates": ["呢個標題故意寫到超過二十個字用來測試自動截斷功能是否生效"],
                    "description": "本地剪片實測心得",
                    "tags": ["本地剪片", "效率"],
                    "pinned_comment": "想要工具清單留言！",
                }
            },
        },
    )
    pack = ccd.compose_autonomous_creative_pack("本地剪片三步法")
    assert pack["generation"]["source"] == "local_llm"
    assert pack["generation"]["model_id"] == "qwen3-14b-instruct"
    assert pack["title_card"] == "本地剪片三步法"
    assert len(pack["platforms"]["xiaohongshu"]["title_candidates"][0]) <= 20
    # Unsupplied platforms still gracefully fall back to valid copy
    assert "bilibili" in pack["platforms"]
    assert "douyin" in pack["platforms"]


def test_non_loopback_endpoint_is_rejected_and_falls_back_safely() -> None:
    model_id, reason = ccd.probe_local_chat_model("https://api.openai.com/v1")
    assert model_id is None
    assert "loopback" in reason


def test_cli_topic_copy_only_and_dual_aspect_wiring(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. --topic --copy-only (no shots needed)
    copy_dir = tmp_path / "copy_only"
    rc = composer.main([
        "--topic", "獨立創作者省時工作流",
        "--key-point", "自動寫粵語口播稿",
        "--key-point", "一鍵出橫豎雙畫幅",
        "--output-dir", str(copy_dir),
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--copy-only",
    ])
    assert rc == 0
    assert (copy_dir / "creative_pack.json").is_file()
    assert (copy_dir / "COPY_KIT.md").is_file()
    payload = json.loads(capsys.readouterr().out)
    assert payload["creative_pack"]["topic"] == "獨立創作者省時工作流"

    # 2. --topic --dual-aspect forwards auto-generated script + title/outro cards to bundle builder
    shot = tmp_path / "shot.mp4"
    shot.write_bytes(b"mp4")
    captured: dict[str, object] = {}

    def _fake_bundle(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"mode": "dual_aspect_studio_bundle", "all_qa_passed": True}

    monkeypatch.setattr(composer, "compose_cantonese_dual_aspect_bundle", _fake_bundle)
    rc2 = composer.main([
        "--topic", "本地 AI 剪片實測",
        "--shot", str(shot),
        "--output-dir", str(tmp_path / "topic_video"),
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--dual-aspect",
    ])
    assert rc2 == 0
    assert "本地 AI 剪片實測" in str(captured["narration_text"])
    assert captured["title_card"]
    assert captured["outro_card"]
    assert (tmp_path / "topic_video" / "COPY_KIT.md").is_file()
    capsys.readouterr()


def test_qwen4_rocm_8080_auto_discovery_priority_and_thinking_strip(monkeypatch: pytest.MonkeyPatch) -> None:
    probed_order: list[str] = []

    def _fake_probe(ep: str, probe_timeout: float = 0.45) -> tuple[str | None, str]:
        probed_order.append(ep)
        if ":8080" in ep:
            return "Qwen4-35B-A3B", "listed_v1"
        return None, "local_llm_offline"

    monkeypatch.delenv("MUSE_LLM_URL", raising=False)
    monkeypatch.delenv("MUSE_LLAMA_CPP_URL", raising=False)
    monkeypatch.delenv("MUSE_LMSTUDIO_URL", raising=False)
    monkeypatch.setattr(ccd, "probe_local_chat_model", _fake_probe)

    ep, mid, reason, log = ccd.discover_local_chat_model("auto")
    assert ep == "http://127.0.0.1:8080/v1"
    assert mid == "Qwen4-35B-A3B"
    assert reason == "listed_v1"
    assert probed_order == ["http://127.0.0.1:8080/v1"]
    assert log[0]["model_id"] == "Qwen4-35B-A3B"

    # Strip <think>...</think> even when reasoning contains braces before the real JSON
    raw_with_think = '<think>思考过程：{draft: 123}\n先检查小红书字数</think>\n```json\n{"narration_script":"大家好！今日用本地電腦實測剪片，嘅確慳返好多時間。"}\n```'
    parsed = ccd._extract_json_object(raw_with_think)
    assert "實測剪片" in parsed["narration_script"]


def test_quality_audit_and_critic_rewrite_removes_risk_words(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ccd,
        "discover_local_chat_model",
        lambda ep, probe_timeout=0.45: (
            "http://127.0.0.1:8080/v1",
            "Qwen4-35B-A3B",
            "listed_v1",
            [{"endpoint": "http://127.0.0.1:8080/v1", "status": "listed_v1", "model_id": "Qwen4-35B-A3B"}],
        ),
    )
    calls: list[dict[str, object]] = []

    def _fake_req(**kwargs: object) -> dict[str, object]:
        calls.append(kwargs)
        if not kwargs.get("critic_feedback"):
            return {
                "narration_script": "大家好！呢套方法係全網第一，必爆兼最牛，用本地工作流即刻慳返一大半時間。",
                "title_card": "全網第一工作流",
                "outro_card": "MUSE · 收藏即用",
                "platforms": {"xiaohongshu": {"title_candidates": ["全網第一必爆本地工作流"]}},
            }
        return {
            "narration_script": "大家好！今日同大家實測呢套本地剪片工作流，嘅確可以省返一大半時間，仲唔使擔心私隱外洩，第一步自動寫好粵語口播稿，第二步一鍵出橫豎雙畫幅成片，最後自動做響度同畫質覆核，收藏低即刻試下啦。",
            "title_card": "本地剪片雙倍提速",
            "outro_card": "MUSE STUDIO · 收藏即用",
            "platforms": {
                "xiaohongshu": {
                    "title_candidates": ["本地剪片三步提速實測", "3步搞掂橫豎雙畫幅", "創作者本地工作流清單"],
                    "description": "實測分享",
                    "tags": ["本地剪片", "效率工具"],
                    "pinned_comment": "留言交流",
                }
            },
        }

    monkeypatch.setattr(ccd, "_request_llm_creative_pack", _fake_req)
    pack = ccd.compose_autonomous_creative_pack(
        "本地剪片雙倍提速",
        llm_endpoint="auto",
        target_seconds=30,
    )
    assert len(calls) == 2
    assert calls[1]["critic_feedback"]
    assert pack["generation"]["backend_kind"] == "llama_cpp_qwen4_rocm"
    assert pack["generation"]["critic_rewrite_attempted"] is True
    assert pack["generation"]["critic_rewrite_improved"] is True
    assert pack["quality_audit"]["passed"] is True
    assert pack["quality_audit"]["risk_words_found"] == []
    assert len(pack["visual_storyboard"]) >= 3


def test_mandarin_offline_mode_and_batch_factory(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from muse.creative_batch_factory import expand_topic_angles, load_topics_file, run_batch_creative_factory

    # Pure Simplified Chinese zh-CN mode has no Traditional marker leakage
    pack_cn = ccd.compose_autonomous_creative_pack(
        "独立开发者本地视频工作流实战",
        language="zh-CN",
        style="contrarian",
        key_points=["自动写口播和四平台文案", "一键导出横竖双画幅"],
        target_seconds=30,
        llm_endpoint="http://127.0.0.1:19999/v1",
    )
    assert pack_cn["quality_audit"]["passed"] is True
    assert "實戰" not in pack_cn["platforms"]["xiaohongshu"]["selected_title"]
    assert "點" not in pack_cn["narration_script"]
    assert len(pack_cn["visual_storyboard"]) >= 3

    # Single-topic angle expansion
    angles = expand_topic_angles("本地AI工作流", count=3, language="zh-HK")
    assert len(angles) == 3
    assert len({a["style"] for a in angles}) == 3

    # CSV batch loading + batch factory output
    csv_path = tmp_path / "topics.csv"
    csv_path.write_text(
        "topic,style,language,key_points,target_seconds\n"
        "RX 6750 GRE 本地跑 Qwen4 實測,story,zh-HK,動態MoE緩存;离线双画幅剪辑,35\n"
        "普通话短视频脚本提效,tutorial,zh-CN,3秒钩子公式;自动分镜提示词,30\n",
        encoding="utf-8",
    )
    items = load_topics_file(csv_path)
    assert len(items) == 2
    out_batch = tmp_path / "batch_out"
    manifest = run_batch_creative_factory(items, out_batch, llm_endpoint="http://127.0.0.1:19999/v1")
    assert manifest["total_items"] == 2
    assert manifest["all_quality_passed"] is True
    assert (out_batch / "BATCH_INDEX.md").is_file()
    assert (out_batch / "batch_manifest.json").is_file()

    # Standalone CLI --angles 3 smoke test (via creative_batch_factory)
    from muse import creative_batch_factory as cbf

    cli_out = tmp_path / "cli_angles"
    rc = cbf.main([
        "--topic", "本地AI剪片",
        "--angles", "3",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(cli_out),
    ])
    assert rc == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["total_items"] == 3
    assert (cli_out / "BATCH_INDEX.md").is_file()
