"""ComfyUI & Wan 2.1 workflow builder, validator, execution verifier, and launcher."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from muse.process_utils import no_console_window_kwargs


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_comfyui_shot_source(endpoint: str = "http://127.0.0.1:8188", *, timeout_seconds: float = 2.0) -> dict[str, Any]:
    """Read-only loopback probe for local ComfyUI (:8188) availability and installed checkpoints."""
    import urllib.error
    import urllib.parse
    import urllib.request

    parsed = urllib.parse.urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("ComfyUI endpoint must be loopback http://127.0.0.1 or http://localhost")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = endpoint.rstrip("/")
    probed_at = datetime.now(timezone.utc).isoformat()
    try:
        with opener.open(f"{base}/system_stats", timeout=timeout_seconds) as resp:
            stats = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        return {
            "online": False,
            "api_health": "offline",
            "probed_at": probed_at,
            "version": None,
            "checkpoints": [],
            "model_status": "offline",
            "active_queue_running": 0,
            "active_queue_pending": 0,
            "gpu_device": None,
            "vram_total_bytes": None,
            "vram_used_bytes": None,
            "vram_free_bytes": None,
            "ready_for_diffusion": False,
            "blocker_code": "comfyui_offline",
            "actionable_hint": f"Start local ComfyUI service on {base} or use shot_source='pil'.",
            "error": f"{type(exc).__name__}: {exc}",
        }

    version = None
    sys_info = stats.get("system") if isinstance(stats, dict) else None
    if isinstance(sys_info, dict) and isinstance(sys_info.get("comfyui_version"), str):
        version = sys_info["comfyui_version"]

    gpu_device = None
    vram_free_bytes = None
    vram_total_bytes = None
    vram_used_bytes = None
    devices = stats.get("devices") if isinstance(stats, dict) else None
    if isinstance(devices, list) and devices and isinstance(devices[0], dict):
        gpu_device = str(devices[0].get("name") or "") or None
        raw_free = devices[0].get("vram_free")
        raw_total = devices[0].get("vram_total")
        if isinstance(raw_free, int) and raw_free >= 0:
            vram_free_bytes = raw_free
        if isinstance(raw_total, int) and raw_total >= 0:
            vram_total_bytes = raw_total
        if vram_total_bytes is not None and vram_free_bytes is not None:
            vram_used_bytes = max(0, vram_total_bytes - vram_free_bytes)

    active_queue_running = 0
    active_queue_pending = 0
    try:
        with opener.open(f"{base}/queue", timeout=timeout_seconds) as resp:
            qdata = json.loads(resp.read(128 * 1024).decode("utf-8", errors="replace"))
        if isinstance(qdata, dict):
            active_queue_running = len(qdata.get("queue_running") or [])
            active_queue_pending = len(qdata.get("queue_pending") or [])
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    def _probe_loader_list(node_name: str, field_name: str) -> list[str]:
        try:
            with opener.open(f"{base}/object_info/{node_name}", timeout=timeout_seconds) as resp:
                info = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
            raw = (
                info.get(node_name, {})
                .get("input", {})
                .get("required", {})
                .get(field_name, [[]])
            )
            if isinstance(raw, list) and raw and isinstance(raw[0], list):
                return [str(c) for c in raw[0] if isinstance(c, str) and c.strip()]
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
            pass
        return []

    checkpoints = _probe_loader_list("CheckpointLoaderSimple", "ckpt_name")
    diffusion_models = _probe_loader_list("UNETLoader", "unet_name")
    text_encoders = _probe_loader_list("CLIPLoader", "clip_name")
    vaes = [v for v in _probe_loader_list("VAELoader", "vae_name") if v.endswith((".safetensors", ".pt", ".pth", ".ckpt"))]

    wan21_ready = bool(diffusion_models and text_encoders and vaes)
    ready = bool(checkpoints) or wan21_ready
    pipeline_mode = "checkpoint" if checkpoints else ("wan21_split" if wan21_ready else None)
    model_status = (
        "checkpoint_ready" if checkpoints else ("wan21_split_ready" if wan21_ready else "no_models_installed")
    )
    return {
        "online": True,
        "api_health": "healthy" if ready else "degraded",
        "probed_at": probed_at,
        "version": version,
        "checkpoints": checkpoints,
        "diffusion_models": diffusion_models,
        "text_encoders": text_encoders,
        "vaes": vaes,
        "pipeline_mode": pipeline_mode,
        "model_status": model_status,
        "active_queue_running": active_queue_running,
        "active_queue_pending": active_queue_pending,
        "gpu_device": gpu_device,
        "vram_total_bytes": vram_total_bytes,
        "vram_used_bytes": vram_used_bytes,
        "vram_free_bytes": vram_free_bytes,
        "ready_for_diffusion": ready,
        "blocker_code": None if ready else "no_checkpoints_installed",
        "actionable_hint": (
            None
            if ready
            else "ComfyUI is online but checkpoints/ and split diffusion_models/text_encoders/vae are empty; place a ROCm-compatible .safetensors model into ComfyUI/models/checkpoints (or diffusion_models+text_encoders+vae) and refresh."
        ),
        "error": None,
    }



WAN21_QUALITY_TIERS: dict[str, dict[str, Any]] = {
    "S0": {
        "tier": "S0",
        "label": "smoke_5f_480x320",
        "width": 480,
        "height": 320,
        "num_frames": 5,
        "fps": 8,
        "steps": 8,
        "cfg": 5.0,
        "tile_size": 256,
        "overlap": 64,
        "temporal_size": 8,
        "temporal_overlap": 4,
        "timeout_seconds": 240.0,
        "cpu_vae_recommended": True,
    },
    "S1": {
        "tier": "S1",
        "label": "short_17f_480x320",
        "width": 480,
        "height": 320,
        "num_frames": 17,
        "fps": 8,
        "steps": 8,
        "cfg": 5.0,
        "tile_size": 256,
        "overlap": 64,
        "temporal_size": 8,
        "temporal_overlap": 4,
        "timeout_seconds": 480.0,
        "cpu_vae_recommended": True,
    },
    "S2": {
        "tier": "S2",
        "label": "long_33f_480x320",
        "width": 480,
        "height": 320,
        "num_frames": 33,
        "fps": 8,
        "steps": 8,
        "cfg": 5.0,
        "tile_size": 256,
        "overlap": 64,
        "temporal_size": 8,
        "temporal_overlap": 4,
        "timeout_seconds": 900.0,
        "cpu_vae_recommended": True,
    },
    "S3": {
        "tier": "S3",
        "label": "native_480p_17f_832x480",
        "width": 832,
        "height": 480,
        "num_frames": 17,
        "fps": 16,
        "steps": 8,
        "cfg": 5.0,
        "tile_size": 256,
        "overlap": 64,
        "temporal_size": 8,
        "temporal_overlap": 4,
        "timeout_seconds": 1200.0,
        "cpu_vae_recommended": True,
    },
}


def resolve_wan21_tier_spec(
    tier: str,
    *,
    width: int | None = None,
    height: int | None = None,
    portrait: bool = False,
) -> dict[str, Any]:
    """Resolve a hardware-verified Wan 2.1 quality tier (S0-S3), preserving portrait orientation if requested."""
    key = str(tier or "").strip().upper()
    if key not in WAN21_QUALITY_TIERS:
        valid = ", ".join(sorted(WAN21_QUALITY_TIERS))
        raise ValueError(f"Unknown Wan 2.1 tier {tier!r}; expected one of: {valid}")
    spec = dict(WAN21_QUALITY_TIERS[key])
    is_portrait = bool(portrait)
    if width is not None and height is not None and int(width) < int(height):
        is_portrait = True
    if is_portrait and spec["width"] > spec["height"]:
        spec["width"], spec["height"] = spec["height"], spec["width"]
    spec["orientation"] = "portrait" if spec["width"] < spec["height"] else "landscape"
    return spec


def build_wan21_workflow(
    *,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    num_frames: int,
    diffusion_model: str,
    text_encoder: str,
    vae: str,
    steps: int = 8,
    cfg: float = 5.0,
    tile_size: int = 256,
    overlap: int = 64,
    temporal_size: int = 8,
    temporal_overlap: int = 4,
    clip_device: str = "default",
    tier: str | None = None,
    seed: int | None = None,
    filename_prefix: str = "muse_wan21_shot",
) -> tuple[dict[str, Any], set[str]]:
    """Construct a split-weight Wan 2.1 ComfyUI workflow with mandatory VAEDecodeTiled for num_frames > 1."""
    if tier is not None:
        spec = resolve_wan21_tier_spec(tier, width=width, height=height)
        gen_w, gen_h = int(spec["width"]), int(spec["height"])
    else:
        aspect_landscape = width >= height
        gen_w, gen_h = (480, 320) if aspect_landscape else (320, 480)
    frames = max(1, int(num_frames))
    use_tiled_vae = frames > 1
    vae_node: dict[str, Any] = (
        {
            "class_type": "VAEDecodeTiled",
            "inputs": {
                "samples": ["8", 0],
                "vae": ["4", 0],
                "tile_size": int(tile_size),
                "overlap": int(overlap),
                "temporal_size": int(temporal_size),
                "temporal_overlap": int(temporal_overlap),
            },
        }
        if use_tiled_vae
        else {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["4", 0]}}
    )
    resolved_seed = abs(hash(prompt)) % (2**31 - 1) if seed is None else int(seed)
    workflow: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": diffusion_model, "weight_dtype": "default"}},
        "2": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": text_encoder, "type": "wan", "device": clip_device}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt[:400], "clip": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt[:300], "clip": ["3", 0]}},
        "7": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": gen_w, "height": gen_h, "length": frames, "batch_size": 1}},
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "seed": resolved_seed,
                "steps": int(steps),
                "cfg": float(cfg),
                "sampler_name": "uni_pc",
                "scheduler": "simple",
                "denoise": 1.0,
                "model": ["2", 0],
                "positive": ["5", 0],
                "negative": ["6", 0],
                "latent_image": ["7", 0],
            },
        },
        "9": vae_node,
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": str(filename_prefix), "images": ["9", 0]}},
    }
    allowlist = {
        "UNETLoader", "ModelSamplingSD3", "CLIPLoader", "VAELoader",
        "CLIPTextEncode", "EmptyHunyuanLatentVideo", "KSampler",
        "VAEDecode", "VAEDecodeTiled", "SaveImage",
    }
    return workflow, allowlist


def build_wan21_workflow_for_tier(
    tier: str,
    *,
    prompt: str,
    negative_prompt: str = "",
    diffusion_model: str,
    text_encoder: str,
    vae: str,
    portrait: bool = False,
    seed: int | None = None,
    clip_device: str = "default",
    filename_prefix: str | None = None,
) -> tuple[dict[str, Any], set[str], dict[str, Any]]:
    """Build and validate a Wan 2.1 workflow from a hardware-verified S0-S3 tier preset."""
    spec = resolve_wan21_tier_spec(tier, portrait=portrait)
    prefix = filename_prefix or f"muse_wan21_{spec['tier'].lower()}"
    workflow, allowlist = build_wan21_workflow(
        prompt=prompt,
        negative_prompt=negative_prompt,
        width=int(spec["width"]),
        height=int(spec["height"]),
        num_frames=int(spec["num_frames"]),
        diffusion_model=diffusion_model,
        text_encoder=text_encoder,
        vae=vae,
        steps=int(spec["steps"]),
        cfg=float(spec["cfg"]),
        tile_size=int(spec["tile_size"]),
        overlap=int(spec["overlap"]),
        temporal_size=int(spec["temporal_size"]),
        temporal_overlap=int(spec["temporal_overlap"]),
        clip_device=clip_device,
        tier=spec["tier"],
        seed=seed,
        filename_prefix=prefix,
    )
    return workflow, allowlist, spec



def validate_wan21_workflow(
    workflow: dict[str, Any],
    *,
    target_frames: int,
    allowed_nodes: set[str] | None = None,
) -> dict[str, Any]:
    """Validate Wan 2.1 workflow structure, node allowlist, frame count, and mandatory VAEDecodeTiled policy."""
    errors: list[str] = []
    if not isinstance(workflow, dict) or not workflow:
        return {"valid": False, "vae_node": None, "errors": ["workflow must be a non-empty dict"]}

    class_types: dict[str, str] = {}
    for nid, node in workflow.items():
        if not isinstance(node, dict) or not node.get("class_type"):
            errors.append(f"node {nid} missing class_type")
            continue
        ct = str(node["class_type"])
        class_types[str(nid)] = ct
        if allowed_nodes is not None and ct not in allowed_nodes:
            errors.append(f"node {nid} uses disallowed class_type {ct!r}")

    present_types = set(class_types.values())
    for req in ("UNETLoader", "CLIPLoader", "VAELoader", "EmptyHunyuanLatentVideo", "KSampler", "SaveImage"):
        if req not in present_types:
            errors.append(f"missing required node class_type: {req}")

    latent_nodes = [n for n in workflow.values() if isinstance(n, dict) and n.get("class_type") == "EmptyHunyuanLatentVideo"]
    if latent_nodes:
        length = int((latent_nodes[0].get("inputs") or {}).get("length") or 0)
        if length != int(target_frames):
            errors.append(f"EmptyHunyuanLatentVideo length ({length}) != target_frames ({target_frames})")

    expected_vae = "VAEDecodeTiled" if int(target_frames) > 1 else "VAEDecode"
    vae_nodes = [n for n in workflow.values() if isinstance(n, dict) and n.get("class_type") in {"VAEDecode", "VAEDecodeTiled"}]
    actual_vae = str(vae_nodes[0]["class_type"]) if vae_nodes else None
    if int(target_frames) > 1 and actual_vae != "VAEDecodeTiled":
        errors.append(f"multi-frame generation (target_frames={target_frames}) requires VAEDecodeTiled, got {actual_vae!r}")
    elif not vae_nodes:
        errors.append("missing VAE decode node")

    if actual_vae == "VAEDecodeTiled" and vae_nodes:
        inp = vae_nodes[0].get("inputs") or {}
        ts = int(inp.get("tile_size") or 0)
        ov = int(inp.get("overlap") or 0)
        tm = int(inp.get("temporal_size") or 0)
        tov = int(inp.get("temporal_overlap") or 0)
        if ts < 64:
            errors.append(f"VAEDecodeTiled tile_size too small: {ts}")
        if ov < 0 or ov >= ts:
            errors.append(f"VAEDecodeTiled overlap ({ov}) must be in [0, tile_size={ts})")
        if tm < 4:
            errors.append(f"VAEDecodeTiled temporal_size too small: {tm}")
        if tov < 0 or tov >= tm:
            errors.append(f"VAEDecodeTiled temporal_overlap ({tov}) must be in [0, temporal_size={tm})")

    return {
        "valid": len(errors) == 0,
        "target_frames": int(target_frames),
        "expected_vae_node": expected_vae,
        "vae_node": actual_vae,
        "node_count": len(workflow),
        "errors": errors,
    }



def verify_wan21_execution_record(
    history_entry: dict[str, Any],
    *,
    expected_vae_node: str = "VAEDecodeTiled",
    expected_prompt_id: str | None = None,
    expected_workflow_sha256: str | None = None,
    expected_models: dict[str, str] | None = None,
    expected_frames: int | None = None,
    actual_frames: int | None = None,
    output_path: str | Path | None = None,
    expected_output_sha256: str | None = None,
) -> dict[str, Any]:
    """Verify from a ComfyUI history record that execution succeeded and the expected VAE node actually ran."""
    if not isinstance(history_entry, dict):
        return {
            "verified": False,
            "vae_node_executed": False,
            "error_message": "history entry is not a dict",
            "rejection_reasons": ["history_not_dict"],
            "runtime_verified_eligible": False,
        }

    rejection_reasons: list[str] = []
    status = history_entry.get("status") if isinstance(history_entry.get("status"), dict) else {}
    status_str = str(status.get("status_str") or "").lower()
    completed = bool(status.get("completed", False))
    messages = status.get("messages") if isinstance(status.get("messages"), list) else []

    error_message: str | None = None
    for msg in messages:
        if isinstance(msg, (list, tuple)) and len(msg) >= 2 and msg[0] == "execution_error":
            detail = msg[1] if isinstance(msg[1], dict) else {"raw": str(msg[1])}
            error_message = str(detail.get("exception_message") or detail.get("message") or detail)
            rejection_reasons.append(f"execution_error:{error_message}")
            break

    prompt_tuple = history_entry.get("prompt")
    prompt_id = ""
    if isinstance(prompt_tuple, (list, tuple)) and len(prompt_tuple) >= 2 and isinstance(prompt_tuple[1], str):
        prompt_id = prompt_tuple[1].strip()
    elif isinstance(history_entry.get("prompt_id"), str):
        prompt_id = str(history_entry.get("prompt_id")).strip()

    if expected_prompt_id is not None:
        exp_pid = str(expected_prompt_id).strip()
        if not exp_pid or prompt_id != exp_pid:
            rejection_reasons.append(f"prompt_id_mismatch:{prompt_id!r}!={exp_pid!r}")
    if prompt_id and any(prompt_id.lower().startswith(p) for p in ("fake", "mock", "dummy", "forged")):
        rejection_reasons.append(f"forged_prompt_id:{prompt_id}")

    wf_graph = prompt_tuple[2] if isinstance(prompt_tuple, (list, tuple)) and len(prompt_tuple) >= 3 and isinstance(prompt_tuple[2], dict) else {}
    workflow_sha256 = hashlib.sha256(
        json.dumps(wf_graph, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest() if wf_graph else None

    if expected_workflow_sha256 is not None and workflow_sha256 != str(expected_workflow_sha256).strip().lower():
        rejection_reasons.append("workflow_sha256_mismatch")

    vae_in_graph = any(
        isinstance(n, dict) and n.get("class_type") == expected_vae_node
        for n in wf_graph.values()
    )
    if not vae_in_graph:
        rejection_reasons.append(f"missing_expected_vae:{expected_vae_node}")

    if expected_models:
        model_map = {
            "diffusion_model": ("UNETLoader", "unet_name"),
            "text_encoder": ("CLIPLoader", "clip_name"),
            "vae": ("VAELoader", "vae_name"),
        }
        for key, exp_val in expected_models.items():
            spec = model_map.get(key)
            if not spec:
                continue
            ct, field = spec
            matched_node = next(
                (n for n in wf_graph.values() if isinstance(n, dict) and n.get("class_type") == ct),
                None,
            )
            actual_val = str((matched_node.get("inputs") or {}).get(field) or "") if matched_node else ""
            if actual_val != str(exp_val):
                rejection_reasons.append(f"model_mismatch:{key}:{actual_val!r}!={exp_val!r}")

    if expected_frames is not None:
        latent_node = next(
            (n for n in wf_graph.values() if isinstance(n, dict) and n.get("class_type") == "EmptyHunyuanLatentVideo"),
            None,
        )
        wf_frames = int((latent_node.get("inputs") or {}).get("length") or 0) if latent_node else 0
        if wf_frames != int(expected_frames):
            rejection_reasons.append(f"workflow_frames_mismatch:{wf_frames}!={expected_frames}")
        if actual_frames is not None and int(actual_frames) != int(expected_frames):
            rejection_reasons.append(f"actual_frames_mismatch:{actual_frames}!={expected_frames}")

    actual_output_sha256: str | None = None
    output_verified = False
    if output_path is not None:
        op = Path(output_path)
        if not op.is_file() or op.stat().st_size == 0:
            rejection_reasons.append("output_file_missing_or_empty")
        else:
            h = hashlib.sha256()
            with op.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            actual_output_sha256 = h.hexdigest()
            if expected_output_sha256 is not None and actual_output_sha256 != str(expected_output_sha256).strip().lower():
                rejection_reasons.append("output_sha256_mismatch")
            else:
                output_verified = True
    elif expected_output_sha256 is not None:
        rejection_reasons.append("output_path_required_for_sha256_check")

    outputs = history_entry.get("outputs") if isinstance(history_entry.get("outputs"), dict) else {}
    has_media_output = any(
        isinstance(node_out, dict) and (bool(node_out.get("images")) or bool(node_out.get("gifs")) or bool(node_out.get("videos")))
        for node_out in outputs.values()
    )
    if status_str != "success":
        rejection_reasons.append(f"status_not_success:{status_str or 'unknown'}")
    if not completed:
        rejection_reasons.append("not_completed")
    if not has_media_output:
        rejection_reasons.append("no_media_output")

    succeeded = (status_str == "success") and completed and (error_message is None) and has_media_output
    vae_executed = succeeded and vae_in_graph and (len(rejection_reasons) == 0)
    return {
        "verified": vae_executed,
        "status_str": status_str or "unknown",
        "completed": completed,
        "has_media_output": has_media_output,
        "vae_in_workflow_graph": vae_in_graph,
        "vae_node_executed": vae_executed,
        "expected_vae_node": expected_vae_node,
        "prompt_id": prompt_id or None,
        "workflow_sha256": workflow_sha256,
        "output_sha256": actual_output_sha256,
        "runtime_verified_eligible": bool(vae_executed and output_verified and bool(prompt_id)),
        "rejection_reasons": rejection_reasons,
        "error_message": error_message,
    }



def _render_scene_via_comfyui(
    output_png: Path,
    *,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    timeout_seconds: float = 60.0,
    wan21_num_frames: int = 1,
    wan21_tier: str | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> Path:
    """Attempt to render one scene plate via local ComfyUI (:8188); raises on any failure for clean fallback."""
    if comfyui_shot_renderer is not None:
        produced = Path(
            comfyui_shot_renderer(
                output_png=output_png,
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                endpoint=endpoint,
            )
        )
        if not produced.is_file() or produced.stat().st_size == 0:
            raise RuntimeError("comfyui_shot_renderer did not produce a valid image file")
        return produced

    ocv_mod = sys.modules.get("muse.one_click_video")
    probe_fn = getattr(ocv_mod, "probe_comfyui_shot_source", probe_comfyui_shot_source)
    probe = probe_fn(endpoint, timeout_seconds=min(3.0, timeout_seconds))
    if not probe.get("online"):
        raise RuntimeError(f"ComfyUI offline at {endpoint}: {probe.get('error')}")
    checkpoints = probe.get("checkpoints") or []
    diffusion_models = probe.get("diffusion_models") or []
    text_encoders = probe.get("text_encoders") or []
    vaes = probe.get("vaes") or []
    pipeline_mode = probe.get("pipeline_mode")
    if not checkpoints and not (diffusion_models and text_encoders and vaes):
        hint = probe.get("actionable_hint") or "install a checkpoint in ComfyUI/models/checkpoints"
        raise RuntimeError(f"ComfyUI online ({probe.get('version')}) but no checkpoints installed in CheckpointLoaderSimple: {hint}")

    import time
    import urllib.parse
    import urllib.request
    from PIL import Image

    from muse.video_engines import ComfyUIClient

    if checkpoints:
        gen_w = max(512, min(1024, (width // 64) * 64))
        gen_h = max(512, min(1024, (height // 64) * 64))
        workflow = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoints[0]}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt[:400], "clip": ["1", 1]}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt[:300], "clip": ["1", 1]}},
            "4": {"class_type": "EmptyLatentImage", "inputs": {"width": gen_w, "height": gen_h, "batch_size": 1}},
            "5": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": abs(hash(prompt)) % (2**31 - 1),
                    "steps": 12,
                    "cfg": 6.5,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["1", 0],
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "latent_image": ["4", 0],
                },
            },
            "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
            "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "muse_shot", "images": ["6", 0]}},
        }
        allowlist = {"CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"}
    else:
        # Split-weight Wan 2.1 (UNETLoader + CLIPLoader(type="wan") + VAELoader)
        if wan21_tier is not None:
            tier_spec = resolve_wan21_tier_spec(wan21_tier, width=width, height=height)
            num_frames = int(tier_spec["num_frames"])
            workflow, allowlist = build_wan21_workflow(
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                num_frames=num_frames,
                diffusion_model=diffusion_models[0],
                text_encoder=text_encoders[0],
                vae=vaes[0],
                steps=int(tier_spec["steps"]),
                cfg=float(tier_spec["cfg"]),
                tile_size=int(tier_spec["tile_size"]),
                overlap=int(tier_spec["overlap"]),
                temporal_size=int(tier_spec["temporal_size"]),
                temporal_overlap=int(tier_spec["temporal_overlap"]),
                tier=tier_spec["tier"],
            )
            timeout_seconds = max(float(timeout_seconds), float(tier_spec["timeout_seconds"]))
        else:
            num_frames = max(1, int(wan21_num_frames))
            workflow, allowlist = build_wan21_workflow(
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                num_frames=num_frames,
                diffusion_model=diffusion_models[0],
                text_encoder=text_encoders[0],
                vae=vaes[0],
            )
            timeout_seconds = max(float(timeout_seconds), 120.0 if num_frames == 1 else 360.0)
        wf_check = validate_wan21_workflow(workflow, target_frames=num_frames, allowed_nodes=allowlist)
        if not wf_check["valid"]:
            raise RuntimeError(f"Wan 2.1 workflow validation failed: {wf_check['errors']}")
    client = ComfyUIClient(endpoint=endpoint, timeout_seconds=min(15.0, timeout_seconds))
    queued = client.submit_workflow(workflow, node_allowlist=allowlist, approved=True)
    prompt_id = queued["prompt_id"]
    deadline = time.monotonic() + timeout_seconds
    image_meta: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        if cancel_check is not None and cancel_check():
            try:
                opener_int = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                req_int = urllib.request.Request(f"{endpoint.rstrip('/')}/interrupt", data=b"{}", method="POST")
                opener_int.open(req_int, timeout=2)
            except Exception as exc:
                from muse.error_journal import record_suppressed_error

                record_suppressed_error(
                    "one_click_video._render_scene_via_comfyui.interrupt",
                    exc,
                    context={"prompt_id": prompt_id},
                )
            raise InterruptedError(f"ComfyUI prompt {prompt_id} cancelled by caller")
        hist = client.history(prompt_id)
        entry = hist.get(prompt_id) if isinstance(hist, dict) else None
        if isinstance(entry, dict):
            status_obj = entry.get("status") if isinstance(entry.get("status"), dict) else {}
            if str(status_obj.get("status_str") or "").lower() == "error":
                err_msg = "ComfyUI execution_error"
                for msg in (status_obj.get("messages") or []):
                    if isinstance(msg, (list, tuple)) and len(msg) >= 2 and msg[0] == "execution_error":
                        detail = msg[1] if isinstance(msg[1], dict) else {"raw": str(msg[1])}
                        err_msg = str(detail.get("exception_message") or detail.get("message") or detail)
                        break
                raise RuntimeError(f"ComfyUI prompt {prompt_id} failed: {err_msg}")
            outputs = entry.get("outputs")
            if isinstance(outputs, dict):
                for node_out in outputs.values():
                    images = node_out.get("images") if isinstance(node_out, dict) else None
                    if isinstance(images, list) and images and isinstance(images[0], dict):
                        image_meta = images[0]
                        break
        if image_meta is not None:
            break
        time.sleep(0.5)
    if image_meta is None:
        raise TimeoutError(f"ComfyUI prompt {prompt_id} did not finish within {timeout_seconds}s")

    query = urllib.parse.urlencode({
        "filename": image_meta["filename"],
        "subfolder": image_meta.get("subfolder", ""),
        "type": image_meta.get("type", "output"),
    })
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"{endpoint.rstrip('/')}/view?{query}", timeout=15) as resp:
        raw_bytes = resp.read(25 * 1024 * 1024)
    if not raw_bytes:
        raise RuntimeError(f"ComfyUI prompt {prompt_id} returned empty image payload")
    output_png.parent.mkdir(parents=True, exist_ok=True)
    raw_tmp = output_png.with_suffix(".raw.png")
    raw_tmp.write_bytes(raw_bytes)
    with Image.open(raw_tmp) as img:
        img.convert("RGB").resize((width, height)).save(output_png, format="PNG")
    raw_tmp.unlink(missing_ok=True)
    return output_png



def resolve_comfyui_portable_launch_spec(
    comfyui_root: str | Path | None = None,
    *,
    port: int = 8188,
    cpu_vae: bool = False,
) -> dict[str, Any]:
    """Locate local ComfyUI portable installation and build safe Windows/ROCm launch arguments."""
    candidates: list[Path] = []
    if comfyui_root is not None:
        candidates.append(Path(comfyui_root).expanduser())
    env_root = os.environ.get("MUSE_COMFYUI_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root).expanduser())
    candidates.extend([
        Path(r"D:\AI\ComfyUI-Rinsei\portable\ComfyUI_windows_portable"),
        Path(r"D:\ComfyUI\ComfyUI_windows_portable"),
        Path(r"C:\ComfyUI\ComfyUI_windows_portable"),
    ])
    for root in candidates:
        py_exe = root / "python_embeded" / "python.exe"
        main_py = root / "ComfyUI" / "main.py"
        if py_exe.is_file() and main_py.is_file():
            args = [
                str(py_exe),
                "-s",
                str(main_py),
                "--windows-standalone-build",
                "--listen",
                "127.0.0.1",
                "--port",
                str(int(port)),
                "--disable-async-offload",
                "--disable-pinned-memory",
            ]
            if cpu_vae:
                args.append("--cpu-vae")
            return {
                "found": True,
                "root": str(root),
                "python_executable": str(py_exe),
                "main_py": str(main_py),
                "command": args,
                "endpoint": f"http://127.0.0.1:{int(port)}",
            }
    return {
        "found": False,
        "searched": [str(c) for c in candidates],
        "endpoint": f"http://127.0.0.1:{int(port)}",
    }



def start_local_comfyui(
    comfyui_root: str | Path | None = None,
    *,
    port: int = 8188,
    wait_seconds: float = 90.0,
    cpu_vae: bool = False,
) -> dict[str, Any]:
    """Start local ComfyUI portable in detached mode with ROCm-safe flags if not already online."""
    import time

    endpoint = f"http://127.0.0.1:{int(port)}"
    probe = probe_comfyui_shot_source(endpoint, timeout_seconds=2.0)
    if probe.get("online"):
        return {"ok": True, "already_running": True, "endpoint": endpoint, "probe": probe}

    spec = resolve_comfyui_portable_launch_spec(comfyui_root, port=port, cpu_vae=cpu_vae)
    if not spec.get("found"):
        return {"ok": False, "error": "comfyui_portable_not_found", **spec}

    log_dir = Path(tempfile.gettempdir())
    out_log = log_dir / f"muse_comfyui_{int(port)}_stdout.log"
    err_log = log_dir / f"muse_comfyui_{int(port)}_stderr.log"
    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    with out_log.open("wb") as out_fh, err_log.open("wb") as err_fh:
        proc = subprocess.Popen(
            spec["command"],
            cwd=spec["root"],
            stdout=out_fh,
            stderr=err_fh,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
        )

    deadline = time.monotonic() + max(5.0, float(wait_seconds))
    while time.monotonic() < deadline:
        time.sleep(2.0)
        probe = probe_comfyui_shot_source(endpoint, timeout_seconds=2.0)
        if probe.get("online"):
            return {
                "ok": True,
                "already_running": False,
                "pid": proc.pid,
                "endpoint": endpoint,
                "stdout_log": str(out_log),
                "stderr_log": str(err_log),
                "probe": probe,
            }
    return {
        "ok": False,
        "error": "comfyui_startup_timeout",
        "pid": proc.pid,
        "endpoint": endpoint,
        "stdout_log": str(out_log),
        "stderr_log": str(err_log),
    }

