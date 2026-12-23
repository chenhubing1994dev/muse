"""HyperFrames / OpenMotion HTML+CSS dynamic scene template generator for Muse.

Produces self-contained, Atelier-styled animated HTML scenes (zero external CDN
dependencies) ready for headless Chromium capture or graceful Pillow fallback.
"""
from __future__ import annotations

import html
import shutil
from pathlib import Path
from typing import Any, Mapping, Sequence

_GRADE_PALETTES: dict[str, dict[str, str]] = {
    "obsidian_gold": {
        "bg": "radial-gradient(circle at 28% 22%, #2b2416 0%, #0b0e16 64%, #06080d 100%)",
        "accent": "#e8c87a",
        "accent_soft": "rgba(232, 200, 122, 0.16)",
        "ink": "#f4efe3",
        "muted": "#9aa3b2",
    },
    "midnight_slate": {
        "bg": "radial-gradient(circle at 30% 20%, #1c2838 0%, #090d14 68%, #05070c 100%)",
        "accent": "#b7c9de",
        "accent_soft": "rgba(183, 201, 222, 0.16)",
        "ink": "#eef2f7",
        "muted": "#8e9caf",
    },
    "cinema_teal_orange": {
        "bg": "radial-gradient(circle at 78% 22%, #3a2417 0%, transparent 48%), radial-gradient(circle at 20% 72%, #13363b 0%, #070c12 72%)",
        "accent": "#f0b07a",
        "accent_soft": "rgba(240, 176, 122, 0.18)",
        "ink": "#f7f1e8",
        "muted": "#9db0b5",
    },
    "clean_editorial": {
        "bg": "radial-gradient(circle at 28% 24%, #252b36 0%, #11141c 68%, #0a0d12 100%)",
        "accent": "#e6ebf2",
        "accent_soft": "rgba(230, 235, 242, 0.14)",
        "ink": "#f5f7fa",
        "muted": "#9aa3b2",
    },
    "hk_neon_cinema": {
        "bg": "radial-gradient(circle at 78% 20%, #3f1d1d 0%, transparent 48%), radial-gradient(circle at 20% 78%, #123635 0%, #090a10 72%)",
        "accent": "#f29d94",
        "accent_soft": "rgba(242, 157, 148, 0.18)",
        "ink": "#f8f0ee",
        "muted": "#a89ea6",
    },
}


def detect_headless_browser_mode() -> dict[str, Any]:
    """Probe whether headless Chromium/Chrome/Playwright is available locally."""
    for bin_name in ("chromium", "google-chrome", "chrome"):
        found = shutil.which(bin_name)
        if found:
            return {"render_mode": "browser_ready", "browser_path": found}
    try:
        import playwright  # type: ignore  # noqa: F401
        return {"render_mode": "browser_ready", "browser_path": "playwright"}
    except Exception:
        return {"render_mode": "html_ready_fallback_pillow", "browser_path": None}


def _highlight_html(text: str, emphasis_tokens: Sequence[str] | None) -> str:
    safe = html.escape(str(text or ""))
    tokens = sorted(
        {str(tok).strip() for tok in (emphasis_tokens or ()) if str(tok).strip()},
        key=len,
        reverse=True,
    )
    for tok in tokens:
        esc = html.escape(tok)
        if esc and esc in safe:
            safe = safe.replace(esc, f'<mark class="hf-em">{esc}</mark>')
    return safe


