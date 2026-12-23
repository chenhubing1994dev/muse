"""Muse Genesis Evolution X — Dashboard Evolution Control Center Service (Phase 4).

Read-only aggregation layer + human-gated control surface over existing Muse stores:
- TaskQueue, ImprovementStore, ReviewStore, EvolutionJournal
- ResearchKnowledgeStore, PhilosophyStore, DualTrackMemory (Agent Track ONLY)
- CapabilityRegistry, ResourcePolicy / probe_host_resources

Governance invariants:
- Never modifies PROTECTED_SURFACES.
- Never lets the evolution loop or any agent identity self-approve Tickets.
- Never exposes or mutates User Track memories; runs `contamination_audit()` on every snapshot.
- Separates mechanical rule checks from distinct-context independent reviews.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.capabilities import CapabilityRegistry
from muse.dual_track_memory import DualTrackMemory
from muse.evolution_journal import EvolutionJournal
from muse.improvement import ImprovementStore
from muse.philosophy import PhilosophyStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.genesis_advanced_capabilities import CapabilityDNARegistry
from muse.resource_governor import ResourcePolicy, probe_host_resources
from muse.review_gate import ReviewStore
from muse.task_queue import TaskQueue
from muse.error_journal import record_suppressed_error
from muse.turso_sql import connect_sql

HUMAN_ISSUER_PREFIXES = ("user:", "human:")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


@dataclass(frozen=True)
class GenesisDashboardPaths:
    """Explicit isolated SQLite/state paths for the Evolution Control Center."""

    state_dir: Path

    @property
    def tasks_db(self) -> Path:
        return self.state_dir / "tasks.sqlite3"

    @property
    def improvements_db(self) -> Path:
        return self.state_dir / "improvements.sqlite3"

    @property
    def reviews_db(self) -> Path:
        return self.state_dir / "reviews.sqlite3"

    @property
    def journal_db(self) -> Path:
        return self.state_dir / "evolution_journal.sqlite3"

    @property
    def research_db(self) -> Path:
        return self.state_dir / "research_knowledge.sqlite3"

    @property
    def philosophy_db(self) -> Path:
        return self.state_dir / "philosophy.sqlite3"

    @property
    def memory_db(self) -> Path:
        return self.state_dir / "dual_track_memory.sqlite3"

    @property
    def capabilities_db(self) -> Path:
        return self.state_dir / "capabilities.sqlite3"


@dataclass
class DashboardControlState:
    """Explicit operator control state (active / paused / stopped)."""

    paused: bool = False
    stopped: bool = False
    reason: str = ""

    def pause(self, reason: str = "") -> None:
        self.paused = True
        self.reason = reason

    def resume(self) -> None:
        self.paused = False
        self.stopped = False
        self.reason = ""

    def stop(self, reason: str = "") -> None:
        self.stopped = True
        self.paused = True
        self.reason = reason


class GenesisDashboardService:
    """Aggregates real Muse evolution backend state for the Dashboard Control Center."""

    def __init__(
        self,
        state_dir: str | Path,
        *,
        control_state: DashboardControlState | None = None,
        resource_policy: ResourcePolicy | None = None,
    ) -> None:
        self.paths = GenesisDashboardPaths(Path(state_dir).resolve())
        self.paths.state_dir.mkdir(parents=True, exist_ok=True)
        self.control_state = control_state or DashboardControlState()
        self.resource_policy = resource_policy or ResourcePolicy()

    # -- Control switch (human operator pause / resume / stop) ----------------

    def pause(self, *, actor: str, reason: str = "") -> dict[str, Any]:
        self._require_human_actor(actor, action="pause")
        self.control_state.pause(reason=reason or f"paused by {actor}")
        return self.control_snapshot()

    def resume(self, *, actor: str) -> dict[str, Any]:
        self._require_human_actor(actor, action="resume")
        self.control_state.resume()
        return self.control_snapshot()

    def stop(self, *, actor: str, reason: str = "") -> dict[str, Any]:
        self._require_human_actor(actor, action="stop")
        self.control_state.stop(reason=reason or f"stopped by {actor}")
        return self.control_snapshot()

    def control_snapshot(self) -> dict[str, Any]:
        return {
            "paused": bool(self.control_state.paused),
            "stopped": bool(self.control_state.stopped),
            "reason": str(self.control_state.reason),
            "status": (
                "stopped"
                if self.control_state.stopped
                else ("paused" if self.control_state.paused else "active")
            ),
            "checked_at": _utc_now(),
        }

    # -- Human-gated approval issuance (never callable by evolution loop) -----

    @staticmethod
    def _require_human_actor(actor: str, *, action: str) -> str:
        cleaned = str(actor or "").strip()
        if not cleaned.startswith(HUMAN_ISSUER_PREFIXES):
            raise PermissionError(
                f"Dashboard control action {action!r} requires a human identity "
                f"(user:/human:), got {actor!r}"
            )
        return cleaned

    def issue_human_approval(
        self,
        *,
        task_id: str,
        issuer: str,
        confirmation: str,
        ttl_seconds: int = 300,
    ) -> dict[str, Any]:
        """Issue a signed TaskQueue approval credential on behalf of an explicit human."""
        human_issuer = self._require_human_actor(issuer, action="issue_human_approval")
        if confirmation != "APPROVE":
            raise PermissionError("explicit confirmation='APPROVE' is required")
        with TaskQueue(self.paths.tasks_db) as queue:
            token = queue.issue_approval_credential(
                task_id,
                issuer=human_issuer,
                source="genesis_dashboard",
                confirmation="APPROVE",
                ttl_seconds=ttl_seconds,
            )
        return {
            "task_id": task_id,
            "issuer": human_issuer,
            "source": "genesis_dashboard",
            "credential_issued": True,
            "approval_token": token,
            "issued_at": _utc_now(),
        }

    # -- Read-only aggregations across existing Muse stores -------------------

    def _read_tasks(self) -> list[dict[str, Any]]:
        if not self.paths.tasks_db.is_file():
            return []
        with TaskQueue(self.paths.tasks_db) as queue:
            raw_tasks = queue.list_tasks(limit=200)
            tasks: list[dict[str, Any]] = []
            for row in raw_tasks:
                tasks.append({
                    "task_id": row.get("task_id") or row.get("id"),
                    "kind": row.get("kind"),
                    "title": row.get("title"),
                    "status": row.get("status"),
                    "priority": row.get("priority"),
                    "payload": row.get("payload") if isinstance(row.get("payload"), dict) else {},
                    "result": row.get("result"),
                    "error": row.get("error"),
                    "created_at": row.get("created_at"),
                    "updated_at": row.get("updated_at"),
                })
            return tasks

    def _read_improvements(self) -> dict[str, list[dict[str, Any]]]:
        if not self.paths.improvements_db.is_file():
            return {"signals": [], "proposals": []}
        with ImprovementStore(self.paths.improvements_db) as store:
            proposals = store.list_proposals()
            signals = [
                p for p in proposals
                if isinstance(p.get("metadata"), dict) and p["metadata"].get("signal_id")
            ]
            return {"signals": signals, "proposals": proposals}

    def _read_reviews(self) -> list[dict[str, Any]]:
        if not self.paths.reviews_db.is_file():
            return []
        with ReviewStore(self.paths.reviews_db) as store:
            rows = store.connection.execute(
                "SELECT * FROM reviews ORDER BY created_at DESC"
            ).fetchall()
            reviews: list[dict[str, Any]] = []
            for row in rows:
                findings = _safe_json_loads(row["findings_json"], [])
                distinct_identity = row["builder_id"] != row["reviewer_id"]
                is_mechanical = str(row["reviewer_id"]).startswith("mechanical:")
                reviews.append({
                    "review_id": row["review_id"],
                    "artifact_id": row["artifact_id"],
                    "builder_id": row["builder_id"],
                    "reviewer_id": row["reviewer_id"],
                    "approved": bool(row["approved"]),
                    "distinct_identity": distinct_identity,
                    "review_kind": "mechanical_rule_check" if is_mechanical else "independent_review",
                    "sufficient_for_promotion": (not is_mechanical) and distinct_identity and bool(row["approved"]),
                    "findings": findings,
                    "summary": row["summary"],
                    "created_at": row["created_at"],
                })
            return reviews

    def _read_journal(self) -> list[dict[str, Any]]:
        if not self.paths.journal_db.is_file():
            return []
        conn = connect_sql(self.paths.journal_db, timeout=5, wal=True)
        conn.row_factory = sqlite3.Row
        try:
            tables = {
                r["name"]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            if "transactions" not in tables:
                return []
            rows = conn.execute("SELECT * FROM transactions ORDER BY rowid DESC LIMIT 100").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _read_research_graph(self) -> dict[str, Any]:
        if not self.paths.research_db.is_file():
            return {"nodes": [], "edges": [], "failure_lessons": []}
        with ResearchKnowledgeStore(self.paths.research_db) as store:
            nodes = store.list_nodes(limit=200)
            edges = store.list_edges(limit=200) if hasattr(store, "list_edges") else []
            failure_lessons = [
                n for n in nodes
                if str(n.get("node_type", "")).lower() == "failure"
                or str(n.get("status", "")).lower() in {"rejected", "refuted", "failed"}
                or "failure" in str(n.get("title", "")).lower()
                or str((n.get("metadata") or {}).get("outcome", "")).lower() == "failed"
            ]
            return {
                "nodes": nodes,
                "edges": edges,
                "failure_lessons": failure_lessons,
            }

    def _read_philosophy(self) -> dict[str, Any]:
        if not self.paths.philosophy_db.is_file():
            return {"experience_count": 0, "principle_count": 0, "principles": []}
        with PhilosophyStore(self.paths.philosophy_db) as store:
            summary = store.summary()
            return summary if isinstance(summary, dict) else {"summary": summary}

    def _read_agent_memory_status(self) -> dict[str, Any]:
        if not self.paths.memory_db.is_file():
            return {
                "agent_memory_count": 0,
                "user_track_exposed": False,
                "contamination_clean": True,
            }
        with DualTrackMemory(self.paths.memory_db) as dtm:
            agent_memories = dtm.store.list_memories(track="agent")
            audit = dtm.contamination_audit()
            return {
                "agent_memory_count": len(agent_memories),
                "user_track_exposed": False,
                "contamination_clean": bool(audit.get("clean", False)),
                "contamination_findings": int(audit.get("contaminated_count", 0)),
            }

    def _read_capabilities(self) -> list[dict[str, Any]]:
        if not self.paths.capabilities_db.is_file():
            return []
        with CapabilityRegistry(self.paths.capabilities_db) as reg:
            return reg.list_all()

    # -- Public Dashboard Control Center Snapshot -----------------------------


    def _read_capability_dna(self) -> list[dict[str, Any]]:
        db = self.paths.capabilities_db
        if not db.is_file():
            return []
        try:
            return CapabilityDNARegistry(db).list_dna()
        except Exception as exc:
            record_suppressed_error("genesis_dashboard_service._read_capability_dna", exc)
            return []

    def _read_dna_dependency_audit(self) -> dict[str, Any]:
        db = self.paths.capabilities_db
        if not db.is_file():
            return {
                "status": "unavailable",
                "ok": True,
                "dna_count": 0,
                "issue_count": 0,
                "missing_dependencies": [],
                "disabled_dependencies": [],
                "cycles": [],
                "expired_evidence": [],
            }
        try:
            audit = CapabilityDNARegistry(db).audit_dependency_graph()
            issue_count = (
                len(audit.get("missing_dependencies", []))
                + len(audit.get("disabled_dependencies", []))
                + len(audit.get("cycles", []))
                + len(audit.get("expired_evidence", []))
            )
            return {
                "status": "ok" if audit.get("ok") else "issues_found",
                "issue_count": issue_count,
                **audit,
            }
        except Exception as exc:
            return {
                "status": "unavailable",
                "ok": False,
                "error": type(exc).__name__,
                "dna_count": 0,
                "issue_count": 0,
                "missing_dependencies": [],
                "disabled_dependencies": [],
                "cycles": [],
                "expired_evidence": [],
            }

    @staticmethod
    def _summarize_evolution_lab(research_nodes: list[dict[str, Any]]) -> dict[str, Any]:
        """Summarize real EvolutionLab comparison records stored in research_knowledge."""
        experiment_records: list[dict[str, Any]] = []
        grouped: dict[str, dict[str, Any]] = {}
        for node in research_nodes:
            meta = node.get("metadata") if isinstance(node.get("metadata"), dict) else {}
            if str(meta.get("epistemic_label", "")) != "experiment_result":
                continue
            exp_name = str(meta.get("experiment_name") or node.get("title") or "unknown_experiment")
            variant_id = str(meta.get("variant_id") or "")
            verdict_raw = str(meta.get("verdict") or "").upper()
            verdict = verdict_raw if verdict_raw in {"PASS", "FAIL", "INCONCLUSIVE"} else "UNKNOWN"
            record = {
                "experiment_name": exp_name,
                "variant_id": variant_id,
                "verdict": verdict,
                "outcome": str(meta.get("outcome") or ""),
                "winner": meta.get("winner"),
                "passed_correctness": bool(meta.get("passed_correctness", False)),
                "median_ms": meta.get("median_ms"),
                "p95_ms": meta.get("p95_ms"),
                "stdev_ms": meta.get("stdev_ms"),
                "samples_count": meta.get("samples_count"),
                "updated_at": node.get("updated_at") or node.get("created_at"),
            }
            experiment_records.append(record)
            entry = grouped.setdefault(
                exp_name,
                {
                    "experiment_name": exp_name,
                    "verdict": verdict,
                    "winner": record["winner"],
                    "variant_count": 0,
                    "variants": [],
                    "updated_at": record["updated_at"],
                },
            )
            entry["variant_count"] += 1
            entry["variants"].append({
                "variant_id": variant_id,
                "passed_correctness": record["passed_correctness"],
                "median_ms": record["median_ms"],
                "p95_ms": record["p95_ms"],
                "stdev_ms": record["stdev_ms"],
                "samples_count": record["samples_count"],
                "outcome": record["outcome"],
            })
            if entry["verdict"] == "UNKNOWN" and verdict != "UNKNOWN":
                entry["verdict"] = verdict
            if entry["winner"] is None and record["winner"] is not None:
                entry["winner"] = record["winner"]

        verdict_counts = {"PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0, "UNKNOWN": 0}
        for exp in grouped.values():
            verdict_counts[exp["verdict"]] = verdict_counts.get(exp["verdict"], 0) + 1

        experiments = list(grouped.values())[:20]
        return {
            "status": "active" if experiments else "no_experiments_yet",
            "experiment_count": len(grouped),
            "variant_record_count": len(experiment_records),
            "verdict_counts": verdict_counts,
            "experiments": experiments,
        }

    def build_control_center_snapshot(self) -> dict[str, Any]:
        """Build the complete Phase 4 Evolution Control Center payload from real stores."""
        tasks = self._read_tasks()
        improvements = self._read_improvements()
        reviews = self._read_reviews()
        journal_txs = self._read_journal()
        research = self._read_research_graph()
        philosophy = self._read_philosophy()
        agent_memory = self._read_agent_memory_status()
        capabilities = self._read_capabilities()
        capability_dna = self._read_capability_dna()
        dna_dependency_audit = self._read_dna_dependency_audit()
        evolution_lab = self._summarize_evolution_lab(research["nodes"])
        meta_architect_cache_ready = (self.paths.state_dir / "meta_architect_cache.json").is_file()

        host = probe_host_resources()
        resource_decision = self.resource_policy.decide(host)
        host_dict = asdict(host)

        by_status: dict[str, list[dict[str, Any]]] = {}
        for t in tasks:
            by_status.setdefault(t["status"], []).append(t)

        waiting_approval = by_status.get("waiting_approval", [])
        approval_items = [
            {
                "task_id": t["task_id"],
                "title": t["title"],
                "kind": t["kind"],
                "priority": t["priority"],
                "diff_sha256": (t["payload"] or {}).get("diff_sha256"),
                "candidate_fingerprint": (t["payload"] or {}).get("candidate_fingerprint"),
                "score": (t["payload"] or {}).get("score"),
                "human_approval_required": True,
                "self_approval_blocked": True,
                "created_at": t["created_at"],
            }
            for t in waiting_approval
        ]

        rollbacks = [
            tx for tx in journal_txs
            if str(tx.get("status", "")).lower() in {"rolled_back", "failed", "aborted", "in_progress"}
        ]
        failed_tasks = by_status.get("failed", [])

        return {
            "generated_at": _utc_now(),
            "control": self.control_snapshot(),
            "overview": {
                "signal_count": len(improvements["signals"]),
                "proposal_count": len(improvements["proposals"]),
                "task_count": len(tasks),
                "pending_approval_count": len(waiting_approval),
                "review_count": len(reviews),
                "journal_tx_count": len(journal_txs),
                "rollback_or_failure_count": len(rollbacks) + len(failed_tasks),
                "capability_count": len(capabilities),
                "dna_count": len(capability_dna),
                "dna_dependency_ok": bool(dna_dependency_audit.get("ok", False)),
                "dna_dependency_issue_count": int(dna_dependency_audit.get("issue_count", 0)),
                "evolution_lab_experiment_count": int(evolution_lab["experiment_count"]),
                "research_node_count": len(research["nodes"]),
                "agent_memory_clean": agent_memory["contamination_clean"],
            },
            "rnd_queue": {
                "counts": {k: len(v) for k, v in by_status.items()},
                "tasks": tasks,
            },
            "approval_center": {
                "pending_count": len(approval_items),
                "self_approval_allowed": False,
                "items": approval_items,
            },
            "independent_review_center": {
                "total": len(reviews),
                "independent_count": sum(1 for r in reviews if r["review_kind"] == "independent_review"),
                "mechanical_count": sum(1 for r in reviews if r["review_kind"] == "mechanical_rule_check"),
                "reviews": reviews,
            },
            "failure_and_rollback_center": {
                "failed_tasks": failed_tasks,
                "journal_rollbacks": rollbacks,
                "failure_lessons": research["failure_lessons"],
            },
            "capability_health_radar": {
                "capabilities": capabilities,
                "capability_dna": capability_dna,
                "dna_dependency_audit": dna_dependency_audit,
                "meta_architect_cache_ready": meta_architect_cache_ready,
                "missing_capabilities": [c for c in capabilities if c.get("status") != "ready"],
                "host_resources": {
                    **host_dict,
                    "pressure": resource_decision.status,
                    "recommended_workers": resource_decision.recommended_workers,
                },
            },
            "evolution_lab_center": evolution_lab,
            "research_and_experience_graph": {
                "research_nodes": research["nodes"],
                "research_edges": research["edges"],
                "philosophy": philosophy,
                "agent_memory": agent_memory,
            },
        }


MAX_GENESIS_API_BODY_BYTES = 16 * 1024


def handle_genesis_dashboard(
    method: str,
    path: str,
    raw_body: bytes,
    state_dir: str | Path,
    *,
    control_state: DashboardControlState | None = None,
) -> tuple[int, dict[str, Any]]:
    """Bounded HTTP route dispatcher for `/api/v1/genesis/*` mounted in `status_api`."""
    svc = GenesisDashboardService(state_dir, control_state=control_state)
    verb = method.upper()

    if verb == "GET" and path == "/api/v1/genesis/control-center":
        return 200, {"api_version": 1, **svc.build_control_center_snapshot()}

    if verb == "POST" and path in {"/api/v1/genesis/control", "/api/v1/genesis/approve"}:
        if len(raw_body) > MAX_GENESIS_API_BODY_BYTES:
            return 413, {"error": "request body too large"}
        try:
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return 400, {"error": "invalid JSON body"}
        if not isinstance(body, dict):
            return 400, {"error": "JSON object required"}

        if path == "/api/v1/genesis/control":
            action = str(body.get("action") or "").strip().lower()
            actor = str(body.get("actor") or "").strip()
            reason = str(body.get("reason") or "").strip()
            try:
                if action == "pause":
                    return 200, {"api_version": 1, "control": svc.pause(actor=actor, reason=reason)}
                if action == "resume":
                    return 200, {"api_version": 1, "control": svc.resume(actor=actor)}
                if action == "stop":
                    return 200, {"api_version": 1, "control": svc.stop(actor=actor, reason=reason)}
                return 400, {"error": "unsupported control action (use pause, resume, or stop)"}
            except PermissionError as exc:
                return 403, {"error": str(exc)}

        if path == "/api/v1/genesis/approve":
            task_id = str(body.get("task_id") or "").strip()
            issuer = str(body.get("issuer") or "").strip()
            confirmation = str(body.get("confirmation") or "")
            ttl = body.get("ttl_seconds", 300)
            if not task_id:
                return 400, {"error": "task_id is required"}
            try:
                ttl_int = max(30, min(int(ttl), 900))
                res = svc.issue_human_approval(
                    task_id=task_id,
                    issuer=issuer,
                    confirmation=confirmation,
                    ttl_seconds=ttl_int,
                )
                return 200, {"api_version": 1, **res}
            except PermissionError as exc:
                return 403, {"error": str(exc)}
            except (KeyError, ValueError) as exc:
                return 409, {"error": str(exc)}

    return 404, {"error": "genesis control center route not found"}
