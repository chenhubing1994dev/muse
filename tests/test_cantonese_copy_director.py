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
