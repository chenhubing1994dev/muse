"""Interactive delivery pack inspector and in-place storyboard/script editor with automatic handoff sync.

.. deprecated:: Phase 12
    Superseded by ``muse.soul_dna_director`` (Cross-Film Aesthetic DNA Genetics &
    Autonomous Critic-Driven Director's Cut Re-Render via ``/api/v1/soul/director-recut``
    and ``muse soul-dna``). Retained only for backward compatibility with legacy pack tools.
"""
from __future__ import annotations

DEPRECATED_LEGACY_EDITOR_NOTICE = (
    "creative_studio_editor.py is deprecated since Phase 12; use muse.soul_dna_director "
    "(/api/v1/soul/dna-breed, /api/v1/soul/director-recut, or `muse soul-dna`)."
)

import json
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file


def refresh_directory_sha256sums(target_dir: str | Path, *, extra_rel_files: list[str] | None = None) -> dict[str, Any] | None:
    """Recompute SHA-256 digests in place for an existing SHA256SUMS.txt so edits never leave stale checksums."""
    root = Path(target_dir).resolve()
    sums_path = root / "SHA256SUMS.txt"
    if not sums_path.is_file():
        return None

    ordered_rels: list[str] = []
    seen_rels: set[str] = set()
    for raw_line in sums_path.read_text(encoding="utf-8-sig").splitlines():
        parts = raw_line.strip().split(None, 1)
        if len(parts) == 2:
            rel = parts[1].strip()
            if rel and rel not in seen_rels:
                ordered_rels.append(rel)
                seen_rels.add(rel)

    for rel in (extra_rel_files or []):
        clean_rel = str(rel or "").strip()
        if clean_rel and clean_rel not in seen_rels:
            ordered_rels.append(clean_rel)
            seen_rels.add(clean_rel)

    lines: list[str] = []
    for rel in ordered_rels:
        fp = root / rel
        if fp.is_file():
            lines.append(f"{_sha256_file(fp)}  {rel}")

    if lines:
        sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"file": sums_path.name, "entries": len(lines)}


