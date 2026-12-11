"""Cantonese/Mandarin tech video commercial workflow extracted from muse.commercial_workflows."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from muse.business_opportunities import BusinessOpportunityStore
from muse.muse_commander import MuseCommander
from muse.one_click_video import PLATFORM_PROFILES
from muse.philosophy import PhilosophyStore
from muse.unit_economics import simulate as simulate_unit_economics


def run_cantonese_video_workflow_impl(
    workspace: Path,
    brief: dict[str, Any],
    *,
    run_id: str,
    project_id: str,
    operator: str,
    shot_source: str = "pil",
    run_one_click_video_via_commander: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    from muse import commercial_workflows as _cw

    SUPPORTED_PLATFORMS = _cw.SUPPORTED_PLATFORMS
    VIDEO_REVIEW_CHECKLIST = _cw.VIDEO_REVIEW_CHECKLIST
    WORKFLOW_CANTONESE_VIDEO = _cw.WORKFLOW_CANTONESE_VIDEO
    _build_cantonese_or_mandarin_script = _cw._build_cantonese_or_mandarin_script
    _commander_result = _cw._commander_result
    _default_unit_economics_hypothesis = _cw._default_unit_economics_hypothesis
    _default_workspace = _cw._default_workspace
    _generate_cover_png = _cw._generate_cover_png
    _run_dir = _cw._run_dir
    _sha256_file = _cw._sha256_file
    _sha256_json = _cw._sha256_json
    _utc_now = _cw._utc_now
    _verify_workspace_artifact = _cw._verify_workspace_artifact
    _write_json_atomic = _cw._write_json_atomic
    save_run_manifest = _cw.save_run_manifest
    if run_one_click_video_via_commander is None:
        run_one_click_video_via_commander = _cw.run_one_click_video_via_commander
    rdir = _run_dir(workspace, run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "").strip()
    if not topic:
        raise ValueError("brief.topic is required for cantonese-tech-video")
    language = str(brief.get("language") or "zh-HK").strip()
    raw_platforms = brief.get("platforms") or list(SUPPORTED_PLATFORMS)
    platforms = [str(p).strip().lower() for p in raw_platforms if str(p).strip().lower() in SUPPORTED_PLATFORMS]
    if not platforms:
        platforms = list(SUPPORTED_PLATFORMS)
    primary_platform = str(brief.get("primary_platform") or platforms[0]).strip().lower()
    if primary_platform not in PLATFORM_PROFILES:
        primary_platform = "douyin"
    duration_seconds = int(brief.get("duration_seconds") or 35)
    target_audience = str(brief.get("target_audience") or "独立开发者、技术爱好者与内容创作者").strip()
    content_goal = str(brief.get("content_goal") or "通过真实本地工具实测建立专业信任并沉淀可复用草稿包").strip()

    commander_root = workspace / "data" / "commander"
    opp_db = workspace / "data" / "business" / "opportunities.sqlite3"
    phil_db = workspace / "data" / "philosophy" / "philosophy.sqlite3"

    # Stage handlers executed strictly through MuseCommander (sole scheduler & TaskQueue)
    def _h_topic_research(ctx: dict[str, Any]) -> dict[str, Any]:
        facts = brief.get("facts") or [
            {
                "claim": "Muse 视频工厂支持 FFprobe 探测、全帧解码与 EBU R128 响度自动质检，并输出 SHA-256 清单。",
                "source": "Muse 本地代码库 src/muse/video_qa.py & src/muse/one_click_video.py",
                "date": "2026-12-07",
                "epistemic_status": "observed",
            },
            {
                "claim": "四平台适配器默认保持 draft_only，未经人工授权不会触发外部平台自动发布。",
                "source": "Muse 本地代码库 src/muse/commerce_adapters.py",
                "date": "2026-12-07",
                "epistemic_status": "observed",
            },
        ]
        counter_evidence = brief.get("counter_evidence") or [
            "本地模型与工具链前期配置门槛高于开箱即用的云端 SaaS。",
            "未配置真实平台账号前，无法获取真实播放量与转化率数据，选题评分仅为研究假设。",
        ]
        ratings = {
            "demand_signal": 4,
            "willingness_to_pay": 3,
            "delivery_fit": 5,
            "competition_gap": 4,
            "repeatability": 5,
            "risk": 2,
        }
        with BusinessOpportunityStore(opp_db) as store:
            opp = store.create(
                idempotency_key=f"cw-opp-{run_id}",
                title=f"短视频内容产品：{topic[:120]}",
                customer_segment=target_audience[:400],
                customer_problem="创作者制作科技短视频时选题、口播、字幕、质检与多平台适配高度重复且易出错。",
                proposed_offer=f"围绕「{topic[:120]}」产出可人工复核的本地四平台草稿包（MP4+封面+字幕+差异化文案）。",
                validation_test="发布 3 期同类主题草稿包，记录人工审阅通过率与真实评论/线索数。",
                success_signal="人工复核一次通过且至少产生 10 条真实咨询线索（仅作假设阈值，非当前订单）。",
                ratings=ratings,
                currency="USD",
                estimated_price_minor=0,
                estimated_cost_minor=100,
            )
            for idx, f in enumerate(facts[:5]):
                store.add_evidence(
                    opp["id"],
                    idempotency_key=f"ev-{run_id}-{idx}",
                    evidence_type="creator_observation",
                    epistemic_status="observed" if f.get("epistemic_status") == "observed" else "assumption",
                    summary=f"{f.get('claim', '')} [来源: {f.get('source', 'local')} @ {f.get('date', '2026-12-07')}]"[:1800],
                )

        ue_sim = simulate_unit_economics(_default_unit_economics_hypothesis(topic, brief.get("pricing_hypothesis")))
        research = {
            "run_id": run_id,
            "workflow_id": WORKFLOW_CANTONESE_VIDEO,
            "epistemic_label": "research_hypothesis_not_order",
            "topic": topic,
            "language": language,
            "target_audience": target_audience,
            "duration_seconds": duration_seconds,
            "target_platforms": platforms,
            "content_goal": content_goal,
            "opportunity_id": opp["id"],
            "opportunity_score": opp["score"],
            "search_demand_and_competition": {
                "demand_hypothesis": "本地 AI、隐私可控工作流与粤语实用科技实测在中小创作者群体中具备差异化切入点。",
                "competition_note": "通用 AI 资讯同质化严重，带真实命令、质检指标与可复现流程的实测内容更具辨识度。",
                "epistemic_status": "assumption",
            },
            "verified_facts": facts,
            "opinions_and_angles": [
                "强调‘可控、可验证、先草稿后人工复核’而非夸大‘全自动躺赚’。",
                "用粤语自然口语讲解硬核工程流程，拉近与湾区及海外粤语受众的距离。",
            ],
            "counter_evidence_and_controversies": counter_evidence,
            "score_and_uncertainty": {
                "heuristic_score": opp["score"],
                "uncertainty_note": "评分仅基于静态启发式权重，不代表预测播放量或必然成交。",
            },
            "positioning_and_differentiation": "以‘真实本地产物 + 可核验质检报告 + 零虚假数据’建立专业技术信任。",
            "unit_economics_simulation": ue_sim,
            "created_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "a1_topic_research.json", research)
        ev = _verify_workspace_artifact(workspace, out_path)
        return _commander_result(
            {"ok": True, "artifact_path": ev["relative_path"], "sha256": ev["sha256"], "opportunity_id": opp["id"]},
            role="researcher",
            checks=["facts_separated", "counter_evidence_recorded", "unit_economics_simulated"],
            files=[out_path],
        )

    def _h_script_storyboard(ctx: dict[str, Any]) -> dict[str, Any]:
        research = json.loads((rdir / "a1_topic_research.json").read_text(encoding="utf-8"))
        script = _build_cantonese_or_mandarin_script(brief, research)
        script_path = _write_json_atomic(rdir / "a2_script_storyboard.json", script)
        vo_lines = [
            f"# 口播稿：{script['topic']} ({script['language']})",
            f"# 风格说明：{script['style_note']}",
            "",
        ]
        for seg in script["shot_list"]:
            vo_lines.append(f"[{seg['scene_id']} | {seg['duration_sec']}s] {seg['narration']}")
        vo_path = rdir / "voiceover_script.txt"
        vo_path.write_text("\n".join(vo_lines) + "\n", encoding="utf-8")
        ev_s = _verify_workspace_artifact(workspace, script_path)
        ev_v = _verify_workspace_artifact(workspace, vo_path)
        return _commander_result(
            {
                "ok": True,
                "script_artifact": ev_s["relative_path"],
                "script_sha256": ev_s["sha256"],
                "voiceover_artifact": ev_v["relative_path"],
                "voiceover_sha256": ev_v["sha256"],
            },
            role="writer",
            checks=["script_generated", "storyboard_segmented", "fact_checklist_created"],
            files=[script_path, vo_path],
        )

    def _h_video_production(ctx: dict[str, Any]) -> dict[str, Any]:
        script = json.loads((rdir / "a2_script_storyboard.json").read_text(encoding="utf-8"))
        scenes = [
            {
                "id": s["scene_id"],
                "title": s["scene_id"],
                "narration": s["narration"],
                "subtitle": s["subtitle"],
                "visual_prompt": s["visual_description"],
                "duration_seconds": float(s["duration_sec"]),
            }
            for s in script["shot_list"]
        ]
        repo_root = _default_workspace()
        tts_pkg = workspace / ".muse-canto-tts-py314"
        if not tts_pkg.is_dir() and (repo_root / ".muse-canto-tts-py314").is_dir():
            tts_pkg = repo_root / ".muse-canto-tts-py314"
        tts_mdl = workspace / "data" / "models" / "canto-tts-nano"
        if not tts_mdl.is_dir() and (repo_root / "data" / "models" / "canto-tts-nano").is_dir():
            tts_mdl = repo_root / "data" / "models" / "canto-tts-nano"

        video_res = run_one_click_video_via_commander(
            workspace,
            topic=topic,
            platform=primary_platform,
            language=language,
            scenes=scenes,
            commander_root=commander_root,
            products_dir=workspace / "data" / "video_products",
            tts_packages_dir=tts_pkg,
            tts_model_dir=tts_mdl,
            shot_source=shot_source,
            approved_by=operator,
        )
        if not video_res.get("ok"):
            raise RuntimeError(f"one_click_video failed: {video_res.get('failed_steps')}")

        prod_info = video_res["product"]
        qa_info = video_res["qa"]
        video_mp4 = Path(prod_info["video_path"])
        srt_path = Path(prod_info["product_dir"]) / "subtitles.srt"
        if not video_mp4.is_file():
            raise FileNotFoundError(f"generated video.mp4 missing: {video_mp4}")

        prof = PLATFORM_PROFILES[primary_platform]
        cover_path = _generate_cover_png(
            rdir / "cover.png",
            title=topic,
            subtitle=script["opening_hook"][:42],
            language=language,
            width=int(prof["width"]),
            height=int(prof["height"]),
        )
        ev_mp4 = _verify_workspace_artifact(workspace, video_mp4)
        ev_cover = _verify_workspace_artifact(workspace, cover_path)
        ev_srt = _verify_workspace_artifact(workspace, srt_path)

        a3_record = {
            "run_id": run_id,
            "video_plan_id": video_res["plan_id"],
            "video_commander_ticket_ids": video_res["ticket_ids"],
            "video_commander_receipt_chain_ok": bool((video_res.get("receipts") or {}).get("ok", True)),
            "primary_platform": primary_platform,
            "provenance": {
                "shot_source_requested": shot_source,
                "provenance_category": "DETERMINISTIC_RENDER" if shot_source == "pil" else "MIXED",
                "provenance_source": "muse_pil_plate_renderer" if shot_source == "pil" else shot_source,
                "wan_used": False,
                "wan_honesty_note": "ComfyUI :8188 离线或未启用 Wan，本片由本地粤语 TTS + PIL 确定性分镜 + FFmpeg 真实编码合成，绝不冒充 Wan 生成。",
            },
            "artifacts": {
                "video_mp4": ev_mp4,
                "cover_png": ev_cover,
                "subtitles_srt": ev_srt,
            },
            "qa_report": qa_info,
            "product_package_zip_internal": prod_info.get("zip_path"),
            "created_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "a3_video_production.json", a3_record)
        ev_out = _verify_workspace_artifact(workspace, out_path)
        return _commander_result(
            {
                "ok": True,
                "artifact_path": ev_out["relative_path"],
                "sha256": ev_out["sha256"],
                "video_plan_id": video_res["plan_id"],
                "video_mp4_sha256": ev_mp4["sha256"],
            },
            role="media",
            checks=["mp4_encoded", "ffprobe_and_full_decode_qa", "cover_png_rendered", "sha256_verified"],
            files=[out_path, video_mp4, cover_path, srt_path],
        )

    step_specs = [
        {
            "key": "a1_topic_research",
            "title": f"A1 选题研究：{topic[:40]}",
            "role": "researcher",
            "objective": "完成选题研究、受众分析、事实/反证分离与单位经济模拟",
            "handler": "commercial.a1_topic_research",
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_CANTONESE_VIDEO},
        },
        {
            "key": "a2_script_storyboard",
            "title": f"A2 脚本与分镜：{topic[:40]}",
            "role": "writer",
            "objective": "生成自然粤语/中文口播脚本、分镜与事实核验清单",
            "handler": "commercial.a2_script_storyboard",
            "depends_on": ["a1_topic_research"],
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_CANTONESE_VIDEO},
        },
        {
            "key": "a3_video_production",
            "title": f"A3 视频生产与 QA：{topic[:40]}",
            "role": "media",
            "objective": "经视频工厂真实生成 MP4、封面 PNG、字幕与 FFprobe/全帧解码 QA 报告",
            "handler": "commercial.a3_video_production",
            "depends_on": ["a2_script_storyboard"],
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_CANTONESE_VIDEO},
        },
    ]

    with MuseCommander(commander_root) as commander:
        commander.register_handler("commercial.a1_topic_research", _h_topic_research)
        commander.register_handler("commercial.a2_script_storyboard", _h_script_storyboard)
        commander.register_handler("commercial.a3_video_production", _h_video_production)
        plan = commander.submit_goal(
            f"Commercial Workflow [{WORKFLOW_CANTONESE_VIDEO}] {topic[:60]}",
            step_specs,
            plan_id=f"cwp-{run_id}",
        )
        ticket_ids = {t["key"]: t["task_id"] for t in plan["tickets"]}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=operator)
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=300)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}

        # Create explicit waiting_approval human-review gate ticket in the SAME TaskQueue
        gate_task = commander.queue.enqueue(
            f"A4 人工复核闸门 [{run_id}]: {topic[:48]}",
            {
                "run_id": run_id,
                "workflow_id": WORKFLOW_CANTONESE_VIDEO,
                "project_id": project_id,
                "gate": "commercial_human_review",
                "requires_human_decision": True,
            },
            require_approval=True,
            idempotency_key=f"commercial-review-gate:{run_id}",
        )
        review_gate_task_id = gate_task["id"]
        receipts = commander.verify_receipt_chain()

    failed = [k for k, st in statuses.items() if st != "succeeded"]
    if failed:
        raise RuntimeError(f"commercial workflow failed at stages: {failed}")

    research = json.loads((rdir / "a1_topic_research.json").read_text(encoding="utf-8"))
    script = json.loads((rdir / "a2_script_storyboard.json").read_text(encoding="utf-8"))
    video_prod = json.loads((rdir / "a3_video_production.json").read_text(encoding="utf-8"))

    # Compute review-bound artifact fingerprint so tampering invalidates human approval
    review_binding_hash = _sha256_json(
        {
            "run_id": run_id,
            "workflow_id": WORKFLOW_CANTONESE_VIDEO,
            "video_mp4_sha256": video_prod["artifacts"]["video_mp4"]["sha256"],
            "cover_png_sha256": video_prod["artifacts"]["cover_png"]["sha256"],
            "subtitles_srt_sha256": video_prod["artifacts"]["subtitles_srt"]["sha256"],
            "research_sha256": _sha256_file(rdir / "a1_topic_research.json"),
            "script_sha256": _sha256_file(rdir / "a2_script_storyboard.json"),
        }
    )

    with PhilosophyStore(phil_db) as phil:
        exp = phil.capture_experience(
            "success",
            (
                f"商业流水线 {WORKFLOW_CANTONESE_VIDEO} ({run_id}) 完成选题、脚本分镜与真实视频合成/QA，"
                f"产物等待 human.decision 人工复核。"
            ),
            source_ref=f"commercial_run:{run_id}",
            epistemic_status="experience",
            metadata={"workflow_id": WORKFLOW_CANTONESE_VIDEO, "run_id": run_id, "video_plan_id": video_prod["video_plan_id"]},
        )

    manifest = {
        "run_id": run_id,
        "workflow_id": WORKFLOW_CANTONESE_VIDEO,
        "project_id": project_id,
        "status": "awaiting_human_review",
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
        "commander": {
            "plan_id": f"cwp-{run_id}",
            "task_ids": ticket_ids,
            "task_statuses": statuses,
            "review_gate_task_id": review_gate_task_id,
            "receipt_chain_ok": bool(receipts.get("ok")),
        },
        "user_input": {
            "brief": brief,
            "brief_sha256": _sha256_json(brief),
        },
        "target_platforms": platforms,
        "opportunity_id": research["opportunity_id"],
        "philosophy_experience_id": exp["id"],
        "stages": {
            "research": {"file": (rdir / "a1_topic_research.json").relative_to(workspace).as_posix()},
            "script_and_storyboard": {"file": (rdir / "a2_script_storyboard.json").relative_to(workspace).as_posix()},
            "video_production": {
                "file": (rdir / "a3_video_production.json").relative_to(workspace).as_posix(),
                "video_plan_id": video_prod["video_plan_id"],
                "provenance": video_prod["provenance"],
                "artifacts": video_prod["artifacts"],
            },
        },
        "qa_report": video_prod["qa_report"],
        "review_binding_sha256": review_binding_hash,
        "human_review": {
            "status": "pending",
            "approved": False,
            "review_gate_task_id": review_gate_task_id,
            "checklist": list(VIDEO_REVIEW_CHECKLIST),
            "decision_event_id": None,
            "actor": None,
            "reviewed_at": None,
        },
        "export_package": None,
        "delivery_receipt": None,
        "unit_economics": research["unit_economics_simulation"],
        "revenue_ledger": {
            "settled_revenue_minor": 0,
            "settled_revenue_display": "US$0.00",
            "status_label": "NO_SETTLED_REVENUE_YET",
            "honesty_boundary": "content_and_draft_export_are_not_settled_revenue",
        },
    }
    save_run_manifest(workspace, manifest)
    return manifest