def render_hyperframe_scene_html(
    *,
    scene_index: int,
    title: str,
    narration: str,
    archetype: str = "hero_monolith",
    color_grade: str = "obsidian_gold",
    aspect: str = "9:16",
    duration_seconds: float = 4.0,
    emphasis_tokens: Sequence[str] | None = None,
    pacing_tempo: str = "steady",
) -> str:
    """Return a standalone HTML5/CSS3 animated motion-scene document."""
    pal = _GRADE_PALETTES.get(str(color_grade or "").strip().lower(), _GRADE_PALETTES["obsidian_gold"])
    is_portrait = str(aspect or "9:16").strip() != "16:9"
    w, h = (1080, 1920) if is_portrait else (1920, 1080)
    dur = max(1.0, float(duration_seconds or 4.0))
    beat = "0.55s" if pacing_tempo == "punchy" else ("1.0s" if pacing_tempo == "contemplative" else "0.75s")
    title_html = _highlight_html(title, emphasis_tokens)
    body_html = _highlight_html(narration, emphasis_tokens)
    arch_label = html.escape(str(archetype or "hero_monolith").replace("_", " ").upper())

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={w},height={h},initial-scale=1" />
<title>HyperFrame Scene {int(scene_index):02d}</title>
<style>
  :root {{
    --hf-accent: {pal["accent"]};
    --hf-accent-soft: {pal["accent_soft"]};
    --hf-ink: {pal["ink"]};
    --hf-muted: {pal["muted"]};
    --hf-enter: {beat};
    --hf-dur: {dur:.2f}s;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    background: {pal["bg"]};
    color: var(--hf-ink);
    font-family: "Noto Sans SC", "PingFang SC", "Inter", system-ui, sans-serif;
  }}
  .hf-stage {{
    position: relative; width: 100%; height: 100%;
    display: flex; flex-direction: column; justify-content: center;
    padding: {"180px 84px 260px" if is_portrait else "96px 140px 140px"};
    gap: 28px;
  }}
  .hf-glass {{
    background: rgba(14, 18, 28, 0.52);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 28px;
    padding: {"54px 48px" if is_portrait else "48px 56px"};
    backdrop-filter: blur(18px);
    box-shadow: 0 24px 80px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.12);
    animation: hfRise var(--hf-enter) cubic-bezier(0.22, 1, 0.36, 1) both;
  }}
  .hf-kicker {{
    font: 500 {"22px" if is_portrait else "18px"}/1.2 ui-monospace, monospace;
    letter-spacing: 0.18em; color: var(--hf-accent);
    margin-bottom: 22px;
  }}
  .hf-title {{
    font-size: {"68px" if is_portrait else "64px"};
    line-height: 1.18; font-weight: 700; letter-spacing: 0.02em;
    margin-bottom: 24px;
  }}
  .hf-body {{
    font-size: {"40px" if is_portrait else "34px"};
    line-height: 1.5; color: var(--hf-muted);
  }}
  .hf-em {{
    background: var(--hf-accent-soft);
    color: var(--hf-accent);
    padding: 0 10px;
    border-radius: 8px;
    animation: hfPulse 2.2s ease-in-out infinite;
  }}
  .hf-bar {{
    position: absolute; left: 0; bottom: 0; height: 6px;
    width: 100%; background: var(--hf-accent); transform-origin: left center;
    animation: hfProgress var(--hf-dur) linear forwards;
  }}
  @keyframes hfRise {{
    from {{ opacity: 0; transform: translateY(34px) scale(0.985); }}
    to {{ opacity: 1; transform: translateY(0) scale(1); }}
  }}
  @keyframes hfPulse {{
    0%, 100% {{ opacity: 0.92; }}
    50% {{ opacity: 1; filter: brightness(1.16); }}
  }}
  @keyframes hfProgress {{
    from {{ transform: scaleX(0); }}
    to {{ transform: scaleX(1); }}
  }}
</style>
</head>
<body data-archetype="{html.escape(archetype)}" data-scene="{int(scene_index)}" data-aspect="{html.escape(aspect)}">
  <main class="hf-stage">
    <section class="hf-glass">
      <div class="hf-kicker">SCENE {int(scene_index):02d} · {arch_label}</div>
      <h1 class="hf-title">{title_html}</h1>
      <p class="hf-body">{body_html}</p>
    </section>
  </main>
  <div class="hf-bar"></div>
</body>
</html>
"""


def export_hyperframe_storyboard(
    scenes: Sequence[Mapping[str, Any]],
    out_dir: str | Path,
    *,
    color_grade: str = "obsidian_gold",
    aspect: str = "9:16",
    directives: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Export animated HTML scene templates for every storyboard scene."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    probe = detect_headless_browser_mode()
    files: list[str] = []
    for idx, scene in enumerate(scenes, start=1):
        d = directives[idx - 1] if (directives and idx - 1 < len(directives)) else {}
        html_doc = render_hyperframe_scene_html(
            scene_index=idx,
            title=str(scene.get("title") or f"分镜 {idx}"),
            narration=str(scene.get("narration") or ""),
            archetype=str(d.get("archetype") or scene.get("archetype") or "hero_monolith"),
            color_grade=color_grade,
            aspect=aspect,
            duration_seconds=float(scene.get("duration_seconds") or 4.0),
            emphasis_tokens=d.get("emphasis_tokens") or scene.get("emphasis_tokens") or (),
            pacing_tempo=str(d.get("pacing_tempo") or "steady"),
        )
        out_path = target / f"hyperframe_scene_{idx:02d}.html"
        out_path.write_text(html_doc, encoding="utf-8")
        files.append(str(out_path))
    return {
        "schema": "muse.hyperframes.v1",
        "aspect": aspect,
        "color_grade": color_grade,
        "scene_count": len(files),
        "files": files,
        **probe,
    }
