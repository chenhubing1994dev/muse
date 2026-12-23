"""Zero-dependency EPUB3 digital product & ebook generator for Muse.

Inspired by claude-epub-skill & book-generator patterns:
Produces a real, standard-compliant ``.epub`` archive using Python stdlib ``zipfile``
plus ``product-listing.json`` ready for KDP / Gumroad / 小报童 / 知识星球 (no fake revenue projections).
"""
from __future__ import annotations

import html
import json
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


def _chapter_xhtml(title: str, paragraphs: list[str], kicker: str = "") -> str:
    body_parts = []
    if kicker:
        body_parts.append(f'<p class="kicker">{html.escape(kicker)}</p>')
    body_parts.append(f"<h1>{html.escape(title)}</h1>")
    for para in paragraphs:
        if para.strip():
            body_parts.append(f"<p>{html.escape(para)}</p>")
    inner = "\n  ".join(body_parts)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-CN" lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" type="text/css" href="style.css" />
</head>
<body>
  <section class="chapter">
  {inner}
  </section>
</body>
</html>
"""


def export_ebook_product(
    brief: Mapping[str, Any],
    out_dir: str | Path,
    *,
    author: str = "Muse Studio",
    cover_image_path: str | Path | None = None,
) -> dict[str, Any]:
    """Build a valid EPUB3 ebook and ``product-listing.json`` from a Muse Brief."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "实用行动指南").strip()
    book_id = f"urn:uuid:{uuid.uuid4()}"
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    chapters: list[dict[str, Any]] = [
        {
            "id": "ch01",
            "href": "chapter_01.xhtml",
            "title": "开篇：核心命题与切入点",
            "kicker": "CHAPTER 01",
            "paragraphs": [
                topic,
                str(brief.get("hook_angle") or "用最小闭环把想法变成可复用成果。"),
                "重点词：" + " · ".join(str(x) for x in (brief.get("emphasis_tokens") or [])),
            ],
        }
    ]
    for idx, p in enumerate(brief.get("perspectives") or [], start=2):
        if not isinstance(p, Mapping):
            continue
        chapters.append({
            "id": f"ch{idx:02d}",
            "href": f"chapter_{idx:02d}.xhtml",
            "title": str(p.get("label") or f"视角 {idx}"),
            "kicker": f"CHAPTER {idx:02d}",
            "paragraphs": [
                f"核心问题：{p.get('question', '')}",
                f"关键结论：{p.get('takeaway', '')}",
            ],
        })
    checklist = [str(x) for x in (brief.get("fact_check_checklist") or [])]
    if checklist:
        ch_idx = len(chapters) + 1
        chapters.append({
            "id": f"ch{ch_idx:02d}",
            "href": f"chapter_{ch_idx:02d}.xhtml",
            "title": "附录：落地与事实核查清单",
            "kicker": "APPENDIX",
            "paragraphs": [f"□ {item}" for item in checklist],
        })

    css_text = """
body { font-family: "Noto Serif SC", "PingFang SC", serif; line-height: 1.75; color: #1a1d24; margin: 1.2em; }
.kicker { font-size: 0.72em; letter-spacing: 0.16em; color: #8c6e2f; font-family: monospace; margin-bottom: 0.4em; }
h1 { font-size: 1.45em; line-height: 1.3; margin: 0 0 0.8em; border-bottom: 1px solid #d9cfb8; padding-bottom: 0.35em; }
p { margin: 0 0 0.9em; }
""".strip()

    cover_path = Path(cover_image_path) if cover_image_path else None
    has_cover = bool(cover_path and cover_path.is_file())
    cover_ext = cover_path.suffix.lower() if has_cover else ""
    cover_media = "image/png" if cover_ext == ".png" else "image/jpeg"
    cover_name = f"cover{cover_ext}" if has_cover else ""

    manifest_items = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
    ]
    if has_cover:
        manifest_items.append(f'<item id="cover-img" href="{cover_name}" media-type="{cover_media}" properties="cover-image"/>')
    spine_items = []
    nav_links = []
    ncx_points = []
    for order, ch in enumerate(chapters, start=1):
        manifest_items.append(f'<item id="{ch["id"]}" href="{ch["href"]}" media-type="application/xhtml+xml"/>')
        spine_items.append(f'<itemref idref="{ch["id"]}"/>')
        nav_links.append(f'<li><a href="{ch["href"]}">{html.escape(ch["title"])}</a></li>')
        ncx_points.append(
            f'<navPoint id="np{order}" playOrder="{order}"><navLabel><text>{html.escape(ch["title"])}</text></navLabel><content src="{ch["href"]}"/></navPoint>'
        )

    container_xml = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""
    content_opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" xml:lang="zh-CN">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="pub-id">{book_id}</dc:identifier>
    <dc:title>{html.escape(topic)}</dc:title>
    <dc:creator>{html.escape(author)}</dc:creator>
    <dc:language>zh-CN</dc:language>
    <meta property="dcterms:modified">{modified}</meta>
  </metadata>
  <manifest>
    {chr(10).join("    " + x for x in manifest_items)}
  </manifest>
  <spine toc="ncx">
    {chr(10).join("    " + x for x in spine_items)}
  </spine>
</package>
"""
    nav_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN" lang="zh-CN">
<head><meta charset="utf-8"/><title>目录</title></head>
<body>
  <nav epub:type="toc" id="toc">
    <h1>目录</h1>
    <ol>
      {chr(10).join("      " + x for x in nav_links)}
    </ol>
  </nav>
</body>
</html>
"""
    toc_ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head><meta name="dtb:uid" content="{book_id}"/></head>
  <docTitle><text>{html.escape(topic)}</text></docTitle>
  <navMap>
    {chr(10).join("    " + x for x in ncx_points)}
  </navMap>
</ncx>
"""

    epub_path = target / "product.epub"
    with zipfile.ZipFile(epub_path, "w") as zf:
        # Per EPUB3 spec, mimetype must be first entry and uncompressed
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", css_text, compress_type=zipfile.ZIP_DEFLATED)
        if has_cover and cover_path is not None:
            zf.write(cover_path, arcname=f"OEBPS/{cover_name}", compress_type=zipfile.ZIP_DEFLATED)
        for ch in chapters:
            zf.writestr(f"OEBPS/{ch['href']}", _chapter_xhtml(ch["title"], ch["paragraphs"], ch["kicker"]), compress_type=zipfile.ZIP_DEFLATED)

    listing = {
        "schema": "muse.product_listing.v1",
        "title": topic,
        "author": author,
        "format": "EPUB3",
        "chapter_count": len(chapters),
        "table_of_contents": [ch["title"] for ch in chapters],
        "selling_points": [
            "标准 EPUB3 格式，手机 / Kindle / 微信读书均兼容",
            "四视角结构化拆解：创作者 / 付费买家 / 反对者 / 落地执行",
            "内置可执行的核查与行动清单",
        ],
        "recommended_channels": ["小报童", "知识星球", "Gumroad", "Amazon KDP"],
        "pricing_note": "请根据目标受众与交付深度自行设定真实售价（不预设虚构营收）。",
        "epub_path": str(epub_path),
    }
    listing_path = target / "product-listing.json"
    listing_path.write_text(json.dumps(listing, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "schema": "muse.ebook_product.v1",
        "epub_path": str(epub_path),
        "epub_bytes": epub_path.stat().st_size,
        "listing_path": str(listing_path),
        "chapter_count": len(chapters),
        "has_cover": has_cover,
    }
