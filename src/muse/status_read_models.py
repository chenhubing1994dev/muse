"""Pure read-model and HTTP byte-range helpers extracted from status_api."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any

from muse.research_knowledge import ResearchKnowledgeStore


def build_inspirations(knowledge_db: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with ResearchKnowledgeStore(knowledge_db) as store:
        nodes = store.list_nodes(node_type="claim", limit=500)
    rows = [node for node in nodes if node.get("metadata", {}).get("origin") == "creator_inspiration_inbox"]
    results = []
    for node in rows[:limit]:
        meta = node.get("metadata") if isinstance(node.get("metadata"), dict) else {}
        results.append({
            "id": node["id"], "title": node["title"], "content": node["summary"],
            "created_at": node["created_at"], "updated_at": node["updated_at"],
            "status": meta.get("review_state", "not_researched"),
            "allow_external_research": meta.get("allow_external_research") is True,
            "tags": list(meta.get("tags", [])),
            "research_domains": list(meta.get("research_domains", [])),
            "source": meta.get("source_kind", "muse_local_dashboard"),
            "evolution_stage": str(meta.get("evolution_stage") or "not_evolved"),
            "blueprint_path": str(meta.get("blueprint_path") or ""),
            "research_report_path": str(meta.get("research_report_path") or ""),
            "improvement_proposal_ids": list(meta.get("improvement_proposal_ids") or [])[:12],
        })
    return results


def build_artifacts(report_dir: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = Path(report_dir).resolve()
    if not root.is_dir():
        return []
    rows = []
    for path in root.iterdir():
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".md":
            continue
        resolved = path.resolve()
        if resolved.parent != root:
            continue
        stat = resolved.stat()
        rows.append({
            "id": resolved.name, "name": resolved.name, "kind": "research_report",
            "size_bytes": stat.st_size, "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            "download_path": "/api/v1/artifacts/" + resolved.name,
        })
    return sorted(rows, key=lambda item: item["modified_at"], reverse=True)[:limit]

def parse_byte_range(header: str | None, size: int) -> tuple[int, int] | str | None:
    """Parse a single ``bytes=`` range (RFC 9110 §14).

    Returns ``(start, end)`` inclusive, ``"unsatisfiable"`` for a syntactically valid range that cannot
    be served (→ 416), or ``None`` when the header is absent or not a single byte range (→ full 200).
    """
    if not header or not isinstance(size, int) or size < 0:
        return None
    match = re.fullmatch(r"\s*bytes\s*=\s*([0-9]{0,19})\s*-\s*([0-9]{0,19})\s*", header)
    if not match or (match.group(1) == "" and match.group(2) == ""):
        return None
    first, last = match.group(1), match.group(2)
    if first == "":
        suffix = int(last)
        if suffix == 0 or size == 0:
            return "unsatisfiable"
        return max(0, size - suffix), size - 1
    start = int(first)
    end = int(last) if last != "" else size - 1
    if start >= size or (last != "" and end < start):
        return "unsatisfiable"
    return start, min(end, size - 1)


def build_gpu_resource_status(database: str | Path) -> dict[str, Any]:
    """Return a redacted GPU lease/supervisor snapshot for the local dashboard."""
    try:
        from muse.gpu_resources import GpuResourceCoordinator
        return GpuResourceCoordinator(database).status_snapshot()
    except Exception:
        return {
            "status": "unknown", "lease": None,
            "model_supervisor": {
                "status": "unknown", "action": "state_unavailable",
                "heartbeat_age_seconds": None, "restore_pending": False,
                "managed_child": False,
            },
            "comfyui_memory_release": {"status": "not_observed", "updated_age_seconds": None},
            "policy": "exclusive_gpu_lease; unknown_vram_is_not_guessed; external_processes_are_never_stopped",
        }
