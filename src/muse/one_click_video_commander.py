"""Commander DAG execution entrypoint extracted from one_click_video."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable, Sequence


def execute_one_click_video_via_commander(
    workspace: str | Path,
    *,
    topic: str,
    platform: str = "douyin",
    language: str = "zh-HK",
    template_id: str | None = None,
    scenes: Sequence[dict[str, Any]] | None = None,
    commander_root: str | Path | None = None,
    products_dir: str | Path | None = None,
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
    narration_synthesizer: Callable[..., dict[str, Any]] | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_video_renderer: Callable[..., Path | str | dict[str, Any]] | None = None,
    wan21_duration_seconds: float = 1.5,
    wan21_steps: int = 10,
    wan21_tier: str | None = None,
    bgm_path: str | Path | None = None,
    transition_seconds: float = 0.35,
    camera_easing: str = "auto",
    color_grade: str | None = "obsidian_gold",
    burn_ass_subtitles: bool = False,
    max_scene_workers: int | None = None,
    enable_cache: bool = True,
    cache_dir: str | Path | None = None,
    video_encoder: str = "auto",
    subtitle_style: str = "karaoke",
    transition_style: str = "auto",
    bgm_style: str = "classic",
    title_card: str | None = None,
    outro_card: str | None = None,
    allow_studio_guide_fallback: bool = False,
    approved_by: str = "user:local-operator",
    plan_id: str | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    build_handlers_fn: Callable[..., dict[str, Any]],
    commander_cls: type[Any],
    read_state_fn: Callable[[Path, str], Any],
) -> dict[str, Any]:
    """Execute the complete One-Click Video DAG through MuseCommander."""
    ws = Path(workspace).resolve()
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")
    resolved_plan_id = (
        plan_id.strip() if isinstance(plan_id, str) and plan_id.strip() else ("vid-" + uuid.uuid4().hex[:12])
    )
    plan_id = resolved_plan_id

    handlers = build_handlers_fn(
        ws,
        products_dir=Path(products_dir) if products_dir is not None else None,
        tts_packages_dir=Path(tts_packages_dir) if tts_packages_dir is not None else None,
        tts_model_dir=Path(tts_model_dir) if tts_model_dir is not None else None,
        narration_synthesizer=narration_synthesizer,
        shot_source=shot_source,
        comfyui_endpoint=comfyui_endpoint,
        comfyui_shot_renderer=comfyui_shot_renderer,
        wan21_video_renderer=wan21_video_renderer,
        wan21_duration_seconds=wan21_duration_seconds,
        wan21_steps=wan21_steps,
        wan21_tier=wan21_tier,
        bgm_path=bgm_path,
        transition_seconds=transition_seconds,
        camera_easing=camera_easing,
        color_grade=color_grade,
        burn_ass_subtitles=burn_ass_subtitles,
        max_scene_workers=max_scene_workers,
        enable_cache=enable_cache,
        cache_dir=cache_dir,
        video_encoder=video_encoder,
        transition_style=transition_style,
        bgm_style=bgm_style,
        progress_callback=progress_callback,
    )

    step_specs = [
        {
            "key": "plan_script",
            "title": "规划选题与分镜",
            "role": "researcher",
            "objective": f"规划选题与分镜：{topic[:60]}",
            "handler": "video_p0.plan_script",
            "payload": {
                "topic": topic,
                "platform": platform,
                "language": language,
                "subtitle_style": subtitle_style,
                "allow_studio_guide_fallback": bool(allow_studio_guide_fallback),
                **({"title_card": title_card} if title_card else {}),
                **({"outro_card": outro_card} if outro_card else {}),
                **({"template_id": template_id} if template_id else {}),
                **({"scenes": [dict(s) for s in scenes]} if scenes is not None else {}),
            },
        },
        {
            "key": "synthesize_narration",
            "title": "本地粤语配音与时间轴字幕",
            "role": "media",
            "objective": "本地粤语/语音配音与时间轴字幕生成",
            "handler": "video_p0.synthesize_narration",
            "depends_on": ["plan_script"],
        },
        {
            "key": "compose_video",
            "title": "分镜渲染、混音均衡与合成",
            "role": "media",
            "objective": "渲染分镜素材、混音均衡与 FFmpeg 合成",
            "handler": "video_p0.compose_video",
            "depends_on": ["synthesize_narration"],
        },
        {
            "key": "quality_gate",
            "title": "自动技术质检",
            "role": "reviewer",
            "objective": "自动技术质检（ffprobe、全片解码、响度与黑帧检测）",
            "handler": "video_p0.quality_gate",
            "depends_on": ["compose_video"],
        },
        {
            "key": "package_product",
            "title": "打包 MP4 + ZIP + SHA-256 清单",
            "role": "operator",
            "objective": "生成 MP4 + 工程 ZIP + SHA-256 清单并通过校验",
            "handler": "video_p0.package_product",
            "depends_on": ["quality_gate"],
        },
        {
            "key": "record_experience",
            "title": "经验回流知识库",
            "role": "researcher",
            "objective": "将运行指标与经验回流知识库",
            "handler": "video_p0.record_experience",
            "depends_on": ["package_product"],
        },
    ]

    with commander_cls(cmd_root) as commander:
        for name, fn in handlers.items():
            commander.register_handler(name, fn)

        plan = commander.submit_goal(topic, step_specs, plan_id=plan_id)
        ticket_ids = {t["key"]: t["task_id"] for t in plan["tickets"]}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=approved_by)
        drain_timeout = min(900, max(600, len(scenes or []) * 90))
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=drain_timeout)
        statuses = {}
        step_errors: dict[str, str] = {}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            st = row["status"] if row is not None else "unknown"
            statuses[t["key"]] = st
            if st != "succeeded" and row is not None and row.get("last_error"):
                step_errors[t["key"]] = str(row["last_error"])[:500]
        receipts = commander.verify_receipt_chain()

    failed = [k for k, st in statuses.items() if st != "succeeded"]
    if failed:
        return {
            "ok": False,
            "plan_id": plan_id,
            "failed_steps": failed,
            "errors": step_errors,
            "ticket_ids": ticket_ids,
            "statuses": statuses,
            "receipts": receipts,
        }

    run_dir = ws / "data" / "one_click_video" / plan_id
    return {
        "ok": True,
        "plan_id": plan_id,
        "ticket_ids": ticket_ids,
        "statuses": statuses,
        "receipts": receipts,
        "qa": read_state_fn(run_dir, "quality_gate"),
        "product": read_state_fn(run_dir, "package_product"),
        "experience": read_state_fn(run_dir, "record_experience"),
    }
