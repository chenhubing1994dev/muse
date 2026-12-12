"""Phase 2 12GB VRAM Zero-Manual-Intervention Relay Orchestrator (RX 6750 GRE / ROCm).

Coordinates Muse's 12GB single-GPU local compute ecosystem without killing or restarting
external services:
  - Read-only loopback telemetry across Qwen4 ROCm (:8080), LM Studio (:1234),
    ComfyUI Wan 2.1 (:8188), and GpuResourceCoordinator lease state.
  - Adaptive Wan 2.1 tier selection (S3 / S2 / S1 / S0 / pil CPU fallback) based on
    live free VRAM so 12GB GPUs never OOM.
  - 4-stage relay blueprint:
      PHASE_1_LLM_SCRIPT -> PHASE_2_VRAM_HANDOFF_UNLOAD ->
      PHASE_3_WAN21_COMFY_RENDER -> PHASE_4_CPU_TTS_ASR_COMPOSE
  - Safe loopback ComfyUI ``/free`` VRAM release (``unload_models + free_memory``)
    without ever terminating local daemons.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.error_journal import record_suppressed_error
from muse.video_comfy_wan_bridge import WAN21_QUALITY_TIERS, probe_comfyui_shot_source

DEFAULT_ROCM_LLM_ENDPOINT = "http://127.0.0.1:8080"
DEFAULT_LMSTUDIO_ENDPOINT = "http://127.0.0.1:1234"
DEFAULT_COMFYUI_ENDPOINT = "http://127.0.0.1:8188"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
VRAM_CAP_GIB_12G = 12.0
SAFE_PEAK_GIB_12G = 10.5


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_loopback_url(endpoint: str) -> str:
    cleaned = str(endpoint or "").strip().rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme != "http" or parsed.hostname not in _LOOPBACK_HOSTS:
        raise ValueError(f"Only loopback http://127.0.0.1|localhost endpoints are permitted: {cleaned!r}")
    return cleaned


def _no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _probe_openai_loopback(endpoint: str, *, label: str, timeout: float = 0.8) -> dict[str, Any]:
    base = _validate_loopback_url(endpoint)
    started = time.perf_counter()
    last_exc: Exception | None = None
    opener = _no_proxy_opener()
    for path in ("/v1/models", "/models"):
        try:
            req = urllib.request.Request(f"{base}{path}", method="GET")
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
                data = json.loads(raw)
            arr = data.get("data") or data.get("models") or []
            models = [
                str(m.get("id") or m.get("name") or "")
                for m in arr
                if isinstance(m, dict) and str(m.get("id") or m.get("name") or "").strip()
            ]
            return {
                "label": label,
                "endpoint": base,
                "online": True,
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 1),
                "models": models[:8],
                "active_model": models[0] if models else None,
                "error": None,
            }
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            last_exc = exc
            record_suppressed_error(f"vram_pipeline_orchestrator.probe_{label}", exc)
    return {
        "label": label,
        "endpoint": base,
        "online": False,
        "latency_ms": round((time.perf_counter() - started) * 1000.0, 1),
        "models": [],
        "active_model": None,
        "error": type(last_exc).__name__ if last_exc else "Unavailable",
    }


def _read_gpu_lease_readonly(workspace_root: Path) -> dict[str, Any]:
    db_path = (workspace_root / "data" / "runtime" / "gpu-resources.sqlite3").resolve()
    if not db_path.is_file():
        return {"db_present": False, "leased": False, "lease": None, "supervisor_action": None}
    try:
        con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            now = time.time()
            lease_row = con.execute(
                "SELECT lease_id, owner_kind, owner_id, owner_pid, acquired_at, expires_at "
                "FROM gpu_lease WHERE singleton=1"
            ).fetchone()
            sup_row = con.execute(
                "SELECT supervisor_id, action, restore_pending, heartbeat_at "
                "FROM gpu_supervisor_state WHERE singleton=1"
            ).fetchone()
        finally:
            con.close()
        active_lease = None
        if lease_row and float(lease_row["expires_at"]) > now:
            active_lease = {
                "lease_id": str(lease_row["lease_id"]),
                "owner_kind": str(lease_row["owner_kind"]),
                "owner_id": str(lease_row["owner_id"]),
                "remaining_seconds": round(float(lease_row["expires_at"]) - now, 1),
            }
        return {
            "db_present": True,
            "leased": active_lease is not None,
            "lease": active_lease,
            "supervisor_action": str(sup_row["action"]) if sup_row else None,
        }
    except Exception as exc:
        record_suppressed_error("vram_pipeline_orchestrator._read_gpu_lease_readonly", exc)
        return {"db_present": True, "leased": False, "lease": None, "supervisor_action": None}


def recommend_wan21_tier_for_vram(
    vram_free_gib: float | None,
    *,
    comfy_online: bool,
    comfy_ready: bool,
    llm_online: bool = False,
) -> dict[str, Any]:
    """Select the highest safe Wan 2.1 tier for a 12GB single-GPU host without OOM."""
    if not comfy_online or not comfy_ready:
        return {
            "recommended_tier": "pil",
            "shot_source": "pil",
            "cpu_vae_required": True,
            "needs_vram_handoff": False,
            "estimated_peak_gib": 0.4,
            "reason": (
                "ComfyUI 离线或未加载 Wan 2.1 模型，自动切换 CPU 动效合成兜底（零显存风险）。"
                if not comfy_online
                else "ComfyUI 在线但缺少 diffusion/text_encoder/vae 权重，暂用 CPU 动效兜底。"
            ),
            "tier_spec": None,
        }

    free_gb = float(vram_free_gib) if isinstance(vram_free_gib, (int, float)) else 0.0
    if free_gb >= 8.5:
        tier = "S3"
        est_peak = 9.8
        reason = f"当前可用显存 {free_gb:.2f} GiB >= 8.5 GiB，可直接启用电影级 S3 (832x480 · 17f · 16fps) + Tiled VAE。"
    elif free_gb >= 5.5:
        tier = "S2"
        est_peak = 7.4
        reason = f"当前可用显存 {free_gb:.2f} GiB，自适应选择长镜 S2 (480x320 · 33f) 保持 12GB 显存安全余量。"
    elif free_gb >= 3.5:
        tier = "S1"
        est_peak = 5.9
        reason = f"当前可用显存 {free_gb:.2f} GiB，自适应选择稳态 S1 (480x320 · 17f) 避免 ROCm 显存抖动。"
    elif free_gb >= 2.0:
        tier = "S0"
        est_peak = 4.6
        reason = f"当前可用显存 {free_gb:.2f} GiB 偏紧，建议先触发 /free 卸载缓存并使用轻量 S0 (5f) 探针。"
    else:
        return {
            "recommended_tier": "pil",
            "shot_source": "pil",
            "cpu_vae_required": True,
            "needs_vram_handoff": True,
            "estimated_peak_gib": 0.4,
            "reason": f"可用显存仅 {free_gb:.2f} GiB（LLM 正在占用显存），建议先执行显存交接释放或使用 CPU 兜底。",
            "tier_spec": None,
        }

    return {
        "recommended_tier": tier,
        "shot_source": "comfyui_wan21",
        "cpu_vae_required": True,
        "needs_vram_handoff": bool(llm_online or free_gb < 6.0),
        "estimated_peak_gib": est_peak,
        "reason": reason,
        "tier_spec": dict(WAN21_QUALITY_TIERS[tier]),
    }


def probe_vram_ecosystem(
    workspace_root: str | Path,
    *,
    rocm_endpoint: str = DEFAULT_ROCM_LLM_ENDPOINT,
    lmstudio_endpoint: str = DEFAULT_LMSTUDIO_ENDPOINT,
    comfy_endpoint: str = DEFAULT_COMFYUI_ENDPOINT,
) -> dict[str, Any]:
    """Read-only probe of Muse's 12GB local GPU relay ecosystem."""
    ws = Path(workspace_root).resolve()
    comfy_base = _validate_loopback_url(comfy_endpoint)

    def _safe_comfy() -> dict[str, Any]:
        try:
            return probe_comfyui_shot_source(endpoint=comfy_base, timeout_seconds=0.9)
        except Exception as exc:
            record_suppressed_error("vram_pipeline_orchestrator.probe_comfyui", exc)
            return {"online": False, "ready_for_diffusion": False, "error": type(exc).__name__}

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_rocm = pool.submit(_probe_openai_loopback, rocm_endpoint, label="rocm_qwen4")
        f_lms = pool.submit(_probe_openai_loopback, lmstudio_endpoint, label="lmstudio")
        f_comfy = pool.submit(_safe_comfy)
        rocm = f_rocm.result()
        lmstudio = f_lms.result()
        comfy = f_comfy.result()

    vram_total_bytes = comfy.get("vram_total_bytes")
    vram_free_bytes = comfy.get("vram_free_bytes")
    vram_used_bytes = comfy.get("vram_used_bytes")
    gib = float(1024 ** 3)
    vram_total_gib = round(vram_total_bytes / gib, 2) if isinstance(vram_total_bytes, (int, float)) and vram_total_bytes > 0 else None
    vram_free_gib = round(vram_free_bytes / gib, 2) if isinstance(vram_free_bytes, (int, float)) and vram_free_bytes >= 0 else None
    vram_used_gib = round(vram_used_bytes / gib, 2) if isinstance(vram_used_bytes, (int, float)) and vram_used_bytes >= 0 else None
    utilization_pct = (
        round((vram_used_gib / vram_total_gib) * 100.0, 1)
        if vram_total_gib and vram_used_gib is not None
        else None
    )

    llm_online = bool(rocm["online"] or lmstudio["online"])
    tier_rec = recommend_wan21_tier_for_vram(
        vram_free_gib,
        comfy_online=bool(comfy.get("online")),
        comfy_ready=bool(comfy.get("ready_for_diffusion")),
        llm_online=llm_online,
    )
    lease_state = _read_gpu_lease_readonly(ws)

    relay_mode = "ready_dual_relay"
    if comfy.get("online") and llm_online:
        relay_mode = "serialized_12gb_handoff"
    elif comfy.get("online") and not llm_online:
        relay_mode = "diffusion_dedicated"
    elif llm_online and not comfy.get("online"):
        relay_mode = "llm_brain_online_cpu_video"
    else:
        relay_mode = "cpu_sovereign_fallback"

    return {
        "schema_version": "muse_vram_ecosystem_v1",
        "probed_at": _now_iso(),
        "gpu_budget_gib": VRAM_CAP_GIB_12G,
        "safe_peak_gib": SAFE_PEAK_GIB_12G,
        "relay_mode": relay_mode,
        "gpu_device": comfy.get("gpu_device") or "AMD Radeon RX 6750 GRE 12GB (Local Target)",
        "vram_total_gib": vram_total_gib,
        "vram_used_gib": vram_used_gib,
        "vram_free_gib": vram_free_gib,
        "vram_utilization_pct": utilization_pct,
        "services": {
            "rocm_qwen4": rocm,
            "lmstudio": lmstudio,
            "comfyui": {
                "endpoint": comfy_base,
                "online": bool(comfy.get("online")),
                "ready_for_diffusion": bool(comfy.get("ready_for_diffusion")),
                "pipeline_mode": comfy.get("pipeline_mode"),
                "model_status": comfy.get("model_status"),
                "queue_running": int(comfy.get("active_queue_running") or 0),
                "queue_pending": int(comfy.get("active_queue_pending") or 0),
                "diffusion_models_count": len(comfy.get("diffusion_models") or []),
                "vaes_count": len(comfy.get("vaes") or []),
            },
        },
        "gpu_lease": lease_state,
        "adaptive_wan21": tier_rec,
    }


