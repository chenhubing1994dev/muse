"""Product/artifact GET, CORS OPTIONS, and domain-prefix POST dispatchers for Muse status_api."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs


def dispatch_product_artifact_get(
    handler: Any,
    parsed: Any,
    *,
    products_path: Path | None,
    products_workspace: Path | None,
    reports_path: Path | None,
    workspace_root: Path,
    enable_http_human_review_approve: bool,
    build_products_fn: Any,
    build_artifacts_fn: Any,
    handle_product_asset_get_fn: Any,
    verified_product_files_fn: Any,
    find_product_subtitle_review_fn: Any,
) -> bool:
    """Handle /api/v1/products* and /api/v1/artifacts* GET routes; return True if handled."""
    if parsed.path == "/api/v1/products":
        if products_path is None:
            handler._send(503, {"error": "product store is not configured"})
            return True
        limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
        products = build_products_fn(products_path, limit=limit)
        handler._send(200, {"api_version": 1, "count": len(products), "products": products})
        return True
    if parsed.path.startswith("/api/v1/products/"):
        handle_product_asset_get_fn(
            handler,
            parsed,
            products_path=products_path,
            products_workspace=products_workspace,
            workspace_root=workspace_root,
            enable_http_human_review_approve=enable_http_human_review_approve,
            verified_product_files=verified_product_files_fn,
            find_product_subtitle_review=find_product_subtitle_review_fn,
        )
        return True
    if parsed.path == "/api/v1/artifacts":
        if reports_path is None:
            handler._send(503, {"error": "artifact store is not configured"})
            return True
        limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
        artifacts = build_artifacts_fn(reports_path, limit=limit)
        handler._send(200, {"api_version": 1, "count": len(artifacts), "artifacts": artifacts})
        return True
    if parsed.path.startswith("/api/v1/artifacts/"):
        if reports_path is None:
            handler._send(503, {"error": "artifact store is not configured"})
            return True
        name = parsed.path.rsplit("/", 1)[-1]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}\.md", name):
            handler._send(400, {"error": "invalid artifact name"})
            return True
        root = reports_path.resolve()
        target = (root / name).resolve()
        if target.parent != root or not target.is_file() or target.is_symlink():
            handler._send(404, {"error": "artifact not found"})
            return True
        if target.stat().st_size > 10 * 1024 * 1024:
            handler._send(413, {"error": "artifact exceeds 10 MiB"})
            return True
        body = target.read_bytes()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/markdown; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Content-Disposition", 'attachment; filename="' + name + '"')
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        handler.wfile.write(body)
        return True
    return False


def handle_status_options(handler: Any, *, allowed_origin_fn: Any) -> None:
    """Handle loopback-only CORS preflight OPTIONS requests."""
    if not handler.client_address or handler.client_address[0] not in {"127.0.0.1", "::1"}:
        handler._send(403, {"error": "loopback clients only"})
        return
    origin = handler.headers.get("Origin")
    if not origin or not allowed_origin_fn(origin):
        handler._send(403, {"error": "origin not allowed"})
        return
    requested_method = handler.headers.get("Access-Control-Request-Method", "").upper()
    requested_headers = {
        value.strip().lower()
        for value in handler.headers.get("Access-Control-Request-Headers", "").split(",")
        if value.strip()
    }
    if requested_method not in {"GET", "POST"} or not requested_headers.issubset(
        {
            "authorization",
            "accept",
            "content-type",
            "x-muse-human-review",
            "range",
            "last-event-id",
            "cache-control",
        }
    ):
        handler._send(403, {"error": "preflight request not allowed"})
        return
    handler.send_response(204)
    handler.send_header("Access-Control-Allow-Origin", origin)
    handler.send_header("Access-Control-Allow-Methods", "GET, POST")
    handler.send_header(
        "Access-Control-Allow-Headers",
        "Authorization, Accept, Content-Type, X-Muse-Human-Review, Range, Last-Event-ID, Cache-Control",
    )
    handler.send_header("Access-Control-Max-Age", "300")
    handler.send_header("Vary", "Origin")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", "0")
    handler.end_headers()


def dispatch_domain_prefix_post(
    handler: Any,
    parsed: Any,
    *,
    read_bounded_json_bytes_fn: Any,
    max_genesis_api_body_bytes: int,
    handle_genesis_dashboard_fn: Any,
    genesis_state_dir: Path,
    genesis_control_state: Any,
    workspace_root: Path,
    control_context: Any,
) -> bool:
    """Dispatch /api/v1/{genesis,omega,money-center,commander,control}/* POST routes."""
    if parsed.path.startswith("/api/v1/genesis/"):
        raw = read_bounded_json_bytes_fn(handler, max_genesis_api_body_bytes)
        if raw is None:
            return True
        g_status, g_body = handle_genesis_dashboard_fn(
            "POST", parsed.path, raw, genesis_state_dir, control_state=genesis_control_state,
        )
        handler._send(g_status, g_body)
        return True
    if parsed.path.startswith("/api/v1/omega/"):
        # P1/C10: every OMEGA_POST_ROUTES entry (10/10) is individually AST-audited by L4.12 (confirmation / HUMAN_APPROVAL_REQUIRED / submit_and_wait / STATELESS_ALLOWED).
        from muse.omega_api import handle_omega, max_body_bytes
        raw = read_bounded_json_bytes_fn(handler, max_body_bytes(parsed.path))
        if raw is None:
            return True
        omega_status, omega_body = handle_omega("POST", parsed.path, parsed.query, raw, workspace_root)
        handler._send(omega_status, omega_body)
        return True
    if parsed.path.startswith("/api/v1/money-center/"):
        # CP024: Money Center POST routes execute strictly via commander_routes.submit_and_wait (route.money_center_action)
        from muse.money_center_api import MAX_BODY as mc_max_body, handle_money_center
        raw = read_bounded_json_bytes_fn(handler, mc_max_body)
        if raw is None:
            return True
        mc_status, mc_body = handle_money_center("POST", parsed.path, parsed.query, raw, workspace_root)
        handler._send(mc_status, mc_body)
        return True
    if parsed.path == "/api/v1/immortal/mentor/ask_stream":
        from muse.commander_gate import check_global_gate
        gate = check_global_gate(workspace_root)
        if not gate.get("allowed", True):
            handler._send(409, {"ok": False, "error": "commander_gate_closed", "gate": gate})
            return True
        import json as _json
        from muse.immortal_api import MAX_BODY as imm_max_body
        from muse.immortal_mentor import stream_mentor_guidance
        from muse.immortal_store import ImmortalStore

        raw = read_bounded_json_bytes_fn(handler, imm_max_body)
        if raw is None:
            return True
        try:
            body = _json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(body, dict):
                raise ValueError("JSON body must be an object")
        except Exception as exc:
            handler._send(400, {"ok": False, "error": f"invalid JSON: {exc}"})
            return True
        handler.send_response(200)
        handler.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Connection", "close")
        handler.end_headers()
        try:
            with ImmortalStore(workspace_root) as store:
                base_url = body.get("local_llm_base_url")
                if not (base_url is not None and str(base_url).strip()):
                    base_url = body.get("mentor_base_url")
                model_name = str(body.get("local_llm_model") or body.get("mentor_model") or "")
                for ev in stream_mentor_guidance(
                    store,
                    str(body.get("profile_id") or ""),
                    question=str(body.get("question") or ""),
                    use_local_llm=bool(body.get("use_local_llm", True)),
                    local_llm_base_url=base_url,
                    local_llm_model=model_name,
                    mentor_persona=str(body.get("mentor_persona") or "").strip() or None,
                ):
                    line = (_json.dumps(ev, ensure_ascii=False) + "\n").encode("utf-8")
                    handler.wfile.write(line)
                    handler.wfile.flush()
        except Exception as exc:
            err_line = (_json.dumps({"type": "error", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False) + "\n").encode("utf-8")
            try:
                handler.wfile.write(err_line)
                handler.wfile.flush()
            except OSError:
                pass
        return True
    if parsed.path.startswith("/api/v1/immortal/"):
        # Muse Immortal M0-B/M1 POST routes execute strictly via commander_routes.submit_and_wait (route.immortal_action)
        from muse.immortal_api import MAX_BODY as imm_max_body, handle_immortal
        raw = read_bounded_json_bytes_fn(handler, imm_max_body)
        if raw is None:
            return True
        imm_status, imm_body = handle_immortal(
            "POST", parsed.path, parsed.query, raw, workspace_root, task_db=control_context.task_path
        )
        handler._send(imm_status, imm_body)
        return True
    if parsed.path.startswith("/api/v1/studio/workbench/"):
        # Phase 1: Creative Studio workbench POST routes execute strictly via commander_routes.submit_and_wait (route.creative_studio_action)
        from muse.creative_commander_bridge import (
            MAX_BODY as studio_bridge_max_body,
            handle_creative_workbench_bridge,
        )
        raw = read_bounded_json_bytes_fn(handler, studio_bridge_max_body)
        if raw is None:
            return True
        sb_status, sb_body = handle_creative_workbench_bridge("POST", parsed.path, parsed.query, raw, workspace_root)
        handler._send(sb_status, sb_body)
        return True
    if parsed.path.startswith("/api/v1/soul/"):
        # Phase 2–7: Soul, Serendipity Spark, Streaming Dialogue (SSE), Dream, Wan 2.1 Push & Evolution routes execute via commander_routes.submit_and_wait (route.soul_engine_action)
        from muse.soul_spark_engine import (
            MAX_BODY as soul_max_body,
            handle_soul_api,
        )
        raw = read_bounded_json_bytes_fn(handler, soul_max_body)
        if raw is None:
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/talk-stream":
            from muse.soul_evolution_studio import stream_soul_talk_sse
            stream_soul_talk_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/parliament-stream":
            from muse.soul_inner_parliament import stream_parliament_sse
            stream_parliament_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/symphony-stream":
            from muse.soul_autonomous_theater import stream_symphony_sse
            stream_symphony_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/72-swarm-stream":
            from muse.soul_72_transformations import stream_72_swarm_sse
            stream_72_swarm_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/72-chain-stream":
            from muse.soul_72_transformations import stream_72_chain_sse
            stream_72_chain_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/72-grand-symphony-stream":
            from muse.soul_72_transformations import stream_nine_palace_symphony_sse
            stream_nine_palace_symphony_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/72-series-symphony-stream":
            from muse.soul_72_transformations import stream_series_nine_palace_sse
            stream_series_nine_palace_sse(handler, raw, workspace_root)
            return True
        if parsed.path.rstrip("/") == "/api/v1/soul/72-series-branch-stream":
            from muse.soul_72_phase28_studio import stream_series_branch_sse
            stream_series_branch_sse(handler, raw, workspace_root)
            return True
        soul_status, soul_body = handle_soul_api("POST", parsed.path, parsed.query, raw, workspace_root)
        handler._send(soul_status, soul_body)
        return True
    if parsed.path.startswith("/api/v1/commander/"):
        from muse.commander_api import MAX_BODY as commander_max_body, handle_commander
        raw = read_bounded_json_bytes_fn(handler, commander_max_body)
        if raw is None:
            return True
        commander_status, commander_body = handle_commander("POST", parsed.path, raw, workspace_root)
        handler._send(commander_status, commander_body)
        return True
    if parsed.path.startswith("/api/v1/control/"):
        # C7: every CONTROL_POST_ROUTES entry is individually audited by L4.12 (confirmation / waiting_approval / submit_and_wait).
        from muse.control_center_api import handle_control, max_body_bytes as control_max_body
        raw = read_bounded_json_bytes_fn(handler, control_max_body(parsed.path))
        if raw is None:
            return True
        control_status, control_body = handle_control("POST", parsed.path, parsed.query, raw, control_context)
        handler._send(control_status, control_body)
        return True
    if parsed.path.startswith("/api/v1/fascon/"):
        from muse.commander_gate import check_global_gate
        gate = check_global_gate(workspace_root)
        if not gate.get("allowed", True):
            handler._send(409, {"ok": False, "error": "commander_gate_closed", "gate": gate})
            return True
        from muse.fascon_api import MAX_FASCON_API_BODY_BYTES, handle_fascon_post
        raw = read_bounded_json_bytes_fn(handler, MAX_FASCON_API_BODY_BYTES)
        if raw is None:
            return True
        f_status, f_body = handle_fascon_post(parsed.path, raw)
        handler._send(f_status, f_body)
        return True
    return False
