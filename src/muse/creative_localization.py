"""Multi-locale derivative localization engine (zh-CN Simplified Mandarin & en-US Overseas Creator Kit).

Takes an existing Muse delivery directory (typically a Cantonese zh-HK master) and produces
publish-ready localized packs, timestamp-preserving mono & bilingual SRT subtitles, and optional
localized dual-aspect covers without mutating the master delivery's SHA-256 files.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

SUPPORTED_LOCALES: tuple[str, ...] = ("zh-CN", "en-US")

# Ordered multi-character Cantonese / Traditional phrases -> idiomatic Simplified Mandarin
_HK_TO_CN_PHRASES: tuple[tuple[str, str], ...] = (
    ("點樣", "怎么"),
    ("點解", "为什么"),
    ("我哋", "我们"),
    ("你哋", "你们"),
    ("佢哋", "他们"),
    ("唔使", "不用"),
    ("唔係", "不是"),
    ("唔會", "不会"),
    ("唔好", "不要"),
    ("唔知", "不知"),
    ("搞掂", "搞定"),
    ("穩陣", "稳妥"),
    ("真係", "真的"),
    ("其實", "其实"),
    ("即刻", "立刻"),
    ("同埋", "以及"),
    ("幫手", "帮忙"),
    ("睇吓", "看看"),
    ("睇明", "看懂"),
    ("聽日", "明天"),
    ("今日", "今天"),
    ("邊個", "哪个"),
    ("邊類", "哪类"),
    ("仲有", "还有"),
    ("亦都", "也都"),
    ("跟住", "跟着"),
    ("一次過", "一次性"),
    ("雙倍提速", "双倍提速"),
    ("雙畫幅", "双画幅"),
    ("橫豎", "横竖"),
    ("視頻", "视频"),
    ("實測", "实测"),
    ("實戰", "实战"),
    ("腳本", "脚本"),
    ("標題", "标题"),
    ("質檢", "质检"),
    ("離線", "离线"),
    ("響度", "响度"),
    ("覆核", "复核"),
    ("覆盤", "复盘"),
    ("創作者", "创作者"),
    ("自媒體", "自媒体"),
    ("工作流", "工作流"),
    ("專題", "专题"),
    ("鏡頭", "镜头"),
    ("畫面", "画面"),
    ("開箱即用", "开箱即用"),
    ("對比", "对比"),
    ("誤區", "误区"),
    ("步驟", "步骤"),
    ("進階", "进阶"),
    ("終極", "终极"),
    ("總結", "总结"),
    ("路線圖", "路线图"),
    ("選擇", "选择"),
    ("節奏", "节奏"),
    ("檢查", "检查"),
    ("清單", "清单"),
    ("轉換", "转换"),
    ("壓縮", "压缩"),
    ("時間", "时间"),
    ("體驗", "体验"),
    ("鏈接", "链接"),
    ("點擊", "点击"),
    ("關注", "关注"),
    ("評論", "评论"),
    ("點讚", "点赞"),
    ("點評", "点评"),
    ("雲端", "云端"),
    ("排隊", "排队"),
    ("優化", "优化"),
    ("自動", "自动"),
    ("對齊", "对齐"),
    ("剪片", "剪辑"),
    ("出片", "出片"),
    ("配音", "配音"),
)

_HK_TO_CN_CHARS: dict[str, str] = str.maketrans({
    "嘅": "的",
    "喺": "在",
    "咗": "了",
    "唔": "不",
    "睇": "看",
    "講": "说",
    "佢": "他",
    "嚟": "来",
    "畀": "给",
    "擺": "放",
    "搵": "找",
    "啲": "些",
    "個": "个",
    "這": "这",
    "為": "为",
    "與": "与",
    "從": "从",
    "點": "点",
    "雙": "双",
    "畫": "画",
    "實": "实",
    "戰": "战",
    "腳": "脚",
    "標": "标",
    "題": "题",
    "質": "质",
    "檢": "检",
    "離": "离",
    "線": "线",
    "響": "响",
    "覆": "复",
    "盤": "盘",
    "創": "创",
    "體": "体",
    "專": "专",
    "鏡": "镜",
    "頭": "头",
    "開": "开",
    "對": "对",
    "誤": "误",
    "區": "区",
    "進": "进",
    "階": "阶",
    "終": "终",
    "極": "极",
    "總": "总",
    "結": "结",
    "選": "选",
    "擇": "择",
    "節": "节",
    "查": "查",
    "單": "单",
    "轉": "转",
    "換": "换",
    "時": "时",
    "間": "间",
    "驗": "验",
    "關": "关",
    "評": "评",
    "論": "论",
    "雲": "云",
    "優": "优",
    "動": "动",
    "齊": "齐",
    "學": "学",
    "會": "会",
    "讓": "让",
    "給": "给",
    "經": "经",
    "過": "过",
    "現": "现",
    "機": "机",
    "電": "电",
    "腦": "脑",
    "網": "网",
    "數": "数",
    "據": "据",
    "無": "无",
    "當": "当",
    "還": "还",
    "沒": "没",
    "說": "说",
    "話": "话",
    "請": "请",
    "問": "问",
    "發": "发",
    "長": "长",
    "業": "业",
    "務": "务",
    "後": "后",
    "裏": "里",
    "裡": "里",
    "稱": "称",
    "準": "准",
    "備": "备",
    "變": "变",
    "簡": "简",
    "繁": "繁",
    "粵": "粤",
    "語": "语",
    "港": "港",
    "廣": "广",
    "東": "东",
})

_SRT_BLOCK_RE = re.compile(
    r"(\d+)\s*\r?\n(\d{2}:\d{2}:\d{2},\d{3}\s*-->\s*\d{2}:\d{2}:\d{2},\d{3})\s*\r?\n(.*?)(?=\r?\n\r?\n|\Z)",
    re.DOTALL,
)


def convert_hk_to_zh_cn(text: str) -> str:
    """Deterministically adapt Cantonese / Traditional Chinese copy to clean Simplified Mandarin."""
    out = str(text or "")
    for src, dst in _HK_TO_CN_PHRASES:
        out = out.replace(src, dst)
    return out.translate(_HK_TO_CN_CHARS)


def _find_master_srt(root: Path) -> Path | None:
    for rel in (
        "landscape_720p/subtitles.srt",
        "portrait_720p/subtitles.srt",
        "subtitles.srt",
    ):
        cand = root / rel
        if cand.is_file() and cand.stat().st_size > 16:
            return cand
    return None


def _parse_srt_blocks(srt_text: str) -> list[dict[str, str]]:
    blocks: list[dict[str, str]] = []
    for m in _SRT_BLOCK_RE.finditer(srt_text.strip()):
        blocks.append({
            "index": m.group(1).strip(),
            "timing": m.group(2).strip(),
            "text": m.group(3).strip(),
        })
    return blocks


def _render_srt_blocks(blocks: list[dict[str, str]]) -> str:
    parts = [f"{b['index']}\n{b['timing']}\n{b['text']}" for b in blocks]
    return "\n\n".join(parts).rstrip() + ("\n" if parts else "")


def _build_en_us_pack(pack: dict[str, Any]) -> dict[str, Any]:
    """Build a structured overseas English creator copy pack grounded in the master creative pack."""
    topic_orig = str(pack.get("topic") or "Local AI Video Workflow").strip()
    brand = str(pack.get("brand_tag") or "MUSE STUDIO").strip()
    kps = [str(k).strip() for k in (pack.get("key_points") or []) if str(k).strip()]
    sb = [s for s in (pack.get("visual_storyboard") or []) if isinstance(s, dict)]

    # Derive concise English framing using storyboard Wan 2.1 English cues when available
    en_cues = [
        str(s.get("wan21_prompt") or s.get("visual_prompt") or "").strip()
        for s in sb
        if str(s.get("wan21_prompt") or s.get("visual_prompt") or "").strip()
    ]
    headline = f"Local AI Studio Workflow: 2x Faster Creator Pipeline ({topic_orig})"
    if len(headline) > 95:
        headline = f"Local AI Creator Workflow ({topic_orig[:42]})"

    bullet_lines = [f"- Step {i}: {kp}" for i, kp in enumerate(kps[:4], start=1)] or [
        "- Step 1: Autonomous script & storyboard generation locally",
        "- Step 2: Dual-aspect 16:9 + 9:16 rendering with subtitle sync",
        "- Step 3: Automated loudness QA & SHA-256 delivery verification",
    ]
    desc = (
        f"[{brand}] End-to-end local video production breakdown for: {topic_orig}.\n"
        + "\n".join(bullet_lines)
        + "\nSave this workflow and comment 'TEMPLATE' if you want the full checklist."
    )
    tags = ["#LocalAI", "#CreatorWorkflow", "#VideoAutomation", "#AIFilmmaking", "#ShortFormVideo"]
    en_narration = (
        f"Here is how we cut local video production time in half for {topic_orig}. "
        f"First, generate structured hooks, subtitles, and shot prompts offline. "
        f"Second, render both widescreen and vertical masters in a single pass with loudness and subtitle checks. "
        f"Save this breakdown to speed up your next release."
    )

    return {
        "locale": "en-US",
        "source_topic": topic_orig,
        "brand_tag": brand,
        "title_card": "2X FASTER LOCAL AI WORKFLOW",
        "outro_card": "SAVE & FOLLOW FOR MORE",
        "narration_script": en_narration,
        "key_points": kps,
        "storyboard_en_cues": en_cues,
        "platforms": {
            "youtube_shorts": {
                "display_name": "YouTube Shorts",
                "recommended_aspect": "9:16",
                "title_max_chars": 100,
                "selected_title": headline[:100],
                "description": desc,
                "hashtags": tags,
                "pinned_comment": "Which part of your editing workflow takes the longest right now? Drop it below.",
            },
            "tiktok": {
                "display_name": "TikTok",
                "recommended_aspect": "9:16",
                "title_max_chars": 80,
                "selected_title": f"Local AI Pipeline: {topic_orig}"[:80],
                "description": desc,
                "hashtags": tags,
                "pinned_comment": "Bookmark this before your next batch shoot!",
            },
            "instagram_reels": {
                "display_name": "Instagram Reels",
                "recommended_aspect": "9:16",
                "title_max_chars": 80,
                "selected_title": f"Creator Speedrun: {topic_orig}"[:80],
                "description": desc,
                "hashtags": tags,
                "pinned_comment": "Save & share with a creator friend who edits late at night.",
            },
        },
    }


def _build_zh_cn_pack(pack: dict[str, Any]) -> dict[str, Any]:
    """Build a Simplified Mandarin (zh-CN) localized derivative pack from a Cantonese/Traditional master."""
    platforms_out: dict[str, Any] = {}
    for pkey, pdata in (pack.get("platforms") or {}).items():
        if not isinstance(pdata, dict):
            continue
        lim = int(pdata.get("title_max_chars") or 80)
        title_cn = convert_hk_to_zh_cn(str(pdata.get("selected_title") or ""))[:lim]
        platforms_out[pkey] = {
            **pdata,
            "selected_title": title_cn,
            "description": convert_hk_to_zh_cn(str(pdata.get("description") or "")),
            "pinned_comment": convert_hk_to_zh_cn(str(pdata.get("pinned_comment") or "")),
            "hashtags": [convert_hk_to_zh_cn(str(h)) for h in (pdata.get("hashtags") or [])],
        }
    return {
        "locale": "zh-CN",
        "source_topic": pack.get("topic"),
        "topic": convert_hk_to_zh_cn(str(pack.get("topic") or "")),
        "brand_tag": convert_hk_to_zh_cn(str(pack.get("brand_tag") or "MUSE STUDIO")),
        "title_card": convert_hk_to_zh_cn(str(pack.get("title_card") or "")),
        "outro_card": convert_hk_to_zh_cn(str(pack.get("outro_card") or "")),
        "narration_script": convert_hk_to_zh_cn(str(pack.get("narration_script") or "")),
        "key_points": [convert_hk_to_zh_cn(str(k)) for k in (pack.get("key_points") or [])],
        "platforms": platforms_out,
    }


def _write_copy_markdown(loc_pack: dict[str, Any], out_path: Path) -> None:
    loc = loc_pack["locale"]
    lines = [
        f"# Localized Publish Kit ({loc}): {loc_pack.get('topic') or loc_pack.get('source_topic')}",
        "",
        f"- **Title Card**: `{loc_pack.get('title_card')}`",
        f"- **Outro Card**: `{loc_pack.get('outro_card')}`",
        "",
        "## Narration Script",
        "",
        str(loc_pack.get("narration_script") or ""),
        "",
        "## Platform Copy",
        "",
    ]
    for pdata in (loc_pack.get("platforms") or {}).values():
        lines.extend([
            f"### {pdata.get('display_name')} ({pdata.get('recommended_aspect', '9:16')})",
            f"- **Title**: {pdata.get('selected_title')}",
            f"- **Hashtags**: {' '.join(pdata.get('hashtags') or [])}",
            f"- **Pinned Comment**: {pdata.get('pinned_comment')}",
            "",
            str(pdata.get("description") or ""),
            "",
        ])
    out_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _resolve_ffmpeg_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, f"{name}.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _srt_ts_to_ass(ts: str) -> str:
    # Convert "HH:MM:SS,mmm" -> "H:MM:SS.cc"
    clean = ts.strip().replace(",", ".")
    parts = clean.split(":")
    if len(parts) != 3:
        return "0:00:00.00"
    hh = int(parts[0])
    mm = int(parts[1])
    sec_parts = parts[2].split(".")
    ss = int(sec_parts[0])
    cc = int((sec_parts[1] + "00")[:2]) if len(sec_parts) > 1 else 0
    return f"{hh}:{mm:02d}:{ss:02d}.{cc:02d}"


def _write_styled_localized_ass(
    blocks: list[dict[str, str]],
    out_ass: Path,
    *,
    width: int,
    height: int,
    layout: str = "bilingual",
) -> Path:
    """Write a crisp, high-legibility ASS subtitle track for localized hard-sub video burn-in."""
    is_portrait = height > width
    font_size = 28 if is_portrait else 30
    # Bilingual mode places translation in upper safe ribbon so it never collides with master bottom subs
    alignment = 8 if layout == "bilingual" else 2
    margin_v = (90 if is_portrait else 34) if layout == "bilingual" else (110 if is_portrait else 34)
    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 1",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: LocMain,Microsoft YaHei,{font_size},&H00F8F4EC,&H00D4A359,&H000C0F16,&HB80C0F16,-1,0,0,0,100,100,0,0,3,6,0,{alignment},36,36,{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for blk in blocks:
        if "-->" not in blk["timing"]:
            continue
        start_s, end_s = [p.strip() for p in blk["timing"].split("-->", 1)]
        ass_start = _srt_ts_to_ass(start_s)
        ass_end = _srt_ts_to_ass(end_s)
        text = blk["text"].replace("\r", "").replace("\n", r"\N").replace("{", "(").replace("}", ")")
        header.append(f"Dialogue: 0,{ass_start},{ass_end},LocMain,,0,0,0,,{text}")
    out_ass.write_text("\n".join(header) + "\n", encoding="utf-8-sig")
    return out_ass


def _discover_master_videos(root: Path) -> list[tuple[str, Path, int, int]]:
    found: list[tuple[str, Path, int, int]] = []
    dman_path = root / "delivery_manifest.json"
    if dman_path.is_file():
        try:
            dman = json.loads(dman_path.read_text(encoding="utf-8-sig"))
            for key, info in (dman.get("variants") or {}).items():
                if not isinstance(info, dict) or not info.get("mp4_file"):
                    continue
                mp4 = root / str(info["mp4_file"])
                if mp4.is_file() and mp4.stat().st_size > 4096:
                    is_port = "portrait" in key.lower()
                    found.append(("9x16" if is_port else "16x9", mp4, 720 if is_port else 1280, 1280 if is_port else 720))
        except Exception as exc:
            record_suppressed_error("creative_localization._discover_master_videos", exc)
    if not found:
        for label, rel, w, h in (
            ("16x9", "landscape_720p", 1280, 720),
            ("9x16", "portrait_720p", 720, 1280),
        ):
            sub = root / rel
            if sub.is_dir():
                mp4s = sorted([p for p in sub.glob("*.mp4") if p.is_file() and p.stat().st_size > 4096])
                if mp4s:
                    found.append((label, mp4s[0], w, h))
    return found


def _burn_localized_videos(
    root: Path,
    out_dir: Path,
    locale: str,
    blocks: list[dict[str, str]],
    *,
    layout: str = "bilingual",
) -> list[dict[str, Any]]:
    ffmpeg = _resolve_ffmpeg_bin("ffmpeg")
    if not ffmpeg or not blocks:
        return []
    masters = _discover_master_videos(root)
    burned: list[dict[str, Any]] = []
    for aspect_tag, src_mp4, w, h in masters:
        ass_path = out_dir / f"subtitles_{aspect_tag}_{locale}.ass"
        _write_styled_localized_ass(blocks, ass_path, width=w, height=h, layout=layout)
        out_mp4 = out_dir / f"video_{aspect_tag}_{locale}.mp4"
        escaped_ass = ass_path.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")
        vf_expr = f"ass='{escaped_ass}'"

        used_encoder = "h264_amf"
        amf_cmd = [
            ffmpeg, "-y", "-i", str(src_mp4),
            "-vf", vf_expr,
            "-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "22", "-qp_p", "24",
            "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
            str(out_mp4),
        ]
        res = subprocess.run(amf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 4096:
            used_encoder = "libx264"
            x264_cmd = [
                ffmpeg, "-y", "-i", str(src_mp4),
                "-vf", vf_expr,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
                str(out_mp4),
            ]
            subprocess.run(x264_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

        dec = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        burned.append({
            "aspect": aspect_tag,
            "file": out_mp4.relative_to(root).as_posix(),
            "ass_file": ass_path.relative_to(root).as_posix(),
            "bytes": out_mp4.stat().st_size,
            "sha256": _sha256_file(out_mp4),
            "used_encoder": used_encoder,
            "subtitle_layout": layout,
            "full_decode_ok": dec.returncode == 0 and not dec.stderr.strip(),
        })
    return burned


def localize_delivery_directory(
    delivery_dir: str | Path,
    *,
    locales: Sequence[str] = ("zh-CN", "en-US"),
    generate_covers: bool = False,
    cover_theme: str = "obsidian_gold",
    burn_video: bool = False,
    subtitle_layout: str = "bilingual",
) -> dict[str, Any]:
    """Derive localized copy packs, timestamp-preserved mono & bilingual SRTs, optional covers & hard-sub videos."""
    root = Path(delivery_dir).resolve()
    pack_path = root / "creative_pack.json"
    if not pack_path.is_file():
        raise FileNotFoundError(f"creative_pack.json not found in {root}")

    master_pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
    master_srt = _find_master_srt(root)
    srt_blocks = _parse_srt_blocks(master_srt.read_text(encoding="utf-8-sig")) if master_srt else []

    clean_locales = [loc.strip() for loc in locales if loc.strip() in SUPPORTED_LOCALES]
    if not clean_locales:
        raise ValueError(f"Unsupported locales; choose from {', '.join(SUPPORTED_LOCALES)}")

    loc_root = root / "localized"
    loc_root.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, dict[str, Any]] = {}
    eff_layout = "mono" if str(subtitle_layout or "").strip().lower() == "mono" else "bilingual"

    for loc in clean_locales:
        out_dir = loc_root / loc
        out_dir.mkdir(parents=True, exist_ok=True)
        loc_pack = _build_zh_cn_pack(master_pack) if loc == "zh-CN" else _build_en_us_pack(master_pack)

        pack_out = out_dir / f"creative_pack_{loc}.json"
        pack_out.write_text(json.dumps(loc_pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        md_out = out_dir / f"PUBLISH_COPY_{loc}.md"
        _write_copy_markdown(loc_pack, md_out)

        srt_files: dict[str, Any] = {}
        mono_blocks: list[dict[str, str]] = []
        bi_blocks: list[dict[str, str]] = []
        if srt_blocks:
            en_sentences = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+", str(loc_pack.get("narration_script") or ""))
                if s.strip()
            ]
            for idx, blk in enumerate(srt_blocks):
                orig = blk["text"]
                if loc == "zh-CN":
                    trans = convert_hk_to_zh_cn(orig)
                else:
                    trans = en_sentences[idx % len(en_sentences)] if en_sentences else str(loc_pack["title_card"])
                mono_blocks.append({"index": blk["index"], "timing": blk["timing"], "text": trans})
                bi_blocks.append({"index": blk["index"], "timing": blk["timing"], "text": f"{orig}\n{trans}"})

            mono_path = out_dir / f"subtitles_{loc}.srt"
            bi_path = out_dir / f"subtitles_bilingual_{loc}.srt"
            mono_path.write_text(_render_srt_blocks(mono_blocks), encoding="utf-8")
            bi_path.write_text(_render_srt_blocks(bi_blocks), encoding="utf-8")
            srt_files = {
                "mono_srt": {"file": mono_path.relative_to(root).as_posix(), "cues": len(mono_blocks), "sha256": _sha256_file(mono_path)},
                "bilingual_srt": {"file": bi_path.relative_to(root).as_posix(), "cues": len(bi_blocks), "sha256": _sha256_file(bi_path)},
            }

        covers_info: dict[str, Any] | None = None
        if generate_covers:
            from muse.creative_cover_studio import generate_dual_aspect_covers

            covers_info = generate_dual_aspect_covers(
                title=str(loc_pack.get("title_card") or loc_pack.get("source_topic") or root.name),
                output_dir=out_dir,
                brand_tag=str(loc_pack.get("brand_tag") or "MUSE STUDIO"),
                subtitle=str(loc_pack.get("outro_card") or ""),
                badge="普通话版" if loc == "zh-CN" else "EN EDITION",
                theme=cover_theme,
                generate_ab_sheet=False,
            )

        burned_videos: list[dict[str, Any]] = []
        if burn_video and mono_blocks:
            burned_videos = _burn_localized_videos(
                root,
                out_dir,
                loc,
                mono_blocks,
                layout=eff_layout,
            )

        outputs[loc] = {
            "locale": loc,
            "pack_file": pack_out.relative_to(root).as_posix(),
            "pack_sha256": _sha256_file(pack_out),
            "copy_markdown": md_out.relative_to(root).as_posix(),
            "subtitles": srt_files,
            "covers": covers_info,
            "burned_videos": burned_videos,
        }

    manifest = {
        "localized_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(root),
        "source_topic": master_pack.get("topic"),
        "master_srt_found": master_srt is not None,
        "master_srt_cues": len(srt_blocks),
        "locales_generated": clean_locales,
        "burn_video": bool(burn_video),
        "subtitle_layout": eff_layout,
        "outputs": outputs,
    }
    man_path = loc_root / "localization_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_file"] = {"file": man_path.relative_to(root).as_posix(), "sha256": _sha256_file(man_path)}
    return manifest
