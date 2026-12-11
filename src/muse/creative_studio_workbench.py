"""Loopback-only local Muse Web Studio Workbench (stdlib ThreadingHTTPServer, zero external CDN/deps).

NEVER auto-started. Launch explicitly via `python -m muse.main studio` (strictly binds to 127.0.0.1/localhost).
All file reads and generation outputs are strictly jailed inside `<workspace_root>/artifacts`.
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import urllib.parse
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

_MAX_BODY_BYTES = 256 * 1024
_SLUG_CLEAN_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff_-]+")


def _safe_slug(text: str) -> str:
    cleaned = _SLUG_CLEAN_RE.sub("_", str(text or "run").strip()).strip("_")
    return (cleaned[:24] or "run").lower()


def _files_url(rel_dir: str, filename: str) -> str:
    encoded = urllib.parse.quote(f"{rel_dir}/{filename}", safe="/")
    return f"/files/{encoded}"


def _resolve_jailed_path(artifacts_root: Path, rel_path: str) -> Path:
    """Resolve a relative path strictly inside artifacts_root; raises ValueError on any traversal."""
    raw = urllib.parse.unquote(str(rel_path or "")).lstrip("/\\")
    if not raw or ".." in Path(raw).parts:
        raise ValueError("Invalid relative path")
    root_resolved = artifacts_root.resolve()
    candidate = (root_resolved / raw).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise ValueError("Path escapes artifacts root")
    return candidate


def list_studio_runs(artifacts_root: Path, *, limit: int = 30) -> list[dict[str, Any]]:
    """Discover existing single deliveries and batch runs inside artifacts_root, newest first."""
    root = artifacts_root.resolve()
    if not root.is_dir():
        return []
    seen_dirs: set[Path] = set()
    runs: list[dict[str, Any]] = []

    # 0. Multi-episode campaign directories first
    for cm in root.rglob("campaign_plan.json"):
        d = cm.parent.resolve()
        if d in seen_dirs:
            continue
        seen_dirs.add(d)
        try:
            data = json.loads(cm.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        rel_dir = d.relative_to(root).as_posix()
        ep_count = int(data.get("episodes_count") or len(data.get("episodes") or []))
        runs.append({
            "kind": "campaign",
            "rel_dir": rel_dir,
            "name": d.name,
            "title": f"系列企划：{data.get('series_theme') or d.name} ({ep_count} 集 · 每{data.get('cadence_days', 2)}天)",
            "updated_ts": cm.stat().st_mtime,
            "quality_passed": True,
            "has_preview": (d / "studio_preview.html").is_file(),
            "preview_url": _files_url(rel_dir, "studio_preview.html") if (d / "studio_preview.html").is_file() else None,
            "calendar_url": _files_url(rel_dir, "CAMPAIGN_CALENDAR.md") if (d / "CAMPAIGN_CALENDAR.md").is_file() else None,
            "cover_url": None,
        })

    # 1. Batch directories next
    for bm in root.rglob("batch_manifest.json"):
        d = bm.parent.resolve()
        if d in seen_dirs:
            continue
        seen_dirs.add(d)
        try:
            data = json.loads(bm.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        rel_dir = d.relative_to(root).as_posix()
        runs.append({
            "kind": "batch",
            "rel_dir": rel_dir,
            "name": d.name,
            "title": f"批量任务 ({data.get('total_items', 0)} 条)",
            "updated_ts": bm.stat().st_mtime,
            "quality_passed": data.get("all_quality_passed"),
            "has_preview": (d / "studio_preview.html").is_file(),
            "preview_url": _files_url(rel_dir, "studio_preview.html") if (d / "studio_preview.html").is_file() else None,
            "cover_url": None,
        })

    # 2. Single deliveries (skip direct children of already-listed batch directories)
    for cp in root.rglob("creative_pack.json"):
        d = cp.parent.resolve()
        if d in seen_dirs or d.parent in seen_dirs:
            continue
        seen_dirs.add(d)
        try:
            pack = json.loads(cp.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        rel_dir = d.relative_to(root).as_posix()
        audit = pack.get("quality_audit") or {}
        c16 = d / "cover_16x9.jpg"
        runs.append({
            "kind": "single",
            "rel_dir": rel_dir,
            "name": d.name,
            "title": str(pack.get("topic") or d.name),
            "brand_tag": pack.get("brand_tag"),
            "updated_ts": cp.stat().st_mtime,
            "quality_score": audit.get("score"),
            "quality_passed": audit.get("passed"),
            "has_preview": (d / "studio_preview.html").is_file(),
            "preview_url": _files_url(rel_dir, "studio_preview.html") if (d / "studio_preview.html").is_file() else None,
            "cover_url": _files_url(rel_dir, "cover_16x9.jpg") if c16.is_file() else None,
            "has_video": (d / "delivery_manifest.json").is_file(),
        })

    runs.sort(key=lambda r: float(r.get("updated_ts") or 0.0), reverse=True)
    return runs[: max(1, int(limit))]


from muse.creative_workbench_ui import _WORKBENCH_HTML

def create_workbench_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    workspace_root: str | Path = ".",
) -> ThreadingHTTPServer:
    """Create (without blocking) a loopback-only Muse Studio Workbench HTTP server."""
    clean_host = str(host or "127.0.0.1").strip().lower()
    if clean_host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Muse Studio Workbench must bind strictly to loopback 127.0.0.1 or localhost")

    ws_root = Path(workspace_root).resolve()
    artifacts_root = ws_root / "artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    ledger_path = artifacts_root / "studio_memory" / "performance_ledger.json"
    render_jobs: dict[str, dict[str, Any]] = {}
    jobs_lock = threading.Lock()

    class _StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length < 0 or length > _MAX_BODY_BYTES:
                raise ValueError("Request body exceeds 256 KiB safety cap")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            return data

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path in {"/", "/index.html"}:
                body = _WORKBENCH_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/doctor":
                from muse.creative_publish_studio import run_studio_doctor

                self._send_json(run_studio_doctor(workspace_root=ws_root))
                return
            if path == "/api/personas":
                from muse.creative_cover_studio import list_persona_presets

                self._send_json(list_persona_presets())
                return
            if path == "/api/runs":
                self._send_json(list_studio_runs(artifacts_root))
                return
            if path == "/api/feedback":
                from muse.creative_performance_loop import load_performance_ledger, summarize_creative_insights

                self._send_json(summarize_creative_insights(load_performance_ledger(ledger_path)))
                return
            if path == "/api/jobs":
                with jobs_lock:
                    self._send_json(list(render_jobs.values()))
                return
            if path == "/api/digest":
                from muse.creative_ops_digest import build_studio_ops_digest

                self._send_json(build_studio_ops_digest(artifacts_root, ledger_path=ledger_path))
                return
            if path == "/api/storage":
                from muse.creative_storage_gc import audit_studio_storage
                self._send_json(audit_studio_storage(artifacts_root, apply_temp_cleanup=False))
                return
            if path == "/api/calendar":
                from muse.creative_release_calendar import build_studio_release_calendar
                self._send_json(build_studio_release_calendar(artifacts_root))
                return
            if path == "/api/bgm":
                from muse.creative_bgm_library import scan_bgm_library
                self._send_json(scan_bgm_library(artifacts_root / "bgm_library", init_starters=True))
                return
            if path == "/api/glossary":
                from muse.creative_glossary_guard import load_brand_glossary
                self._send_json(load_brand_glossary(artifacts_root / "studio_memory" / "brand_glossary.json"))
                return
            if path == "/api/profiles":
                from muse.creative_channel_profiles import load_channel_profiles
                self._send_json(load_channel_profiles(artifacts_root / "studio_memory" / "channel_profiles.json"))
                return
            if path == "/api/telemetry":
                from muse.creative_studio_telemetry import summarize_studio_telemetry
                self._send_json(summarize_studio_telemetry(artifacts_root / "studio_memory" / "telemetry_ledger.json"))
                return
            if path == "/api/inspect":
                qs = urllib.parse.parse_qs(parsed.query)
                rel = (qs.get("rel_dir") or [""])[0]
                try:
                    target = _resolve_jailed_path(artifacts_root, rel)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_studio_editor import inspect_delivery_pack

                self._send_json(inspect_delivery_pack(target))
                return
            if path.startswith("/files/"):
                rel = path[len("/files/") :]
                try:
                    target = _resolve_jailed_path(artifacts_root, rel)
                except ValueError:
                    self._send_json({"error": "forbidden_path"}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_file():
                    self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                data = target.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/generate":
                topic = str(body.get("topic") or "").strip()
                if not topic:
                    self._send_json({"error": "topic is required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                run_dir = artifacts_root / "studio_runs" / f"{stamp}_{_safe_slug(topic)}"
                persona = None
                if body.get("persona"):
                    from muse.creative_cover_studio import resolve_persona_profile

                    persona = resolve_persona_profile(str(body["persona"]))
                mode = str(body.get("mode") or "single").strip().lower()
                llm_ep = str(body.get("llm_endpoint") or "auto").strip()
                kps = [str(x).strip() for x in (body.get("key_points") or []) if str(x).strip()]
                lang = str(body.get("language") or (persona or {}).get("language") or "zh-HK")
                eff_style = str(body.get("style") or "editorial")
                theme = str(body.get("cover_theme") or (persona or {}).get("theme") or "obsidian_gold")
                if body.get("use_feedback"):
                    from muse.creative_performance_loop import resolve_feedback_defaults

                    fb = resolve_feedback_defaults(ledger_path)
                    if fb["has_history"]:
                        eff_style = fb["recommended_style"]
                        if not body.get("cover_theme"):
                            theme = fb["recommended_theme"]

                if mode == "campaign":
                    from muse.creative_campaign_planner import plan_content_campaign

                    res = plan_content_campaign(
                        topic,
                        output_dir=run_dir,
                        episodes=int(body.get("angles") or 3),
                        language=lang,
                        persona=persona,
                        preferred_style=eff_style if body.get("use_feedback") else None,
                        key_points=kps,
                        execute=True,
                        generate_covers=bool(body.get("generate_covers", True)),
                        cover_ab=bool(body.get("cover_ab", False)),
                        cover_theme=theme,
                        llm_endpoint=llm_ep,
                    )
                elif mode == "batch":
                    from muse.creative_batch_factory import expand_topic_angles, run_batch_creative_factory

                    items = expand_topic_angles(topic, count=int(body.get("angles") or 3), language=lang, key_points=kps)
                    res = run_batch_creative_factory(
                        items,
                        run_dir,
                        llm_endpoint=llm_ep,
                        generate_covers=bool(body.get("generate_covers", True)),
                        cover_theme=theme,
                        generate_cover_ab=bool(body.get("cover_ab", False)),
                        persona=persona,
                    )
                else:
                    from muse.cantonese_copy_director import compose_autonomous_creative_pack, write_creative_pack_artifacts
                    from muse.creative_cover_studio import (
                        apply_persona_post_audit,
                        generate_dual_aspect_covers,
                        write_delivery_handoff_readme,
                    )
                    from muse.creative_publish_studio import build_publish_kit

                    pack = compose_autonomous_creative_pack(
                        topic,
                        audience=str((persona or {}).get("audience") or "創作者同埋自媒體人"),
                        style=eff_style,
                        language=lang,
                        key_points=kps,
                        brand_tag=str((persona or {}).get("brand_tag") or "MUSE STUDIO"),
                        llm_endpoint=llm_ep,
                    )
                    pack = apply_persona_post_audit(pack, persona)
                    arts = write_creative_pack_artifacts(pack, run_dir)
                    covers = None
                    if body.get("generate_covers", True) or body.get("cover_ab", False):
                        covers = generate_dual_aspect_covers(
                            title=str(pack.get("title_card") or topic),
                            output_dir=run_dir,
                            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                            subtitle=str(pack.get("outro_card") or ""),
                            badge=(persona or {}).get("badge") or "實戰拆解",
                            accent_hex=(persona or {}).get("accent_hex"),
                            theme=theme,
                            generate_ab_sheet=bool(body.get("cover_ab", False)),
                        )
                        write_delivery_handoff_readme(output_dir=run_dir, creative_pack=pack, covers=covers)
                    pub = build_publish_kit(run_dir)
                    res = {"creative_pack": pack, "artifacts": arts, "covers": covers, "publish_kit": pub}

                rel_dir = run_dir.relative_to(artifacts_root).as_posix()
                self._send_json({
                    "status": "ok",
                    "rel_dir": rel_dir,
                    "preview_url": _files_url(rel_dir, "studio_preview.html"),
                    "result": res,
                })
                return

            if path == "/api/feedback":
                from muse.creative_performance_loop import record_publish_metrics

                topic = str(body.get("topic") or "").strip()
                platform = str(body.get("platform") or "").strip()
                if not topic or not platform:
                    self._send_json({"error": "topic and platform are required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                res = record_publish_metrics(
                    topic=topic,
                    platform=platform,
                    views=int(body.get("views") or 0),
                    likes=int(body.get("likes") or 0),
                    saves=int(body.get("saves") or 0),
                    comments=int(body.get("comments") or 0),
                    avg_watch_pct=float(body.get("avg_watch_pct") or 0.0),
                    style=str(body.get("style") or "editorial"),
                    language=str(body.get("language") or "zh-HK"),
                    cover_variant=str(body.get("cover_variant") or "A"),
                    persona=body.get("persona"),
                    title_used=body.get("title_used"),
                    rel_dir=body.get("rel_dir"),
                    ledger_path=ledger_path,
                )
                self._send_json(res)
                return

            if path == "/api/render-video":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                pack_path = target / "creative_pack.json"
                if not pack_path.is_file():
                    self._send_json({"error": "creative_pack.json not found in rel_dir"}, status=HTTPStatus.NOT_FOUND)
                    return
                job_id = uuid.uuid4().hex[:10]
                with jobs_lock:
                    render_jobs[job_id] = {
                        "job_id": job_id,
                        "rel_dir": str(body.get("rel_dir")),
                        "status": "queued",
                        "started_at": datetime.now(timezone.utc).isoformat(),
                    }

                def _worker() -> None:
                    with jobs_lock:
                        render_jobs[job_id]["status"] = "running"
                    try:
                        from muse.cantonese_studio_bundle import compose_cantonese_dual_aspect_bundle
                        from muse.creative_motion_shots import synthesize_kinetic_motion_shots

                        pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
                        k_res = synthesize_kinetic_motion_shots(
                            topic=str(pack.get("topic") or target.name),
                            output_dir=target / "kinetic_shots",
                            key_points=pack.get("key_points") or (),
                            visual_storyboard=pack.get("visual_storyboard") or (),
                            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                        )
                        bundle = compose_cantonese_dual_aspect_bundle(
                            narration_text=str(pack.get("narration_script") or ""),
                            shot_paths=[Path(p) for p in k_res["shot_paths"]],
                            output_dir=target,
                            title_card=pack.get("title_card"),
                            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                            outro_card=pack.get("outro_card"),
                            creative_pack=pack,
                            generate_covers=True,
                        )
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "completed"
                            render_jobs[job_id]["all_qa_passed"] = bundle.get("all_qa_passed")
                    except Exception as exc:
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "failed"
                            render_jobs[job_id]["error"] = str(exc)

                threading.Thread(target=_worker, daemon=True).start()
                self._send_json({"status": "accepted", "job_id": job_id, "poll_url": "/api/jobs"}, status=HTTPStatus.ACCEPTED)
                return

            if path == "/api/save-pack":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not (target / "creative_pack.json").is_file():
                    self._send_json({"error": "creative_pack.json not found in rel_dir"}, status=HTTPStatus.NOT_FOUND)
                    return
                patch = body.get("patch")
                if not isinstance(patch, dict):
                    self._send_json({"error": "patch must be a JSON object"}, status=HTTPStatus.BAD_REQUEST)
                    return
                from muse.creative_studio_editor import update_delivery_pack

                res = update_delivery_pack(
                    target,
                    patch,
                    refresh_covers=bool(body.get("refresh_covers", False)),
                    cover_theme=body.get("cover_theme"),
                    cover_ab=bool(body.get("cover_ab", False)),
                )
                self._send_json(res)
                return

            if path == "/api/backfill":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                    real_dir = (
                        _resolve_jailed_path(artifacts_root, str(body["real_shots_dir"]))
                        if body.get("real_shots_dir")
                        else None
                    )
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if not body.get("recompose"):
                    from muse.creative_shot_backfill import execute_shot_backfill

                    self._send_json(execute_shot_backfill(target, real_shots_dir=real_dir, recompose=False))
                    return
                job_id = uuid.uuid4().hex[:10]
                with jobs_lock:
                    render_jobs[job_id] = {
                        "job_id": job_id,
                        "kind": "backfill_recompose",
                        "rel_dir": str(body.get("rel_dir")),
                        "status": "queued",
                        "started_at": datetime.now(timezone.utc).isoformat(),
                    }

                def _backfill_worker() -> None:
                    with jobs_lock:
                        render_jobs[job_id]["status"] = "running"
                    try:
                        from muse.creative_shot_backfill import execute_shot_backfill

                        res = execute_shot_backfill(
                            target,
                            real_shots_dir=real_dir,
                            recompose=True,
                            reuse_existing_wav=bool(body.get("reuse_existing_wav", True)),
                            cover_theme=body.get("cover_theme"),
                            cover_ab=bool(body.get("cover_ab", False)),
                        )
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "completed"
                            render_jobs[job_id]["real_coverage_pct"] = res["plan"]["real_coverage_pct"]
                            render_jobs[job_id]["wav_reused"] = res["wav_reused"]
                    except Exception as exc:
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "failed"
                            render_jobs[job_id]["error"] = str(exc)

                threading.Thread(target=_backfill_worker, daemon=True).start()
                self._send_json({"status": "accepted", "job_id": job_id, "poll_url": "/api/jobs"}, status=HTTPStatus.ACCEPTED)
                return

            if path == "/api/localize":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not (target / "creative_pack.json").is_file():
                    self._send_json({"error": "creative_pack.json not found in rel_dir"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_localization import localize_delivery_directory

                raw_locales = body.get("locales") or ["zh-CN", "en-US"]
                if isinstance(raw_locales, str):
                    locales = [x.strip() for x in raw_locales.split(",") if x.strip()]
                else:
                    locales = [str(x).strip() for x in raw_locales if str(x).strip()]
                res = localize_delivery_directory(
                    target,
                    locales=locales,
                    generate_covers=bool(body.get("generate_covers", False)),
                    cover_theme=str(body.get("cover_theme") or "obsidian_gold"),
                    burn_video=bool(body.get("burn_video", False)),
                    subtitle_layout=str(body.get("subtitle_layout") or "bilingual"),
                )
                self._send_json(res)
                return

            if path == "/api/radar":
                from muse.creative_topic_radar import generate_topic_radar

                niche = str(body.get("niche") or "").strip()
                if not niche:
                    self._send_json({"error": "niche is required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                persona = None
                if body.get("persona"):
                    from muse.creative_cover_studio import resolve_persona_profile

                    persona = resolve_persona_profile(str(body["persona"]))
                fb_defaults = None
                if body.get("use_feedback"):
                    from muse.creative_performance_loop import resolve_feedback_defaults

                    fb_defaults = resolve_feedback_defaults(ledger_path)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                radar_dir = artifacts_root / "studio_runs" / f"{stamp}_radar_{_safe_slug(niche)}"
                res = generate_topic_radar(
                    niche,
                    output_dir=radar_dir,
                    reference_titles=body.get("reference_titles") or (),
                    count=int(body.get("count") or 6),
                    language=str(body.get("language") or "zh-HK"),
                    persona=persona,
                    feedback_defaults=fb_defaults,
                )
                self._send_json(res)
                return

            if path == "/api/digest":
                from muse.creative_ops_digest import build_studio_ops_digest

                out_dir = artifacts_root / "studio_digest"
                res = build_studio_ops_digest(artifacts_root, ledger_path=ledger_path, output_dir=out_dir)
                res["digest_url"] = _files_url("studio_digest", "STUDIO_WEEKLY_DIGEST.html")
                self._send_json(res)
                return

            if path == "/api/slice":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                # Resolve source MP4 from either a direct MP4 path or a delivery/campaign directory
                if target.is_file() and target.suffix.lower() == ".mp4":
                    src_mp4 = target
                    out_dir = target.parent / "highlight_slices"
                    srt_cand = target.parent / "subtitles.srt"
                    chap_cand = target.parent / "SERIES_CHAPTERS.txt"
                else:
                    src_mp4 = None
                    for cand in (
                        target / "series_compilation_16x9.mp4",
                        *(sorted((target / "landscape_720p").glob("*.mp4")) if (target / "landscape_720p").is_dir() else []),
                        *sorted(target.glob("*.mp4")),
                    ):
                        if cand.is_file() and cand.stat().st_size > 4096:
                            src_mp4 = cand
                            break
                    if src_mp4 is None:
                        self._send_json({"error": "no_video_mp4_found"}, status=HTTPStatus.NOT_FOUND)
                        return
                    out_dir = target / "highlight_slices"
                    srt_cand = target / "landscape_720p" / "subtitles.srt"
                    chap_cand = target / "SERIES_CHAPTERS.txt"
                from muse.creative_clip_slicer import slice_video_into_shorts

                res = slice_video_into_shorts(
                    src_mp4,
                    out_dir,
                    srt_path=srt_cand if srt_cand.is_file() else None,
                    chapters_path=chap_cand if chap_cand.is_file() else None,
                    count=int(body.get("count") or 3),
                    aspect=str(body.get("aspect") or "9:16"),
                    generate_covers=bool(body.get("generate_covers", True)),
                    cover_theme=str(body.get("cover_theme") or "obsidian_gold"),
                )
                self._send_json(res)
                return

            if path in {"/api/carousel", "/api/audio-master", "/api/omni", "/api/article"}:
                rel_dir = str(body.get("rel_dir") or "")
                try:
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if path == "/api/omni" and not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if path == "/api/carousel":
                    from muse.creative_carousel_studio import generate_social_carousel
                    self._send_json(generate_social_carousel(target, aspect=str(body.get("aspect") or "3:4"), theme=str(body.get("theme") or "obsidian_gold"), max_slides=int(body.get("max_slides") or 7), include_video_frames=bool(body.get("include_video_frames", True))))
                    return
                if path == "/api/audio-master":
                    from muse.creative_audio_master import master_delivery_audio
                    self._send_json(master_delivery_audio(target, preset=str(body.get("preset") or "video_social"), ambient_bed=body.get("ambient_bed"), voice_clarity=bool(body.get("voice_clarity", True)), export_podcast_mp3=bool(body.get("export_podcast_mp3", True))))
                    return
                if path == "/api/omni":
                    from muse.creative_omni_pipeline import run_omnichannel_pipeline
                    res = run_omnichannel_pipeline(target, preset=str(body.get("preset") or "video_social"), ambient_bed=body.get("ambient_bed", "warm_studio"), slice_count=int(body.get("slice_count") or 2), carousel_aspect=str(body.get("carousel_aspect") or "3:4"), theme=str(body.get("theme") or "obsidian_gold"), burn_localized_video=bool(body.get("burn_localized_video", False)), resume=bool(body.get("resume", True)))
                    res["hub_url"] = _files_url(rel_dir, "OMNI_HUB.html")
                    self._send_json(res)
                    return
                from muse.creative_article_studio import generate_longform_article
                res = generate_longform_article(target, include_video_stills=bool(body.get("include_video_stills", True)))
                res["wechat_url"] = _files_url(rel_dir, "article_kit/ARTICLE_WECHAT.html")
                self._send_json(res)
                return

            if path == "/api/compare":
                try:
                    rel_a = str(body.get("rel_dir_a") or "")
                    rel_b = str(body.get("rel_dir_b") or "")
                    target_a = _resolve_jailed_path(artifacts_root, rel_a)
                    target_b = _resolve_jailed_path(artifacts_root, rel_b)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target_a.is_dir() or not target_b.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_ab_compare import compare_delivery_directories

                cmp_out = artifacts_root / "ab_compare"
                res = compare_delivery_directories(target_a, target_b, output_dir=cmp_out)
                res["compare_url"] = _files_url("ab_compare", "AB_COMPARE_REPORT.html")
                self._send_json(res)
                return
            if path == "/api/calendar":
                from muse.creative_release_calendar import build_studio_release_calendar
                res = build_studio_release_calendar(artifacts_root, start_date=body.get("start_date"), cadence_days=int(body.get("cadence_days") or 2), output_dir=artifacts_root / "release_calendar")
                res["calendar_url"] = _files_url("release_calendar", "STUDIO_RELEASE_CALENDAR.html")
                self._send_json(res)
                return
            if path == "/api/brand-video":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_video_branding import apply_video_branding
                res = apply_video_branding(target, brand_tag=body.get("brand_tag"), theme=str(body.get("theme") or "obsidian_gold"), corner=str(body.get("corner") or "top_right"))
                base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
                res["branded_url"] = _files_url(base_rel, f"branded_video/{res['output_video']}")
                self._send_json(res)
                return
            if path == "/api/checklist":
                rel_dir = str(body.get("rel_dir") or "").strip()
                try:
                    target = _resolve_jailed_path(artifacts_root, rel_dir) if rel_dir else artifacts_root
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_publish_checklist import build_publish_checklist
                res = build_publish_checklist(target)
                res["checklist_url"] = _files_url(rel_dir, "publish_checklist/PUBLISH_CHECKLIST.html") if rel_dir else _files_url("publish_checklist", "PUBLISH_CHECKLIST.html")
                self._send_json(res)
                return
            if path == "/api/bgm-mix":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_bgm_library import mix_bgm_onto_video
                res = mix_bgm_onto_video(target, library_dir=artifacts_root / "bgm_library", mood=body.get("mood"), bgm_gain_db=float(body.get("bgm_gain_db") or -18.0))
                base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
                res["mixed_url"] = _files_url(base_rel, f"bgm_mixed/{res['output_video']}")
                self._send_json(res)
                return
            if path == "/api/glossary-check":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_glossary_guard import audit_and_fix_glossary
                res = audit_and_fix_glossary(
                    target,
                    glossary_path=artifacts_root / "studio_memory" / "brand_glossary.json",
                    apply_fixes=bool(body.get("apply_fixes", False)),
                )
                self._send_json(res)
                return
            if path == "/api/bumper":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_intro_outro import package_video_with_bumpers
                res = package_video_with_bumpers(
                    target,
                    intro_sec=float(body.get("intro_sec") or 2.5),
                    outro_sec=float(body.get("outro_sec") or 3.0),
                    theme=str(body.get("theme") or "obsidian_gold"),
                )
                base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
                res["packaged_url"] = _files_url(base_rel, f"bumper_packaged/{res['output_video']}")
                self._send_json(res)
                return
            if path == "/api/profiles":
                from muse.creative_channel_profiles import save_channel_profile, set_active_channel_profile
                reg_p = artifacts_root / "studio_memory" / "channel_profiles.json"
                if body.get("activate_only") and body.get("profile_id"):
                    try:
                        self._send_json(set_active_channel_profile(str(body["profile_id"]), registry_path=reg_p))
                    except KeyError as exc:
                        self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
                    return
                if not body.get("profile_id") or not body.get("display_name"):
                    self._send_json({"error": "profile_id and display_name are required"}, status=HTTPStatus.BAD_REQUEST)
                    return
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
                self._send_json(res)
                return
            if path in {"/api/archive-export", "/api/archive-verify"}:
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if path == "/api/archive-export":
                    if not target.is_dir():
                        self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                        return
                    from muse.creative_archive_bundle import export_verified_archive
                    res = export_verified_archive(target)
                    res["archive_url"] = _files_url(rel_dir, f"verified_archive/{res['bundle_file']}")
                    self._send_json(res)
                    return
                if not target.is_file():
                    self._send_json({"error": "file_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_archive_bundle import verify_archive_bundle
                self._send_json(verify_archive_bundle(target))
                return
            if path == "/api/telemetry":
                from muse.creative_studio_telemetry import export_studio_telemetry_report
                out_dir = artifacts_root / "studio_telemetry"
                res = export_studio_telemetry_report(
                    out_dir,
                    ledger_path=artifacts_root / "studio_memory" / "telemetry_ledger.json",
                )
                res["telemetry_url"] = _files_url("studio_telemetry", "STUDIO_TELEMETRY.html")
                self._send_json(res)
                return
            if path == "/api/produce":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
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
                    res["receipt_url"] = _files_url(prod_rel, "PRODUCTION_RECEIPT.md")
                    if res.get("checklist_html"):
                        res["checklist_url"] = _files_url(prod_rel, str(res["checklist_html"]))
                    if res.get("archive_bundle"):
                        res["archive_url"] = _files_url(prod_rel, str(res["archive_bundle"]))
                self._send_json(res)
                return
            if path == "/api/matrix":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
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
                    res["matrix_url"] = _files_url(mat_rel, "CHANNEL_MATRIX_HUB.html")
                self._send_json(res)
                return
            if path == "/api/review-pack":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_review_pack import build_review_pack
                res = build_review_pack(target, reviewer=str(body.get("reviewer") or "Client Reviewer"))
                rev_rel = f"{rel_dir.strip('/')}/review_pack".lstrip("/")
                res["review_url"] = _files_url(rev_rel, "REVIEW_PLAYER.html")
                self._send_json(res)
                return
            if path == "/api/review-import":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_review_pack import import_review_notes
                notes_payload = {
                    "title": str(body.get("title") or target.name),
                    "fps": float(body.get("fps") or 24.0),
                    "comments": body.get("comments") if isinstance(body.get("comments"), list) else [],
                }
                res = import_review_notes(notes_payload, output_dir=target / "review_pack")
                rev_rel = f"{rel_dir.strip('/')}/review_pack".lstrip("/")
                res["edl_url"] = _files_url(rev_rel, "review_markers.edl")
                res["action_list_url"] = _files_url(rev_rel, "REVIEW_ACTION_LIST.md")
                self._send_json(res)
                return

            if path == "/api/render-campaign":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                job_id = uuid.uuid4().hex[:10]
                with jobs_lock:
                    render_jobs[job_id] = {
                        "job_id": job_id,
                        "kind": "campaign_render",
                        "rel_dir": str(body.get("rel_dir")),
                        "status": "queued",
                        "started_at": datetime.now(timezone.utc).isoformat(),
                    }

                def _camp_worker() -> None:
                    with jobs_lock:
                        render_jobs[job_id]["status"] = "running"
                    try:
                        from muse.creative_campaign_planner import render_campaign_series

                        res = render_campaign_series(
                            target,
                            auto_kinetic=True,
                            resume=bool(body.get("resume", True)),
                            cover_ab=bool(body.get("cover_ab", False)),
                            cover_theme=body.get("cover_theme"),
                            build_compilation=bool(body.get("build_compilation", True)),
                        )
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "completed"
                            render_jobs[job_id]["total_episodes"] = res.get("total_episodes")
                            render_jobs[job_id]["all_episodes_passed"] = res.get("all_episodes_passed")
                    except Exception as exc:
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "failed"
                            render_jobs[job_id]["error"] = str(exc)

                threading.Thread(target=_camp_worker, daemon=True).start()
                self._send_json({"status": "accepted", "job_id": job_id, "poll_url": "/api/jobs"}, status=HTTPStatus.ACCEPTED)
                return

            if path in {"/api/publish", "/api/zip", "/api/wan-queue", "/api/verify"}:
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if path == "/api/publish":
                    from muse.creative_publish_studio import build_publish_kit
                    self._send_json(build_publish_kit(target))
                    return
                if path == "/api/zip":
                    from muse.creative_studio_ops import package_delivery_zip
                    self._send_json(package_delivery_zip(target))
                    return
                if path == "/api/wan-queue":
                    from muse.creative_studio_ops import execute_wan21_queue
                    self._send_json(execute_wan21_queue(target, execute=False))
                    return
                if path == "/api/verify":
                    from muse.creative_llm_bench import verify_delivery_directory
                    self._send_json(verify_delivery_directory(target))
                    return

            self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer((clean_host, int(port)), _StudioHandler)
