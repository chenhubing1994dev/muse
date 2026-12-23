"""Cross-platform CJK typography, 5 art-directed motion-graphics archetypes,
and domain-intelligent viral retention scene crafting for Muse Video Studio.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable, Sequence


VISUAL_ARCHETYPES: tuple[str, ...] = (
    "hero_monolith",
    "data_telemetry",
    "versus_split",
    "process_blueprint",
    "manifesto_seal",
)

_METRIC_EXTRACT_RE = re.compile(
    r"([+-]?\d+(?:\.\d+)?)\s*(%|倍|x|X|秒|分钟|小時|小时|天|万|億|亿|kHz|Hz|dB|LUFS|fps|GB|MB|\$|¥|元)?"
)


@lru_cache(maxsize=1)
def resolve_bundled_fonts_dir() -> Path | None:
    """Locate the bundled `assets/fonts` directory inside the Muse repository or frozen bundle."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "fonts")
    repo_root = Path(__file__).resolve().parents[2]
    candidates.append(repo_root / "assets" / "fonts")
    candidates.append(Path.cwd() / "assets" / "fonts")
    for cand in candidates:
        if cand.is_dir():
            return cand.resolve()
    return None


_ASS_FONT_EXTENSIONS: tuple[str, ...] = (".ttf", ".otf", ".ttc", ".woff", ".woff2")


@lru_cache(maxsize=1)
def resolve_ass_fonts_dir() -> Path | None:
    """Return a clean fontsdir containing only font files so libass never warns on OFL license .txt files."""
    bundled = resolve_bundled_fonts_dir()
    if bundled is None:
        return None
    entries = list(bundled.iterdir())
    font_files = [p for p in entries if p.is_file() and p.suffix.lower() in _ASS_FONT_EXTENSIONS]
    if not font_files:
        return None
    has_non_font = any(p.is_file() and p.suffix.lower() not in _ASS_FONT_EXTENSIONS for p in entries)
    if not has_non_font:
        return bundled
    import shutil
    import tempfile

    clean_dir = Path(tempfile.gettempdir()) / "muse_ass_fonts"
    clean_dir.mkdir(parents=True, exist_ok=True)
    for src in font_files:
        dst = clean_dir / src.name
        if dst.exists() or dst.is_symlink():
            try:
                if dst.resolve() == src.resolve():
                    continue
                dst.unlink()
            except OSError:
                continue
        try:
            dst.symlink_to(src)
        except OSError:
            shutil.copy2(src, dst)
    return clean_dir


@lru_cache(maxsize=8)
def resolve_cjk_font_path(*, bold: bool = True, serif: bool = False) -> str | None:
    """Resolve the highest-quality available CJK TrueType/OpenType font across Linux, macOS, and Windows."""
    env_font = os.environ.get("MUSE_CJK_FONT_PATH", "").strip()
    if env_font and Path(env_font).is_file():
        return str(Path(env_font).resolve())

    bundled_dir = resolve_bundled_fonts_dir()
    bundled_vf = (bundled_dir / "NotoSansCJKhk-VF.ttf") if bundled_dir is not None else None

    candidates: list[str | Path] = []
    if serif:
        candidates.extend([
            "/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc",
            "/usr/share/fonts/noto-cjk/NotoSerifCJK-SemiBold.ttc",
            "/usr/share/fonts/noto-cjk/NotoSerifCJK-Medium.ttc",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
        ])
    if bold:
        candidates.extend([
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Black.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            r"C:\Windows\Fonts\msyhbd.ttc",
        ])
    if bundled_vf is not None:
        candidates.append(bundled_vf)
    candidates.extend([
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/wenquanyi/wqy-microhei/wqy-microhei.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\mingliub.ttc",
        r"C:\Windows\Fonts\arial.ttf",
    ])
    for raw in candidates:
        p = Path(raw)
        if p.is_file():
            return str(p.resolve())
    return None


@lru_cache(maxsize=64)
def pick_cjk_font_cached(size: int, bold: bool = True, serif: bool = False) -> Any:
    """Load and cache a Pillow FreeTypeFont with full CJK coverage across platforms."""
    from PIL import ImageFont

    px = max(12, int(size))
    font_path = resolve_cjk_font_path(bold=bold, serif=serif)
    if font_path:
        try:
            font = ImageFont.truetype(font_path, size=px)
            # Set variable font weight axis when loading NotoSansCJKhk-VF.ttf
            if hasattr(font, "set_variation_by_axes") and font_path.endswith("-VF.ttf"):
                try:
                    font.set_variation_by_axes([700 if bold else 450])
                except Exception:
                    pass
            return font
        except OSError:
            pass
    return ImageFont.load_default()


