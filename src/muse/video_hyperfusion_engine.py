"""Hyper-Fusion Video Production Engine distilled from Top-20 GitHub Video Repositories.

Clean-room mathematical, typesetting, signal-processing, and NLE-interchange algorithms
synthesized from permissive (MIT / Apache-2.0 / BSD / Unlicense) open-source leaders,
governed strictly by MuseCommander without cloning or linking copyleft code:

1. Manifest & License Gate (`load_top20_hyperfusion_manifest`, `summarize_top20_hyperfusion`):
   - SHA-pinned 20-repository catalog enforcing strict isolation for GPL/AGPL/Remotion
     and clean-room mathematical absorption for permissive engines.
2. Netflix-Grade ASS & Karaoke Subtitle Engine (`build_cinematic_ass_subtitles`, `split_cjk_balanced_lines`):
   - Golden-unit resolution-invariant typography (`short_side / 288`, inspired by VideoLingo).
   - CJK visual-width balanced line splitting with punctuation-hanging protection (no orphan `。！？，`).
   - Phoneme/character-weighted sub-segment `\\kf` karaoke sweep highlights (inspired by WhisperX & Short-Video-Maker).
3. Signal-Driven Smart Breath Trimming & Adaptive Cut Detection (`compute_energy_keep_windows`, `detect_adaptive_scene_cuts`):
   - Boolean energy mask + asymmetric attack/release margin dilation (`pad_before=80ms`, `pad_after=160ms`,
     inspired by Auto-Editor `Unlicense`) so dead silence is tightened while natural breaths survive.
   - Rolling-window adaptive frame-difference cut detector (`score > ratio * local_mean` + min_scene_len,
     inspired by PySceneDetect `BSD-3-Clause`).
4. Dual Lossless NLE Project Interchange (`build_opentimelineio_document`, `build_jianying_draft_bundle`):
   - ASWF OpenTimelineIO (`Timeline.1` / `RationalTime.1`) JSON for DaVinci Resolve / Premiere / Nuke.
   - Native Jianying Pro / CapCut (`draft_content.json` + `draft_meta_info.json`, microsecond timeline,
     multi-track video + voiceover + BGM + text captions, inspired by pyJianYingDraft `Apache-2.0`).
"""
from __future__ import annotations

import hashlib
from functools import lru_cache
import json
import math
import re
import struct
import uuid
import wave

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None
from pathlib import Path
from typing import Any, Sequence

_MANIFEST_PATH = Path(__file__).with_name("video_github_hyperfusion_manifest.json")

_CJK_CLOSING_PUNCT = frozenset("。！？；，、：）》」』】”’!?,.;:)]}")
_CJK_OPENING_PUNCT = frozenset("（《「『【“‘([{")
_NATURAL_BREAK_PUNCT = frozenset("。！？；，、：!?,.;:")


# ---------------------------------------------------------------------------
# 1. SHA-Pinned Top-20 GitHub Hyper-Fusion Registry & License Governance
# ---------------------------------------------------------------------------


def load_top20_hyperfusion_manifest() -> dict[str, Any]:
    """Load and validate the SHA-pinned 20-repository GitHub video hyper-fusion manifest."""
    payload = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("top20 hyperfusion manifest schema_version must be 1")
    repos = payload.get("repositories")
    if not isinstance(repos, list) or len(repos) != 20:
        raise ValueError("top20 hyperfusion manifest must contain exactly 20 repositories")

    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for row in repos:
        if not isinstance(row, dict):
            raise ValueError("repository entry must be an object")
        rid = str(row.get("repo_id") or "")
        fname = str(row.get("full_name") or "")
        sha = str(row.get("commit_sha") or "")
        spdx = str(row.get("spdx_license") or "")
        mode = str(row.get("integration_mode") or "")
        if not rid or rid in seen_ids or not fname or fname in seen_names:
            raise ValueError(f"duplicate or empty repo identity: {rid} / {fname}")
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError(f"repository {rid} missing valid 40-char commit_sha")
        if spdx in {"GPL-3.0", "AGPL-3.0"} and mode != "external_process_only":
            raise ValueError(f"copyleft repository {rid} ({spdx}) must use external_process_only")
        if row.get("license_category") == "custom_commercial_threshold" and row.get("commercial_use_allowed") is not False:
            raise ValueError(f"custom-threshold repository {rid} must block unverified commercial use by default")
        seen_ids.add(rid)
        seen_names.add(fname)
    return payload


def summarize_top20_hyperfusion(*, commercial: bool = True) -> dict[str, Any]:
    """Return a license-audited summary of all 20 GitHub repositories and active clean-room techniques."""
    manifest = load_top20_hyperfusion_manifest()
    repos = manifest["repositories"]
    clean_room_active: list[str] = []
    isolated_reference: list[str] = []
    commercial_blocked: list[str] = []
    total_stars = 0

    for row in repos:
        total_stars += int(row.get("stars") or 0)
        rid = row["repo_id"]
        if commercial and not row.get("commercial_use_allowed", False):
            commercial_blocked.append(rid)
        elif row["integration_mode"] == "clean_room_algorithm":
            clean_room_active.append(rid)
        else:
            isolated_reference.append(rid)

    return {
        "manifest_id": manifest["manifest_id"],
        "repository_count": len(repos),
        "total_community_stars": total_stars,
        "commercial_mode": bool(commercial),
        "clean_room_active_repos": clean_room_active,
        "isolated_or_reference_repos": isolated_reference,
        "commercial_blocked_repos": commercial_blocked,
        "commander_is_sole_scheduler": True,
    }


# ---------------------------------------------------------------------------
# 2. Netflix-Grade ASS & Karaoke Subtitle Engine (VideoLingo + WhisperX + SVM)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4096)
def visual_char_units(ch: str) -> float:
    """Estimate normalized visual advance width (CJK ideograph = 1.0, ASCII letter/digit = 0.55)."""
    if not ch:
        return 0.0
    if ch.isspace():
        return 0.32
    code = ord(ch)
    if (
        0x2E80 <= code <= 0x9FFF
        or 0xAC00 <= code <= 0xD7AF
        or 0xF900 <= code <= 0xFAFF
        or 0xFF01 <= code <= 0xFF60
    ):
        return 1.0
    return 0.55


@lru_cache(maxsize=4096)
def measure_visual_units(text: str) -> float:
    return round(sum(map(visual_char_units, text)), 3)


