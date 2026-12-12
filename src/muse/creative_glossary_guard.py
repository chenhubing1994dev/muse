"""Brand Glossary & Subtitle Terminology Guard (audit & safe in-place normalizer for SRT/ASS/Markdown/JSON).

Detects and optionally fixes inconsistent brand/technical spellings (e.g. ASR typos like `qwen 4`/`千问4` ->
`Qwen4`, `wan21`/`万2.1` -> `Wan 2.1`, `ffmpeg` -> `FFmpeg`) and flags forbidden/off-brand phrases across
subtitles, copy kits, long-form articles, and `creative_pack.json` without corrupting SRT timecodes or ASS tags.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_GLOSSARY_PATH = Path("artifacts/studio_memory/brand_glossary.json")
_SRT_TIMECODE_RE = re.compile(r"^\s*\d{2}:\d{2}:\d{2}[,\.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,\.]\d{3}")
_ASS_TAG_SPLIT_RE = re.compile(r"(\{[^}]*\})")
_TARGET_FILENAMES = {"COPY_KIT.md", "ARTICLE_MARKDOWN.md", "CAROUSEL_POST.md", "creative_pack.json"}
_TARGET_EXTS = {".srt", ".ass", ".vtt"}

DEFAULT_GLOSSARY: dict[str, Any] = {
    "version": 1,
    "terms": [
        {"canonical": "Qwen4", "aliases": ["qwen4", "qwen 4", "千问4", "千問4"]},
        {"canonical": "Wan 2.1", "aliases": ["wan2.1", "wan 2.1", "wan21", "万2.1", "萬2.1"]},
        {"canonical": "FFmpeg", "aliases": ["ffmpeg", "Ffmpeg", "f f mpeg"]},
        {"canonical": "ComfyUI", "aliases": ["comfyui", "comfy ui", "Comfyui"]},
        {"canonical": "Muse Studio", "aliases": ["muse studio", "缪斯工作室", "繆斯工作室"]},
        {"canonical": "LUFS", "aliases": ["lufs", "Lufs"]},
        {"canonical": "YouTube Shorts", "aliases": ["youtube shorts", "Youtube Shorts"]},
        {"canonical": "ROCm", "aliases": ["rocm", "Rocm"]},
    ],
    "forbidden_terms": [
        "全网第一",
        "全網第一",
        "绝对保底",
        "絕對保底",
        "百分百爆款",
        "稳赚不赔",
    ],
}


def load_brand_glossary(glossary_path: str | Path | None = None) -> dict[str, Any]:
    """Load custom studio glossary JSON merged cleanly with built-in defaults."""
    path = Path(glossary_path) if glossary_path is not None else DEFAULT_GLOSSARY_PATH
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("terms"), list):
                return {
                    "version": int(data.get("version") or 1),
                    "terms": data["terms"],
                    "forbidden_terms": list(data.get("forbidden_terms") or []),
                    "glossary_file": str(path.resolve()),
                }
        except Exception as exc:
            record_suppressed_error("creative_glossary_guard.load_brand_glossary", exc)
    return {
        "version": DEFAULT_GLOSSARY["version"],
        "terms": [dict(t) for t in DEFAULT_GLOSSARY["terms"]],
        "forbidden_terms": list(DEFAULT_GLOSSARY["forbidden_terms"]),
        "glossary_file": str(path.resolve()),
    }


def save_brand_glossary(glossary: dict[str, Any], glossary_path: str | Path | None = None) -> Path:
    path = Path(glossary_path) if glossary_path is not None else DEFAULT_GLOSSARY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = {
        "version": int(glossary.get("version") or 1),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "terms": glossary.get("terms") or [],
        "forbidden_terms": glossary.get("forbidden_terms") or [],
    }
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def add_glossary_rule(
    *,
    canonical: str | None = None,
    aliases: list[str] | None = None,
    forbidden: list[str] | None = None,
    glossary_path: str | Path | None = None,
) -> dict[str, Any]:
    gl = load_brand_glossary(glossary_path)
    if canonical:
        canon = canonical.strip()
        new_aliases = [a.strip() for a in (aliases or []) if a.strip() and a.strip() != canon]
        existing = next((t for t in gl["terms"] if str(t.get("canonical")) == canon), None)
        if existing is not None:
            merged = list(dict.fromkeys([*(existing.get("aliases") or []), *new_aliases]))
            existing["aliases"] = merged
        else:
            gl["terms"].append({"canonical": canon, "aliases": new_aliases})
    if forbidden:
        gl["forbidden_terms"] = list(dict.fromkeys([*gl["forbidden_terms"], *[f.strip() for f in forbidden if f.strip()]]))
    saved = save_brand_glossary(gl, glossary_path)
    gl["glossary_file"] = str(saved.resolve())
    return gl


def _compile_patterns(glossary: dict[str, Any]) -> tuple[list[tuple[str, str, re.Pattern[str]]], list[str]]:
    compiled: list[tuple[str, str, re.Pattern[str]]] = []
    for entry in glossary.get("terms") or []:
        canon = str(entry.get("canonical") or "").strip()
        if not canon:
            continue
        for alias in entry.get("aliases") or []:
            al = str(alias or "").strip()
            if not al or al == canon:
                continue
            # Use ASCII word boundaries when alias starts/ends with ASCII word chars to prevent substring corruption
            prefix = r"(?<![A-Za-z0-9_])" if re.match(r"^[A-Za-z0-9_]", al) else ""
            suffix = r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", al) else ""
            compiled.append((canon, al, re.compile(prefix + re.escape(al) + suffix)))
    forbidden = [str(f).strip() for f in (glossary.get("forbidden_terms") or []) if str(f).strip()]
    return compiled, forbidden


def _apply_to_segment(
    text: str,
    patterns: list[tuple[str, str, re.Pattern[str]]],
    forbidden: list[str],
    rel_file: str,
    line_no: int,
    findings: list[dict[str, Any]],
    forbidden_hits: list[dict[str, Any]],
) -> tuple[str, int]:
    updated = text
    fixes = 0
    for canon, alias, pat in patterns:
        if pat.search(updated):
            def _repl(m: re.Match[str]) -> str:
                nonlocal fixes
                matched = m.group(0)
                if matched == canon:
                    return matched
                findings.append(
                    {
                        "file": rel_file,
                        "line": line_no,
                        "found": matched,
                        "canonical": canon,
                        "snippet": text.strip()[:120],
                    }
                )
                fixes += 1
                return canon

            updated = pat.sub(_repl, updated)
    for bad in forbidden:
        if bad in updated:
            forbidden_hits.append({"file": rel_file, "line": line_no, "term": bad, "snippet": text.strip()[:120]})
    return updated, fixes


def _process_plain_or_subtitle_file(
    path: Path,
    rel_file: str,
    patterns: list[tuple[str, str, re.Pattern[str]]],
    forbidden: list[str],
    *,
    apply_fixes: bool,
    findings: list[dict[str, Any]],
    forbidden_hits: list[dict[str, Any]],
) -> int:
    raw = path.read_text(encoding="utf-8-sig")
    lines = raw.splitlines(keepends=True)
    out_lines: list[str] = []
    file_fixes = 0
    ext = path.suffix.lower()

    for idx, line in enumerate(lines, start=1):
        # Preserve SRT/VTT timecodes and numeric cue indices untouched
        if ext in {".srt", ".vtt"} and (_SRT_TIMECODE_RE.match(line) or line.strip().isdigit() or line.strip() == "WEBVTT"):
            out_lines.append(line)
            continue
        # Preserve ASS non-Dialogue headers and inline {\...} override tags
        if ext == ".ass":
            if not line.startswith("Dialogue:"):
                out_lines.append(line)
                continue
            parts = line.split(",", 9)
            if len(parts) < 10:
                out_lines.append(line)
                continue
            chunks = _ASS_TAG_SPLIT_RE.split(parts[9])
            new_chunks: list[str] = []
            for ch in chunks:
                if ch.startswith("{") and ch.endswith("}"):
                    new_chunks.append(ch)
                else:
                    fixed, cnt = _apply_to_segment(ch, patterns, forbidden, rel_file, idx, findings, forbidden_hits)
                    file_fixes += cnt
                    new_chunks.append(fixed)
            parts[9] = "".join(new_chunks)
            out_lines.append(",".join(parts))
            continue

        fixed, cnt = _apply_to_segment(line, patterns, forbidden, rel_file, idx, findings, forbidden_hits)
        file_fixes += cnt
        out_lines.append(fixed)

    if apply_fixes and file_fixes > 0:
        path.write_text("".join(out_lines), encoding="utf-8")
    return file_fixes


def _walk_json_strings(
    obj: Any,
    rel_file: str,
    patterns: list[tuple[str, str, re.Pattern[str]]],
    forbidden: list[str],
    findings: list[dict[str, Any]],
    forbidden_hits: list[dict[str, Any]],
) -> tuple[Any, int]:
    if isinstance(obj, str):
        return _apply_to_segment(obj, patterns, forbidden, rel_file, 0, findings, forbidden_hits)
    if isinstance(obj, list):
        total = 0
        out = []
        for item in obj:
            v, c = _walk_json_strings(item, rel_file, patterns, forbidden, findings, forbidden_hits)
            total += c
            out.append(v)
        return out, total
    if isinstance(obj, dict):
        total = 0
        out_d: dict[str, Any] = {}
        for k, v in obj.items():
            # Never mutate machine paths/hashes/keys
            if k in {"sha256", "file", "path", "source_video", "output_video", "style", "language"}:
                out_d[k] = v
            else:
                nv, c = _walk_json_strings(v, rel_file, patterns, forbidden, findings, forbidden_hits)
                total += c
                out_d[k] = nv
        return out_d, total
    return obj, 0


def audit_and_fix_glossary(
    target_path: str | Path,
    *,
    glossary_path: str | Path | None = None,
    apply_fixes: bool = False,
    output_dir: str | Path | None = None,
    write_report: bool = True,
) -> dict[str, Any]:
    """Audit (and optionally fix in-place) brand/tech terminology & forbidden words across a delivery directory."""
    target = Path(target_path).resolve()
    if not target.exists():
        raise FileNotFoundError(f"Target path not found: {target}")

    gl = load_brand_glossary(glossary_path)
    patterns, forbidden = _compile_patterns(gl)
    files: list[Path] = []
    if target.is_file():
        files = [target]
        base_root = target.parent
    else:
        base_root = target
        for p in sorted(target.rglob("*")):
            if not p.is_file() or p.name.startswith("._"):
                continue
            if "glossary_audit" in p.relative_to(base_root).parts:
                continue
            if p.name in _TARGET_FILENAMES or p.suffix.lower() in _TARGET_EXTS:
                files.append(p)

    findings: list[dict[str, Any]] = []
    forbidden_hits: list[dict[str, Any]] = []
    files_modified: list[str] = []
    total_replacements = 0

    for fp in files:
        rel = fp.relative_to(base_root).as_posix()
        if fp.suffix.lower() == ".json":
            try:
                data = json.loads(fp.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                record_suppressed_error("creative_glossary_guard.audit_and_fix_glossary", exc)
                continue
            updated, cnt = _walk_json_strings(data, rel, patterns, forbidden, findings, forbidden_hits)
            total_replacements += cnt
            if apply_fixes and cnt > 0:
                fp.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                files_modified.append(rel)
        else:
            cnt = _process_plain_or_subtitle_file(
                fp,
                rel,
                patterns,
                forbidden,
                apply_fixes=apply_fixes,
                findings=findings,
                forbidden_hits=forbidden_hits,
            )
            total_replacements += cnt
            if apply_fixes and cnt > 0:
                files_modified.append(rel)

    passed = (len(forbidden_hits) == 0) and (apply_fixes or len(findings) == 0)
    payload: dict[str, Any] = {
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "target_path": str(target),
        "apply_fixes": bool(apply_fixes),
        "passed": passed,
        "files_scanned": len(files),
        "term_mismatches_count": len(findings),
        "replacements_applied": total_replacements if apply_fixes else 0,
        "files_modified": files_modified,
        "forbidden_hits_count": len(forbidden_hits),
        "findings": findings[:100],
        "forbidden_hits": forbidden_hits[:50],
    }

    if not write_report:
        return payload

    out_root = Path(output_dir).resolve() if output_dir is not None else (base_root / "glossary_audit")
    out_root.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    md_lines = [
        "# 品牌术语词典与字幕专有名词质检报告",
        "",
        f"- **扫描目标**：`{target}`｜**模式**：`{'自动修正 (--fix)' if apply_fixes else '只读审计'}`｜**结论**：`{'PASS' if passed else 'NEEDS_FIX'}`",
        f"- **扫描文件数**：{len(files)}｜**发现不规范术语**：{len(findings)} 处｜**已修正**：{payload['replacements_applied']} 处｜**禁用风险词**：{len(forbidden_hits)} 处",
        "",
    ]
    if findings:
        md_lines.append("## 术语规范化明细")
        md_lines.append("")
        for f in findings[:40]:
            md_lines.append(f"- `{f['file']}` (L{f['line']})：`{f['found']}` → **`{f['canonical']}`**")
        md_lines.append("")
    if forbidden_hits:
        md_lines.append("## 禁用/违禁词命中")
        md_lines.append("")
        for h in forbidden_hits[:20]:
            md_lines.append(f"- `{h['file']}` (L{h['line']})：命中禁用词 **`{h['term']}`**")
        md_lines.append("")

    md_path = out_root / "GLOSSARY_AUDIT_REPORT.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    json_path = out_root / "glossary_audit.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    payload["artifacts"] = {
        "report_md": md_path.name,
        "audit_json": json_path.name,
        "sha256sums": sums_path.name,
    }
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse glossary",
        description="Brand Glossary & Subtitle Terminology Guard (init/add rules, audit & safe in-place --fix).",
    )
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_init = sub.add_parser("init", help="Initialize persistent studio brand_glossary.json with built-in defaults")
    p_init.add_argument("--glossary", default=str(DEFAULT_GLOSSARY_PATH), help="Glossary JSON path")

    p_add = sub.add_parser("add", help="Add or update a canonical term / aliases / forbidden words")
    p_add.add_argument("--glossary", default=str(DEFAULT_GLOSSARY_PATH), help="Glossary JSON path")
    p_add.add_argument("--canonical", default=None, help="Canonical spelling (e.g. Qwen4)")
    p_add.add_argument("--aliases", default="", help="Comma-separated variants to normalize")
    p_add.add_argument("--forbidden", default="", help="Comma-separated forbidden phrases")

    p_chk = sub.add_parser("check", help="Audit (and optionally --fix) subtitles, copy kits & packs against glossary")
    p_chk.add_argument("target_path", help="Delivery directory or file to audit")
    p_chk.add_argument("--glossary", default=str(DEFAULT_GLOSSARY_PATH), help="Glossary JSON path")
    p_chk.add_argument("--fix", action="store_true", help="Apply safe in-place normalization to non-canonical variants")
    p_chk.add_argument("--output-dir", default=None, help="Output directory for report & SHA256SUMS")

    args = parser.parse_args(argv)
    if args.subcmd == "init":
        gl = load_brand_glossary(args.glossary)
        saved = save_brand_glossary(gl, args.glossary)
        res: Any = {"status": "initialized", "glossary_file": str(saved.resolve()), "terms_count": len(gl["terms"]), "forbidden_count": len(gl["forbidden_terms"])}
    elif args.subcmd == "add":
        res = add_glossary_rule(
            canonical=args.canonical,
            aliases=[a.strip() for a in str(args.aliases or "").split(",") if a.strip()],
            forbidden=[f.strip() for f in str(args.forbidden or "").split(",") if f.strip()],
            glossary_path=args.glossary,
        )
    else:
        res = audit_and_fix_glossary(
            args.target_path,
            glossary_path=args.glossary,
            apply_fixes=bool(args.fix),
            output_dir=args.output_dir,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