@lru_cache(maxsize=1)
def resolve_default_ass_font_family() -> str:
    """Return a platform-appropriate default CJK font family name for libass."""
    if os.name == "nt":
        return "Microsoft YaHei UI"
    if sys.platform == "darwin":
        return "PingFang HK"
    bundled = resolve_bundled_fonts_dir()
    if bundled is not None and (bundled / "NotoSansCJKhk-VF.ttf").is_file():
        return "Noto Sans CJK HK"
    if Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc").is_file():
        return "Noto Sans CJK SC"
    return "Noto Sans CJK HK"


_VERSUS_CUES: tuple[str, ...] = (
    "对比", "對比", "传统", "傳統", "过去", "過去", "误区", "誤區", "vs", "VS", "反而", "痛点", "痛點",
)
_TELEMETRY_CUES: tuple[str, ...] = (
    "数据", "數據", "倍", "%", "效率", "成本", "收益", "增长", "增長", "提速", "指标",
)
_MIDDLE_ARCHETYPE_ROTATION: tuple[str, ...] = (
    "data_telemetry",
    "process_blueprint",
    "versus_split",
)


def select_scene_archetype(
    *,
    scene_index: int,
    total_scenes: int,
    scene_title: str = "",
    narration: str = "",
    explicit_archetype: str | None = None,
    prev_archetype: str | None = None,
) -> str:
    """Select one of 5 visual archetypes based on narrative position, cues, and anti-repeat pacing."""
    if explicit_archetype and str(explicit_archetype).strip().lower() in VISUAL_ARCHETYPES:
        return str(explicit_archetype).strip().lower()
    idx = max(1, int(scene_index))
    total = max(1, int(total_scenes))
    if idx == 1:
        return "hero_monolith"
    if total >= 2 and idx >= total:
        return "manifesto_seal"

    combined = f"{scene_title} {narration}"
    if any(k in combined for k in _VERSUS_CUES):
        pick = "versus_split"
    elif len(_METRIC_EXTRACT_RE.findall(combined)) >= 2 or any(k in combined for k in _TELEMETRY_CUES):
        pick = "data_telemetry"
    else:
        pick = "process_blueprint" if (idx % 2 == 0) else "data_telemetry"

    # Avoid repeating the exact same middle-scene infographic archetype back-to-back
    if prev_archetype and pick == prev_archetype:
        for alt in _MIDDLE_ARCHETYPE_ROTATION:
            if alt != prev_archetype:
                return alt
    return pick


def _extract_telemetry_points(
    topic: str,
    narration: str,
    highlight_keywords: Sequence[str] | None,
) -> list[tuple[str, str, float, bool]]:
    """Extract real numeric metrics from narration; never fabricate fake percentages from hashes.

    Returns ``(label, display_val, fill_ratio, is_measured)`` rows.
    """
    kws = [str(k).strip()[:10] for k in (highlight_keywords or []) if str(k).strip()]
    matches: list[tuple[str, str]] = []
    if narration:
        seen_disp: set[str] = set()
        for m in _METRIC_EXTRACT_RE.finditer(narration):
            num_s, unit_s = m.group(1), m.group(2) or ""
            if not unit_s and num_s in {"1", "2", "3", "01", "02", "03"}:
                continue
            disp_key = f"{num_s}{unit_s}".lower()
            if disp_key in seen_disp:
                continue
            seen_disp.add(disp_key)
            matches.append((num_s, unit_s))
            if len(matches) >= 3:
                break
    rows: list[tuple[str, str, float, bool]] = []
    default_labels = ["核心杠杆", "执行密度", "复利留存"]
    for i in range(3):
        lbl = kws[i] if i < len(kws) else default_labels[i]
        if i < len(matches):
            num_s, unit_s = matches[i]
            disp = f"{num_s}{unit_s}"
            try:
                fv = abs(float(num_s))
                ratio = min(0.95, max(0.28, (fv / 100.0) if unit_s == "%" else 0.78))
            except ValueError:
                ratio = 0.72
            rows.append((lbl, disp, ratio, True))
        else:
            # Conceptual anchor row (honest non-numeric stage marker instead of fabricated %)
            rows.append((lbl, f"0{i + 1}", 0.0, False))
    return rows