@lru_cache(maxsize=4096)
def _split_cjk_balanced_lines_cached(
    cleaned: str,
    limit: float,
    max_lines: int,
) -> tuple[str, ...]:
    unit_fn = visual_char_units
    widths = list(map(unit_fn, cleaned))
    total_units = round(sum(widths), 3)
    if total_units <= limit or max_lines <= 1:
        return (cleaned,)

    closing = _CJK_CLOSING_PUNCT
    opening = _CJK_OPENING_PUNCT

    # If fits within 2 lines, search for the best balanced split near the visual midpoint
    if max_lines == 2 and total_units <= limit * 2.0:
        half = total_units * 0.5
        max_side = limit * 1.12
        acc = 0.0
        best_idx = -1
        best_cost = float("inf")
        natural = _NATURAL_BREAK_PUNCT
        for idx in range(1, len(cleaned)):
            left_end = cleaned[idx - 1]
            acc += widths[idx - 1]
            right_units = total_units - acc
            if acc > max_side or right_units > max_side:
                continue
            right_start = cleaned[idx]
            if right_start in closing or left_end in opening:
                continue
            # Avoid splitting mid-ASCII word
            if left_end.isascii() and left_end.isalnum() and right_start.isascii() and right_start.isalnum():
                continue
            bonus = -2.2 if left_end in natural else (-1.2 if left_end == " " else 0.0)
            # Discourage single-character orphan heads/tails for balanced editorial rhythm
            orphan_penalty = 3.5 if (acc < 2.0 or right_units < 2.0) else (1.5 if right_units <= 2.5 else 0.0)
            cost = abs(acc - half) + bonus + orphan_penalty
            if cost < best_cost:
                best_cost = cost
                best_idx = idx
        if best_idx != -1:
            left = cleaned[:best_idx].strip().rstrip("，,、")
            right = cleaned[best_idx:].strip()
            return tuple(line for line in (left, right) if line)

    # Greedy visual-width wrapping with punctuation-hanging guard
    lines: list[str] = []
    buf_chars: list[str] = []
    buf_units = 0.0
    for ch, w in zip(cleaned, widths):
        if buf_chars and (buf_units + w > limit) and ch not in closing:
            if buf_chars[-1] in opening and len(buf_chars) > 1:
                carry = buf_chars.pop()
                lines.append("".join(buf_chars).strip())
                buf_chars = [carry, ch]
                buf_units = round(unit_fn(carry) + w, 3)
            else:
                lines.append("".join(buf_chars).strip().rstrip("，,、"))
                if ch.isspace():
                    buf_chars = []
                    buf_units = 0.0
                else:
                    buf_chars = [ch]
                    buf_units = round(w, 3)
        else:
            buf_chars.append(ch)
            buf_units += w
    if buf_chars:
        tail_s = "".join(buf_chars).strip()
        if tail_s:
            lines.append(tail_s)

    if len(lines) > max_lines:
        kept = lines[: max_lines - 1]
        kept.append("".join(lines[max_lines - 1 :]))
        return tuple(kept)
    return tuple(lines)


def split_cjk_balanced_lines(
    text: str,
    *,
    max_units_per_line: float = 14.5,
    max_lines: int = 2,
) -> list[str]:
    """Split subtitle text into visually balanced lines while preventing orphan punctuation.

    Inspired by VideoLingo's CJK visual-width typesetter:
    - Never starts a new line with closing punctuation (`。！？，、；：`).
    - Never leaves an opening bracket (`《「（【`) dangling at the end of a line.
    - Balances 2-line splits near the midpoint at natural punctuation/space boundaries.
    """
    if not text:
        return []
    cleaned = " ".join(str(text).split())
    if not cleaned:
        return []
    limit = 4.0 if max_units_per_line < 4.0 else float(max_units_per_line)
    return list(_split_cjk_balanced_lines_cached(cleaned, limit, int(max_lines)))


_HEX_COLOR_RE = re.compile(r"[0-9A-Fa-f]{6}")
_SAFE_FONT_RE = re.compile(r"[,:;='\\\[\]\r\n]")
_KARAOKE_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?|\s+|.")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？；!?;])")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[，、,:：])")
_ASS_BREATH_TAG = r"{\blur0.8\fad(110,120)\fscx97\fscy97\t(0,130,\fscx100\fscy100)}"
_ASS_EDITORIAL_TAG = r"{\blur1.2\fad(140,120)}"
_ASS_EDITORIAL_ACCENT_RE = re.compile(
    r"(「[^」]{1,16}」|“[^”]{1,16}”|【[^】]{1,16}】|《[^》]{1,16}》|"
    r"Muse|Wan\s*2\.1|CosyVoice\d*|Qwen\d*|OK|v\d+(?:\.\d+)+|"
    r"\d+(?:\.\d+)?(?:%|秒|分鐘|分钟|小时|小時|年|天|倍|元|万|萬|亿|億|美元|USD|CNY|GB|TB|ms|px|Hz|kHz|dB|LUFS|fps|°C)?)"
)


@lru_cache(maxsize=4096)
def _format_editorial_line(line: str, accent_ass_bgr: str, reset_style: str = "MuseMain") -> str:
    """Highlight key metrics, brand names, and quoted terms in restrained editorial gold."""
    out: list[str] = []
    pos = 0
    reset_tag = f"{{\\r{reset_style}}}" if reset_style else r"{\r}"
    for m in _ASS_EDITORIAL_ACCENT_RE.finditer(line):
        if m.start() > pos:
            out.append(_escape_ass_text(line[pos : m.start()]))
        out.append(f"{{\\c{accent_ass_bgr}}}{_escape_ass_text(m.group(0))}{reset_tag}")
        pos = m.end()
    if pos < len(line):
        out.append(_escape_ass_text(line[pos:]))
    return "".join(out)



def apply_emphasis_tokens_ass(
    line: str,
    emphasis_tokens: Sequence[str] | None,
    accent_ass_bgr: str,
    reset_style: str = "MuseMain",
) -> str:
    """Highlight director-selected emphasis tokens using restrained ASS inline color tags.

    Escapes all text safely for ASS, avoids nested tags, and preserves line breaks.
    """
    raw = str(line or "")
    if not raw:
        return ""
    tokens = [
        str(tok).strip()
        for tok in (emphasis_tokens or ())
        if str(tok).strip()
    ]
    if not tokens:
        return _escape_ass_text(raw)
    # Match longest tokens first so overlapping terms stay clean
    unique_sorted = sorted(set(tokens), key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(tok) for tok in unique_sorted))
    reset_tag = f"{{\\r{reset_style}}}" if reset_style else r"{\r}"
    out: list[str] = []
    pos = 0
    for m in pattern.finditer(raw):
        if m.start() > pos:
            out.append(_escape_ass_text(raw[pos : m.start()]))
        out.append(f"{{\\c{accent_ass_bgr}}}{_escape_ass_text(m.group(0))}{reset_tag}")
        pos = m.end()
    if pos < len(raw):
        out.append(_escape_ass_text(raw[pos:]))
    return "".join(out)


