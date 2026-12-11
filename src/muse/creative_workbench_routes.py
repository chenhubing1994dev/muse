"""Extended HTTP GET/POST route dispatcher for Muse Studio Workbench.

Extracted from `creative_studio_workbench.py` to keep both modules compact, testable, and well
below architectural complexity limits while preserving strict path-jail (`403 Forbidden`) security.
"""
from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

SendJsonFn = Callable[[Any, HTTPStatus], None]
ResolveJailedFn = Callable[[Path, str], Path]
FilesUrlFn = Callable[[str, str], str]


def handle_extended_get(
    path: str,
    *,
    artifacts_root: Path,
    send_json: SendJsonFn,
) -> bool:
    """Handle extended studio GET API routes; returns True if handled."""
    if path == "/api/calendar":
        from muse.creative_release_calendar import build_studio_release_calendar
        send_json(build_studio_release_calendar(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/bgm":
        from muse.creative_bgm_library import scan_bgm_library
        send_json(scan_bgm_library(artifacts_root / "bgm_library", init_starters=True), HTTPStatus.OK)
        return True
    if path == "/api/glossary":
        from muse.creative_glossary_guard import load_brand_glossary
        send_json(load_brand_glossary(artifacts_root / "studio_memory" / "brand_glossary.json"), HTTPStatus.OK)
        return True
    if path == "/api/profiles":
        from muse.creative_channel_profiles import load_channel_profiles
        send_json(load_channel_profiles(artifacts_root / "studio_memory" / "channel_profiles.json"), HTTPStatus.OK)
        return True
    if path == "/api/telemetry":
        from muse.creative_studio_telemetry import summarize_studio_telemetry
        send_json(summarize_studio_telemetry(artifacts_root / "studio_memory" / "telemetry_ledger.json"), HTTPStatus.OK)
        return True
    if path == "/api/rss":
        from muse.creative_podcast_rss import build_podcast_rss_feed
        res = build_podcast_rss_feed(artifacts_root, output_dir=artifacts_root / "podcast_rss")
        send_json(res, HTTPStatus.OK)
        return True
    if path == "/api/audit-all":
        from muse.creative_studio_audit_all import audit_all_deliveries
        res = audit_all_deliveries(
            artifacts_root,
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
        )
        send_json(res, HTTPStatus.OK)
        return True
    if path == "/api/receipts":
        from muse.creative_publish_receipt import list_publish_receipts
        send_json(list_publish_receipts(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/roi":
        from muse.creative_studio_roi import build_studio_roi_report
        send_json(build_studio_roi_report(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/blueprint":
        from muse.creative_sprint_blueprint import build_sprint_blueprint
        send_json(build_sprint_blueprint(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/revenue":
        from muse.creative_revenue_ledger import build_studio_revenue_ledger
        send_json(build_studio_revenue_ledger(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/cockpit":
        from muse.creative_studio_cockpit import build_studio_cockpit
        send_json(build_studio_cockpit(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/studio-backups":
        from muse.creative_studio_backup import list_studio_backups
        send_json(list_studio_backups(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/studio-watch":
        from muse.creative_studio_watch import load_latest_studio_watch
        send_json(load_latest_studio_watch(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/client-crm":
        from muse.creative_client_crm import build_client_crm
        send_json(build_client_crm(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/retention":
        from muse.creative_retention_policy import run_retention_policy
        send_json(run_retention_policy(artifacts_root, apply=False), HTTPStatus.OK)
        return True
    if path == "/api/ratecard":
        from muse.creative_media_ratecard import build_media_ratecard
        send_json(build_media_ratecard(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/exec-brief":
        from muse.creative_exec_brief import build_executive_brief
        send_json(build_executive_brief(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/templates":
        from muse.creative_project_template import list_project_templates
        send_json(list_project_templates(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/schedule":
        from muse.creative_production_schedule import build_production_schedule
        send_json(build_production_schedule(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/receivables":
        from muse.creative_receivables_ledger import build_receivables_ledger
        send_json(build_receivables_ledger(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/pnl":
        from muse.creative_project_pnl import build_project_pnl
        send_json(build_project_pnl(artifacts_root), HTTPStatus.OK)
        return True
    if path == "/api/tax-pack":
        from muse.creative_tax_pack import build_quarterly_tax_pack
        send_json(build_quarterly_tax_pack(artifacts_root), HTTPStatus.OK)
        return True
    return False


def handle_extended_post(
    path: str,
    body: dict[str, Any],
    *,
    artifacts_root: Path,
    resolve_jailed: ResolveJailedFn,
    files_url: FilesUrlFn,
    send_json: SendJsonFn,
) -> bool:
    """Handle extended studio POST API routes; returns True if handled."""
    if path == "/api/calendar":
        from muse.creative_release_calendar import build_studio_release_calendar
        res = build_studio_release_calendar(
            artifacts_root,
            start_date=body.get("start_date"),
            cadence_days=int(body.get("cadence_days") or 2),
            output_dir=artifacts_root / "release_calendar",
        )
        res["calendar_url"] = files_url("release_calendar", "STUDIO_RELEASE_CALENDAR.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/brand-video":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.exists():
            send_json({"error": "target_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_video_branding import apply_video_branding
        res = apply_video_branding(
            target,
            brand_tag=body.get("brand_tag"),
            theme=str(body.get("theme") or "obsidian_gold"),
            corner=str(body.get("corner") or "top_right"),
        )
        base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
        res["branded_url"] = files_url(base_rel, f"branded_video/{res['output_video']}")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/checklist":
        rel_dir = str(body.get("rel_dir") or "").strip()
        try:
            target = resolve_jailed(artifacts_root, rel_dir) if rel_dir else artifacts_root
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_publish_checklist import build_publish_checklist
        res = build_publish_checklist(target)
        res["checklist_url"] = (
            files_url(rel_dir, "publish_checklist/PUBLISH_CHECKLIST.html")
            if rel_dir
            else files_url("publish_checklist", "PUBLISH_CHECKLIST.html")
        )
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/bgm-mix":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.exists():
            send_json({"error": "target_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_bgm_library import mix_bgm_onto_video
        res = mix_bgm_onto_video(
            target,
            library_dir=artifacts_root / "bgm_library",
            mood=body.get("mood"),
            bgm_gain_db=float(body.get("bgm_gain_db") or -18.0),
        )
        base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
        res["mixed_url"] = files_url(base_rel, f"bgm_mixed/{res['output_video']}")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/glossary-check":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.exists():
            send_json({"error": "target_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_glossary_guard import audit_and_fix_glossary
        res = audit_and_fix_glossary(
            target,
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            apply_fixes=bool(body.get("apply_fixes", False)),
        )
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/bumper":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.exists():
            send_json({"error": "target_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_intro_outro import package_video_with_bumpers
        res = package_video_with_bumpers(
            target,
            intro_sec=float(body.get("intro_sec") or 2.5),
            outro_sec=float(body.get("outro_sec") or 3.0),
            theme=str(body.get("theme") or "obsidian_gold"),
        )
        base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
        res["packaged_url"] = files_url(base_rel, f"bumper_packaged/{res['output_video']}")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/profiles":
        from muse.creative_channel_profiles import save_channel_profile, set_active_channel_profile
        reg_p = artifacts_root / "studio_memory" / "channel_profiles.json"
        if body.get("activate_only") and body.get("profile_id"):
            try:
                send_json(set_active_channel_profile(str(body["profile_id"]), registry_path=reg_p), HTTPStatus.OK)
            except KeyError as exc:
                send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return True
        if not body.get("profile_id") or not body.get("display_name"):
            send_json({"error": "profile_id and display_name are required"}, HTTPStatus.BAD_REQUEST)
            return True
        res = save_channel_profile(
            str(body["profile_id"]),
            display_name=str(body["display_name"]),
            brand_tag=str(body.get("brand_tag") or "MUSE STUDIO"),
            language=str(body.get("language") or "zh-HK"),
            style=str(body.get("style") or "editorial"),
            theme=str(body.get("theme") or "obsidian_gold"),
            corner=str(body.get("corner") or "top_right"),
            bgm_mood=str(body.get("bgm_mood") or "editorial"),
            activate=bool(body.get("activate", False)),
            registry_path=reg_p,
        )
        send_json(res, HTTPStatus.OK)
        return True

    if path in {"/api/archive-export", "/api/archive-verify"}:
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if path == "/api/archive-export":
            if not target.is_dir():
                send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
                return True
            from muse.creative_archive_bundle import export_verified_archive
            res = export_verified_archive(target)
            res["archive_url"] = files_url(rel_dir, f"verified_archive/{res['bundle_file']}")
            send_json(res, HTTPStatus.OK)
            return True
        if not target.is_file():
            send_json({"error": "file_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_archive_bundle import verify_archive_bundle
        send_json(verify_archive_bundle(target), HTTPStatus.OK)
        return True

    if path == "/api/telemetry":
        from muse.creative_studio_telemetry import export_studio_telemetry_report
        out_dir = artifacts_root / "studio_telemetry"
        res = export_studio_telemetry_report(
            out_dir,
            ledger_path=artifacts_root / "studio_memory" / "telemetry_ledger.json",
        )
        res["telemetry_url"] = files_url("studio_telemetry", "STUDIO_TELEMETRY.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/produce":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_channel_producer import run_channel_production
        res = run_channel_production(
            target,
            profile_id=body.get("profile_id"),
            profiles_registry_path=artifacts_root / "studio_memory" / "channel_profiles.json",
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            bgm_library_dir=artifacts_root / "bgm_library",
            telemetry_ledger_path=artifacts_root / "studio_memory" / "telemetry_ledger.json",
            fix_glossary=bool(body.get("fix_glossary", False)),
            with_archive=bool(body.get("with_archive", False)),
            resume=not bool(body.get("force", False)),
            dry_run=bool(body.get("dry_run", False)),
        )
        if not res.get("dry_run"):
            prod_rel = f"{rel_dir.strip('/')}/channel_production_{res['profile_id']}".lstrip("/")
            res["receipt_url"] = files_url(prod_rel, "PRODUCTION_RECEIPT.md")
            if res.get("checklist_html"):
                res["checklist_url"] = files_url(prod_rel, str(res["checklist_html"]))
            if res.get("archive_bundle"):
                res["archive_url"] = files_url(prod_rel, str(res["archive_bundle"]))
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/matrix":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_channel_matrix import run_channel_matrix_production
        raw_pids = body.get("profiles")
        pids = [str(x).strip() for x in raw_pids if str(x).strip()] if isinstance(raw_pids, list) else None
        res = run_channel_matrix_production(
            target,
            profile_ids=pids,
            profiles_registry_path=artifacts_root / "studio_memory" / "channel_profiles.json",
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            bgm_library_dir=artifacts_root / "bgm_library",
            telemetry_ledger_path=artifacts_root / "studio_memory" / "telemetry_ledger.json",
            with_archive=bool(body.get("with_archive", False)),
            resume=not bool(body.get("force", False)),
            dry_run=bool(body.get("dry_run", False)),
        )
        if not res.get("dry_run"):
            mat_rel = f"{rel_dir.strip('/')}/channel_matrix".lstrip("/")
            res["matrix_url"] = files_url(mat_rel, "CHANNEL_MATRIX_HUB.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/review-pack":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_review_pack import build_review_pack
        res = build_review_pack(target, reviewer=str(body.get("reviewer") or "Client Reviewer"))
        rev_rel = f"{rel_dir.strip('/')}/review_pack".lstrip("/")
        res["review_url"] = files_url(rev_rel, "REVIEW_PLAYER.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/review-import":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_review_pack import import_review_notes
        notes_payload = {
            "title": str(body.get("title") or target.name),
            "fps": float(body.get("fps") or 24.0),
            "comments": body.get("comments") if isinstance(body.get("comments"), list) else [],
        }
        res = import_review_notes(notes_payload, output_dir=target / "review_pack")
        rev_rel = f"{rel_dir.strip('/')}/review_pack".lstrip("/")
        res["edl_url"] = files_url(rev_rel, "review_markers.edl")
        res["action_list_url"] = files_url(rev_rel, "REVIEW_ACTION_LIST.md")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/rss":
        from muse.creative_podcast_rss import build_podcast_rss_feed
        res = build_podcast_rss_feed(
            artifacts_root,
            output_dir=artifacts_root / "podcast_rss",
            channel_title=str(body.get("title") or "Muse Creator Studio Podcast"),
            author=str(body.get("author") or "Muse Studio"),
            language=str(body.get("language") or "zh-HK"),
            base_url=str(body.get("base_url") or "https://podcast.example.com/muse"),
        )
        res["hub_url"] = files_url("podcast_rss", "PODCAST_HUB.html")
        res["feed_url"] = files_url("podcast_rss", "podcast_feed.xml")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/gate":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_release_gate import evaluate_release_gate
        res = evaluate_release_gate(
            target,
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            strict=bool(body.get("strict", False)),
        )
        gate_rel = f"{rel_dir.strip('/')}/release_gate".lstrip("/")
        res["gate_url"] = files_url(gate_rel, "RELEASE_GATE_REPORT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/audit-all":
        from muse.creative_studio_audit_all import audit_all_deliveries
        res = audit_all_deliveries(
            artifacts_root,
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            strict=bool(body.get("strict", False)),
            output_dir=artifacts_root / "studio_audit_all",
        )
        res["matrix_url"] = files_url("studio_audit_all", "STUDIO_READINESS_MATRIX.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path in {"/api/sign-issue", "/api/sign-verify"}:
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        if path == "/api/sign-issue":
            from muse.creative_delivery_signer import issue_delivery_certificate
            res = issue_delivery_certificate(
                target,
                issuer=str(body.get("issuer") or "Muse Creator Studio"),
                client=str(body.get("client") or "Client Partner"),
                project_code=body.get("project_code"),
                secret_key=body.get("secret_key"),
            )
            cert_rel = f"{rel_dir.strip('/')}/delivery_certificate".lstrip("/")
            res["certificate_url"] = files_url(cert_rel, "DELIVERY_CERTIFICATE.html")
            send_json(res, HTTPStatus.OK)
            return True
        from muse.creative_delivery_signer import verify_delivery_certificate
        try:
            res = verify_delivery_certificate(target, secret_key=body.get("secret_key"))
        except FileNotFoundError as exc:
            send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return True
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/roi":
        from muse.creative_studio_roi import build_studio_roi_report
        res = build_studio_roi_report(
            artifacts_root,
            output_dir=artifacts_root / "studio_roi",
            min_views_alert=int(body.get("min_views_alert") or 500),
        )
        res["roi_url"] = files_url("studio_roi", "STUDIO_ROI_REPORT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path in {"/api/receipt-record", "/api/receipt-verify"}:
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        if path == "/api/receipt-record":
            from muse.creative_publish_receipt import record_publish_receipt
            try:
                res = record_publish_receipt(
                    target,
                    platform=str(body.get("platform") or "douyin"),
                    post_url=str(body.get("post_url") or ""),
                    published_at=body.get("published_at"),
                    post_id=body.get("post_id"),
                    views=int(body.get("views") or 0),
                    likes=int(body.get("likes") or 0),
                    comments=int(body.get("comments") or 0),
                    shares=int(body.get("shares") or 0),
                    saves=int(body.get("saves") or 0),
                    avg_watch_sec=body.get("avg_watch_sec"),
                    completion_rate_pct=body.get("completion_rate_pct"),
                    channel_profile=body.get("channel_profile"),
                    notes=body.get("notes"),
                )
            except ValueError as exc:
                send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return True
            rcpt_rel = f"{rel_dir.strip('/')}/publish_receipts".lstrip("/")
            res["ledger_url"] = files_url(rcpt_rel, "PUBLISH_RECEIPT_LEDGER.html")
            send_json(res, HTTPStatus.OK)
            return True
        from muse.creative_publish_receipt import verify_publish_receipts
        try:
            res = verify_publish_receipts(target, secret_key=body.get("secret_key"))
        except FileNotFoundError as exc:
            send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return True
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/blueprint":
        from muse.creative_sprint_blueprint import build_sprint_blueprint
        res = build_sprint_blueprint(
            artifacts_root,
            niche=str(body.get("niche") or "本地 AI 内容工作室提效实战"),
            episodes=int(body.get("episodes") or 4),
            start_date=body.get("start_date"),
            cadence_days=int(body.get("cadence_days") or 2),
            language=str(body.get("language") or "zh-HK"),
            output_dir=artifacts_root / "sprint_blueprint",
        )
        res["blueprint_url"] = files_url("sprint_blueprint", "SPRINT_BLUEPRINT.html")
        res["csv_url"] = files_url("sprint_blueprint", "sprint_batch_queue.csv")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/sponsor-settle":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_sponsor_settlement import build_sponsor_settlement
        try:
            res = build_sponsor_settlement(
                target,
                sponsor_name=str(body.get("sponsor_name") or ""),
                base_fee=float(body.get("base_fee") or 0.0),
                cpm_rate=float(body.get("cpm_rate") or 0.0),
                bonus_cap=float(body["bonus_cap"]) if body.get("bonus_cap") is not None else None,
                currency=str(body.get("currency") or "CNY"),
                tax_rate_pct=float(body.get("tax_rate_pct") or 0.0),
                min_views_kpi=int(body["min_views_kpi"]) if body.get("min_views_kpi") is not None else None,
                campaign_code=body.get("campaign_code"),
                issuer=str(body.get("issuer") or "Muse Creator Studio"),
                payment_terms=str(body.get("payment_terms") or "Net 15"),
            )
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return True
        sp_rel = f"{rel_dir.strip('/')}/sponsor_settlement".lstrip("/")
        res["settlement_url"] = files_url(sp_rel, "SPONSOR_SETTLEMENT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/revenue":
        from muse.creative_revenue_ledger import build_studio_revenue_ledger
        res = build_studio_revenue_ledger(artifacts_root, output_dir=artifacts_root / "studio_revenue")
        res["revenue_url"] = files_url("studio_revenue", "STUDIO_REVENUE_LEDGER.html")
        res["csv_url"] = files_url("studio_revenue", "studio_revenue_ledger.csv")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/rights-audit":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_rights_clearance import audit_delivery_rights
        res = audit_delivery_rights(
            target,
            rights_holder=str(body.get("rights_holder") or "Muse Creator Studio"),
            territory=str(body.get("territory") or "Global / 全球全平台"),
            license_term=str(body.get("license_term") or "Perpetual Commercial / 永久商用授权"),
        )
        rc_rel = f"{rel_dir.strip('/')}/rights_clearance".lstrip("/")
        res["rights_url"] = files_url(rc_rel, "RIGHTS_CLEARANCE_PACK.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/cockpit":
        from muse.creative_studio_cockpit import build_studio_cockpit
        res = build_studio_cockpit(artifacts_root, output_dir=artifacts_root / "studio_cockpit")
        res["cockpit_url"] = files_url("studio_cockpit", "STUDIO_COCKPIT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/client-portal":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_client_portal import build_client_handover_portal
        res = build_client_handover_portal(
            target,
            client=str(body.get("client") or "Client Partner"),
            issuer=str(body.get("issuer") or "Muse Creator Studio"),
        )
        cp_rel = f"{rel_dir.strip('/')}/client_portal".lstrip("/")
        res["portal_url"] = files_url(cp_rel, "CLIENT_HANDOVER_PORTAL.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/studio-backup-export":
        from muse.creative_studio_backup import export_studio_backup
        res = export_studio_backup(
            artifacts_root,
            output_dir=artifacts_root / "studio_backups",
            include_ledgers=bool(body.get("include_ledgers", True)),
            label=body.get("label"),
        )
        res["backup_url"] = files_url("studio_backups", res["backup_file"])
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/closeout":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_delivery_closeout import run_delivery_closeout
        res = run_delivery_closeout(
            target,
            client=str(body.get("client") or "Client Partner"),
            issuer=str(body.get("issuer") or "Muse Creator Studio"),
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            sponsor_name=body.get("sponsor_name"),
            base_fee=float(body["base_fee"]) if body.get("base_fee") is not None else None,
            cpm_rate=float(body.get("cpm_rate") or 0.0),
            currency=str(body.get("currency") or "CNY"),
            tax_rate_pct=float(body.get("tax_rate_pct") or 0.0),
            create_archive=bool(body.get("create_archive", False)),
            strict=bool(body.get("strict", False)),
            resume=not bool(body.get("force", False)),
        )
        co_rel = f"{rel_dir.strip('/')}/closeout_report".lstrip("/")
        res["closeout_url"] = files_url(co_rel, "CLOSEOUT_SUMMARY.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/studio-watch":
        from muse.creative_studio_watch import run_studio_watch
        res = run_studio_watch(
            artifacts_root,
            output_dir=artifacts_root / "studio_watch",
            max_backup_age_hours=float(body.get("max_backup_age_hours") or 168.0),
        )
        res["watch_url"] = files_url("studio_watch", "STUDIO_WATCH_REPORT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/diff-delivery":
        try:
            base_rel = str(body.get("base_dir") or "")
            rev_rel = str(body.get("revised_dir") or "")
            base_target = resolve_jailed(artifacts_root, base_rel)
            rev_target = resolve_jailed(artifacts_root, rev_rel)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not base_target.is_dir() or not rev_target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_delivery_diff import compare_deliveries
        res = compare_deliveries(
            base_target,
            rev_target,
            glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
            label_base=str(body.get("label_base") or base_target.name),
            label_revised=str(body.get("label_revised") or rev_target.name),
            output_dir=rev_target / "delivery_diff",
        )
        dd_rel = f"{rev_rel.strip('/')}/delivery_diff".lstrip("/")
        res["diff_url"] = files_url(dd_rel, "REVISION_DIFF.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/client-crm":
        from muse.creative_client_crm import build_client_crm
        res = build_client_crm(
            artifacts_root,
            client_filter=body.get("client_filter"),
            output_dir=artifacts_root / "studio_crm",
        )
        res["crm_url"] = files_url("studio_crm", "CLIENT_CRM_HUB.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/retention":
        from muse.creative_retention_policy import run_retention_policy
        res = run_retention_policy(
            artifacts_root,
            apply=bool(body.get("apply", False)),
            keep_backups=int(body.get("keep_backups") or 5),
            output_dir=artifacts_root / "studio_retention",
        )
        res["retention_url"] = files_url("studio_retention", "RETENTION_AUDIT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/ratecard":
        from muse.creative_media_ratecard import build_media_ratecard
        res = build_media_ratecard(
            artifacts_root,
            studio_name=str(body.get("studio_name") or "Muse Creator Studio"),
            currency=str(body.get("currency") or "CNY"),
            base_ecpm=float(body["base_ecpm"]) if body.get("base_ecpm") is not None else None,
            valid_days=int(body.get("valid_days") or 30),
            output_dir=artifacts_root / "studio_ratecard",
        )
        res["ratecard_url"] = files_url("studio_ratecard", "MEDIA_RATECARD.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/exec-brief":
        from muse.creative_exec_brief import build_executive_brief
        res = build_executive_brief(
            artifacts_root,
            period=str(body.get("period") or "all"),
            studio_name=str(body.get("studio_name") or "Muse Creator Studio"),
            output_dir=artifacts_root / "studio_exec_brief",
        )
        res["brief_url"] = files_url("studio_exec_brief", "EXECUTIVE_BRIEF.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/proposal":
        from muse.creative_sponsor_proposal import _slugify, build_sponsor_proposal
        cname = str(body.get("client_name") or "").strip()
        if not cname:
            send_json({"error": "client_name_required"}, HTTPStatus.BAD_REQUEST)
            return True
        prop_sub = f"prop_{_slugify(cname)}"
        res = build_sponsor_proposal(
            artifacts_root,
            client_name=cname,
            campaign_title=str(body.get("campaign_title") or "定制商业内容合作项目"),
            tier=str(body.get("tier") or "tier3_flagship_dual"),
            addons=body.get("addons") if isinstance(body.get("addons"), list) else [],
            episodes=int(body.get("episodes") or 1),
            discount_pct=float(body.get("discount_pct") or 0.0),
            tax_rate_pct=float(body.get("tax_rate_pct") if body.get("tax_rate_pct") is not None else 6.0),
            currency=str(body.get("currency") or "CNY"),
            output_dir=artifacts_root / "studio_proposals" / prop_sub,
        )
        res["proposal_url"] = files_url(f"studio_proposals/{prop_sub}", "SPONSOR_PROPOSAL.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/template-save":
        try:
            rel_dir = str(body.get("rel_dir") or "")
            target = resolve_jailed(artifacts_root, rel_dir)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        if not target.is_dir():
            send_json({"error": "directory_not_found"}, HTTPStatus.NOT_FOUND)
            return True
        from muse.creative_project_template import save_project_template
        tname = str(body.get("template_name") or target.name)
        res = save_project_template(target, template_name=tname, artifacts_root=artifacts_root)
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/template-apply":
        try:
            target_rel = str(body.get("target_rel_dir") or "")
            target = resolve_jailed(artifacts_root, target_rel)
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            return True
        from muse.creative_project_template import apply_project_template
        try:
            res = apply_project_template(
                str(body.get("template_id") or ""),
                target,
                topic=str(body.get("topic") or "新模板项目"),
                artifacts_root=artifacts_root,
                client=body.get("client"),
                force=bool(body.get("force", False)),
            )
        except (FileNotFoundError, FileExistsError, ValueError) as exc:
            send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return True
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/schedule":
        from muse.creative_production_schedule import build_production_schedule
        res = build_production_schedule(
            artifacts_root,
            as_of=body.get("as_of"),
            max_concurrent=int(body.get("max_concurrent") or 2),
            window_days=int(body.get("window_days") or 45),
            studio_name=str(body.get("studio_name") or "Muse Creator Studio"),
            output_dir=artifacts_root / "studio_schedules",
        )
        res["schedule_url"] = files_url("studio_schedules", "PRODUCTION_SCHEDULE.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/receivables":
        from muse.creative_receivables_ledger import build_receivables_ledger
        res = build_receivables_ledger(
            artifacts_root,
            as_of=body.get("as_of"),
            client_filter=body.get("client_filter"),
            studio_name=str(body.get("studio_name") or "Muse Creator Studio"),
            output_dir=artifacts_root / "studio_receivables",
        )
        res["receivables_url"] = files_url("studio_receivables", "RECEIVABLES_LEDGER.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/receivables-record":
        from muse.creative_receivables_ledger import record_payment_event
        try:
            res = record_payment_event(
                artifacts_root,
                ref_code=str(body.get("ref_code") or ""),
                client_name=str(body.get("client_name") or ""),
                amount=float(body.get("amount") or 0.0),
                currency=str(body.get("currency") or "CNY"),
                kind=str(body.get("kind") or "deposit"),
                paid_on=body.get("paid_on"),
                note=str(body.get("note") or ""),
            )
        except (ValueError, TypeError) as exc:
            send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return True
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/pnl":
        from muse.creative_project_pnl import build_project_pnl
        res = build_project_pnl(
            artifacts_root,
            client_filter=body.get("client_filter"),
            compute_overhead_per_project=float(body.get("compute_overhead_per_project") or 0.0),
            studio_name=str(body.get("studio_name") or "Muse Creator Studio"),
            output_dir=artifacts_root / "studio_pnl",
        )
        res["pnl_url"] = files_url("studio_pnl", "PROJECT_PNL_REPORT.html")
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/pnl-cost":
        from muse.creative_project_pnl import record_project_cost
        try:
            res = record_project_cost(
                artifacts_root,
                ref_code=str(body.get("ref_code") or ""),
                category=str(body.get("category") or ""),
                amount=float(body.get("amount") or 0.0),
                currency=str(body.get("currency") or "CNY"),
                incurred_on=body.get("incurred_on"),
                note=str(body.get("note") or ""),
            )
        except (ValueError, TypeError) as exc:
            send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return True
        send_json(res, HTTPStatus.OK)
        return True

    if path == "/api/tax-pack":
        from muse.creative_tax_pack import build_quarterly_tax_pack
        try:
            res = build_quarterly_tax_pack(
                artifacts_root,
                quarter=str(body.get("quarter") or "all"),
                studio_name=str(body.get("studio_name") or "Muse Creator Studio"),
                output_dir=artifacts_root / "studio_tax_packs",
            )
        except ValueError as exc:
            send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return True
        res["tax_pack_url"] = files_url("studio_tax_packs", "QUARTERLY_TAX_PACK.html")
        send_json(res, HTTPStatus.OK)
        return True

    return False