def render_archetype_graphic_overlay(
    draw: Any,
    *,
    archetype: str,
    width: int,
    height: int,
    margin: int,
    zone_top: int,
    zone_bottom: int,
    accent_rgb: tuple[int, int, int],
    accent_bright: tuple[int, int, int],
    topic: str,
    scene_title: str,
    narration: str,
    highlight_keywords: Sequence[str] | None,
    font_small: Any,
    font_metric: Any,
) -> None:
    """Draw bespoke vector editorial infographics inside `(zone_top .. zone_bottom)`."""
    if zone_bottom - zone_top < 90:
        return
    left = margin
    right = width - margin
    span_w = right - left
    span_h = zone_bottom - zone_top
    is_portrait = height > width

    # Subtle architectural corner viewfinder ticks on all archetypes
    tick = max(14, min(width, height) // 52)
    tick_col = (*accent_rgb, 115)
    for cx, cy, dx, dy in (
        (left, zone_top, 1, 1),
        (right, zone_top, -1, 1),
        (left, zone_bottom, 1, -1),
        (right, zone_bottom, -1, -1),
    ):
        draw.line([(cx, cy), (cx + dx * tick, cy)], fill=tick_col, width=2)
        draw.line([(cx, cy), (cx, cy + dy * tick)], fill=tick_col, width=2)

    if archetype == "hero_monolith":
        # Concentric orbital reticle in upper-right focal space + bold quote callout strip
        orb_r = max(46, min(span_h // 2 - 12, int(min(width, height) * 0.14)))
        orb_cx = right - orb_r - 24
        orb_cy = zone_top + orb_r + 18
        draw.ellipse(
            [(orb_cx - orb_r, orb_cy - orb_r), (orb_cx + orb_r, orb_cy + orb_r)],
            outline=(*accent_rgb, 72),
            width=2,
        )
        inner_r = int(orb_r * 0.64)
        draw.ellipse(
            [(orb_cx - inner_r, orb_cy - inner_r), (orb_cx + inner_r, orb_cy + inner_r)],
            outline=(*accent_bright, 135),
            width=2,
        )
        draw.line([(orb_cx - orb_r - 12, orb_cy), (orb_cx + orb_r + 12, orb_cy)], fill=(*accent_rgb, 48), width=1)
        draw.line([(orb_cx, orb_cy - orb_r - 12), (orb_cx, orb_cy + orb_r + 12)], fill=(*accent_rgb, 48), width=1)
        dot_r = max(5, orb_r // 10)
        draw.ellipse([(orb_cx - dot_r, orb_cy - dot_r), (orb_cx + dot_r, orb_cy + dot_r)], fill=(*accent_bright, 245))

    elif archetype == "data_telemetry":
        # Honest telemetry bars for measured narration metrics; clean conceptual tracks otherwise
        rows = _extract_telemetry_points(topic, narration, highlight_keywords)
        bar_zone_h = min(132, max(84, int(span_h * 0.42)))
        bar_top = zone_bottom - bar_zone_h - 14
        row_step = bar_zone_h // 3
        label_w = int(span_w * (0.28 if is_portrait else 0.22))
        track_x0 = left + 36 + label_w
        track_x1 = right - 110
        if track_x1 > track_x0 + 60:
            track_w = track_x1 - track_x0
            # Subtle hairline grid ticks at 25% / 50% / 75% for architectural precision
            for frac in (0.25, 0.50, 0.75):
                gx = track_x0 + int(track_w * frac)
                draw.line([(gx, bar_top + 6), (gx, bar_top + bar_zone_h - 6)], fill=(255, 255, 255, 16), width=1)
            for idx, (lbl, disp, ratio, is_measured) in enumerate(rows):
                ry = bar_top + idx * row_step + row_step / 2
                draw.text((left + 36, ry), lbl, fill=(214, 218, 224, 236), font=font_small, anchor="lm")
                draw.rounded_rectangle(
                    [(track_x0, ry - 5), (track_x1, ry + 5)],
                    radius=5,
                    fill=(255, 255, 255, 24),
                )
                if is_measured:
                    fill_x1 = max(track_x0 + 14, track_x0 + int(track_w * ratio))
                    draw.rounded_rectangle(
                        [(track_x0, ry - 5), (fill_x1, ry + 5)],
                        radius=5,
                        fill=(*accent_bright, 235),
                    )
                    # Specular end-cap pip for instant visual lock
                    draw.ellipse(
                        [(fill_x1 - 5, ry - 5), (fill_x1 + 5, ry + 5)],
                        fill=(255, 248, 228, 245),
                    )
                    draw.text((track_x1 + 14, ry), disp, fill=(*accent_bright, 255), font=font_metric, anchor="lm")
                else:
                    # Subtle non-numeric accent anchor (never fabricate %)
                    dot_x = track_x0 + max(18, int(track_w * 0.14))
                    draw.rounded_rectangle(
                        [(track_x0, ry - 4), (dot_x, ry + 4)],
                        radius=4,
                        fill=(*accent_rgb, 138),
                    )
                    draw.ellipse(
                        [(dot_x - 3, ry - 3), (dot_x + 3, ry + 3)],
                        fill=(*accent_bright, 195),
                    )
                    draw.text((track_x1 + 14, ry), disp, fill=(170, 180, 198, 212), font=font_metric, anchor="lm")

    elif archetype == "versus_split":
        # Dual-pill contrast strip at bottom of zone: Bottleneck vs Muse Leverage + VS medallion
        strip_h = min(68, max(48, int(span_h * 0.24)))
        sy0 = zone_bottom - strip_h - 16
        mid = (left + right) // 2
        kws = [str(k).strip()[:9] for k in (highlight_keywords or []) if str(k).strip()]
        left_tag = f"× 旧范式：{kws[0]}" if len(kws) >= 2 else "× 传统低效路径"
        right_tag = f"✦ 破局点：{kws[1]}" if len(kws) >= 2 else (f"✦ 破局：{kws[0]}" if kws else "✦ 结构化高维跃迁")
        draw.rounded_rectangle(
            [(left + 28, sy0), (mid - 16, sy0 + strip_h)],
            radius=14,
            fill=(24, 29, 42, 214),
            outline=(120, 132, 156, 108),
            width=1,
        )
        draw.rounded_rectangle(
            [(mid + 16, sy0), (right - 28, sy0 + strip_h)],
            radius=14,
            fill=(accent_rgb[0] // 4 + 16, accent_rgb[1] // 4 + 18, accent_rgb[2] // 4 + 24, 230),
            outline=(*accent_bright, 205),
            width=2,
        )
        ty = sy0 + strip_h / 2
        draw.text((left + 46, ty), left_tag, fill=(176, 185, 202, 228), font=font_small, anchor="lm")
        draw.text((mid + 36, ty), right_tag, fill=(*accent_bright, 255), font=font_small, anchor="lm")
        # Compact center VS emblem linking the contrast halves
        badge_r = max(16, min(20, strip_h // 2 - 6))
        draw.ellipse(
            [(mid - badge_r, ty - badge_r), (mid + badge_r, ty + badge_r)],
            fill=(12, 15, 22, 250),
            outline=(*accent_bright, 215),
            width=2,
        )
        draw.text((mid, ty), "VS", fill=(*accent_bright, 250), font=font_metric, anchor="mm")

    elif archetype == "process_blueprint":
        # 3-node connected vector workflow bus with exact full-label centering
        kws = [str(k).strip()[:8] for k in (highlight_keywords or []) if str(k).strip()]
        nodes = (kws + ["信号捕获", "结构拆解", "闭环验证"])[:3]
        bus_y = zone_bottom - 40
        xs = [
            left + int(span_w * 0.19),
            left + int(span_w * 0.50),
            left + int(span_w * 0.81),
        ]
        draw.line([(xs[0], bus_y), (xs[2], bus_y)], fill=(*accent_rgb, 132), width=3)
        # Subtle directional midpoint pips between nodes
        for seg_i in range(2):
            mx = (xs[seg_i] + xs[seg_i + 1]) // 2
            draw.ellipse([(mx - 3, bus_y - 3), (mx + 3, bus_y + 3)], fill=(*accent_bright, 190))
        for idx, (nx, nlabel) in enumerate(zip(xs, nodes), start=1):
            r = 16
            draw.ellipse(
                [(nx - r, bus_y - r), (nx + r, bus_y + r)],
                fill=(14, 18, 28, 248),
                outline=(*accent_bright, 240),
                width=2,
            )
            draw.text((nx, bus_y), str(idx), fill=(*accent_bright, 255), font=font_metric, anchor="mm")
            full_lbl = f"0{idx} · {nlabel}"
            draw.text((nx, bus_y - r - 12), full_lbl, fill=(236, 238, 242, 240), font=font_small, anchor="mb")

    elif archetype == "manifesto_seal":
        # Editorial verification crest in bottom-right corner of card (double ring + 8-point star)
        seal_r = max(30, min(48, span_h // 5))
        scx = right - seal_r - 32
        scy = zone_bottom - seal_r - 22
        draw.ellipse(
            [(scx - seal_r, scy - seal_r), (scx + seal_r, scy + seal_r)],
            fill=(accent_rgb[0] // 5 + 10, accent_rgb[1] // 5 + 14, accent_rgb[2] // 5 + 22, 228),
            outline=(*accent_bright, 215),
            width=2,
        )
        inner_r = max(18, int(seal_r * 0.78))
        draw.ellipse(
            [(scx - inner_r, scy - inner_r), (scx + inner_r, scy + inner_r)],
            outline=(*accent_rgb, 130),
            width=1,
        )
        pts = []
        for k in range(8):
            ang = k * (math.pi / 4.0)
            rad = seal_r * (0.58 if k % 2 == 0 else 0.24)
            pts.append((scx + math.cos(ang) * rad, scy + math.sin(ang) * rad))
        # Four cardinal horology ticks between outer and inner ring for crisp closing-crest precision
        tick_outer = seal_r - 2
        tick_inner = inner_r + 2
        for k in range(4):
            ang = k * (math.pi / 2.0)
            ca, sa = math.cos(ang), math.sin(ang)
            draw.line(
                [(scx + ca * tick_inner, scy + sa * tick_inner), (scx + ca * tick_outer, scy + sa * tick_outer)],
                fill=(*accent_bright, 185),
                width=1,
            )
        draw.polygon(pts, outline=(*accent_bright, 232), fill=(*accent_bright, 82))


def craft_domain_retention_scenes(
    topic: str,
    *,
    platform: str = "douyin",
    language: str = "zh-HK",
) -> list[dict[str, Any]]:
    """Craft a topic-specific 3-scene high-retention narrative (Curiosity Hook -> Mechanism & Leverage -> Actionable Takeaway)."""
    clean_topic = " ".join(str(topic or "").split()).strip()[:120] or "AI 生产力破局"
    short_focus = clean_topic[:24]
    is_canto = str(language or "zh-HK").strip().lower().startswith("zh-hk")

    # Classify domain tone so fallback scripts feel tailored to the user's real subject
    t_low = clean_topic.lower()
    is_money = any(k in t_low for k in ("赚钱", "賺錢", "变现", "變現", "商业", "商業", "副业", "副業", "报价", "報價", "电商", "電商", "saas", "roi", "客户", "客戶"))
    is_creator = any(k in t_low for k in ("视频", "視頻", "短片", "内容", "內容", "流量", "爆款", "播客", "自媒体", "自媒體", "剪辑", "剪輯"))

    if is_canto:
        if is_money:
            return [
                {
                    "id": "scene_hook",
                    "title": "點解90%人賺唔到複利？",
                    "narration": f"講到「{clean_topic}」，點解好多人日日忙到爆，但實際時薪依然上唔去？關鍵其實唔係唔夠勤力，而係揀錯咗變現槓桿。",
                    "visual_prompt": f"High-contrast obsidian gold editorial poster questioning profit leverage in {clean_topic}, dramatic rim lighting",
                    "accent_hex": "#D4A359",
                    "visual_archetype": "hero_monolith",
                    "highlight_keywords": ["變現槓桿", "真實時薪", "破局點"],
                },
                {
                    "id": "scene_core",
                    "title": "痛點拆解與高價值閉環",
                    "narration": "真正能幫大家創造價值嘅做法，係先鎖定高頻剛需痛點，將複雜交付封裝成標準化工具包同三檔報價，令邊際成本降低80%。",
                    "visual_prompt": f"Clean data telemetry blueprint showing 80% marginal cost reduction and 3-tier value ladder for {short_focus}",
                    "accent_hex": "#3FA88C",
                    "visual_archetype": "data_telemetry",
                    "highlight_keywords": ["高頻痛點", "三檔報價", "降本80%"],
                },
                {
                    "id": "scene_close",
                    "title": "最小閉環立即驗證",
                    "narration": "唔好等完美先出發：今日就用一個免費診斷工具吸引精準客戶，跑通首單正現金流，將每一次交付沉澱做長期資產。",
                    "visual_prompt": f"Minimalist cinema manifesto seal showing validated cashflow flywheel for {short_focus}",
                    "accent_hex": "#5E8BFF",
                    "visual_archetype": "manifesto_seal",
                    "highlight_keywords": ["精準引流", "首單驗證", "長期複利"],
                },
            ]
        if is_creator:
            return [
                {
                    "id": "scene_hook",
                    "title": "前3秒決定80%完播率",
                    "narration": f"做「{clean_topic}」最怕乜嘢？唔係冇素材，而係頭3秒平鋪直敘，觀眾手指一滑就走咗！",
                    "visual_prompt": f"Cinematic dark editorial hook card about 3-second audience retention for {clean_topic}",
                    "accent_hex": "#D4A359",
                    "visual_archetype": "hero_monolith",
                    "highlight_keywords": ["黃金3秒", "反常識衝突", "80%完播"],
                },
                {
                    "id": "scene_core",
                    "title": "視覺節奏×信息密度",
                    "narration": "高質感短片靠三個支點：第一句拋出認知反差，中段每3至5秒切換視覺焦點同關鍵數據，配合呼吸感壓限混音。",
                    "visual_prompt": f"Editorial motion graphics blueprint illustrating pacing beats, typography hierarchy, and audio ducking for {short_focus}",
                    "accent_hex": "#3FA88C",
                    "visual_archetype": "process_blueprint",
                    "highlight_keywords": ["認知反差", "視覺焦點", "-16LUFS"],
                },
                {
                    "id": "scene_close",
                    "title": "一套母本多平台放大",
                    "narration": "當每一條內容都有清晰觀點同行動鈎子，就可以一鍵拆成短片、圖文同深度專欄，持續累積信任同商業轉化。",
                    "visual_prompt": f"Omnichannel content distribution crest in obsidian and warm gold for {short_focus}",
                    "accent_hex": "#5E8BFF",
                    "visual_archetype": "manifesto_seal",
                    "highlight_keywords": ["一源多用", "信任資產", "持續轉化"],
                },
            ]
        return [
            {
                "id": "scene_hook",
                "title": "打破慣性思維嘅第一問",
                "narration": f"關於「{clean_topic}」，大部分人睇到嘅只係表面現象；真正決定成敗嘅底層邏輯，其實藏喺三個關鍵變量入面。",
                "visual_prompt": f"Architectural obsidian gold editorial monolith revealing hidden variables of {clean_topic}",
                "accent_hex": "#D4A359",
                "visual_archetype": "hero_monolith",
                "highlight_keywords": ["底層邏輯", "關鍵變量", "破局視角"],
            },
            {
                "id": "scene_core",
                "title": "第一性原理結構拆解",
                "narration": "我哋用第一性原理拆開睇：先剔除無效噪音，搵出核心瓶頸，再用可量化嘅對照實驗逐項驗證，效率即刻提升3倍。",
                "visual_prompt": f"Precision analytical telemetry chart and causal diagram deconstructing {short_focus}",
                "accent_hex": "#3FA88C",
                "visual_archetype": "data_telemetry",
                "highlight_keywords": ["第一性原理", "核心瓶頸", "3倍效率"],
            },
            {
                "id": "scene_close",
                "title": "可執行結論與下一步",
                "narration": "記住呢條準則：用證據代替猜測，用小步實驗代替空想，今日就揀最關鍵嘅一步落地驗證！",
                "visual_prompt": f"Verified editorial takeaway seal with warm gold rim lighting for {short_focus}",
                "accent_hex": "#5E8BFF",
                "visual_archetype": "manifesto_seal",
                "highlight_keywords": ["證據驅動", "小步驗證", "立即行動"],
            },
        ]

    # Mandarin (zh-CN) high-retention scripts
    if is_money:
        return [
            {
                "id": "scene_hook",
                "title": "为什么忙却赚不到复利？",
                "narration": f"聊到「{clean_topic}」，为什么很多人每天全力投入，真实时薪却卡在原地？核心原因往往是选错了变现杠杆。",
                "visual_prompt": f"High-contrast obsidian gold editorial poster questioning profit leverage in {clean_topic}, dramatic rim lighting",
                "accent_hex": "#D4A359",
                "visual_archetype": "hero_monolith",
                "highlight_keywords": ["变现杠杆", "真实时薪", "破局点"],
            },
            {
                "id": "scene_core",
                "title": "高频痛点×标准化交付",
                "narration": "真正能持续创造价值的解法：先锁定高频刚需痛点，把服务封装成可复用的数字工具包与三档报价，边际成本直降80%。",
                "visual_prompt": f"Clean data telemetry blueprint showing 80% marginal cost reduction and 3-tier value ladder for {short_focus}",
                "accent_hex": "#3FA88C",
                "visual_archetype": "data_telemetry",
                "highlight_keywords": ["高频刚需", "三档报价", "降本80%"],
            },
            {
                "id": "scene_close",
                "title": "最小闭环跑通正向现金流",
                "narration": "别等万事俱备再出发：用一个高价值免费诊断工具吸引精准客户，快速验证首单闭环，让每次交付沉淀为复利资产。",
                "visual_prompt": f"Minimalist cinema manifesto seal showing validated cashflow flywheel for {short_focus}",
                "accent_hex": "#5E8BFF",
                "visual_archetype": "manifesto_seal",
                "highlight_keywords": ["精准获客", "首单闭环", "复利资产"],
            },
        ]
    if is_creator:
        return [
            {
                "id": "scene_hook",
                "title": "黄金前3秒决定80%完播",
                "narration": f"做「{clean_topic}」最怕什么？不是缺工具，而是开篇前3秒平铺直叙，观众手指一划就彻底流失！",
                "visual_prompt": f"Cinematic dark editorial hook card about 3-second audience retention for {clean_topic}",
                "accent_hex": "#D4A359",
                "visual_archetype": "hero_monolith",
                "highlight_keywords": ["黄金3秒", "认知反差", "80%完播"],
            },
            {
                "id": "scene_core",
                "title": "视觉叙事×广播级声场",
                "narration": "爆款短片靠三大支点：首句抛出反常识悬念，中段用动态图表与对比版式承接干货，再配齐-16LUFS侧链闪避混音。",
                "visual_prompt": f"Editorial motion graphics blueprint illustrating pacing beats, typography hierarchy, and audio ducking for {short_focus}",
                "accent_hex": "#3FA88C",
                "visual_archetype": "process_blueprint",
                "highlight_keywords": ["反常识悬念", "动态信息图", "-16LUFS"],
            },
            {
                "id": "scene_close",
                "title": "一源多用放大商业价值",
                "narration": "当每条视频都具备清晰观点与行动钩子，就能一键裂变为竖屏短片、小红书图文与深度专栏，持续沉淀影响力。",
                "visual_prompt": f"Omnichannel content distribution crest in obsidian and warm gold for {short_focus}",
                "accent_hex": "#5E8BFF",
                "visual_archetype": "manifesto_seal",
                "highlight_keywords": ["一源多用", "全域分发", "长期资产"],
            },
        ]
    return [
        {
            "id": "scene_hook",
            "title": "看透表象背后的关键变量",
            "narration": f"面对「{clean_topic}」，大多数人只看到了表层热闹；真正决定结果的底层机制，其实浓缩在三个核心支点里。",
            "visual_prompt": f"Architectural obsidian gold editorial monolith revealing hidden variables of {clean_topic}",
            "accent_hex": "#D4A359",
            "visual_archetype": "hero_monolith",
            "highlight_keywords": ["底层机制", "关键变量", "认知破局"],
        },
        {
            "id": "scene_core",
            "title": "第一性原理与量化拆解",
            "narration": "从第一性原理出发：先剥离干扰噪音、定位系统瓶颈，再用对照实验逐一验证关键假设，让执行效率提升3倍。",
            "visual_prompt": f"Precision analytical telemetry chart and causal diagram deconstructing {short_focus}",
            "accent_hex": "#3FA88C",
            "visual_archetype": "data_telemetry",
            "highlight_keywords": ["第一性原理", "系统瓶颈", "3倍提速"],
        },
        {
            "id": "scene_close",
            "title": "可落地的行动闭环",
            "narration": "记住这条铁律：用真实证据替代主观猜测，用最小闭环替代漫长空想，现在就选最关键的一步动手验证。",
            "visual_prompt": f"Verified editorial takeaway seal with warm gold rim lighting for {short_focus}",
            "accent_hex": "#5E8BFF",
            "visual_archetype": "manifesto_seal",
            "highlight_keywords": ["证据驱动", "最小闭环", "立即行动"],
        },
    ]


_ARCHETYPE_TO_TRANSITION: dict[str, tuple[str, ...]] = {
    "hero_monolith": ("fade", "dissolve"),
    "process_blueprint": ("smoothleft", "dissolve"),
    "data_telemetry": ("smoothright", "dissolve"),
    "versus_split": ("smoothleft", "smoothright", "fade"),
    "manifesto_seal": ("dissolve", "fade"),
}

_EMPHASIS_TOKEN_RE = re.compile(
    r"(?:\d+(?:\.\d+)?(?:%|倍|万|亿|分钟|小时|天|步|个|条|元|美元)?|「[^」]{2,8}」|“[^”]{2,8}”)"
)


def plan_director_scene_directives(
    scenes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Compute deterministic AI-director cues for each storyboard scene.

    Builds on the 5 visual archetypes with:
    - anti-repeat semantic xfade transition selection into each subsequent scene
    - up to 3 extracted emphasis tokens (numbers/metrics/quoted terms) for highlight cues
    - pacing tempo (``punchy`` / ``steady`` / ``contemplative``) from narration density
    - recommended subtitle safe-zone bottom margin ratio per archetype
    """
    directives: list[dict[str, Any]] = []
    total = len(scenes)
    prev_archetype: str | None = None
    prev_transition: str | None = None

    for idx, scene in enumerate(scenes, start=1):
        title = str(scene.get("title") or "")
        narration = str(scene.get("narration") or "")
        duration = float(scene.get("duration_seconds") or 4.0)
        safe_dur = max(0.5, duration)
        archetype = select_scene_archetype(
            scene_index=idx,
            total_scenes=total,
            scene_title=title,
            narration=narration,
            explicit_archetype=scene.get("archetype"),
            prev_archetype=prev_archetype,
        )
        prev_archetype = archetype

        # Pick transition into the NEXT scene without back-to-back duplication
        trans_to_next: str | None = None
        if idx < total:
            next_scene = scenes[idx]
            next_arch = select_scene_archetype(
                scene_index=idx + 1,
                total_scenes=total,
                scene_title=str(next_scene.get("title") or ""),
                narration=str(next_scene.get("narration") or ""),
                explicit_archetype=next_scene.get("archetype"),
                prev_archetype=archetype,
            )
            pool = _ARCHETYPE_TO_TRANSITION.get(next_arch, ("dissolve", "fade"))
            chosen = pool[0]
            if chosen == prev_transition:
                for cand in pool[1:]:
                    if cand != prev_transition:
                        chosen = cand
                        break
            trans_to_next = chosen
            prev_transition = chosen

        # Extract high-signal emphasis tokens (deduplicated, max 3)
        raw_tokens = _EMPHASIS_TOKEN_RE.findall(f"{title} {narration}")
        emphasis_tokens: list[str] = []
        seen: set[str] = set()
        for tok in raw_tokens:
            cleaned = tok.strip("「」“” ")
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            emphasis_tokens.append(cleaned)
            if len(emphasis_tokens) >= 3:
                break

        chars_per_sec = len(narration.strip()) / safe_dur
        if archetype in ("versus_split", "data_telemetry") or chars_per_sec >= 5.5:
            tempo = "punchy"
        elif archetype == "manifesto_seal" or chars_per_sec <= 3.0:
            tempo = "contemplative"
        else:
            tempo = "steady"

        safe_zone_ratio = 0.19 if archetype in ("data_telemetry", "process_blueprint") else 0.15

        directives.append({
            "scene_index": idx,
            "scene_id": scene.get("id", f"scene_{idx:02d}"),
            "archetype": archetype,
            "transition_to_next": trans_to_next,
            "emphasis_tokens": emphasis_tokens,
            "pacing_tempo": tempo,
            "chars_per_second": round(chars_per_sec, 2),
            "suggested_safe_zone_ratio": safe_zone_ratio,
        })
    return directives