def hex_to_ass_color(hex_rgb: str, *, alpha: int = 0) -> str:
    """Convert `#RRGGBB` + alpha (0=opaque .. 255=transparent) into ASS `&HAABBGGRR`."""
    raw = str(hex_rgb or "#FFFFFF").strip().lstrip("#")
    if not _HEX_COLOR_RE.fullmatch(raw):
        raw = "FFFFFF"
    r, g, b = raw[0:2].upper(), raw[2:4].upper(), raw[4:6].upper()
    a = max(0, min(255, int(alpha)))
    return f"&H{a:02X}{b}{g}{r}"


@lru_cache(maxsize=8192)
def _format_ass_timestamp_cs(cs_total: int) -> str:
    hours, rem = divmod(cs_total, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _format_ass_timestamp(seconds: float) -> str:
    cs_total = int(round(float(seconds) * 100))
    return _format_ass_timestamp_cs(0 if cs_total < 0 else cs_total)


@lru_cache(maxsize=4096)
def _split_segment_chunks_cached(raw_text: str, chunk_limit: float) -> tuple[tuple[str, ...], tuple[float, ...], float]:
    total_units = measure_visual_units(raw_text)
    if total_units <= chunk_limit:
        w0 = 1.0 if total_units < 1.0 else total_units
        return (raw_text,), (w0,), w0
    raw_clauses = [c.strip() for c in _SENTENCE_SPLIT_RE.split(raw_text) if c.strip()]
    clauses: list[str] = []
    for seg_cl in raw_clauses:
        if measure_visual_units(seg_cl) > chunk_limit:
            sub = [s.strip() for s in _CLAUSE_SPLIT_RE.split(seg_cl) if s.strip()]
            clauses.extend(sub if len(sub) > 1 else [seg_cl])
        else:
            clauses.append(seg_cl)
    clause_chunks: list[str] = []
    chunk_weights: list[float] = []
    buf = ""
    buf_units = 0.0
    for cl in clauses:
        cl_units = measure_visual_units(cl)
        if buf and round(buf_units + cl_units, 3) > chunk_limit:
            clause_chunks.append(buf)
            chunk_weights.append(1.0 if buf_units < 1.0 else buf_units)
            buf = cl
            buf_units = cl_units
        else:
            buf = f"{buf}{cl}" if buf else cl
            buf_units = round(buf_units + cl_units, 3) if buf != cl else cl_units
    if buf:
        if clause_chunks and buf_units < 2.0 and (chunk_weights[-1] + buf_units) <= chunk_limit * 1.25:
            clause_chunks[-1] = f"{clause_chunks[-1]}{buf}"
            chunk_weights[-1] = round(chunk_weights[-1] + buf_units, 3)
        else:
            clause_chunks.append(buf)
            chunk_weights.append(1.0 if buf_units < 1.0 else buf_units)
    return tuple(clause_chunks), tuple(chunk_weights), sum(chunk_weights)


@lru_cache(maxsize=2048)
def _tokenize_for_karaoke_cached(line: str) -> tuple[tuple[str, float], ...]:
    natural = _NATURAL_BREAK_PUNCT
    tokens: list[tuple[str, float]] = []
    for tok in _KARAOKE_TOKEN_RE.findall(line):
        if tok.isspace():
            tokens.append((tok, 0.25))
        elif tok in natural:
            tokens.append((tok, 0.65))
        elif len(tok) > 1 and tok[0].isascii():
            tokens.append((tok, max(0.8, len(tok) * 0.28)))
        else:
            tokens.append((tok, 1.0))
    return tuple(tokens)


def _tokenize_for_karaoke(line: str) -> list[tuple[str, float]]:
    """Tokenize a line into CJK characters / Latin words with acoustic duration weights."""
    return list(_tokenize_for_karaoke_cached(line))


def _escape_ass_text(text: str) -> str:
    if "\\" not in text and "{" not in text and "}" not in text:
        return text
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def allocate_karaoke_centiseconds(tokens: Sequence[tuple[str, float]], total_cs: int) -> list[int]:
    """Deterministically distribute `total_cs` across tokens so `sum(durations) == total_cs`."""
    n = len(tokens)
    if not n:
        return []
    budget = n if total_cs < n else int(total_cs)
    weights = [0.05 if (fw := float(w)) < 0.05 else fw for _, w in tokens]
    weight_sum = sum(weights)
    floors: list[int] = []
    fracs: list[float] = []
    floor_sum = 0
    for w in weights:
        val = budget * (w / weight_sum)
        fl = int(val)
        fracs.append(val - fl)
        fval = fl if fl > 1 else 1
        floors.append(fval)
        floor_sum += fval
    diff = budget - floor_sum
    if diff == 0:
        return floors
    order = sorted(range(n), key=fracs.__getitem__, reverse=(diff > 0))
    idx_ptr = 0
    max_iters = n * 4
    while diff != 0 and order:
        target = order[idx_ptr % n]
        if diff > 0:
            floors[target] += 1
            diff -= 1
        elif floors[target] > 1:
            floors[target] -= 1
            diff += 1
        idx_ptr += 1
        if idx_ptr > max_iters and diff < 0:
            break
    return floors


@lru_cache(maxsize=4096)
def _render_karaoke_lines_cached(lines: tuple[str, ...], total_cs: int) -> str:
    line_tokens = [_tokenize_for_karaoke_cached(ln) for ln in lines]
    flat_tokens = [tok for group in line_tokens for tok in group]
    lead_cs = 0
    sweep_cs = total_cs
    n_flat = len(flat_tokens)
    if total_cs >= 35 and n_flat <= total_cs - 12:
        lead_cs = min(6, max(3, total_cs // 25))
        tail_cs = min(8, max(4, total_cs // 20))
        sweep_cs = max(n_flat, total_cs - lead_cs - tail_cs)
    cs_alloc = allocate_karaoke_centiseconds(flat_tokens, sweep_cs)
    ptr = 0
    esc_fn = _escape_ass_text
    rendered_lines: list[str] = []
    for group in line_tokens:
        parts: list[str] = []
        for tok_str, _ in group:
            dur_cs = cs_alloc[ptr]
            ptr += 1
            parts.append(f"{{\\kf{dur_cs}}}{esc_fn(tok_str)}")
        rendered_lines.append("".join(parts))
    lead_tag = f"{{\\k{lead_cs}}}" if lead_cs > 0 else ""
    return lead_tag + r"\N".join(rendered_lines)


def build_cinematic_ass_subtitles(
    segments: Sequence[dict[str, Any]],
    *,
    width: int = 1080,
    height: int = 1920,
    font_family: str | None = None,
    primary_hex: str = "#FFFDF7",
    highlight_hex: str = "#F5B95F",
    outline_hex: str = "#0B0E14",
    karaoke: bool = True,
    subtitle_style: str = "karaoke",
    title_card: str | None = None,
    brand_tag: str = "MUSE STUDIO",
    outro_card: str | None = None,
    total_duration_seconds: float | None = None,
) -> str:
    """Compile timed segments into a resolution-locked Netflix/TikTok-grade ASS script.

    Combines:
    - VideoLingo's `golden_unit = min(width, height) / 288.0` proportional scaling.
    - Safe-zone bottom margin (`12%` on 9:16 portrait so platform UI buttons never cover captions;
      `7.5%`–`9.0%` on 16:9 landscape).
    - `subtitle_style="karaoke"`: smooth `\\kf` sweep highlight.
    - `subtitle_style="editorial"`: restrained documentary/cinema ivory captions with subtle gold
      accent on key phrases/numbers, diffused soft shadow, and zero KTV scale bounce.
    - Optional opening `title_card` overlay with brand eyebrow for finished short-film framing.
    """
    w = max(320, int(width))
    h = max(320, int(height))
    short_side = min(w, h)
    golden_unit = short_side / 288.0
    is_portrait = h > w
    is_editorial = str(subtitle_style or "karaoke").strip().lower() == "editorial"
    use_karaoke = bool(karaoke) and not is_editorial

    font_size = max(
        20,
        int(round((14.0 if is_portrait else (15.8 if is_editorial else 17.5)) * golden_unit)),
    )
    outline_px = round(max(1.4, (0.72 if is_editorial else 0.90) * golden_unit), 2)
    shadow_px = round(max(1.2, (0.68 if is_editorial else 0.55) * golden_unit), 2)
    spacing_px = round((0.65 if is_editorial else 0.42) * golden_unit, 2)
    margin_v = int(round(h * (0.125 if is_portrait else (0.088 if is_editorial else 0.082))))
    margin_h = int(round(w * (0.080 if is_editorial else 0.075)))
    max_units = 13.5 if is_portrait else (20.0 if is_editorial else 19.5)
    chunk_limit = max_units * (1.35 if is_editorial else 1.65)

    # In ASS \kf karaoke: SecondaryColour is shown BEFORE sweep, PrimaryColour AFTER sweep.
    primary_ass = hex_to_ass_color(highlight_hex if use_karaoke else primary_hex, alpha=0)
    secondary_ass = hex_to_ass_color(primary_hex, alpha=24 if use_karaoke else 0)
    outline_ass = hex_to_ass_color(outline_hex, alpha=28 if is_editorial else 12)
    back_ass = hex_to_ass_color("#04060B", alpha=76 if is_editorial else 96)
    accent_raw = str(highlight_hex or "#F5C77A").strip().lstrip("#")
    if not _HEX_COLOR_RE.fullmatch(accent_raw):
        accent_raw = "F5C77A"
    accent_ass_bgr = f"&H{accent_raw[4:6].upper()}{accent_raw[2:4].upper()}{accent_raw[0:2].upper()}&"

    resolved_family = font_family
    if not resolved_family:
        try:
            from muse.video_visual_archetypes import resolve_default_ass_font_family

            resolved_family = resolve_default_ass_font_family()
        except Exception:
            resolved_family = "Microsoft YaHei UI"
    safe_font = _SAFE_FONT_RE.sub("", str(resolved_family or "Microsoft YaHei")).strip() or "Arial"
    title_font_size = max(24, int(round(20.0 * golden_unit)))
    tag_font_size = max(13, int(round(9.5 * golden_unit)))
    title_margin_v = int(round(h * 0.10))
    tag_margin_v = int(round(h * 0.062))
    title_margin_l = int(round(w * 0.055))
    tag_ass = hex_to_ass_color(highlight_hex, alpha=16)

    lines_out = [
        "[Script Info]",
        "Title: Muse Hyper-Fusion Cinematic Subtitles",
        "ScriptType: v4.00+",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        f"PlayResX: {w}",
        f"PlayResY: {h}",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: MuseMain,{safe_font},{font_size},{primary_ass},{secondary_ass},{outline_ass},{back_ass},"
        f"-1,0,0,0,100,100,{spacing_px},0,1,{outline_px},{shadow_px},2,{margin_h},{margin_h},{margin_v},1",
        f"Style: MuseTitle,{safe_font},{title_font_size},{hex_to_ass_color(primary_hex, alpha=0)},{primary_ass},{outline_ass},{back_ass},"
        f"-1,0,0,0,100,100,{round(0.9 * golden_unit, 2)},0,1,{round(max(1.2, 0.65 * golden_unit), 2)},{shadow_px},7,{title_margin_l},{margin_h},{title_margin_v},1",
        f"Style: MuseTag,{safe_font},{tag_font_size},{tag_ass},{tag_ass},{outline_ass},{back_ass},"
        f"-1,0,0,0,100,100,{round(1.6 * golden_unit, 2)},0,1,{round(max(1.0, 0.45 * golden_unit), 2)},{round(max(0.8, 0.4 * golden_unit), 2)},7,{title_margin_l},{margin_h},{tag_margin_v},1",
    ]

    # Optional per-speaker color-coded styles for dual-host podcast dialogue mode
    speaker_styles: dict[str, tuple[str, str]] = {}
    for seg in segments:
        spk_name = str(seg.get("speaker_name") or "").strip()
        if not spk_name or spk_name in speaker_styles:
            continue
        spk_hex = str(seg.get("speaker_color_hex") or "").strip()
        if not spk_hex:
            spk_hex = "#FF8DA1" if str(seg.get("speaker_gender") or "").strip().lower() == "female" else highlight_hex
        style_name = f"MuseSpk{len(speaker_styles) + 1}"
        spk_primary = hex_to_ass_color(spk_hex if use_karaoke else primary_hex, alpha=0)
        spk_clean_hex = spk_hex.lstrip("#")
        if not _HEX_COLOR_RE.fullmatch(spk_clean_hex):
            spk_clean_hex = accent_raw
        spk_bgr = f"&H{spk_clean_hex[4:6].upper()}{spk_clean_hex[2:4].upper()}{spk_clean_hex[0:2].upper()}&"
        lines_out.append(
            f"Style: {style_name},{safe_font},{font_size},{spk_primary},{secondary_ass},{outline_ass},{back_ass},"
            f"-1,0,0,0,100,100,{spacing_px},0,1,{outline_px},{shadow_px},2,{margin_h},{margin_h},{margin_v},1"
        )
        speaker_styles[spk_name] = (style_name, spk_bgr)

    lines_out.extend([
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    append_event = lines_out.append
    fmt_ts = _format_ass_timestamp
    clean_title = str(title_card or "").strip()
    if clean_title:
        clean_brand = str(brand_tag or "MUSE STUDIO").strip()
        if clean_brand:
            append_event(
                f"Dialogue: 1,0:00:00.20,0:00:02.60,MuseTag,,0,0,0,,"
                f"{{\\blur0.6\\fad(280,380)}}{_escape_ass_text(clean_brand)}"
            )
        append_event(
            f"Dialogue: 1,0:00:00.30,0:00:02.75,MuseTitle,,0,0,0,,"
            f"{{\\blur0.7\\fad(320,420)}}{_escape_ass_text(clean_title)}"
        )

    clean_outro = str(outro_card or "").strip()
    if clean_outro:
        inferred_end = max(
            (float(s.get("end_seconds", 0.0)) for s in segments),
            default=3.0,
        )
        end_total = max(inferred_end, float(total_duration_seconds or inferred_end))
        outro_end = max(1.0, end_total - 0.10)
        outro_start = max(0.2, outro_end - min(2.0, max(1.0, end_total * 0.14)))
        append_event(
            f"Dialogue: 1,{fmt_ts(outro_start)},{fmt_ts(outro_end)},MuseTag,,0,0,0,,"
            f"{{\\an8\\blur0.6\\fad(260,340)}}{_escape_ass_text(clean_outro)}"
        )

    split_chunks_fn = _split_segment_chunks_cached
    split_lines_cached = _split_cjk_balanced_lines_cached
    esc_fn = _escape_ass_text
    karaoke_cached = _render_karaoke_lines_cached
    fmt_ts_cs = _format_ass_timestamp_cs
    breath_tag = _ASS_EDITORIAL_TAG if is_editorial else _ASS_BREATH_TAG
    prev_end = 0.0

    for seg in segments:
        raw_text = str(seg.get("text") or "").strip()
        if not raw_text:
            continue
        start_s = float(seg.get("start_seconds", 0.0))
        if start_s < prev_end:
            start_s = prev_end
        end_s = float(seg.get("end_seconds", start_s + 1.5))
        if end_s < start_s + 0.12:
            end_s = start_s + 0.12
        prev_end = end_s

        clause_chunks, chunk_weights, weight_total = split_chunks_fn(raw_text, chunk_limit)
        seg_dur = end_s - start_s
        cursor = start_s
        last_chunk_idx = len(clause_chunks) - 1

        spk_raw = seg.get("speaker_name")
        if spk_raw:
            spk_name = str(spk_raw).strip()
            cue_style, cue_bgr = speaker_styles.get(spk_name, ("MuseMain", accent_ass_bgr))
            spk_esc = esc_fn(spk_name)
        else:
            spk_name = ""
            cue_style = "MuseMain"
            cue_bgr = accent_ass_bgr
            spk_esc = ""

        for idx in range(last_chunk_idx + 1):
            chunk = clause_chunks[idx]
            if idx == last_chunk_idx:
                sub_end = max(cursor + 0.08, end_s)
            else:
                remaining_floor = (last_chunk_idx - idx) * 0.08
                raw_end = round(cursor + seg_dur * (chunk_weights[idx] / weight_total), 3)
                sub_end = min(end_s - remaining_floor, max(cursor + 0.08, raw_end))
            lines = split_lines_cached(chunk, max_units, 2)
            total_cs = int(round((sub_end - cursor) * 100))
            if total_cs < 8:
                total_cs = 8
            spk_prefix = (
                f"{{\\c{cue_bgr}}}{spk_esc}：{{\\r{cue_style}}}"
                if (spk_name and idx == 0)
                else ""
            )

            if use_karaoke:
                ass_body = breath_tag + spk_prefix + karaoke_cached(lines, total_cs)
            elif is_editorial:
                ass_body = breath_tag + spk_prefix + r"\N".join(_format_editorial_line(ln, cue_bgr, cue_style) for ln in lines)
            else:
                ass_body = breath_tag + spk_prefix + r"\N".join(esc_fn(ln) for ln in lines)

            cs_start = int(round(cursor * 100))
            cs_end = int(round(sub_end * 100))
            append_event(
                f"Dialogue: 0,{fmt_ts_cs(0 if cs_start < 0 else cs_start)},{fmt_ts_cs(0 if cs_end < 0 else cs_end)},"
                f"{cue_style},{spk_esc},0,0,0,,{ass_body}"
            )
            cursor = sub_end

    return "\n".join(lines_out) + "\n"


# ---------------------------------------------------------------------------
# 3. Signal-Driven Breath-Preserving Silence Trimming & Adaptive Cut Detector
#    (Clean-room synthesis of Auto-Editor + PySceneDetect)
# ---------------------------------------------------------------------------


def compute_energy_keep_windows(
    wav_path: str | Path,
    *,
    window_ms: int = 25,
    silence_threshold_db: float = -40.0,
    pad_before_ms: int = 80,
    pad_after_ms: int = 160,
    min_cut_gap_ms: int = 280,
) -> dict[str, Any]:
    """Analyze a PCM16 WAV using boolean energy mask dilation (Auto-Editor style).

    Tightens dead air longer than `min_cut_gap_ms` while preserving natural pre-phonation
    breaths (`pad_before_ms`) and consonant/reverb tails (`pad_after_ms`).
    """
    path = Path(wav_path)
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if rate <= 0 or nframes <= 0 or sampwidth != 2:
        dur = round(nframes / max(1, rate), 3)
        return {
            "total_duration_seconds": dur,
            "kept_duration_seconds": dur,
            "saved_seconds": 0.0,
            "windows": [(0.0, dur)] if dur > 0 else [],
        }

    total_dur = nframes / float(rate)
    win_ms = max(5, int(window_ms))
    frames_per_win = max(1, int(round(rate * (win_ms / 1000.0))))
    bytes_per_frame = channels * 2
    win_bytes = frames_per_win * bytes_per_frame
    thresh_linear = 32768.0 * (10.0 ** (float(silence_threshold_db) / 20.0))
    thresh_sq = thresh_linear * thresh_linear

    active_mask: list[bool] = []
    total_samples = len(raw) // 2
    samples_per_win = win_bytes // 2
    rust_mask: list[bool] | None = None
    if total_samples > 0 and samples_per_win > 0:
        try:
            from muse.native_dsp import compute_energy_mask_i16_fast
            rust_mask = compute_energy_mask_i16_fast(raw, samples_per_win, thresh_sq)
        except Exception:
            rust_mask = None
    if rust_mask is not None:
        active_mask = rust_mask
    elif _np is not None and total_samples > 0 and samples_per_win > 0:
        arr = _np.frombuffer(raw, dtype="<i2", count=total_samples)
        full_wins = total_samples // samples_per_win
        if full_wins > 0:
            blocks = arr[: full_wins * samples_per_win].reshape(full_wins, samples_per_win).astype(_np.float64)
            mean_sq_arr = _np.mean(blocks * blocks, axis=1)
            active_mask.extend((mean_sq_arr >= thresh_sq).tolist())
        rem = total_samples - full_wins * samples_per_win
        if rem > 0:
            tail = arr[full_wins * samples_per_win :].astype(_np.float64)
            active_mask.append(bool(float(_np.mean(tail * tail)) >= thresh_sq))
    else:
        for offset in range(0, len(raw), win_bytes):
            chunk = raw[offset : offset + win_bytes]
            sample_count = len(chunk) // 2
            if sample_count == 0:
                break
            samples = struct.unpack(f"<{sample_count}h", chunk[: sample_count * 2])
            mean_sq = sum(s * s for s in samples) / sample_count
            active_mask.append(mean_sq >= thresh_sq)

    if not active_mask or not any(active_mask):
        return {
            "total_duration_seconds": round(total_dur, 3),
            "kept_duration_seconds": round(total_dur, 3),
            "saved_seconds": 0.0,
            "windows": [(0.0, round(total_dur, 3))],
        }

    # O(N) difference-array asymmetric boolean dilation (Auto-Editor margin algebra)
    pre_bins = max(0, int(round(pad_before_ms / win_ms)))
    post_bins = max(0, int(round(pad_after_ms / win_ms)))
    n_bins = len(active_mask)
    diff = [0] * (n_bins + 1)
    for idx, val in enumerate(active_mask):
        if val:
            lo = 0 if idx < pre_bins else idx - pre_bins
            hi = n_bins if idx + post_bins + 1 > n_bins else idx + post_bins + 1
            diff[lo] += 1
            diff[hi] -= 1
    dilated = [False] * n_bins
    acc = 0
    for idx in range(n_bins):
        acc += diff[idx]
        if acc > 0:
            dilated[idx] = True

    # Bridge micro-gaps shorter than min_cut_gap_ms so speech rhythm never sounds choppy
    min_gap_bins = max(1, int(round(min_cut_gap_ms / win_ms)))
    run_start: int | None = None
    for idx, val in enumerate(dilated):
        if not val and run_start is None:
            run_start = idx
        elif val and run_start is not None:
            if 0 < (idx - run_start) < min_gap_bins and run_start > 0:
                dilated[run_start:idx] = [True] * (idx - run_start)
            run_start = None

    win_sec = frames_per_win / float(rate)
    windows: list[tuple[float, float]] = []
    seg_start: int | None = None
    for idx, val in enumerate(dilated):
        if val and seg_start is None:
            seg_start = idx
        elif not val and seg_start is not None:
            windows.append((round(seg_start * win_sec, 3), round(min(total_dur, idx * win_sec), 3)))
            seg_start = None
    if seg_start is not None:
        windows.append((round(seg_start * win_sec, 3), round(total_dur, 3)))

    kept_dur = round(sum(e - s for s, e in windows), 3)
    return {
        "total_duration_seconds": round(total_dur, 3),
        "kept_duration_seconds": kept_dur,
        "saved_seconds": round(max(0.0, total_dur - kept_dur), 3),
        "windows": windows,
    }


def detect_adaptive_scene_cuts(
    frame_scores: Sequence[float],
    *,
    fps: float = 24.0,
    adaptive_ratio: float = 3.0,
    min_content_val: float = 12.0,
    window_width: int = 3,
    min_scene_seconds: float = 0.6,
) -> list[dict[str, float | int]]:
    """Two-pass rolling-average adaptive cut detector (inspired by PySceneDetect AdaptiveDetector).

    Suppresses false cuts during fast camera pans by requiring a frame delta to exceed BOTH
    `min_content_val` AND `adaptive_ratio * local_rolling_neighbor_mean`, spaced by `min_scene_seconds`.
    """
    if _np is not None and isinstance(frame_scores, _np.ndarray) and frame_scores.size >= 256:
        try:
            from muse.native_dsp import detect_adaptive_scene_cuts_fast

            fast_cuts = detect_adaptive_scene_cuts_fast(
                frame_scores,
                fps=fps,
                adaptive_ratio=adaptive_ratio,
                min_content_val=min_content_val,
                window_width=window_width,
                min_scene_seconds=min_scene_seconds,
            )
            if fast_cuts is not None:
                return fast_cuts
        except Exception:
            pass
    n = len(frame_scores)
    rate = 1.0 if fps < 1.0 else float(fps)
    w = 1 if window_width < 1 else int(window_width)
    min_gap_frames = max(1, int(round(float(min_scene_seconds) * rate)))

    cuts: list[dict[str, float | int]] = []
    append_cut = cuts.append
    last_cut_frame = -min_gap_frames
    for i, raw_val in enumerate(frame_scores):
        if raw_val < min_content_val or (i - last_cut_frame) < min_gap_frames:
            continue
        val = float(raw_val)
        lo = 0 if i < w else i - w
        hi = n if i + w + 1 > n else i + w + 1
        cnt = hi - lo - 1
        if cnt > 0:
            s_acc = 0.0
            for j in range(lo, i):
                v = float(frame_scores[j])
                if v > 0.0:
                    s_acc += v
            for j in range(i + 1, hi):
                v = float(frame_scores[j])
                if v > 0.0:
                    s_acc += v
            local_mean = s_acc / cnt
        else:
            local_mean = 0.0
        denom = 0.25 if local_mean < 0.25 else local_mean
        ratio = val / denom
        if ratio >= adaptive_ratio:
            append_cut({
                "frame": i,
                "time_seconds": round(i / rate, 3),
                "content_score": round(val, 3),
                "adaptive_ratio": round(ratio, 3),
            })
            last_cut_frame = i
    return cuts


# ---------------------------------------------------------------------------
# 4. Dual Lossless NLE Project Interchange: OpenTimelineIO + Jianying/CapCut
#    (Clean-room synthesis of ASWF OpenTimelineIO & pyJianYingDraft schemas)
# ---------------------------------------------------------------------------


def _otio_rational_time(seconds: float, rate: int) -> dict[str, Any]:
    frames = int(round(max(0.0, float(seconds)) * int(rate)))
    return {
        "OTIO_SCHEMA": "RationalTime.1",
        "rate": float(rate),
        "value": float(frames),
    }


def _otio_time_range(start_seconds: float, duration_seconds: float, rate: int) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "start_time": _otio_rational_time(start_seconds, rate),
        "duration": _otio_rational_time(duration_seconds, rate),
    }


def build_opentimelineio_document(
    *,
    title: str,
    fps: int,
    width: int,
    height: int,
    scenes: Sequence[dict[str, Any]],
    segments: Sequence[dict[str, Any]],
    boundary_transitions: Sequence[float] = (),
    narration_relpath: str = "narration/voiceover.wav",
    bgm_relpath: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a standards-compliant ASWF OpenTimelineIO (`Timeline.1`) interchange JSON."""
    rate = max(1, int(fps))
    video_children: list[dict[str, Any]] = []
    total_dur = 0.0

    for idx, (sc, seg) in enumerate(zip(scenes, segments), start=1):
        dur = max(0.1, float(seg.get("duration_seconds", 2.0)))
        trans_before = float(boundary_transitions[idx - 2]) if idx >= 2 and (idx - 2) < len(boundary_transitions) else 0.0
        if trans_before > 0:
            half_frames = max(1, int(round((trans_before * 0.5) * rate)))
            video_children.append({
                "OTIO_SCHEMA": "Transition.1",
                "name": f"xfade_{idx - 1}_{idx}",
                "transition_type": "SMPTE_Dissolve",
                "in_offset": {"OTIO_SCHEMA": "RationalTime.1", "rate": float(rate), "value": float(half_frames)},
                "out_offset": {"OTIO_SCHEMA": "RationalTime.1", "rate": float(rate), "value": float(half_frames)},
                "metadata": {"muse_transition_seconds": round(trans_before, 3)},
            })
        clip_rel = str(sc.get("clip_relpath") or f"scenes/scene_{idx:02d}.mp4")
        video_children.append({
            "OTIO_SCHEMA": "Clip.2",
            "name": str(sc.get("title") or sc.get("id") or f"Scene {idx}"),
            "source_range": _otio_time_range(0.0, dur, rate),
            "media_references": {
                "DEFAULT_MEDIA": {
                    "OTIO_SCHEMA": "ExternalReference.1",
                    "name": Path(clip_rel).name,
                    "target_url": clip_rel,
                    "available_range": _otio_time_range(0.0, dur, rate),
                    "metadata": {"width": int(width), "height": int(height)},
                }
            },
            "DEFAULT_MEDIA_KEY": "DEFAULT_MEDIA",
            "effects": [],
            "markers": [
                {
                    "OTIO_SCHEMA": "Marker.2",
                    "name": str(sc.get("id") or f"scene_{idx}"),
                    "color": "GOLD",
                    "marked_range": _otio_time_range(0.0, min(0.5, dur), rate),
                    "comment": str(seg.get("text") or sc.get("narration") or "")[:160],
                }
            ],
            "metadata": {
                "scene_id": str(sc.get("id") or f"scene_{idx}"),
                "visual_prompt": str(sc.get("visual_prompt") or ""),
                "camera_move": str(sc.get("camera_move") or ""),
            },
        })
        total_dur += dur

    total_dur = round(max(0.1, total_dur), 3)
    tracks: list[dict[str, Any]] = [
        {
            "OTIO_SCHEMA": "Track.1",
            "name": "V1 - Muse Storyboard Video",
            "kind": "Video",
            "children": video_children,
            "metadata": {"canvas_width": int(width), "canvas_height": int(height)},
        },
        {
            "OTIO_SCHEMA": "Track.1",
            "name": "A1 - Local TTS Narration",
            "kind": "Audio",
            "children": [
                {
                    "OTIO_SCHEMA": "Clip.2",
                    "name": "Voiceover",
                    "source_range": _otio_time_range(0.0, total_dur, rate),
                    "media_references": {
                        "DEFAULT_MEDIA": {
                            "OTIO_SCHEMA": "ExternalReference.1",
                            "name": Path(narration_relpath).name,
                            "target_url": narration_relpath,
                            "available_range": _otio_time_range(0.0, total_dur, rate),
                        }
                    },
                    "DEFAULT_MEDIA_KEY": "DEFAULT_MEDIA",
                    "effects": [],
                    "markers": [],
                    "metadata": {"role": "dialogue", "loudness_target_lufs": -16.0},
                }
            ],
            "metadata": {},
        },
    ]

    if bgm_relpath:
        tracks.append({
            "OTIO_SCHEMA": "Track.1",
            "name": "A2 - Ducked BGM Bed",
            "kind": "Audio",
            "children": [
                {
                    "OTIO_SCHEMA": "Clip.2",
                    "name": "BGM Bed",
                    "source_range": _otio_time_range(0.0, total_dur, rate),
                    "media_references": {
                        "DEFAULT_MEDIA": {
                            "OTIO_SCHEMA": "ExternalReference.1",
                            "name": Path(bgm_relpath).name,
                            "target_url": bgm_relpath,
                            "available_range": _otio_time_range(0.0, total_dur, rate),
                        }
                    },
                    "DEFAULT_MEDIA_KEY": "DEFAULT_MEDIA",
                    "effects": [],
                    "markers": [],
                    "metadata": {"role": "music", "sidechain_ducked": True},
                }
            ],
            "metadata": {},
        })

    return {
        "OTIO_SCHEMA": "Timeline.1",
        "name": str(title)[:160],
        "global_start_time": _otio_rational_time(0.0, rate),
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": tracks,
            "metadata": {},
        },
        "metadata": {
            "generator": "Muse Hyper-Fusion Video Engine",
            "canvas": {"width": int(width), "height": int(height), "fps": rate},
            **(metadata or {}),
        },
    }


def _det_uuid(seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]
    return str(uuid.UUID(digest)).upper()


def build_jianying_draft_bundle(
    *,
    draft_id: str,
    title: str,
    width: int,
    height: int,
    fps: int,
    scenes: Sequence[dict[str, Any]],
    segments: Sequence[dict[str, Any]],
    narration_relpath: str = "narration/voiceover.wav",
    bgm_relpath: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Build native Jianying Pro / CapCut `draft_content.json` + `draft_meta_info.json` payloads.

    Uses Jianying's exact microsecond (`1_000_000 us/s`) timeline convention and relational
    `materials` <-> `tracks.segments` UUID binding so creators can open the package directly
    in Jianying/CapCut with separate Video, Voiceover, BGM, and Editable Text Subtitle tracks.
    """
    w = max(320, int(width))
    h = max(320, int(height))
    rate = float(max(1, int(fps)))
    ratio_label = "9:16" if h > w else ("16:9" if w > h else "1:1")

    video_materials: list[dict[str, Any]] = []
    audio_materials: list[dict[str, Any]] = []
    text_materials: list[dict[str, Any]] = []
    speed_materials: list[dict[str, Any]] = []

    video_segments: list[dict[str, Any]] = []
    audio_vox_segments: list[dict[str, Any]] = []
    audio_bgm_segments: list[dict[str, Any]] = []
    text_segments: list[dict[str, Any]] = []

    cursor_us = 0
    for idx, (sc, seg) in enumerate(zip(scenes, segments), start=1):
        dur_s = max(0.1, float(seg.get("duration_seconds", 2.0)))
        dur_us = max(100_000, int(round(dur_s * 1_000_000)))
        clip_rel = str(sc.get("clip_relpath") or f"scenes/scene_{idx:02d}.mp4")

        v_mat_id = _det_uuid(f"{draft_id}:vmat:{idx}")
        v_spd_id = _det_uuid(f"{draft_id}:vspd:{idx}")
        v_seg_id = _det_uuid(f"{draft_id}:vseg:{idx}")

        video_materials.append({
            "id": v_mat_id,
            "type": "video",
            "path": clip_rel,
            "material_name": Path(clip_rel).name,
            "width": w,
            "height": h,
            "duration": dur_us,
            "has_audio": False,
            "crop_ratio": "free",
        })
        speed_materials.append({"id": v_spd_id, "type": "speed", "speed": 1.0, "mode": 0})
        video_segments.append({
            "id": v_seg_id,
            "material_id": v_mat_id,
            "extra_material_refs": [v_spd_id],
            "source_timerange": {"start": 0, "duration": dur_us},
            "target_timerange": {"start": cursor_us, "duration": dur_us},
            "speed": 1.0,
            "volume": 0.0,
            "visible": True,
            "render_index": 0,
        })

        caption_text = "\n".join(
            split_cjk_balanced_lines(
                str(seg.get("text") or sc.get("narration") or ""),
                max_units_per_line=13.5 if h > w else 24.0,
                max_lines=2,
            )
        )
        if caption_text:
            t_mat_id = _det_uuid(f"{draft_id}:tmat:{idx}")
            t_seg_id = _det_uuid(f"{draft_id}:tseg:{idx}")
            text_content_json = json.dumps(
                {
                    "text": caption_text,
                    "styles": [
                        {
                            "fill": {"content": {"solid": {"color": [1.0, 0.98, 0.94]}}},
                            "range": [0, len(caption_text)],
                            "size": 8.0 if h > w else 7.0,
                            "bold": True,
                            "strokes": [{"content": {"solid": {"color": [0.05, 0.06, 0.09]}}, "width": 0.08}],
                        }
                    ],
                },
                ensure_ascii=False,
            )
            text_materials.append({
                "id": t_mat_id,
                "type": "subtitle",
                "content": text_content_json,
                "alignment": 1,
                "font_size": 8.0 if h > w else 7.0,
                "text_color": "#FFFDF7",
                "border_color": "#0B0E14",
                "border_width": 0.08,
            })
            text_segments.append({
                "id": t_seg_id,
                "material_id": t_mat_id,
                "extra_material_refs": [],
                "source_timerange": {"start": 0, "duration": dur_us},
                "target_timerange": {"start": cursor_us, "duration": dur_us},
                "visible": True,
                "render_index": 14000,
                "clip": {"alpha": 1.0, "rotation": 0.0, "scale": {"x": 1.0, "y": 1.0}, "transform": {"x": 0.0, "y": -0.74}},
            })

        cursor_us += dur_us

    total_us = max(100_000, cursor_us)
    vox_mat_id = _det_uuid(f"{draft_id}:amat:vox")
    vox_spd_id = _det_uuid(f"{draft_id}:aspd:vox")
    vox_seg_id = _det_uuid(f"{draft_id}:aseg:vox")
    audio_materials.append({
        "id": vox_mat_id,
        "type": "extract_music",
        "path": narration_relpath,
        "name": Path(narration_relpath).name,
        "duration": total_us,
    })
    speed_materials.append({"id": vox_spd_id, "type": "speed", "speed": 1.0, "mode": 0})
    audio_vox_segments.append({
        "id": vox_seg_id,
        "material_id": vox_mat_id,
        "extra_material_refs": [vox_spd_id],
        "source_timerange": {"start": 0, "duration": total_us},
        "target_timerange": {"start": 0, "duration": total_us},
        "speed": 1.0,
        "volume": 1.0,
        "visible": True,
    })

    tracks: list[dict[str, Any]] = [
        {"id": _det_uuid(f"{draft_id}:track:video"), "type": "video", "attribute": 0, "flag": 0, "segments": video_segments},
        {"id": _det_uuid(f"{draft_id}:track:text"), "type": "text", "attribute": 0, "flag": 0, "segments": text_segments},
        {"id": _det_uuid(f"{draft_id}:track:vox"), "type": "audio", "attribute": 0, "flag": 0, "segments": audio_vox_segments},
    ]

    if bgm_relpath:
        bgm_mat_id = _det_uuid(f"{draft_id}:amat:bgm")
        bgm_spd_id = _det_uuid(f"{draft_id}:aspd:bgm")
        bgm_seg_id = _det_uuid(f"{draft_id}:aseg:bgm")
        audio_materials.append({
            "id": bgm_mat_id,
            "type": "music",
            "path": bgm_relpath,
            "name": Path(bgm_relpath).name,
            "duration": total_us,
        })
        speed_materials.append({"id": bgm_spd_id, "type": "speed", "speed": 1.0, "mode": 0})
        audio_bgm_segments.append({
            "id": bgm_seg_id,
            "material_id": bgm_mat_id,
            "extra_material_refs": [bgm_spd_id],
            "source_timerange": {"start": 0, "duration": total_us},
            "target_timerange": {"start": 0, "duration": total_us},
            "speed": 1.0,
            "volume": 0.16,
            "visible": True,
        })
        tracks.append(
            {"id": _det_uuid(f"{draft_id}:track:bgm"), "type": "audio", "attribute": 0, "flag": 0, "segments": audio_bgm_segments}
        )

    draft_content: dict[str, Any] = {
        "id": _det_uuid(f"{draft_id}:root"),
        "name": str(title)[:120],
        "duration": total_us,
        "fps": rate,
        "color_space": 0,
        "canvas_config": {"width": w, "height": h, "ratio": ratio_label},
        "config": {
            "maintrack_adsorb": True,
            "subtitle_sync": True,
            "video_mute": False,
            "material_save_mode": 0,
        },
        "platform": {"app_id": 3704, "app_source": "lv", "app_version": "5.9.0", "os": "windows"},
        "last_modified_platform": {"app_id": 3704, "app_source": "lv", "app_version": "5.9.0", "os": "windows"},
        "keyframes": {
            "adjusts": [], "audios": [], "effects": [], "filters": [],
            "handwrites": [], "stickers": [], "texts": [], "videos": [],
        },
        "materials": {
            "videos": video_materials,
            "audios": audio_materials,
            "texts": text_materials,
            "speeds": speed_materials,
            "transitions": [],
            "canvases": [],
            "effects": [],
            "material_animations": [],
        },
        "tracks": tracks,
    }

    draft_meta_info: dict[str, Any] = {
        "draft_id": draft_content["id"],
        "draft_name": str(title)[:120],
        "tm_duration": total_us,
        "draft_materials_copied": False,
        "muse_generator": "muse.video_hyperfusion_engine",
    }
    return {
        "draft_content": draft_content,
        "draft_meta_info": draft_meta_info,
    }
