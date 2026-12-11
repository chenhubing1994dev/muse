"""Atomic ZIP export and read-only summary helpers for Muse commercial workflows."""
from __future__ import annotations

import hashlib
import json
import uuid
import zipfile
from pathlib import Path
from typing import Any


def _write_atomic_zip(zip_path: Path, members: list[tuple[str, Path]]) -> dict[str, Any]:
    from muse.commercial_workflows import _sha256_file, _utc_now

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = zip_path.with_name(f".{zip_path.name}.{uuid.uuid4().hex[:8]}.tmp")
    sha_lines: list[str] = []
    manifest_entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, src in members:
            arc = arcname.replace("\\", "/").lstrip("/")
            if ".." in arc.split("/"):
                raise ValueError(f"unsafe zip member path: {arcname}")
            digest = _sha256_file(src)
            size = src.stat().st_size
            zf.write(src, arcname=arc)
            sha_lines.append(f"{digest}  {arc}")
            manifest_entries.append({"path": arc, "bytes": size, "sha256": digest})
        sha_bytes = ("\n".join(sha_lines) + "\n").encode("utf-8")
        zf.writestr("SHA256SUMS.txt", sha_bytes)
        pkg_manifest = {
            "generated_at": _utc_now(),
            "member_count": len(manifest_entries),
            "members": manifest_entries,
            "sha256sums_sha256": hashlib.sha256(sha_bytes).hexdigest(),
        }
        zf.writestr(
            "package_manifest.json",
            (json.dumps(pkg_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
    # Verify CRC integrity before atomic replace
    with zipfile.ZipFile(tmp_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError(f"ZIP CRC check failed on member: {bad}")
    tmp_zip.replace(zip_path)
    return {
        "zip_path": zip_path,
        "zip_sha256": _sha256_file(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "member_count": len(manifest_entries) + 2,
    }


def export_commercial_run(
    workspace: str | Path,
    run_id: str,
    *,
    data_origin: str = "sandbox",
) -> dict[str, Any]:
    """Export a human-approved commercial package (platform draft pack or digital product ZIP)."""
    from muse.commercial_workflows import (
        PlatformAdapterRegistry,
        SUPPORTED_PLATFORMS,
        WORKFLOW_CANTONESE_VIDEO,
        WORKFLOW_DIGITAL_PRODUCT,
        _build_platform_copy_variants,
        _run_dir,
        _utc_now,
        _verify_human_decision_in_queue,
        _verify_workspace_artifact,
        _write_json_atomic,
        load_run_manifest,
        save_run_manifest,
    )

    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    decision_ev = _verify_human_decision_in_queue(ws, manifest)
    rdir = _run_dir(ws, run_id)
    export_dir = rdir / "export"
    export_dir.mkdir(parents=True, exist_ok=True)

    wf_id = manifest["workflow_id"]
    if wf_id == WORKFLOW_CANTONESE_VIDEO:
        research = json.loads((rdir / "a1_topic_research.json").read_text(encoding="utf-8"))
        script = json.loads((rdir / "a2_script_storyboard.json").read_text(encoding="utf-8"))
        video_prod = json.loads((rdir / "a3_video_production.json").read_text(encoding="utf-8"))
        platforms = list(manifest.get("target_platforms") or SUPPORTED_PLATFORMS)
        registry = PlatformAdapterRegistry(ws)
        variants = _build_platform_copy_variants(
            topic=research["topic"],
            language=research["language"],
            script=script,
            research=research,
            platforms=platforms,
            registry=registry,
        )

        adapter_drafts: dict[str, dict[str, Any]] = {}
        plat_dir = export_dir / "platforms"
        plat_dir.mkdir(parents=True, exist_ok=True)
        members: list[tuple[str, Path]] = []
        for plat in platforms:
            adapter = registry.get(plat)
            v = variants[plat]
            drf = adapter.create_content_draft(
                video_plan_id=video_prod["video_plan_id"],
                title=v["selected_title"],
                video_version=1,
                idempotency_key=f"cw-{run_id}-{plat}",
                cost_minor=0,
                currency="USD",
                campaign_id=f"cmp-{run_id}",
                data_origin=data_origin,
            )
            adapter_drafts[plat] = {
                "draft_id": drf["draft_id"],
                "attribution_record_id": drf["attribution_record_id"],
                "publish_status": drf["publish_status"],
                "can_publish": drf["can_publish"],
                "draft_sha256": drf["draft_sha256"],
            }
            pf = _write_json_atomic(
                plat_dir / f"{plat}_draft.json",
                {**v, "adapter_draft": adapter_drafts[plat]},
            )
            members.append((f"platforms/{plat}_draft.json", pf))

        fact_file = _write_json_atomic(
            export_dir / "fact_check.json",
            {
                "verified_facts": research["verified_facts"],
                "counter_evidence": research["counter_evidence_and_controversies"],
                "checklist": script["fact_check_checklist"],
            },
        )
        qa_file = _write_json_atomic(export_dir / "qa_report.json", video_prod["qa_report"])
        guide_lines = [
            f"# 手动上传说明 — {research['topic']} ({run_id})",
            "",
            "> **安全边界**：本包为本地 `draft_only` 草稿包，未执行任何自动 OAuth 外发。请在核对内容后手动上传。",
            f"> **人工复核记录**：`{decision_ev['actor']}` @ `{decision_ev['created_at']}` (event `{decision_ev['event_id']}`)",
            "",
        ]
        for plat in platforms:
            v = variants[plat]
            guide_lines.extend(
                [
                    f"## {v['display_name']} (`{plat}`)",
                    f"- 推荐标题：{v['selected_title']}",
                    f"- 标题上限：{v['title_max_chars']} 字 | 简介上限：{v['description_max_chars']} 字",
                    f"- 标签：{', '.join(v['tags'])}",
                    f"- 置顶评论建议：{v['pinned_comment']}",
                    f"- 上传要点：{v['upload_instructions']}",
                    "",
                ]
            )
        upload_guide = export_dir / "UPLOAD_GUIDE.md"
        upload_guide.write_text("\n".join(guide_lines), encoding="utf-8")

        video_mp4 = ws / video_prod["artifacts"]["video_mp4"]["relative_path"]
        cover_png = ws / video_prod["artifacts"]["cover_png"]["relative_path"]
        srt_file = ws / video_prod["artifacts"]["subtitles_srt"]["relative_path"]
        vo_file = rdir / "voiceover_script.txt"
        members.extend(
            [
                ("final.mp4", video_mp4),
                ("cover.png", cover_png),
                ("subtitles.srt", srt_file),
                ("voiceover_script.txt", vo_file),
                ("fact_check.json", fact_file),
                ("qa_report.json", qa_file),
                ("UPLOAD_GUIDE.md", upload_guide),
            ]
        )
        zip_info = _write_atomic_zip(export_dir / f"{run_id}_platform_draft_pack.zip", members)
        ev_zip = _verify_workspace_artifact(ws, zip_info["zip_path"])
        manifest["export_package"] = {
            "package_kind": "video_platform_draft_pack",
            "publish_mode": "draft_only",
            "external_publish_executed": False,
            "zip_artifact": ev_zip,
            "member_count": zip_info["member_count"],
            "platform_drafts": adapter_drafts,
            "human_decision_event_id": decision_ev["event_id"],
            "exported_at": _utc_now(),
        }
    elif wf_id == WORKFLOW_DIGITAL_PRODUCT:
        prod_dir = rdir / "product_files"
        qa_file = rdir / "b3_qa_report.json"
        market_file = rdir / "b1_market_research.json"
        members = [
            (f.relative_to(prod_dir).as_posix(), f)
            for f in sorted(p for p in prod_dir.rglob("*") if p.is_file())
        ]
        members.append(("qa_report.json", qa_file))
        members.append(("market_research.json", market_file))
        zip_info = _write_atomic_zip(export_dir / f"{run_id}_digital_product_package.zip", members)
        ev_zip = _verify_workspace_artifact(ws, zip_info["zip_path"])
        manifest["export_package"] = {
            "package_kind": "digital_product_delivery_package",
            "publish_mode": "local_delivery_package",
            "external_publish_executed": False,
            "zip_artifact": ev_zip,
            "member_count": zip_info["member_count"],
            "human_decision_event_id": decision_ev["event_id"],
            "exported_at": _utc_now(),
        }
    else:
        raise ValueError(f"unsupported workflow_id: {wf_id}")

    manifest["status"] = "exported_ready_for_delivery"
    save_run_manifest(ws, manifest)
    return manifest


def read_commercial_workflows_summary(workspace: str | Path, *, limit: int = 20) -> dict[str, Any]:
    """Read-only summary of commercial workflow catalog & runs for Omega API / Dashboard."""
    from muse.commercial_workflows import WORKFLOW_CATALOG, list_runs, list_workflows

    ws = Path(workspace).resolve()
    runs = list_runs(ws, limit=limit)
    compact_runs = []
    for r in runs:
        hr = r.get("human_review") or {}
        exp = r.get("export_package") or {}
        rcpt = r.get("delivery_receipt") or {}
        rev = r.get("revenue_ledger") or {}
        ue = r.get("unit_economics") or {}
        compact_runs.append(
            {
                "run_id": r.get("run_id"),
                "workflow_id": r.get("workflow_id"),
                "project_id": r.get("project_id"),
                "status": r.get("status"),
                "created_at": r.get("created_at"),
                "updated_at": r.get("updated_at"),
                "human_review_status": hr.get("status", "pending"),
                "human_review_approved": bool(hr.get("approved")),
                "exported": bool(exp.get("zip_artifact")),
                "export_publish_mode": exp.get("publish_mode"),
                "delivery_receipt_id": rcpt.get("receipt_id"),
                "handoff_ready": bool((r.get("operator_handoff") or {}).get("handoff_id")),
                "publish_receipts_count": len(r.get("publish_receipts") or []),
                "verified_settlements_count": len(r.get("verified_settlements") or []),
                "break_even_units": ue.get("break_even_units"),
                "price_hypothesis": ue.get("price_hypothesis"),
                "settled_revenue_display": rev.get("settled_revenue_display", "US$0.00"),
                "measured_costs_minor": rev.get("measured_compute_and_tool_costs_minor", 0),
            }
        )
    return {
        "workflow_count": len(WORKFLOW_CATALOG),
        "workflows": [
            {"workflow_id": w["workflow_id"], "name": w["name"], "publish_mode": w["publish_mode"]}
            for w in list_workflows()
        ],
        "run_count": len(compact_runs),
        "runs": compact_runs,
        "honesty_boundary": "local_delivery_and_draft_export_never_count_as_settled_revenue",
    }
