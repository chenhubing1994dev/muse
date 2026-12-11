"""Data-path resolution and CLI entrypoint for Muse HTTPS web portal."""
from __future__ import annotations

import argparse
import json
import os
import threading
from pathlib import Path


def resolve_portal_data_paths(
    task_db: str | Path,
    *,
    agent_db: str | Path | None = None,
    improvement_db: str | Path | None = None,
    knowledge_db: str | Path | None = None,
    report_dir: str | Path | None = None,
    products_dir: str | Path | None = None,
    gpu_resource_db: str | Path | None = None,
    memory_db: str | Path | None = None,
    plugin_db: str | Path | None = None,
) -> dict[str, Path | None]:
    """Resolve optional stores from the real Muse data layout without creating empty stores."""
    task_path = Path(task_db).resolve()
    if not task_path.is_file():
        raise ValueError("task-db must point to an existing Muse TaskQueue database")
    if task_path.parent.name == "tasks" and task_path.parent.parent.name == "data":
        workspace_root = task_path.parent.parent.parent
    elif task_path.parent.name == "tasks":
        workspace_root = task_path.parent.parent
    else:
        workspace_root = task_path.parent

    data_root = workspace_root / "data"
    products_candidate = Path(products_dir).resolve() if products_dir is not None else data_root / "products"
    if products_candidate.is_dir() and products_candidate.parent.name == "data":
        workspace_root = products_candidate.parent.parent
        data_root = workspace_root / "data"

    def existing_file(value: str | Path | None, default: Path) -> Path | None:
        candidate = Path(value).resolve() if value is not None else default.resolve()
        return candidate if candidate.is_file() else None

    def existing_dir(value: str | Path | None, default: Path) -> Path | None:
        candidate = Path(value).resolve() if value is not None else default.resolve()
        return candidate if candidate.is_dir() else None

    return {
        "workspace_root": workspace_root.resolve(),
        "agent_db": existing_file(agent_db, data_root / "agents" / "muse.sqlite3"),
        "improvement_db": existing_file(improvement_db, data_root / "improvements" / "muse.sqlite3"),
        "knowledge_db": existing_file(knowledge_db, data_root / "research" / "knowledge.sqlite3"),
        "report_dir": existing_dir(report_dir, data_root / "research" / "reports"),
        "products_dir": existing_dir(products_dir, data_root / "products"),
        "gpu_resource_db": existing_file(gpu_resource_db, data_root / "gpu-resources.sqlite3"),
        "memory_db": (Path(memory_db).resolve() if memory_db is not None
                      else (data_root / "memory" / "muse.sqlite3").resolve()),
        "plugin_db": (Path(plugin_db).resolve() if plugin_db is not None
                      else (data_root / "plugins" / "registry.sqlite3").resolve()),
    }


def run_web_portal_cli(argv: list[str] | None = None) -> int:
    from muse.web_portal import (
        PortalError,
        WebPortalServer,
        create_status_server,
        parse_trusted_proxy_cidrs,
        validate_public_origin,
    )

    parser = argparse.ArgumentParser(description="Start Muse HTTPS portal with cross-device inspiration workflows and Commander-governed plugins")
    parser.add_argument("--task-db", required=True)
    parser.add_argument("--progress-db", required=True)
    parser.add_argument("--capability-db", required=True)
    parser.add_argument("--agent-db")
    parser.add_argument("--improvement-db")
    parser.add_argument("--knowledge-db")
    parser.add_argument("--report-dir")
    parser.add_argument("--products-dir")
    parser.add_argument("--gpu-resource-db")
    parser.add_argument("--memory-db")
    parser.add_argument("--plugin-db")
    parser.add_argument("--session-db", required=True)
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--origin", required=True, help="Exact public HTTPS origin, e.g. https://muse.example.com")
    parser.add_argument("--trusted-proxy-cidr", action="append", default=[], help="Optional trusted proxy peer network; only one X-Forwarded-For IP is used for login rate limiting")
    parser.add_argument("--static-dir", default="web-portal")
    parser.add_argument("--bind", default="127.0.0.1", help="Defaults to loopback; public binding must be explicit")
    parser.add_argument("--port", type=int, default=8443)
    args = parser.parse_args(argv)
    password = os.environ.get("MUSE_WEB_PASSWORD", "")
    try:
        password_bytes = password.encode("utf-8")
    except UnicodeEncodeError:
        parser.error("set MUSE_WEB_PASSWORD to a secret containing 32-1024 valid UTF-8 bytes")
    if not 32 <= len(password_bytes) <= 1024:
        parser.error("set MUSE_WEB_PASSWORD to a secret containing 32-1024 UTF-8 bytes")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        parse_trusted_proxy_cidrs(args.trusted_proxy_cidr)
    except PortalError as exc:
        parser.error(str(exc))
    try:
        data_paths = resolve_portal_data_paths(
            args.task_db, agent_db=args.agent_db, improvement_db=args.improvement_db,
            knowledge_db=args.knowledge_db, report_dir=args.report_dir, products_dir=args.products_dir,
            gpu_resource_db=args.gpu_resource_db, memory_db=args.memory_db, plugin_db=args.plugin_db,
        )
    except ValueError as exc:
        parser.error(str(exc))
    plugin_db = data_paths["plugin_db"]
    assert isinstance(plugin_db, Path)
    upstream, token = create_status_server(
        task_db=args.task_db, progress_db=args.progress_db, capability_db=args.capability_db,
        agent_db=data_paths["agent_db"], improvement_db=data_paths["improvement_db"], port=0,
        knowledge_db=data_paths["knowledge_db"], report_dir=data_paths["report_dir"],
        products_dir=data_paths["products_dir"], gpu_resource_db=data_paths["gpu_resource_db"],
        memory_db=data_paths["memory_db"], plugin_db=plugin_db,
    )
    upstream_thread = threading.Thread(target=upstream.serve_forever, name="muse-web-upstream", daemon=True)
    upstream_thread.start()
    try:
        server = WebPortalServer(
            (args.bind, args.port), public_origin=args.origin, certfile=args.cert, keyfile=args.key,
            session_db=args.session_db, password=password,
            upstream_url=f"http://127.0.0.1:{upstream.server_address[1]}", upstream_token=token,
            plugin_db=plugin_db, task_db=args.task_db, capability_db=args.capability_db,
            static_dir=args.static_dir,
            trusted_proxy_cidrs=tuple(args.trusted_proxy_cidr),
        )
    except (OSError, PortalError) as exc:
        upstream.shutdown()
        upstream.server_close()
        parser.error(str(exc))
    print(json.dumps({
        "service": "muse-web-portal", "origin": validate_public_origin(args.origin),
        "configured_public_url": validate_public_origin(args.origin),
        "trusted_proxy_cidrs": args.trusted_proxy_cidr,
        "address": args.bind, "port": args.port, "tls": "1.2-1.3",
        "browser_api": "authenticated-read+inspiration-capture/evolution+plugin-manifest-discovery+commander-approval-submit",
        "browser_plugin_approval_exposed": False,
        "desktop_bearer_exposed": False,
        "commander_execution_exposed": False,
    }, separators=(",", ":")))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.close_portal()
        upstream.shutdown()
        upstream.server_close()
    return 0
