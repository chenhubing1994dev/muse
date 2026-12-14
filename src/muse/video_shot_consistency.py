"""Shot visual signature and consistency evaluation extracted from muse.video_production_templates."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
import re
from pathlib import Path
from typing import Any, Sequence


def _sha256_file_optional(path: str | Path | None) -> str | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    with p.open("rb") as f:
        if hasattr(hashlib, "file_digest"):
            return hashlib.file_digest(f, "sha256").hexdigest()
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()

def _image_visual_signature(image_path: Path) -> dict[str, Any]:
    from PIL import Image, ImageStat

    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        native_sig = None
        try:
            from muse.fascon_core import rgb_visual_signature_fascon

            native_sig = rgb_visual_signature_fascon(rgb)
        except Exception:
            native_sig = None
        if native_sig is not None:
            mean_r, mean_g, mean_b = [round(float(x), 3) for x in native_sig["mean_rgb"]]
            std_r, std_g, std_b = [round(float(x), 3) for x in native_sig["std_rgb"]]
            binned = native_sig["color_hist_48"]
        else:
            stat = ImageStat.Stat(rgb)
            mean_r, mean_g, mean_b = [round(float(x), 3) for x in stat.mean]
            std_r, std_g, std_b = [round(float(x), 3) for x in stat.stddev]
            # Coarse 16-bin per-channel normalized color histogram for style similarity
            hist = rgb.histogram()
            binned = []
            total_px = float(max(1, w * h))
            for ch in range(3):
                ch_hist = hist[ch * 256 : (ch + 1) * 256]
                for b in range(16):
                    binned.append(sum(ch_hist[b * 16 : (b + 1) * 16]) / total_px)
        luma = 0.299 * mean_r + 0.587 * mean_g + 0.114 * mean_b
        contrast = (std_r + std_g + std_b) / 3.0
        return {
            "width": w,
            "height": h,
            "aspect_ratio": round(w / max(1, h), 4),
            "mean_rgb": [mean_r, mean_g, mean_b],
            "mean_luma": round(luma, 3),
            "contrast_std": round(contrast, 3),
            "color_hist_48": binned,
            "sha256": _sha256_file_optional(image_path),
        }

def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))

def _prompt_tokens(prompt: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9_\u4e00-\u9fff]{2,}", (prompt or "").lower())}

def evaluate_shot_consistency(shot_items: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate reproducible visual, lighting, framing, and prompt-anchor continuity across shots.

    Each item in ``shot_items`` should provide ``scene_id`` and either ``image_path`` (PNG/JPG plate or frame)
    and optional ``prompt`` / ``consistency_anchors``.
    """
    def _analyze_item(item: dict[str, Any]) -> dict[str, Any]:
        sid = str(item.get("scene_id") or "")
        img_raw = item.get("image_path")
        sig: dict[str, Any] = {
            "scene_id": sid,
            "prompt": str(item.get("prompt") or ""),
            "anchors": dict(item.get("consistency_anchors") or {}),
            "image_analyzed": False,
        }
        if img_raw and Path(img_raw).is_file():
            sig.update(_image_visual_signature(Path(img_raw)))
            sig["image_analyzed"] = True
        return sig

    if len(shot_items) >= 3:
        max_workers = min(6, len(shot_items))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            signatures = list(pool.map(_analyze_item, shot_items))
    else:
        signatures = [_analyze_item(item) for item in shot_items]

    if len(signatures) < 2:
        return {
            "shot_count": len(signatures),
            "overall_score": 1.0 if signatures else 0.0,
            "dimensions": {
                "color_style_score": 1.0 if signatures else 0.0,
                "lighting_score": 1.0 if signatures else 0.0,
                "framing_resolution_score": 1.0 if signatures else 0.0,
                "prompt_anchor_score": 1.0 if signatures else 0.0,
            },
            "adjacent_pairs": [],
            "issues": [] if signatures else ["no_shots_provided"],
        }

    pairs: list[dict[str, Any]] = []
    color_scores: list[float] = []
    lighting_scores: list[float] = []
    framing_scores: list[float] = []
    anchor_scores: list[float] = []
    issues: list[str] = []

    for a, b in zip(signatures, signatures[1:]):
        if a["image_analyzed"] and b["image_analyzed"]:
            color_sim = round(_cosine_similarity(a["color_hist_48"], b["color_hist_48"]), 4)
            luma_delta = abs(a["mean_luma"] - b["mean_luma"])
            light_sim = round(max(0.0, 1.0 - (luma_delta / 128.0)), 4)
            same_res = (a["width"] == b["width"] and a["height"] == b["height"])
            ar_delta = abs(a["aspect_ratio"] - b["aspect_ratio"])
            frame_sim = 1.0 if same_res else round(max(0.0, 1.0 - ar_delta), 4)
        else:
            color_sim, light_sim, frame_sim = 0.0, 0.0, 0.0
            luma_delta = None
            issues.append(f"missing_visual_frame:{a['scene_id']}->{b['scene_id']}")

        # Anchor / prompt continuity
        if a["anchors"] and b["anchors"]:
            shared_keys = set(a["anchors"]) | set(b["anchors"])
            matched = sum(1 for k in shared_keys if a["anchors"].get(k) == b["anchors"].get(k))
            anchor_sim = round(matched / max(1, len(shared_keys)), 4)
        else:
            ta, tb = _prompt_tokens(a["prompt"]), _prompt_tokens(b["prompt"])
            anchor_sim = round(len(ta & tb) / max(1, len(ta | tb)), 4) if (ta or tb) else 0.5

        color_scores.append(color_sim)
        lighting_scores.append(light_sim)
        framing_scores.append(frame_sim)
        anchor_scores.append(anchor_sim)
        if color_sim < 0.55:
            issues.append(f"color_style_drift:{a['scene_id']}->{b['scene_id']}")
        if light_sim < 0.60:
            issues.append(f"lighting_jump:{a['scene_id']}->{b['scene_id']}")
        if frame_sim < 1.0:
            issues.append(f"resolution_mismatch:{a['scene_id']}->{b['scene_id']}")

        pairs.append({
            "from_scene": a["scene_id"],
            "to_scene": b["scene_id"],
            "color_style_similarity": color_sim,
            "lighting_consistency": light_sim,
            "luma_delta": round(luma_delta, 3) if luma_delta is not None else None,
            "framing_resolution_score": frame_sim,
            "prompt_anchor_score": anchor_sim,
        })

    avg = lambda vals: round(sum(vals) / max(1, len(vals)), 4)
    dims = {
        "color_style_score": avg(color_scores),
        "lighting_score": avg(lighting_scores),
        "framing_resolution_score": avg(framing_scores),
        "prompt_anchor_score": avg(anchor_scores),
    }
    overall = round(
        0.35 * dims["color_style_score"]
        + 0.30 * dims["lighting_score"]
        + 0.20 * dims["framing_resolution_score"]
        + 0.15 * dims["prompt_anchor_score"],
        4,
    )
    return {
        "shot_count": len(signatures),
        "overall_score": overall,
        "dimensions": dims,
        "adjacent_pairs": pairs,
        "issues": issues,
        "per_shot_metrics": [
            {
                "scene_id": s["scene_id"],
                "image_analyzed": s["image_analyzed"],
                "width": s.get("width"),
                "height": s.get("height"),
                "mean_luma": s.get("mean_luma"),
                "contrast_std": s.get("contrast_std"),
                "sha256": s.get("sha256"),
            }
            for s in signatures
        ],
    }

