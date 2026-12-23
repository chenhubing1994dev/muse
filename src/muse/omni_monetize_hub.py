"""Unified Omni Create & Monetize orchestrator for Muse.

Connects dual idea sources (user-provided OR autonomous TrendRadar discovery)
-> STORM-style multi-perspective brief
-> one-click multi-format asset & monetization pack generation.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

DEFAULT_FORMATS: tuple[str, ...] = ("carousel", "podcast", "video_assets", "report", "ebook", "landing_geo", "newsletter", "affiliate_compare", "product_kit", "chat_delivery")


def run_omni_create_and_monetize(
    *,
    user_idea: str | None = None,
    auto_research: bool = True,
    formats: Sequence[str] | None = None,
    output_dir: str | Path,
    color_grade: str = "obsidian_gold",
    enable_network_radar: bool = False,
    local_documents: Sequence[str] | None = None,
    cookies_dir: str | Path | None = None,
    scenario_type: str | None = None,
    scenario_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the full dual-source -> multi-format creation & monetization bundle pipeline."""
    from muse.autonomous_brief_engine import build_multi_perspective_brief, render_brief_markdown
    from muse.carousel_card_engine import export_carousel_cards
    from muse.hyperframes_motion import export_hyperframe_storyboard
    from muse.multi_platform_publish import (
        build_publish_manifest,
        evaluate_platform_session_state,
        generate_dual_covers,
    )
    from muse.one_click_podcast import build_dual_speaker_podcast_script
    from muse.one_click_video_packaging import build_multi_platform_distribution_pack
    from muse.trend_idea_radar import scan_trend_ideas
    from muse.video_visual_archetypes import plan_director_scene_directives

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    chosen_formats = [str(f).strip().lower() for f in (formats or DEFAULT_FORMATS) if str(f).strip()]

    # Step 1: Life-demand scenario / Dual-source idea selection
    cleaned_user_idea = str(user_idea or "").strip()
    cleaned_scenario = str(scenario_type or "").strip().lower()
    scenario_seed: dict[str, Any] | None = None
    radar_result: dict[str, Any] | None = None
    if cleaned_scenario and cleaned_scenario not in {"auto", "free", "none"}:
        from muse.life_demand_scenarios import build_scenario_brief_seed

        merged_params = dict(scenario_params or {})
        if cleaned_user_idea and not merged_params.get("keyword"):
            merged_params["keyword"] = cleaned_user_idea
        scenario_seed = build_scenario_brief_seed(cleaned_scenario, merged_params)
        idea_source = f"scenario:{scenario_seed['scenario_type']}"
        selected_topic = scenario_seed["topic"]
        hook_angle = scenario_seed["hook_angle"]
    elif cleaned_user_idea:
        idea_source = "user_input"
        selected_topic = cleaned_user_idea
        hook_angle = ""
    elif auto_research:
        radar_result = scan_trend_ideas(enable_network=enable_network_radar, top_k=5)
        top_idea = (radar_result.get("ideas") or [{}])[0]
        idea_source = f"auto_radar:{top_idea.get('source', 'offline_seed')}"
        selected_topic = str(top_idea.get("topic") or "实用效率方法与闭环复盘")
        hook_angle = str(top_idea.get("hook_angle") or "")
    else:
        raise ValueError("user_idea is empty and auto_research is False")

    # Step 2: Multi-perspective brief
    brief = build_multi_perspective_brief(
        selected_topic,
        idea_source=idea_source,
        hook_angle=hook_angle,
        local_documents=local_documents,
    )
    # Single source of truth: compute director directives once and unify emphasis_tokens / pacing_tempo
    directives = plan_director_scene_directives(brief["scenes"])
    unified_emphasis_tokens: list[str] = []
    for _tok in list(brief.get("emphasis_tokens") or []):
        _s = str(_tok).strip()
        if _s and _s not in unified_emphasis_tokens:
            unified_emphasis_tokens.append(_s)
    for _d in directives:
        for _tok in (_d.get("emphasis_tokens") or []):
            _s = str(_tok).strip()
            if _s and _s not in unified_emphasis_tokens:
                unified_emphasis_tokens.append(_s)
    tempos = [str(_d.get("pacing_tempo")) for _d in directives if _d.get("pacing_tempo")]
    dominant_tempo = max(set(tempos), key=tempos.count) if tempos else "steady"
    brief["emphasis_tokens"] = unified_emphasis_tokens[:5]
    brief["pacing_tempo"] = dominant_tempo
    brief["director_directives"] = directives

    scenario_plan_path: Path | None = None
    if scenario_seed is not None:
        scenario_plan_path = out / "scenario-plan.json"
        scenario_plan_path.write_text(
            json.dumps(scenario_seed["scenario_payload"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        brief["scenario_type"] = scenario_seed["scenario_type"]
        brief["scenario_summary"] = scenario_seed["summary"]

    brief_json_path = out / "brief.json"
    brief_json_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")

    outputs: dict[str, Any] = {}
    carousel_info: dict[str, Any] | None = None

    # Step 3: Multi-format asset generation
    if "carousel" in chosen_formats:
        carousel_info = export_carousel_cards(brief, out / "carousel", color_grade=color_grade)
        outputs["carousel"] = carousel_info

    if "report" in chosen_formats:
        report_md = render_brief_markdown(brief)
        report_path = out / "brief-report.md"
        report_path.write_text(report_md, encoding="utf-8")
        outputs["report"] = {"path": str(report_path), "bytes": report_path.stat().st_size}

    if "podcast" in chosen_formats:
        pod_path = out / "podcast-script.json"
        pod = build_dual_speaker_podcast_script(brief, mode="short", output_path=pod_path)
        outputs["podcast"] = {"path": str(pod_path), "turns": len(pod["turns"]), "estimated_total_seconds": pod["estimated_total_seconds"]}

    if "video_assets" in chosen_formats:
        hf = export_hyperframe_storyboard(
            brief["scenes"],
            out / "hyperframes",
            color_grade=color_grade,
            aspect="9:16",
            directives=directives,
        )
        dist_pack = build_multi_platform_distribution_pack(
            topic=brief["topic"],
            scenes=brief["scenes"],
            emphasis_tokens=brief["emphasis_tokens"],
            pacing_tempo=dominant_tempo,
            color_grade=color_grade,
        )
        dist_path = out / "distribution-pack.json"
        dist_path.write_text(json.dumps(dist_pack, ensure_ascii=False, indent=2), encoding="utf-8")

        covers_info: dict[str, Any] = {"status": "skipped", "covers": {}, "spec_only": True}
        cover_src = Path(carousel_info["png_files"][0]) if (carousel_info and carousel_info.get("png_files")) else None
        if cover_src and cover_src.is_file():
            covers_info = generate_dual_covers(
                cover_src,
                out / "covers",
                title=brief["topic"],
                subtitle=" · ".join(brief["emphasis_tokens"][:2]),
                color_grade=color_grade,
            )

        sess_states = evaluate_platform_session_state(cookies_dir or (out / "publish_cookies"))
        manifest_path = out / "publish-manifest.json"
        manifest = build_publish_manifest(
            dist_pack,
            video_path=out / "video.mp4",
            covers=covers_info.get("covers") or {},
            session_states=sess_states,
            output_path=manifest_path,
        )
        outputs["video_assets"] = {
            "hyperframes": hf,
            "distribution_pack_path": str(dist_path),
            "covers": covers_info,
            "publish_manifest_path": str(manifest_path),
            "publish_ready_count": manifest["ready_count"],
            "publish_blocked_count": manifest["blocked_count"],
        }


    if "ebook" in chosen_formats:
        from muse.ebook_product_engine import export_ebook_product

        cover_src = Path(carousel_info["png_files"][0]) if (carousel_info and carousel_info.get("png_files")) else None
        outputs["ebook"] = export_ebook_product(brief, out / "ebook", cover_image_path=cover_src)

    if "landing_geo" in chosen_formats:
        from muse.geo_landing_engine import export_geo_landing_pack

        outputs["landing_geo"] = export_geo_landing_pack(brief, out / "geo_landing")

    if "newsletter" in chosen_formats:
        from muse.newsletter_funnel_engine import export_newsletter_funnel

        outputs["newsletter"] = export_newsletter_funnel(brief, out / "newsletter")

    if "affiliate_compare" in chosen_formats:
        from muse.affiliate_compare_engine import export_affiliate_compare_pack

        outputs["affiliate_compare"] = export_affiliate_compare_pack(brief, out / "affiliate_compare")

    if "product_kit" in chosen_formats:
        from muse.sellable_product_kit import generate_sellable_product_kit

        outputs["product_kit"] = generate_sellable_product_kit(
            brief,
            out / "product_kit",
            color_grade=color_grade,
        )

    if "chat_delivery" in chosen_formats:
        from muse.chat_delivery_pack import generate_chat_delivery_pack

        outputs["chat_delivery"] = generate_chat_delivery_pack(brief, out / "chat_delivery")

    if scenario_seed is not None:
        stype = scenario_seed["scenario_type"]
        spayload = scenario_seed.get("scenario_payload") or {}
        if stype == "clarity_compass" or (
            stype == "solo_stage" and spayload.get("stage") in {"self_upgrade", "solo_living"}
        ):
            from muse.habit_experiment_engine import build_habit_experiment_plan

            exp_goal = str(
                spayload.get("first_output_suggestion")
                or scenario_seed.get("topic")
                or "每天 20 分钟最小行动"
            )
            outputs["habit_experiment"] = build_habit_experiment_plan(
                exp_goal,
                days=14,
                freeze_days=2,
                output_dir=out,
            )

    bundle = {
        "schema": "muse.omni_bundle.v1",
        "topic": brief["topic"],
        "idea_source": idea_source,
        "formats": chosen_formats,
        "color_grade": color_grade,
        "brief_path": str(brief_json_path),
        "pacing_tempo": dominant_tempo,
        "emphasis_tokens": brief["emphasis_tokens"],
        "radar_mode": radar_result.get("mode") if radar_result else None,
        "scenario_type": scenario_seed["scenario_type"] if scenario_seed else None,
        "scenario_summary": scenario_seed["summary"] if scenario_seed else None,
        "scenario_plan_path": str(scenario_plan_path) if scenario_plan_path else None,
        "outputs": outputs,
    }
    try:
        from muse.delivery_zip_packager import build_delivery_zip_package

        bundle["delivery_package"] = build_delivery_zip_package(out, bundle)
    except Exception as exc:  # pragma: no cover - graceful degradation
        bundle["delivery_package"] = {"schema": "muse.delivery_zip_packager.v1", "error": str(exc)}

    bundle_path = out / "omni-bundle.json"
    bundle_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    bundle["bundle_path"] = str(bundle_path)
    return bundle
