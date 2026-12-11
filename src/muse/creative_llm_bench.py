"""Creative LLM vs Offline quality benchmark harness and SHA-256 + platform-compliance delivery verifier."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file

DEFAULT_BENCHMARK_TOPICS: tuple[dict[str, Any], ...] = (
    {
        "topic": "本地工作流點樣幫創作者雙倍提速",
        "language": "zh-HK",
        "style": "editorial",
        "key_points": ["Qwen4 自動寫稿", "橫豎雙畫幅成片", "離線響度同字幕覆核"],
        "target_seconds": 35,
    },
    {
        "topic": "凌晨三點香港茶餐廳嘅煙火氣",
        "language": "zh-HK",
        "style": "story",
        "key_points": ["霓虹燈牌同鐵閘聲", "熱奶茶配菠蘿油", "夜班打工仔嘅喘息空間"],
        "target_seconds": 35,
    },
    {
        "topic": "自媒体新手剪辑最容易踩的三个坑",
        "language": "zh-CN",
        "style": "contrarian",
        "key_points": ["前3秒铺垫太长", "横屏直接硬裁竖屏", "忽视音量响度统一"],
        "target_seconds": 35,
    },
)

_CANTONESE_MARKERS = ("嘅", "喺", "唔", "咗", "點樣", "點解", "睇", "講", "我哋", "其實", "真係", "即刻", "同埋", "搞掂", "穩陣")


def _cantonese_marker_density(text: str) -> float:
    clean = str(text or "").strip()
    if not clean:
        return 0.0
    hits = sum(clean.count(m) for m in _CANTONESE_MARKERS)
    return round(hits * 100.0 / max(1, len(clean)), 2)


def run_creative_benchmark(
    topics: Sequence[dict[str, Any]] | None = None,
    *,
    llm_endpoint: str = "auto",
    thinking_modes: Sequence[str] = ("off",),
    persona: dict[str, Any] | None = None,
    output_dir: str | Path | None = None,
    llm_timeout_seconds: float = 60.0,
) -> dict[str, Any]:
    """Benchmark autonomous creative generation (Qwen4 ROCm :8080 / local LLM vs offline engine)."""
    from muse.cantonese_copy_director import compose_autonomous_creative_pack
    from muse.creative_cover_studio import apply_persona_post_audit

    specs = list(topics) if topics else [dict(t) for t in DEFAULT_BENCHMARK_TOPICS]
    modes = [str(m).strip().lower() for m in thinking_modes if str(m).strip()] or ["off"]
    rows: list[dict[str, Any]] = []

    for mode in modes:
        for idx, spec in enumerate(specs, start=1):
            t0 = time.monotonic()
            pack = compose_autonomous_creative_pack(
                str(spec["topic"]),
                audience=str(spec.get("audience") or (persona or {}).get("audience") or "創作者同埋自媒體人"),
                style=str(spec.get("style") or "editorial"),
                language=str(spec.get("language") or (persona or {}).get("language") or "zh-HK"),
                key_points=spec.get("key_points") or (),
                brand_tag=str((persona or {}).get("brand_tag") or "MUSE STUDIO"),
                target_seconds=int(spec.get("target_seconds") or 35),
                llm_endpoint=llm_endpoint,
                thinking_mode=mode,
                llm_timeout_seconds=llm_timeout_seconds,
            )
            pack = apply_persona_post_audit(pack, persona)
            elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)

            audit = pack.get("quality_audit") or {}
            gen = pack.get("generation") or {}
            platforms = pack.get("platforms") or {}
            plat_ok = 0
            plat_total = 0
            for pdata in platforms.values():
                if not isinstance(pdata, dict):
                    continue
                plat_total += 1
                lim = int(pdata.get("title_max_chars") or 100)
                if len(str(pdata.get("selected_title") or "")) <= lim:
                    plat_ok += 1

            script = str(pack.get("narration_script") or "")
            rows.append({
                "index": idx,
                "thinking_mode": mode,
                "topic": pack["topic"],
                "language": pack["language"],
                "style": pack["style"],
                "source": gen.get("source"),
                "model_id": gen.get("model_id"),
                "elapsed_ms": elapsed_ms,
                "quality_score": int(audit.get("score") or 0),
                "quality_passed": bool(audit.get("passed")),
                "risk_hits": len(audit.get("risk_words_found") or []),
                "platform_title_compliance": f"{plat_ok}/{plat_total}",
                "platform_all_ok": plat_ok == plat_total and plat_total > 0,
                "storyboard_shots": len(pack.get("visual_storyboard") or []),
                "cantonese_marker_density": _cantonese_marker_density(script),
                "script_chars": len(script),
                "critic_rewritten": bool(gen.get("critic_rewritten")),
            })

    avg_score = round(sum(r["quality_score"] for r in rows) / max(1, len(rows)), 2)
    avg_ms = round(sum(r["elapsed_ms"] for r in rows) / max(1, len(rows)), 2)
    summary: dict[str, Any] = {
        "benchmarked_at": datetime.now(timezone.utc).isoformat(),
        "llm_endpoint": llm_endpoint,
        "thinking_modes": modes,
        "total_runs": len(rows),
        "all_quality_passed": all(r["quality_passed"] for r in rows),
        "all_platform_limits_ok": all(r["platform_all_ok"] for r in rows),
        "avg_quality_score": avg_score,
        "avg_elapsed_ms": avg_ms,
        "rows": rows,
    }

    if output_dir is not None:
        out_root = Path(output_dir)
        out_root.mkdir(parents=True, exist_ok=True)
        json_path = out_root / "benchmark_report.json"
        md_path = out_root / "BENCHMARK_REPORT.md"

        md_lines = [
            "# Muse 自主创作质量与耗时基准报告 (BENCHMARK_REPORT)",
            "",
            f"- **测试时间 (UTC)**：{summary['benchmarked_at']}",
            f"- **平均质检分**：`{avg_score}/100`｜**平均耗时**：`{avg_ms} ms`｜**平台字数合规**：`{'全部通过' if summary['all_platform_limits_ok'] else '存在超限'}`",
            "",
            "| 序号 | 思考模式 | 主题 | 语言 | 生成来源 / 模型 | 耗时 | 质检分 | 风险词 | 平台字数 | 分镜数 | 粤语密度 |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in rows:
            src_txt = f"`{r['model_id']}`" if r["model_id"] else f"`{r['source']}`"
            md_lines.append(
                f"| {r['index']} | `{r['thinking_mode']}` | {r['topic']} | `{r['language']}` | {src_txt} | {r['elapsed_ms']}ms | {r['quality_score']}/100 | {r['risk_hits']} | {r['platform_title_compliance']} | {r['storyboard_shots']} | {r['cantonese_marker_density']} |"
            )
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary["report_json"] = {"file": json_path.name, "sha256": _sha256_file(json_path)}
        summary["report_md"] = {"file": md_path.name, "sha256": _sha256_file(md_path)}

    return summary


def _verify_sha256sums_file(sums_path: Path) -> dict[str, Any]:
    checked = 0
    mismatches: list[str] = []
    missing: list[str] = []
    for raw_line in sums_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        expected_hash, rel_name = parts[0].strip().lower(), parts[1].strip()
        target = sums_path.parent / rel_name
        if not target.is_file():
            missing.append(rel_name)
            continue
        checked += 1
        actual_hash = _sha256_file(target).lower()
        if actual_hash != expected_hash:
            mismatches.append(f"{rel_name} (expected {expected_hash[:12]}.., got {actual_hash[:12]}..)")
    return {
        "sums_file": str(sums_path.name),
        "checked_files": checked,
        "missing_files": missing,
        "hash_mismatches": mismatches,
        "ok": checked > 0 and not missing and not mismatches,
    }


def verify_delivery_directory(target_dir: str | Path) -> dict[str, Any]:
    """Verify SHA-256 integrity, required handoff assets, and 4-platform title/risk compliance."""
    root = Path(target_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")

    errors: list[str] = []
    warnings: list[str] = []
    sha_reports: list[dict[str, Any]] = []

    # 1. Verify every SHA256SUMS.txt in the delivery tree
    for sums_file in sorted(root.rglob("SHA256SUMS.txt")):
        rep = _verify_sha256sums_file(sums_file)
        rep["relative_path"] = sums_file.relative_to(root).as_posix()
        sha_reports.append(rep)
        if rep["missing_files"]:
            errors.append(f"{rep['relative_path']} 缺失校验文件: {', '.join(rep['missing_files'])}")
        if rep["hash_mismatches"]:
            errors.append(f"{rep['relative_path']} 哈希不匹配: {', '.join(rep['hash_mismatches'])}")

    # 2. Discover and validate creative_pack.json files (single or batch)
    pack_paths = sorted(root.rglob("creative_pack.json"))
    pack_checks: list[dict[str, Any]] = []
    for ppath in pack_paths:
        rel = ppath.relative_to(root).as_posix()
        try:
            pack = json.loads(ppath.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            errors.append(f"{rel} JSON 解析失败: {exc}")
            continue
        audit = pack.get("quality_audit") or {}
        risk_words = [str(r.get("term")) for r in (audit.get("risk_words_found") or []) if isinstance(r, dict) and r.get("term")]
        overflows: list[str] = []
        for pkey, pdata in (pack.get("platforms") or {}).items():
            if not isinstance(pdata, dict):
                continue
            lim = int(pdata.get("title_max_chars") or 100)
            title = str(pdata.get("selected_title") or "")
            if len(title) > lim:
                overflows.append(f"{pkey}({len(title)}/{lim})")
        if risk_words:
            warnings.append(f"{rel} 命中风险词: {', '.join(risk_words)}")
        if overflows:
            errors.append(f"{rel} 平台标题超限: {', '.join(overflows)}")
        pack_checks.append({
            "file": rel,
            "topic": pack.get("topic"),
            "quality_score": audit.get("score"),
            "risk_words": risk_words,
            "title_overflows": overflows,
        })

    # 3. Check publish handoff completeness
    has_preview = (root / "studio_preview.html").is_file()
    has_calendar = (root / "publish_kit" / "publish_calendar.csv").is_file()
    has_fcpxml = (root / "publish_kit" / "timeline_edit.fcpxml").is_file()
    if not has_preview:
        warnings.append("缺少 studio_preview.html（可运行 `python -m muse.main publish <目录>` 补生成）")
    if not has_calendar:
        warnings.append("缺少 publish_kit/publish_calendar.csv")

    passed = len(errors) == 0 and (len(pack_checks) > 0 or len(sha_reports) > 0)
    return {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "target_dir": str(root),
        "passed": passed,
        "sha256_manifests_checked": len(sha_reports),
        "sha256_all_ok": all(r["ok"] for r in sha_reports) if sha_reports else None,
        "creative_packs_checked": len(pack_checks),
        "handoff_assets": {
            "studio_preview_html": has_preview,
            "publish_calendar_csv": has_calendar,
            "timeline_edit_fcpxml": has_fcpxml,
        },
        "errors": errors,
        "warnings": warnings,
        "sha_reports": sha_reports,
        "pack_checks": pack_checks,
    }