def compare_shot_rework_consistency(
    before_shots: Sequence[dict[str, Any]],
    after_shots: Sequence[dict[str, Any]],
    *,
    reworked_scene_id: str,
) -> dict[str, Any]:
    """Compare shot continuity and SHA-256 invariance before and after single-shot rework."""
    before_eval = evaluate_shot_consistency(before_shots)
    after_eval = evaluate_shot_consistency(after_shots)
    before_sha = {
        str(s.get("scene_id")): s.get("shot_sha256") or _sha256_file_optional(s.get("image_path"))
        for s in before_shots
    }
    after_sha = {
        str(s.get("scene_id")): s.get("shot_sha256") or _sha256_file_optional(s.get("image_path"))
        for s in after_shots
    }
    untouched_preserved: dict[str, bool] = {}
    for sid, old_h in before_sha.items():
        if sid == reworked_scene_id:
            continue
        untouched_preserved[sid] = (old_h is not None and old_h == after_sha.get(sid))
    return {
        "reworked_scene_id": reworked_scene_id,
        "before_overall_score": before_eval["overall_score"],
        "after_overall_score": after_eval["overall_score"],
        "score_delta": round(after_eval["overall_score"] - before_eval["overall_score"], 4),
        "reworked_scene_changed": before_sha.get(reworked_scene_id) != after_sha.get(reworked_scene_id),
        "untouched_shots_sha256_preserved": untouched_preserved,
        "all_untouched_preserved": all(untouched_preserved.values()) if untouched_preserved else True,
        "before": before_eval,
        "after": after_eval,
    }
