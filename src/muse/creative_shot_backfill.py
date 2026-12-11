"""Progressive real-shot backfill & hybrid shot upgrade pipeline for Muse Studio deliveries.

Replaces zero-footage kinetic placeholder clips slot-by-slot as real Wan 2.1 renders
(`wan21_shots/`) or custom/pool footage become available, with optional fast WAV-reusing
dual-aspect video recomposition.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from muse.hashing import sha256_file as _sha256_file

_SLOT_NUM_RE = re.compile(r"(?:^|[_-])(?:shot|clip|scene|ep)?0*(\d{1,2})(?:[_-]|$)", re.IGNORECASE)


def _list_valid_mp4s(directory: Path | None) -> list[Path]:
    if directory is None or not directory.is_dir():
        return []
    return sorted(
        [p for p in directory.glob("*.mp4") if p.is_file() and p.stat().st_size > 1024],
        key=lambda p: p.name.lower(),
    )


def _extract_slot_index(path: Path) -> int | None:
    m = _SLOT_NUM_RE.search(path.stem)
    if not m:
        return None
    try:
        idx = int(m.group(1))
        return idx if idx >= 1 else None
    except ValueError:
        return None


def _rel_display(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path)


def plan_shot_backfill(
    delivery_dir: str | Path,
    *,
    real_shots_dir: str | Path | None = None,
    shot_pool_dir: str | Path | None = None,
    prefer_aspect: str = "landscape",
    write_plan: bool = True,
) -> dict[str, Any]:
    """Compute a deterministic slot-by-slot shot replacement plan mixing real clips and kinetic placeholders."""
    root = Path(delivery_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")

    pack_path = root / "creative_pack.json"
    pack: dict[str, Any] = json.loads(pack_path.read_text(encoding="utf-8-sig")) if pack_path.is_file() else {}
    storyboard = [s for s in (pack.get("visual_storyboard") or []) if isinstance(s, dict)]

    kinetic_mp4s = _list_valid_mp4s(root / "kinetic_shots")
    wan_mp4s = _list_valid_mp4s(root / "wan21_shots")
    custom_mp4s = _list_valid_mp4s(Path(real_shots_dir)) if real_shots_dir else []

    # Optional semantic topic matching from a reusable local shot pool
    pool_mp4s: list[Path] = []
    if shot_pool_dir:
        pool_path = Path(shot_pool_dir)
        if pool_path.is_dir():
            from muse.creative_studio_ops import scan_shot_library, select_shots_for_topic

            topic_text = str(pack.get("topic") or root.name)
            kps = [str(k) for k in (pack.get("key_points") or []) if str(k).strip()]
            catalog = scan_shot_library([pool_path])
            picks = select_shots_for_topic(
                catalog,
                " ".join([topic_text, *kps]),
                count=max(4, len(storyboard) or 4),
                prefer_aspect=prefer_aspect,
            )
            pool_mp4s = [Path(row["path"]) for row in picks if row.get("path") and Path(row["path"]).is_file()]

    # Index Wan 2.1 & custom real shots by explicit slot number (shot_01_*, shot_02_*, ...)
    wan_by_slot: dict[int, Path] = {}
    wan_unindexed: list[Path] = []
    for p in wan_mp4s:
        sidx = _extract_slot_index(p)
        if sidx is not None and sidx not in wan_by_slot:
            wan_by_slot[sidx] = p
        else:
            wan_unindexed.append(p)

    custom_by_slot: dict[int, Path] = {}
    custom_unindexed: list[Path] = []
    for p in custom_mp4s:
        sidx = _extract_slot_index(p)
        if sidx is not None and sidx not in custom_by_slot:
            custom_by_slot[sidx] = p
        else:
            custom_unindexed.append(p)

    kinetic_by_slot: dict[int, Path] = {}
    kinetic_unindexed: list[Path] = []
    for p in kinetic_mp4s:
        sidx = _extract_slot_index(p)
        if sidx is not None and sidx not in kinetic_by_slot:
            kinetic_by_slot[sidx] = p
        else:
            kinetic_unindexed.append(p)

    max_indexed = max([0, *wan_by_slot.keys(), *custom_by_slot.keys(), *kinetic_by_slot.keys()])
    slot_count = max(len(storyboard), len(kinetic_mp4s), max_indexed, len(wan_mp4s), len(custom_mp4s))
    if slot_count == 0 and pool_mp4s:
        slot_count = len(pool_mp4s)

    slots: list[dict[str, Any]] = []
    selected_paths: list[str] = []
    used_paths: set[Path] = set()

    def _pop_unused(candidates: list[Path]) -> Path | None:
        for cand in candidates:
            resolved = cand.resolve()
            if resolved not in used_paths:
                used_paths.add(resolved)
                return cand
        return None

    for idx in range(1, slot_count + 1):
        sb = storyboard[idx - 1] if idx - 1 < len(storyboard) else {}
        beat_name = str(sb.get("beat") or f"shot_{idx:02d}")
        chosen: Path | None = None
        source_kind = "missing"

        # Priority 1: Wan 2.1 slot-indexed or unindexed real shot
        if idx in wan_by_slot and wan_by_slot[idx].resolve() not in used_paths:
            chosen = wan_by_slot[idx]
            used_paths.add(chosen.resolve())
            source_kind = "wan21_real"
        elif wan_unindexed:
            cand = _pop_unused(wan_unindexed)
            if cand is not None:
                chosen = cand
                source_kind = "wan21_real"

        # Priority 2: Explicit --real-shots-dir clip
        if chosen is None:
            if idx in custom_by_slot and custom_by_slot[idx].resolve() not in used_paths:
                chosen = custom_by_slot[idx]
                used_paths.add(chosen.resolve())
                source_kind = "custom_real"
            elif custom_unindexed:
                cand = _pop_unused(custom_unindexed)
                if cand is not None:
                    chosen = cand
                    source_kind = "custom_real"

        # Priority 3: Matched local shot-pool real clip
        if chosen is None and pool_mp4s:
            cand = _pop_unused(pool_mp4s)
            if cand is not None:
                chosen = cand
                source_kind = "shot_pool_real"

        # Priority 4: Existing kinetic placeholder fallback
        if chosen is None:
            if idx in kinetic_by_slot and kinetic_by_slot[idx].resolve() not in used_paths:
                chosen = kinetic_by_slot[idx]
                used_paths.add(chosen.resolve())
                source_kind = "kinetic_placeholder"
            elif kinetic_unindexed:
                cand = _pop_unused(kinetic_unindexed)
                if cand is not None:
                    chosen = cand
                    source_kind = "kinetic_placeholder"

        is_real = source_kind in {"wan21_real", "custom_real", "shot_pool_real"}
        if chosen is not None:
            selected_paths.append(str(chosen.resolve()))

        slots.append({
            "slot": idx,
            "beat": beat_name,
            "duration_sec": sb.get("duration_sec"),
            "source_kind": source_kind,
            "is_real_shot": is_real,
            "file": _rel_display(chosen, root) if chosen is not None else None,
            "abs_path": str(chosen.resolve()) if chosen is not None else None,
            "bytes": chosen.stat().st_size if chosen is not None and chosen.is_file() else 0,
        })

    real_count = sum(1 for s in slots if s["is_real_shot"])
    kinetic_count = sum(1 for s in slots if s["source_kind"] == "kinetic_placeholder")
    coverage_pct = round((real_count / max(1, len(slots))) * 100.0, 1) if slots else 0.0

    plan: dict[str, Any] = {
        "planned_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(root),
        "topic": pack.get("topic") or root.name,
        "total_slots": len(slots),
        "real_slots": real_count,
        "kinetic_slots": kinetic_count,
        "missing_slots": sum(1 for s in slots if s["source_kind"] == "missing"),
        "real_coverage_pct": coverage_pct,
        "ready_to_recompose": bool(selected_paths and pack_path.is_file()),
        "selected_shot_paths": selected_paths,
        "slots": slots,
    }

    if write_plan:
        plan_path = root / "shot_backfill_plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        plan["plan_file"] = {"file": plan_path.name, "sha256": _sha256_file(plan_path)}

    return plan


def _find_reusable_wav(delivery_root: Path) -> Path | None:
    for rel in (
        "landscape_720p/cantonese_narration_48k.wav",
        "portrait_720p/cantonese_narration_48k.wav",
        "cantonese_narration_48k.wav",
    ):
        cand = delivery_root / rel
        if cand.is_file() and cand.stat().st_size > 1024:
            return cand
    return None


def execute_shot_backfill(
    delivery_dir: str | Path,
    *,
    real_shots_dir: str | Path | None = None,
    shot_pool_dir: str | Path | None = None,
    recompose: bool = False,
    reuse_existing_wav: bool = True,
    cover_theme: str | None = None,
    cover_ab: bool = False,
    bundle_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Plan and optionally execute a progressive real-shot upgrade on an existing delivery bundle."""
    root = Path(delivery_dir).resolve()
    plan = plan_shot_backfill(
        root,
        real_shots_dir=real_shots_dir,
        shot_pool_dir=shot_pool_dir,
        write_plan=True,
    )
    if not recompose:
        return {
            "status": "planned",
            "recomposed": False,
            "wav_reused": False,
            "plan": plan,
        }

    pack_path = root / "creative_pack.json"
    if not pack_path.is_file():
        raise FileNotFoundError(f"creative_pack.json not found in {root}")
    shot_paths = [Path(p) for p in plan["selected_shot_paths"] if Path(p).is_file()]
    if not shot_paths:
        raise ValueError("No valid MP4 shots available to recompose (check wan21_shots/ or kinetic_shots/)")

    pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
    existing_wav = _find_reusable_wav(root) if reuse_existing_wav else None

    composer = bundle_fn
    if composer is None:
        from muse.cantonese_studio_bundle import compose_cantonese_dual_aspect_bundle

        composer = compose_cantonese_dual_aspect_bundle

    eff_theme = str(cover_theme or "obsidian_gold").strip() or "obsidian_gold"
    bundle_kwargs: dict[str, Any] = {
        "narration_text": str(pack.get("narration_script") or ""),
        "shot_paths": shot_paths,
        "output_dir": root,
        "title_card": pack.get("title_card"),
        "brand_tag": str(pack.get("brand_tag") or "MUSE STUDIO"),
        "outro_card": pack.get("outro_card"),
        "creative_pack": pack,
        "generate_covers": True,
        "cover_theme": eff_theme,
        "generate_cover_ab": bool(cover_ab),
        "generate_publish_kit": True,
    }
    if existing_wav is not None:
        bundle_kwargs["existing_wav"] = existing_wav

    bundle = composer(**bundle_kwargs)
    return {
        "status": "recomposed",
        "recomposed": True,
        "wav_reused": existing_wav is not None,
        "reused_wav_file": _rel_display(existing_wav, root) if existing_wav is not None else None,
        "plan": plan,
        "bundle": bundle,
    }