def inspect_delivery_pack(target_dir: str | Path) -> dict[str, Any]:
    """Return a structured inspection payload for a single delivery, batch, or campaign folder."""
    root = Path(target_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")

    pack_path = root / "creative_pack.json"
    campaign_path = root / "campaign_plan.json"
    dman_path = root / "delivery_manifest.json"

    pack = json.loads(pack_path.read_text(encoding="utf-8-sig")) if pack_path.is_file() else None
    campaign = json.loads(campaign_path.read_text(encoding="utf-8-sig")) if campaign_path.is_file() else None
    dman = json.loads(dman_path.read_text(encoding="utf-8-sig")) if dman_path.is_file() else None

    shot_backfill: dict[str, Any] | None = None
    if pack is not None:
        from muse.creative_shot_backfill import plan_shot_backfill

        shot_backfill = plan_shot_backfill(root, write_plan=False)

    return {
        "directory": root.name,
        "has_creative_pack": pack is not None,
        "has_campaign_plan": campaign is not None,
        "has_delivery_manifest": dman is not None,
        "creative_pack": pack,
        "campaign_plan": campaign,
        "shot_backfill": shot_backfill,
        "assets": {
            "cover_16x9": (root / "cover_16x9.jpg").is_file(),
            "cover_9x16": (root / "cover_9x16.jpg").is_file(),
            "cover_ab_sheet": (root / "cover_ab_sheet.jpg").is_file(),
            "studio_preview_html": (root / "studio_preview.html").is_file(),
            "timeline_edit_fcpxml": (root / "publish_kit" / "timeline_edit.fcpxml").is_file(),
            "wan21_shots_queue": (root / "publish_kit" / "wan21_shots_queue.json").is_file(),
            "sha256sums": (root / "SHA256SUMS.txt").is_file(),
        },
    }


def _normalize_storyboard(raw_items: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_items, list):
        return []
    cleaned: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            continue
        dur_raw = item.get("duration_sec", 6)
        try:
            dur = max(2.0, min(30.0, float(dur_raw)))
        except (TypeError, ValueError):
            dur = 6.0
        beat = str(item.get("beat") or f"shot_{idx:02d}").strip() or f"shot_{idx:02d}"
        prompt_text = str(
            item.get("wan21_prompt")
            or item.get("visual_prompt")
            or item.get("visual_cue")
            or item.get("visual")
            or ""
        ).strip()
        on_screen = str(item.get("on_screen_text") or item.get("subtitle") or item.get("visual_cue") or "").strip()
        cleaned.append({
            "beat": beat,
            "duration_sec": round(dur, 1),
            "wan21_prompt": prompt_text,
            "visual_prompt": prompt_text,
            "visual_cue": on_screen or prompt_text,
            "on_screen_text": on_screen,
            "camera_motion": str(item.get("camera_motion") or "smooth_push_in").strip(),
        })
    return cleaned


def update_delivery_pack(
    target_dir: str | Path,
    patch: dict[str, Any],
    *,
    refresh_covers: bool = False,
    cover_theme: str | None = None,
    cover_ab: bool = False,
) -> dict[str, Any]:
    """Apply validated script/title/storyboard edits, re-audit compliance, and synchronize all handoff artifacts."""
    root = Path(target_dir).resolve()
    pack_path = root / "creative_pack.json"
    if not pack_path.is_file():
        raise FileNotFoundError(f"creative_pack.json not found in {root}")

    pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
    if not isinstance(pack, dict):
        raise ValueError("creative_pack.json root must be a JSON object")

    for key in ("topic", "brand_tag", "title_card", "outro_card", "narration_script"):
        if key in patch and patch[key] is not None:
            val = str(patch[key]).strip()
            if val or key in {"outro_card"}:
                pack[key] = val

    if "key_points" in patch and isinstance(patch["key_points"], list):
        kps = [str(k).strip() for k in patch["key_points"] if str(k).strip()]
        if kps:
            pack["key_points"] = kps

    if "visual_storyboard" in patch and isinstance(patch["visual_storyboard"], list):
        sb = _normalize_storyboard(patch["visual_storyboard"])
        if sb:
            pack["visual_storyboard"] = sb

    if "platforms" in patch and isinstance(patch["platforms"], dict):
        existing_plats = pack.get("platforms")
        if not isinstance(existing_plats, dict):
            existing_plats = {}
            pack["platforms"] = existing_plats
        for pkey, ppatch in patch["platforms"].items():
            if not isinstance(ppatch, dict):
                continue
            cur = existing_plats.get(pkey) if isinstance(existing_plats.get(pkey), dict) else {}
            for field in ("selected_title", "description"):
                if field in ppatch and ppatch[field] is not None:
                    cur[field] = str(ppatch[field]).strip()
            if "hashtags" in ppatch and isinstance(ppatch["hashtags"], list):
                cur["hashtags"] = [str(h).strip() for h in ppatch["hashtags"] if str(h).strip()]
            existing_plats[pkey] = cur

    from muse.cantonese_copy_director import audit_creative_pack, write_creative_pack_artifacts
    from muse.creative_cover_studio import apply_persona_post_audit, generate_dual_aspect_covers, write_delivery_handoff_readme
    from muse.creative_publish_studio import build_publish_kit

    target_seconds = int(pack.get("target_seconds") or 35)
    pack["quality_audit"] = audit_creative_pack(pack, target_seconds=target_seconds)
    persona_meta = pack.get("persona") if isinstance(pack.get("persona"), dict) else None
    if persona_meta:
        pack = apply_persona_post_audit(pack, persona_meta)

    artifacts = write_creative_pack_artifacts(pack, root)
    if pack.get("narration_script"):
        (root / "narration_script.txt").write_text(str(pack["narration_script"]) + "\n", encoding="utf-8")

    dman_path = root / "delivery_manifest.json"
    dman = json.loads(dman_path.read_text(encoding="utf-8-sig")) if dman_path.is_file() else None

    new_covers: dict[str, Any] | None = None
    extra_rels: list[str] = []
    if refresh_covers or cover_ab or cover_theme:
        land_mp4 = None
        port_mp4 = None
        if isinstance(dman, dict):
            for k, v in (dman.get("variants") or {}).items():
                if isinstance(v, dict) and v.get("mp4_file"):
                    cand = root / str(v["mp4_file"])
                    if cand.is_file():
                        if "portrait" in k:
                            port_mp4 = cand
                        else:
                            land_mp4 = cand
        new_covers = generate_dual_aspect_covers(
            title=str(pack.get("title_card") or pack.get("topic") or root.name),
            output_dir=root,
            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
            subtitle=str(pack.get("outro_card") or ""),
            landscape_video=land_mp4,
            portrait_video=port_mp4,
            theme=str(cover_theme or (persona_meta or {}).get("theme") or "obsidian_gold"),
            accent_hex=(persona_meta or {}).get("accent_hex"),
            generate_ab_sheet=bool(cover_ab),
        )
        for info in new_covers.values():
            if isinstance(info, dict) and info.get("file"):
                extra_rels.append(str(info["file"]))

    if (root / "DELIVERY_README.md").is_file() or new_covers is not None:
        write_delivery_handoff_readme(
            output_dir=root,
            creative_pack=pack,
            bundle_manifest=dman if isinstance(dman, dict) else None,
            covers=new_covers or (dman.get("covers") if isinstance(dman, dict) else None),
        )

    pub_kit = build_publish_kit(root)
    if isinstance(dman, dict):
        if new_covers is not None:
            dman["covers"] = new_covers
        dman["publish_kit"] = pub_kit
        dman_path.write_text(json.dumps(dman, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sha_sync = refresh_directory_sha256sums(root, extra_rel_files=extra_rels)
    return {
        "status": "updated",
        "topic": pack.get("topic"),
        "quality_audit": pack.get("quality_audit"),
        "storyboard_count": len(pack.get("visual_storyboard") or []),
        "artifacts": artifacts,
        "covers": new_covers,
        "publish_kit": pub_kit,
        "sha256_refreshed": sha_sync,
    }
