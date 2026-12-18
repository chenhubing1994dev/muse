"""SSE streaming helpers extracted from ``muse.soul_72_transformations``."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from muse.error_journal import record_suppressed_error


def _core() -> Any:
    from muse import soul_72_transformations

    return soul_72_transformations


def iter_72_swarm_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Stream 4-Agent Creative Swarm + 72-Transformation execution via MuseCommander."""
    ws = Path(workspace_root).resolve()
    from muse.soul_spark_engine import handle_soul_api

    yield (
        "meta",
        {
            "topic": str(payload.get("topic") or "").strip() or "本地 12GB 显存驱动拥有七十二变神通的东方赛博电影工坊",
            "skill_codes": payload.get("skill_codes") or ["T01", "T22", "T31"],
            "roles": list(_core().SWARM_ROLES),
        },
    )
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/72-swarm", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "72-swarm failed"})
        return

    res = body.get("result") or {}
    swarm = res.get("swarm") or {}
    for ag in swarm.get("agents") or []:
        yield ("agent", {"agent": ag})
    if swarm.get("audio"):
        yield ("soundtrack", {"swarm_id": swarm.get("swarm_id"), "wav_rel_path": swarm.get("wav_rel_path"), "audio": swarm.get("audio")})
    yield (
        "done",
        {
            "ok": True,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
            "swarm": swarm,
        },
    )


def stream_72_swarm_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a true Server-Sent Events (`text/event-stream`) 72-Transformation Swarm Director stream."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for ev_name, data in iter_72_swarm_stream_events(workspace_root, payload):
        frame = f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_72_transformations.stream_72_swarm_sse.write", exc)
            break
        if ev_name == "agent":
            time.sleep(0.08)


def iter_72_chain_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Stream multi-step 72-Transformation Skill Chain planning & Commander-authorized execution."""
    ws = Path(workspace_root).resolve()
    from muse.soul_spark_engine import handle_soul_api

    raw_codes = payload.get("codes")
    codes_list = [str(c) for c in raw_codes] if isinstance(raw_codes, list) else None
    plan = _core().plan_skill_chain(
        ws,
        goal=str(payload.get("goal") or ""),
        preset=str(payload.get("preset") or ""),
        template_id=str(payload.get("template_id") or ""),
        codes=codes_list,
        max_steps=int(payload.get("max_steps") or 4),
    )
    yield ("plan", {"plan": plan})

    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/72-chain", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "72-chain failed"})
        return

    res = body.get("result") or {}
    chain = res.get("chain") or {}
    for step_receipt in chain.get("steps") or []:
        yield ("step", {"step": step_receipt})
    yield (
        "done",
        {
            "ok": True,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
            "chain": chain,
        },
    )


def stream_72_chain_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a Server-Sent Events (`text/event-stream`) 72-Skill Chain Orchestrator stream."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for ev_name, data in iter_72_chain_stream_events(workspace_root, payload):
        frame = f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_72_transformations.stream_72_chain_sse.write", exc)
            break
        if ev_name == "step":
            time.sleep(0.06)


def iter_nine_palace_symphony_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Stream 7-stage Nine-Palace Spirit Grand Symphony execution via MuseCommander."""
    ws = Path(workspace_root).resolve()
    from muse.soul_spark_engine import handle_soul_api

    yield (
        "meta",
        {
            "topic": str(payload.get("topic") or "").strip(),
            "total_stages": 7,
            "auto_render_film": bool(payload.get("auto_render_film", True)),
            "execute_live_wan21": bool(payload.get("execute_live_wan21", False)),
        },
    )
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/72-grand-symphony", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "72-grand-symphony failed"})
        return

    res = body.get("result") or {}
    sym = res.get("symphony") or {}
    for st in sym.get("stages") or []:
        yield ("stage", {"stage": st})
    yield (
        "done",
        {
            "ok": True,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
            "symphony": sym,
            "publish_pack": res.get("publish_pack"),
            "cultivation_realm": res.get("cultivation_realm"),
            "milestones": res.get("milestones"),
        },
    )


def stream_nine_palace_symphony_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a Server-Sent Events (`text/event-stream`) 7-stage Nine-Palace Grand Symphony stream."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for ev_name, data in iter_nine_palace_symphony_stream_events(workspace_root, payload):
        frame = f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_72_transformations.stream_nine_palace_symphony_sse.write", exc)
            break
        if ev_name == "stage":
            time.sleep(0.05)


def iter_series_nine_palace_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Stream Multi-Episode Nine-Palace Series Batch execution via MuseCommander (Phase 24)."""
    ws = Path(workspace_root).resolve()
    from muse.soul_spark_engine import handle_soul_api

    try:
        ep_req = max(2, min(6, int(payload.get("episodes") or 3)))
    except (TypeError, ValueError):
        ep_req = 3
    yield (
        "meta",
        {
            "series_title": str(payload.get("series_title") or payload.get("title") or "").strip(),
            "episodes": ep_req,
            "auto_render_film": bool(payload.get("auto_render_film", False)),
            "auto_package_zip": bool(payload.get("auto_package_zip", True)),
        },
    )
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/72-series-symphony", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "72-series-symphony failed"})
        return

    res = body.get("result") or {}
    batch = res.get("series_batch") or {}
    for ep_rec in batch.get("episodes") or []:
        yield ("episode", {"episode": ep_rec})
    yield (
        "done",
        {
            "ok": True,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
            "series_batch": batch,
            "release_zip": res.get("release_zip"),
            "cultivation_realm": res.get("cultivation_realm"),
            "milestones": res.get("milestones"),
        },
    )


def stream_series_nine_palace_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a Server-Sent Events (`text/event-stream`) Multi-Episode Nine-Palace Series Batch stream."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for ev_name, data in iter_series_nine_palace_stream_events(workspace_root, payload):
        frame = f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_72_transformations.stream_series_nine_palace_sse.write", exc)
            break
        if ev_name == "episode":
            time.sleep(0.05)
