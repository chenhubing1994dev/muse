"""Podcast RSS 2.0 / iTunes XML Feed & Offline Episode Hub (`muse rss`).

Scans an artifacts root (or single delivery directory) for mastered podcast MP3 assets
(`podcast_master.mp3` or `audio_master/*.mp3`), pairs them with sibling `creative_pack.json`
metadata and FFprobe duration/bitrate stats, and exports:
  - `podcast_feed.xml` (valid RSS 2.0 + Apple/Spotify iTunes namespace)
  - `PODCAST_HUB.html` (zero-CDN offline dark audio player hub)
  - `PODCAST_FEED_SUMMARY.md`
  - `podcast_rss_manifest.json`
  - `SHA256SUMS.txt`
"""
from __future__ import annotations

import argparse
import email.utils
import html
import json
import os
import shutil
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"


def _resolve_ffprobe() -> str | None:
    found = shutil.which("ffprobe")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffprobe.exe", r"C:\ffmpeg\bin\ffprobe.exe"):
        if os.path.isfile(cand):
            return cand
    return None


def _probe_audio_duration(mp3_path: Path) -> float:
    ffprobe = _resolve_ffprobe()
    if not ffprobe or not mp3_path.is_file():
        return 0.0
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(mp3_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            check=False,
        )
        val = (proc.stdout or "").strip()
        return round(float(val), 2) if val else 0.0
    except Exception as exc:
        record_suppressed_error("creative_podcast_rss._probe_audio_duration", exc)
        return 0.0


def _fmt_itunes_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_podcast_rss._safe_json", exc)
        return {}


def _find_podcast_episodes(scan_root: Path, out_root: Path, base_url: str) -> list[dict[str, Any]]:
    candidates: list[Path] = []
    seen: set[Path] = set()
    for mp3 in sorted(scan_root.rglob("*.mp3")):
        if not mp3.is_file() or mp3.name.startswith("._") or mp3.stat().st_size < 1024:
            continue
        if mp3.name == "podcast_master.mp3" or mp3.parent.name == "audio_master":
            resolved = mp3.resolve()
            if resolved not in seen:
                seen.add(resolved)
                candidates.append(resolved)

    episodes: list[dict[str, Any]] = []
    clean_base = base_url.rstrip("/")
    for mp3 in candidates:
        proj_dir = mp3.parent.parent if mp3.parent.name == "audio_master" else mp3.parent
        pack = _safe_json(proj_dir / "creative_pack.json")
        am_rep = _safe_json(mp3.parent / "audio_master_report.json")
        dur = float(am_rep.get("duration_sec") or 0.0) or _probe_audio_duration(mp3)
        lufs = am_rep.get("measured_lufs")
        if lufs is None and isinstance(am_rep.get("after_metrics"), dict):
            lufs = am_rep["after_metrics"].get("integrated_lufs")
        rel_from_scan = mp3.relative_to(scan_root).as_posix()
        try:
            audio_href = os.path.relpath(mp3, out_root).replace("\\", "/")
        except ValueError:
            audio_href = mp3.as_uri()

        enclosure_url = f"{clean_base}/{urllib.parse.quote(rel_from_scan, safe='/')}"
        mtime_dt = datetime.fromtimestamp(mp3.stat().st_mtime, tz=timezone.utc)
        title = str(pack.get("title_card") or pack.get("topic") or proj_dir.name).strip()
        desc = str(pack.get("narration_script") or pack.get("topic") or f"Muse Studio Podcast Episode: {title}").strip()
        if len(desc) > 400:
            desc = desc[:397] + "..."
        digest = _sha256_file(mp3)

        episodes.append(
            {
                "guid": f"sha256:{digest[:32]}",
                "title": title,
                "description": desc,
                "project_dir": proj_dir.name,
                "mp3_rel_path": rel_from_scan,
                "audio_href": audio_href,
                "enclosure_url": enclosure_url,
                "bytes": int(mp3.stat().st_size),
                "duration_sec": round(dur, 2),
                "itunes_duration": _fmt_itunes_duration(dur),
                "measured_lufs": lufs,
                "pub_date_rfc2822": email.utils.format_datetime(mtime_dt),
                "mtime": mp3.stat().st_mtime,
                "sha256": digest,
            }
        )

    episodes.sort(key=lambda e: e["mtime"], reverse=True)
    for ep in episodes:
        ep.pop("mtime", None)
    return episodes