def release_comfyui_vram(
    *,
    comfy_endpoint: str = DEFAULT_COMFYUI_ENDPOINT,
    timeout: float = 4.0,
) -> dict[str, Any]:
    """Ask loopback ComfyUI to unload models & free VRAM cache via POST /free (non-destructive)."""
    base = _validate_loopback_url(comfy_endpoint)
    payload = json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/free",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with _no_proxy_opener().open(req, timeout=timeout) as resp:
            status_code = int(getattr(resp, "status", 200))
            _ = resp.read(4096)
        after = probe_comfyui_shot_source(endpoint=base, timeout_seconds=1.5)
        gib = float(1024 ** 3)
        free_bytes = after.get("vram_free_bytes")
        return {
            "ok": 200 <= status_code < 300,
            "endpoint": f"{base}/free",
            "http_status": status_code,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
            "vram_free_gib_after": round(free_bytes / gib, 2) if isinstance(free_bytes, (int, float)) else None,
            "message": "已向 ComfyUI 发送无损显存卸载指令（unload_models + free_memory），未重启任何进程。",
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        record_suppressed_error("vram_pipeline_orchestrator.release_comfyui_vram", exc)
        return {
            "ok": False,
            "endpoint": f"{base}/free",
            "http_status": None,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
            "vram_free_gib_after": None,
            "error": type(exc).__name__,
            "message": "ComfyUI 当前未在线或未响应 /free，已保持安全空操作。",
        }


def build_vram_relay_plan(
    workspace_root: str | Path,
    *,
    topic: str,
    language: str = "zh-HK",
    target_tier: str = "auto",
    shot_count: int = 3,
    style: str = "editorial",
    persist: bool = True,
) -> dict[str, Any]:
    """Generate a deterministic 4-stage 12GB VRAM zero-manual-intervention relay plan."""
    ws = Path(workspace_root).resolve()
    clean_topic = str(topic or "").strip()
    if not clean_topic:
        raise ValueError("topic is required")
    shots = max(1, min(8, int(shot_count)))
    ecosystem = probe_vram_ecosystem(ws)
    rec = ecosystem["adaptive_wan21"]

    requested_tier = str(target_tier or "auto").strip().upper()
    if requested_tier in WAN21_QUALITY_TIERS and ecosystem["services"]["comfyui"]["ready_for_diffusion"]:
        resolved_tier = requested_tier
        shot_source = "comfyui_wan21"
        tier_spec = dict(WAN21_QUALITY_TIERS[resolved_tier])
    elif requested_tier == "PIL":
        resolved_tier = "pil"
        shot_source = "pil"
        tier_spec = None
    else:
        resolved_tier = str(rec["recommended_tier"])
        shot_source = str(rec["shot_source"])
        tier_spec = rec.get("tier_spec")

    llm_active = ecosystem["services"]["rocm_qwen4"]["online"] or ecosystem["services"]["lmstudio"]["online"]
    llm_label = (
        f"ROCm Qwen4 ({ecosystem['services']['rocm_qwen4']['active_model'] or ':8080'})"
        if ecosystem["services"]["rocm_qwen4"]["online"]
        else (
            f"LM Studio ({ecosystem['services']['lmstudio']['active_model'] or ':1234'})"
            if ecosystem["services"]["lmstudio"]["online"]
            else "Deterministic Muse Script Engine (CPU)"
        )
    )

    stages = [
        {
            "stage_id": "PHASE_1_LLM_SCRIPT",
            "title": "阶段 1 · 本地大脑脚本与分镜词生成",
            "compute_owner": "ROCm LLM (:8080)" if llm_active else "CPU Deterministic",
            "estimated_vram_gib": 6.4 if llm_active else 0.2,
            "actions": [
                f"使用 {llm_label} 生成主题「{clean_topic}」的 {language} 黄金 3 秒钩子、{shots} 幕分镜与 Wan 2.1 英文电影提示词。",
                "输出结构化剧本 JSON，随后立即释放推理上下文缓存。",
            ],
        },
        {
            "stage_id": "PHASE_2_VRAM_HANDOFF_UNLOAD",
            "title": "阶段 2 · 12GB 显存接力与无损清场",
            "compute_owner": "GpuResourceCoordinator + ComfyUI /free",
            "estimated_vram_gib": 1.2,
            "actions": [
                "通过 GpuResourceCoordinator 申请独占显存租约（防 LLM 与 Wan 2.1 并发撞车）。",
                "向 ComfyUI 发送 POST /free (unload_models=true, free_memory=true) 清理残留张量缓存。",
                "校验可用显存安全水位 (< 10.5 GiB 峰值红线) 后解锁扩散渲染阶段。",
            ],
        },
        {
            "stage_id": "PHASE_3_WAN21_COMFY_RENDER",
            "title": f"阶段 3 · 视觉镜头渲染 ({resolved_tier})",
            "compute_owner": "ComfyUI Wan 2.1 (ROCm)" if shot_source == "comfyui_wan21" else "CPU PIL Kinetic Engine",
            "estimated_vram_gib": float(rec["estimated_peak_gib"]) if shot_source == "comfyui_wan21" else 0.4,
            "actions": [
                (
                    f"按自适应档位 {resolved_tier} ({tier_spec['width']}x{tier_spec['height']} · {tier_spec['num_frames']}f · "
                    f"{tier_spec['fps']}fps · Tiled VAE + CPU Decode) 串行渲染 {shots} 镜头。"
                    if tier_spec
                    else f"ComfyUI 当前不可用，自动使用 CPU 动效镜头引擎渲染 {shots} 镜头（零 OOM 保障）。"
                ),
                "每镜完成后回收中间帧缓存，渲染完毕立刻调用 /free 归还显存。",
            ],
        },
        {
            "stage_id": "PHASE_4_CPU_TTS_ASR_COMPOSE",
            "title": "阶段 4 · 纯 CPU 粤语配音、词级字幕与成片质检",
            "compute_owner": "CPU (Piper/Edge TTS + Whisper ASR + FFmpeg + Video QA)",
            "estimated_vram_gib": 0.0,
            "actions": [
                f"在 CPU 线程并行执行 {language} 语音合成与词级 ASS 硬字幕对齐（零显存占用）。",
                "FFmpeg 合并镜头、配音与背景节奏，执行 Video QA 响度/黑帧门禁并产出待人工确认发布包。",
            ],
        },
    ]

    peak_vram_gib = round(max(float(s["estimated_vram_gib"]) for s in stages), 2)
    cli_command = (
        f'python -m muse.cli canto-video --topic "{clean_topic}" '
        f'--shots {shots} --tier {resolved_tier if resolved_tier != "pil" else "S1"}'
    )
    plan = {
        "schema_version": "muse_vram_relay_plan_v1",
        "created_at": _now_iso(),
        "topic": clean_topic,
        "language": language,
        "style": style,
        "shot_count": shots,
        "resolved_tier": resolved_tier,
        "shot_source": shot_source,
        "tier_spec": tier_spec,
        "peak_estimated_vram_gib": peak_vram_gib,
        "within_12gb_guardrail": peak_vram_gib <= SAFE_PEAK_GIB_12G,
        "relay_mode": ecosystem["relay_mode"],
        "cli_command": cli_command,
        "stages": stages,
        "ecosystem_snapshot": ecosystem,
    }

    if persist:
        out_dir = (ws / "artifacts" / "vram_relay_plans").resolve()
        if out_dir.is_relative_to(ws):
            out_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            out_file = out_dir / f"relay_plan_{stamp}.json"
            out_file.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            plan["plan_file"] = out_file.relative_to(ws).as_posix()

    return plan


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse vram-pipeline",
        description="12GB VRAM 零人工干预接力编排器（ROCm LLM <-> ComfyUI Wan 2.1 <-> CPU TTS/FFmpeg）",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("status", help="探测 12GB 显存生态与自适应 Wan 2.1 推荐档位")

    p_plan = sub.add_parser("plan", help="生成四阶段零显存冲突成片接力计划")
    p_plan.add_argument("--topic", required=True, help="视频主题")
    p_plan.add_argument("--language", default="zh-HK", help="语种（默认 zh-HK）")
    p_plan.add_argument("--tier", default="auto", help="Wan 2.1 档位（auto/S0/S1/S2/S3/pil）")
    p_plan.add_argument("--shots", type=int, default=3, help="镜头数（1..8）")
    p_plan.add_argument("--no-persist", action="store_true", help="仅输出计划，不落盘")

    sub.add_parser("release", help="向本地 ComfyUI 发送无损 /free 显存释放指令")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "status"

    if cmd == "status":
        print(json.dumps(probe_vram_ecosystem(ws), ensure_ascii=False, indent=2))
        return 0
    if cmd == "plan":
        plan = build_vram_relay_plan(
            ws,
            topic=args.topic,
            language=args.language,
            target_tier=args.tier,
            shot_count=args.shots,
            persist=not args.no_persist,
        )
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0
    if cmd == "release":
        print(json.dumps(release_comfyui_vram(), ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
