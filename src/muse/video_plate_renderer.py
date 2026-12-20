"""Editorial studio scene plate and cover renderer for Muse One-Click Video."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Sequence


def _pick_cjk_font(size: int, *, bold: bool = True, serif: bool = False) -> Any:
    from muse.video_visual_archetypes import pick_cjk_font_cached

    return pick_cjk_font_cached(int(size), bold=bold, serif=serif)



def _wrap_text(text: str, max_chars: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for ch in text.strip():
        current += ch
        if len(current) >= max_chars or ch in "。！？!?；;":
            lines.append(current.strip())
            current = ""
    if current.strip():
        lines.append(current.strip())
    return [line for line in lines if line]



def _render_scene_plate(
    output_png: Path,
    *,
    width: int,
    height: int,
    scene_index: int,
    total_scenes: int,
    topic: str,
    scene_title: str,
    narration: str,
    accent_hex: str,
    compact_for_ass: bool = False,
    scene_role: str | None = None,
    highlight_keywords: Sequence[str] | None = None,
    visual_archetype: str | None = None,
) -> Path:
    """Render an editorial dark-obsidian + warm-accent studio scene plate using PIL."""
    from muse.video_compose_quality import render_editorial_scene_plate

    return render_editorial_scene_plate(
        output_png,
        width=width,
        height=height,
        scene_index=scene_index,
        total_scenes=total_scenes,
        topic=topic,
        scene_title=scene_title,
        narration=narration,
        accent_hex=accent_hex,
        font_picker=_pick_cjk_font,
        compact_for_ass=compact_for_ass,
        scene_role=scene_role,
        highlight_keywords=highlight_keywords,
        visual_archetype=visual_archetype,
    )