def _build_rss_xml(
    *,
    channel_title: str,
    channel_description: str,
    author: str,
    language: str,
    category: str,
    base_url: str,
    episodes: list[dict[str, Any]],
) -> str:
    ET.register_namespace("itunes", ITUNES_NS)
    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = channel_title
    ET.SubElement(ch, "link").text = base_url.rstrip("/")
    ET.SubElement(ch, "description").text = channel_description
    ET.SubElement(ch, "language").text = language
    ET.SubElement(ch, "lastBuildDate").text = email.utils.format_datetime(datetime.now(timezone.utc))
    ET.SubElement(ch, f"{{{ITUNES_NS}}}author").text = author
    ET.SubElement(ch, f"{{{ITUNES_NS}}}explicit").text = "false"
    ET.SubElement(ch, f"{{{ITUNES_NS}}}category", {"text": category})

    for ep in episodes:
        item = ET.SubElement(ch, "item")
        ET.SubElement(item, "title").text = ep["title"]
        ET.SubElement(item, "description").text = ep["description"]
        guid = ET.SubElement(item, "guid", {"isPermaLink": "false"})
        guid.text = ep["guid"]
        ET.SubElement(item, "pubDate").text = ep["pub_date_rfc2822"]
        ET.SubElement(
            item,
            "enclosure",
            {
                "url": ep["enclosure_url"],
                "length": str(ep["bytes"]),
                "type": "audio/mpeg",
            },
        )
        ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = ep["itunes_duration"]
        ET.SubElement(item, f"{{{ITUNES_NS}}}author").text = author
        ET.SubElement(item, f"{{{ITUNES_NS}}}explicit").text = "false"

    ET.indent(rss, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode") + "\n"


def _render_podcast_hub_html(manifest: dict[str, Any]) -> str:
    cards = []
    for ep in manifest["episodes"]:
        lufs_pill = f"<span class='pill ok'>{ep['measured_lufs']} LUFS</span>" if ep.get("measured_lufs") is not None else ""
        size_mb = round(int(ep["bytes"]) / (1024.0 * 1024.0), 2)
        cards.append(
            "<div class='card'>"
            "<div class='head'>"
            f"<div><h2>{html.escape(ep['title'])}</h2>"
            f"<div class='sub'>项目：{html.escape(ep['project_dir'])} · 时长 <b>{ep['itunes_duration']}</b> · 大小 <b>{size_mb} MB</b></div></div>"
            f"<div>{lufs_pill}<span class='pill muted'>MP3</span></div>"
            "</div>"
            f"<p class='desc'>{html.escape(ep['description'])}</p>"
            f"<audio controls preload='metadata' src='{html.escape(ep['audio_href'])}'></audio>"
            f"<div class='sub'>Enclosure URL: <code>{html.escape(ep['enclosure_url'])}</code></div>"
            "</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(manifest['channel_title'])} - Muse 离线播客试听与 RSS 中心</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1100px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; word-break:break-all; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; margin-bottom:14px; }}
.head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:10px; }}
.head h2 {{ margin:0; font-size:17px; color:var(--gold); }}
.desc {{ font-size:13px; color:#cbd5e1; line-height:1.6; margin:10px 0; }}
audio {{ width:100%; margin:8px 0; }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; margin-left:6px; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.muted {{ background:rgba(149,163,184,.16); color:var(--muted); }}
a.btn {{ text-decoration:none; background:var(--gold); color:#0b0e15; padding:8px 14px; border-radius:8px; font-weight:700; font-size:13px; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>{html.escape(manifest['channel_title'])}</h1>
    <div class="sub">作者：{html.escape(manifest['author'])} · 语言：{html.escape(manifest['language'])} · 分类：{html.escape(manifest['category'])} · 共 <b>{manifest['episodes_count']}</b> 期</div>
  </div>
  <a class="btn" href="podcast_feed.xml" target="_blank">打开 podcast_feed.xml</a>
</header>
{"".join(cards) or "<div class='card'><div class='sub'>未扫描到 podcast_master.mp3，可先运行 `python -m muse.main audio-master <目录>` 生成播客母带。</div></div>"}
</div>
</body>
</html>
"""


def build_podcast_rss_feed(
    scan_dir: str | Path = "artifacts",
    *,
    output_dir: str | Path | None = None,
    channel_title: str = "Muse Creator Studio Podcast",
    channel_description: str = "由 Muse Creator Studio 本地广播级母带管线自动生成的播客频道。",
    author: str = "Muse Studio",
    language: str = "zh-HK",
    category: str = "Technology",
    base_url: str = "https://podcast.example.com/muse",
) -> dict[str, Any]:
    """Scan mastered podcast MP3s and export RSS 2.0/iTunes XML, offline HTML hub & SHA256SUMS."""
    src = Path(scan_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Scan directory not found: {src}")
    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "podcast_rss")
    out_root.mkdir(parents=True, exist_ok=True)

    episodes = _find_podcast_episodes(src, out_root, base_url)
    total_dur = round(sum(float(e["duration_sec"]) for e in episodes), 2)
    total_bytes = sum(int(e["bytes"]) for e in episodes)

    manifest: dict[str, Any] = {
        "schema": "muse_podcast_rss_v22",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scan_dir": str(src),
        "output_dir": str(out_root),
        "channel_title": channel_title,
        "author": author,
        "language": language,
        "category": category,
        "base_url": base_url.rstrip("/"),
        "episodes_count": len(episodes),
        "total_duration_sec": total_dur,
        "total_bytes": total_bytes,
        "episodes": episodes,
    }

    checksum_lines: list[str] = []
    xml_path = out_root / "podcast_feed.xml"
    xml_path.write_text(
        _build_rss_xml(
            channel_title=channel_title,
            channel_description=channel_description,
            author=author,
            language=language,
            category=category,
            base_url=base_url,
            episodes=episodes,
        ),
        encoding="utf-8",
    )
    checksum_lines.append(f"{_sha256_file(xml_path)}  {xml_path.name}")

    hub_path = out_root / "PODCAST_HUB.html"
    hub_path.write_text(_render_podcast_hub_html(manifest), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(hub_path)}  {hub_path.name}")

    md_lines = [
        f"# 播客 RSS 频道汇总：{channel_title}",
        "",
        f"- **作者**：{author}｜**语言**：`{language}`｜**分类**：`{category}`｜**总期数**：{len(episodes)} 期（总时长 `{_fmt_itunes_duration(total_dur)}`）",
        f"- **RSS 订阅源**：`podcast_feed.xml`｜**离线试听页**：`PODCAST_HUB.html`",
        "",
        "| 期数标题 | 项目目录 | 时长 | 响度 | 大小 (MB) |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for ep in episodes:
        lufs_s = f"{ep['measured_lufs']} LUFS" if ep.get("measured_lufs") is not None else "-"
        md_lines.append(
            f"| {ep['title']} | `{ep['project_dir']}` | `{ep['itunes_duration']}` | {lufs_s} | {round(ep['bytes']/(1024*1024), 2)} |"
        )
    md_lines.append("")
    md_path = out_root / "PODCAST_FEED_SUMMARY.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest["artifacts"] = {
        "feed_xml": xml_path.name,
        "hub_html": hub_path.name,
        "summary_md": md_path.name,
        "manifest_json": "podcast_rss_manifest.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    man_path = out_root / "podcast_rss_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse rss",
        description="Build standard RSS 2.0 / iTunes podcast feed XML & offline PODCAST_HUB.html from podcast_master.mp3 assets.",
    )
    parser.add_argument("scan_dir", nargs="?", default="artifacts", help="Directory to scan for podcast_master.mp3 (default: artifacts)")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <scan_dir>/podcast_rss)")
    parser.add_argument("--title", default="Muse Creator Studio Podcast", help="Podcast channel title")
    parser.add_argument("--description", default="由 Muse Creator Studio 本地广播级母带管线自动生成的播客频道。", help="Channel description")
    parser.add_argument("--author", default="Muse Studio", help="Channel author")
    parser.add_argument("--language", default="zh-HK", help="RSS language tag (default: zh-HK)")
    parser.add_argument("--category", default="Technology", help="iTunes category (default: Technology)")
    parser.add_argument("--base-url", default="https://podcast.example.com/muse", help="Public hosting base URL for MP3 enclosures")
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = build_podcast_rss_feed(
        args.scan_dir,
        output_dir=args.output_dir,
        channel_title=args.title,
        channel_description=args.description,
        author=args.author,
        language=args.language,
        category=args.category,
        base_url=args.base_url,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
