"""Persistent registry of verified local tools and Muse capabilities."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from muse.turso_sql import connect_sql


STATUSES = frozenset({"ready", "missing", "unverified", "disabled", "needs_approval"})
LIFECYCLE_STAGES = ("discovered", "installed", "registered", "tested", "runnable", "production")
LIFECYCLE_STAGE_SET = frozenset(LIFECYCLE_STAGES)
RISK_LEVELS = frozenset({"low", "medium", "high", "critical"})
HEALTH_STATUSES = frozenset({"healthy", "degraded", "unavailable", "unknown"})


class CapabilityRegistry:
    """Store capability metadata; registration never launches an executable."""

    def __init__(self, database: str | Path) -> None:
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self._connection = connect_sql(self.database, timeout=10, wal=True)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS capabilities (
                capability_id TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                executable TEXT,
                capabilities_json TEXT NOT NULL,
                requirements_json TEXT NOT NULL,
                trust TEXT NOT NULL,
                license TEXT NOT NULL,
                status TEXT NOT NULL,
                version TEXT,
                metadata_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_capabilities_domain ON capabilities(domain, status)"
        )
        self._connection.commit()

    def __enter__(self) -> CapabilityRegistry:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._connection.close()

    def register(
        self, *, capability_id: str, domain: str, name: str, description: str,
        status: str = "unverified", executable: str | None = None,
        capabilities: Iterable[str] = (), requirements: Iterable[str] = (),
        trust: str = "unverified", license: str = "unknown", version: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        values = (capability_id, domain, name, description, trust, license)
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("capability_id, domain, name, description, trust and license must be non-empty text")
        if status not in STATUSES:
            raise ValueError(f"unsupported capability status: {status!r}")
        if executable is not None and (not isinstance(executable, str) or not executable.strip()):
            raise ValueError("executable must be non-empty text when provided")
        capability_list = sorted(set(capabilities))
        requirement_list = sorted(set(requirements))
        if any(not isinstance(item, str) or not item.strip() for item in capability_list + requirement_list):
            raise ValueError("capabilities and requirements must contain non-empty text")
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError("metadata must be a dictionary")
        updated_at = datetime.now(timezone.utc).isoformat()
        self._connection.execute(
            """INSERT INTO capabilities (
                capability_id, domain, name, description, executable, capabilities_json,
                requirements_json, trust, license, status, version, metadata_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(capability_id) DO UPDATE SET
                domain=excluded.domain, name=excluded.name, description=excluded.description,
                executable=excluded.executable, capabilities_json=excluded.capabilities_json,
                requirements_json=excluded.requirements_json, trust=excluded.trust,
                license=excluded.license, status=excluded.status, version=excluded.version,
                metadata_json=excluded.metadata_json, updated_at=excluded.updated_at""",
            (capability_id.strip(), domain.strip(), name.strip(), description.strip(), executable,
             json.dumps(capability_list), json.dumps(requirement_list), trust.strip(), license.strip(),
             status, version, json.dumps(metadata or {}, ensure_ascii=False), updated_at),
        )
        self._connection.commit()
        return self.get(capability_id)

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["capabilities"] = json.loads(item.pop("capabilities_json"))
        item["requirements"] = json.loads(item.pop("requirements_json"))
        item["metadata"] = json.loads(item.pop("metadata_json"))
        return item

    def get(self, capability_id: str) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT * FROM capabilities WHERE capability_id = ?", (capability_id,)
        ).fetchone()
        return self._decode(row)

    def find_by_capability(self, capability: str, *, status: str | None = None) -> list[dict[str, Any]]:
        if not isinstance(capability, str) or not capability.strip():
            raise ValueError("capability must be non-empty text")
        if status is not None and status not in STATUSES:
            raise ValueError(f"unsupported capability status: {status!r}")
        # Pre-filter in SQLite via instr() on JSON-encoded capability token (both UTF-8 & ASCII-escaped)
        # to avoid json.loads() on non-matching rows, then verify exact list membership in Python.
        needle_utf8 = json.dumps(capability, ensure_ascii=False)
        needle_ascii = json.dumps(capability, ensure_ascii=True)
        clauses: list[str] = []
        parameters: list[str] = []
        if status is not None:
            clauses.append("status = ?")
            parameters.append(status)
        if needle_utf8 == needle_ascii:
            clauses.append("instr(capabilities_json, ?) > 0")
            parameters.append(needle_utf8)
        else:
            clauses.append("(instr(capabilities_json, ?) > 0 OR instr(capabilities_json, ?) > 0)")
            parameters.extend([needle_utf8, needle_ascii])
        where = " WHERE " + " AND ".join(clauses)
        rows = self._connection.execute(
            "SELECT * FROM capabilities" + where + " ORDER BY domain, capability_id",
            parameters,
        ).fetchall()
        matched: list[dict[str, Any]] = []
        for row in rows:
            item = self._decode(row)
            if item is not None and capability in item["capabilities"]:
                matched.append(item)
        return matched

    def list_all(self, *, domain: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        if status is not None and status not in STATUSES:
            raise ValueError(f"unsupported capability status: {status!r}")
        clauses: list[str] = []
        parameters: list[str] = []
        if domain is not None:
            clauses.append("domain = ?")
            parameters.append(domain)
        if status is not None:
            clauses.append("status = ?")
            parameters.append(status)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._connection.execute(
            "SELECT * FROM capabilities" + where + " ORDER BY domain, capability_id", parameters
        ).fetchall()
        return [self._decode(row) for row in rows]

    def register_standard_capability(
        self,
        *,
        capability_id: str,
        domain: str,
        name: str,
        description: str,
        version: str = "1.0.0",
        input_schema: dict[str, Any] | None = None,
        output_schema: dict[str, Any] | None = None,
        execution_mode: str = "commander_handler",
        dependencies: Iterable[str] = (),
        permissions: Iterable[str] = (),
        risk_level: str = "low",
        resource_requirements: dict[str, Any] | None = None,
        timeout_seconds: int = 300,
        cancel_policy: str = "cooperative",
        artifact_types: Iterable[str] = (),
        acceptance_rules: Iterable[str] = (),
        lifecycle_stage: str = "registered",
        health_status: str = "unknown",
        capabilities: Iterable[str] = (),
        executable: str | None = None,
        trust: str = "muse_builtin",
        license: str = "Apache-2.0",
    ) -> dict[str, Any]:
        """Register a capability with full Muse Stage-2 contract metadata.

        Registration never implies runnable or production status unless verified.
        """
        if lifecycle_stage not in LIFECYCLE_STAGE_SET:
            raise ValueError(f"unsupported lifecycle_stage: {lifecycle_stage!r}")
        if risk_level not in RISK_LEVELS:
            raise ValueError(f"unsupported risk_level: {risk_level!r}")
        if health_status not in HEALTH_STATUSES:
            raise ValueError(f"unsupported health_status: {health_status!r}")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or timeout_seconds < 1:
            raise ValueError("timeout_seconds must be a positive integer")

        status = "ready" if lifecycle_stage in {"runnable", "production"} and health_status == "healthy" else (
            "missing" if health_status == "unavailable" else "unverified"
        )
        existing = self.get(capability_id)
        prev_meta = dict(existing["metadata"]) if existing and isinstance(existing.get("metadata"), dict) else {}
        contract = {
            "schema_version": 1,
            "input_schema": dict(input_schema or {}),
            "output_schema": dict(output_schema or {}),
            "execution_mode": execution_mode,
            "permissions": sorted(set(permissions)),
            "risk_level": risk_level,
            "resource_requirements": dict(resource_requirements or {"cpu": True, "gpu": False}),
            "timeout_seconds": timeout_seconds,
            "cancel_policy": cancel_policy,
            "artifact_types": sorted(set(artifact_types)),
            "acceptance_rules": list(acceptance_rules),
            "lifecycle_stage": lifecycle_stage,
            "health_status": health_status,
            "last_health_check_at": prev_meta.get("contract", {}).get("last_health_check_at"),
            "last_test_result": prev_meta.get("contract", {}).get("last_test_result"),
        }
        prev_meta["contract"] = contract
        return self.register(
            capability_id=capability_id,
            domain=domain,
            name=name,
            description=description,
            status=status,
            executable=executable,
            capabilities=capabilities or (capability_id,),
            requirements=dependencies,
            trust=trust,
            license=license,
            version=version,
            metadata=prev_meta,
        )

    def record_health_check(
        self,
        capability_id: str,
        *,
        health_status: str,
        detail: str,
        observed_stage: str | None = None,
    ) -> dict[str, Any]:
        """Persist a real health probe outcome for an existing capability."""
        if health_status not in HEALTH_STATUSES:
            raise ValueError(f"unsupported health_status: {health_status!r}")
        item = self.get(capability_id)
        if item is None:
            raise KeyError(f"unknown capability_id: {capability_id}")
        meta = dict(item.get("metadata") or {})
        contract = dict(meta.get("contract") or {})
        now = datetime.now(timezone.utc).isoformat()
        contract["health_status"] = health_status
        contract["health_detail"] = detail[:500]
        contract["last_health_check_at"] = now
        if observed_stage is not None:
            if observed_stage not in LIFECYCLE_STAGE_SET:
                raise ValueError(f"unsupported lifecycle_stage: {observed_stage!r}")
            contract["lifecycle_stage"] = observed_stage
        meta["contract"] = contract
        new_status = "ready" if health_status == "healthy" else ("missing" if health_status == "unavailable" else "unverified")
        return self.register(
            capability_id=item["capability_id"],
            domain=item["domain"],
            name=item["name"],
            description=item["description"],
            status=new_status,
            executable=item.get("executable"),
            capabilities=item["capabilities"],
            requirements=item["requirements"],
            trust=item["trust"],
            license=item["license"],
            version=item.get("version"),
            metadata=meta,
        )

    def record_test_result(
        self,
        capability_id: str,
        *,
        passed: bool,
        test_command: str,
        detail: str,
    ) -> dict[str, Any]:
        """Record verifiable test evidence; passing tests advance 'registered' to 'tested'."""
        item = self.get(capability_id)
        if item is None:
            raise KeyError(f"unknown capability_id: {capability_id}")
        meta = dict(item.get("metadata") or {})
        contract = dict(meta.get("contract") or {})
        now = datetime.now(timezone.utc).isoformat()
        contract["last_test_result"] = {
            "passed": bool(passed),
            "test_command": test_command[:300],
            "detail": detail[:500],
            "recorded_at": now,
        }
        current_stage = contract.get("lifecycle_stage", "registered")
        if passed and current_stage in {"discovered", "installed", "registered"}:
            contract["lifecycle_stage"] = "tested"
        meta["contract"] = contract
        return self.register(
            capability_id=item["capability_id"],
            domain=item["domain"],
            name=item["name"],
            description=item["description"],
            status=item["status"],
            executable=item.get("executable"),
            capabilities=item["capabilities"],
            requirements=item["requirements"],
            trust=item["trust"],
            license=item["license"],
            version=item.get("version"),
            metadata=meta,
        )

    def promote_lifecycle(self, capability_id: str, target_stage: str, *, reason: str) -> dict[str, Any]:
        """Promote a capability lifecycle stage with fail-closed evidence checks."""
        if target_stage not in LIFECYCLE_STAGE_SET:
            raise ValueError(f"unsupported lifecycle_stage: {target_stage!r}")
        item = self.get(capability_id)
        if item is None:
            raise KeyError(f"unknown capability_id: {capability_id}")
        meta = dict(item.get("metadata") or {})
        contract = dict(meta.get("contract") or {})
        if target_stage in {"runnable", "production"}:
            if contract.get("health_status") != "healthy":
                raise ValueError(f"cannot promote {capability_id} to {target_stage}: health_status is not healthy")
        if target_stage == "production":
            last_test = contract.get("last_test_result")
            if not isinstance(last_test, dict) or last_test.get("passed") is not True:
                raise ValueError(f"cannot promote {capability_id} to production: passing test evidence required")
        contract["lifecycle_stage"] = target_stage
        contract["promotion_reason"] = reason[:300]
        contract["promoted_at"] = datetime.now(timezone.utc).isoformat()
        meta["contract"] = contract
        new_status = "ready" if target_stage in {"runnable", "production"} else item["status"]
        return self.register(
            capability_id=item["capability_id"],
            domain=item["domain"],
            name=item["name"],
            description=item["description"],
            status=new_status,
            executable=item.get("executable"),
            capabilities=item["capabilities"],
            requirements=item["requirements"],
            trust=item["trust"],
            license=item["license"],
            version=item.get("version"),
            metadata=meta,
        )

    def lifecycle_summary(self) -> dict[str, Any]:
        """Return honest aggregate counts across lifecycle stages and health states."""
        items = self.list_all()
        by_stage = {stage: 0 for stage in LIFECYCLE_STAGES}
        by_health = {h: 0 for h in sorted(HEALTH_STATUSES)}
        for item in items:
            contract = (item.get("metadata") or {}).get("contract") or {}
            stage = contract.get("lifecycle_stage")
            if stage not in by_stage:
                stage = "runnable" if item["status"] == "ready" else ("discovered" if item["status"] == "missing" else "registered")
            health = contract.get("health_status")
            if health not in by_health:
                health = "healthy" if item["status"] == "ready" else ("unavailable" if item["status"] == "missing" else "unknown")
            by_stage[stage] += 1
            by_health[health] += 1
        return {"total": len(items), "by_lifecycle_stage": by_stage, "by_health_status": by_health}


def sync_media_capabilities(registry: CapabilityRegistry, inventory: Any) -> dict[str, int]:
    """Synchronize only tools already confirmed by media.discover_media_tools()."""
    registered = 0
    updated = 0
    for tool in inventory.tools:
        capability_id = f"media.{tool.tool_id}"
        existed = registry.get(capability_id) is not None
        has_audio = any(value.startswith("audio_") or value in {"speech_synthesis", "voiceover_generation"} for value in tool.capabilities)
        has_video = any(value.startswith("video_") for value in tool.capabilities)
        domain = "media" if has_audio and has_video else ("audio" if has_audio else "video")
        version = inventory.ffmpeg_version if tool.tool_id == "ffmpeg" else None
        registry.register(
            capability_id=capability_id,
            domain=domain,
            name=tool.name,
            description=f"Discovered local executable for: {', '.join(tool.capabilities)}.",
            executable=tool.executable,
            capabilities=tool.capabilities,
            requirements=(),
            trust="local_path_discovered",
            license="not_applicable",
            status="ready",
            version=version,
            metadata={"hardware_encoders": list(inventory.hardware_encoders) if tool.tool_id == "ffmpeg" else []},
        )
        if existed:
            updated += 1
        else:
            registered += 1
    return {"registered": registered, "updated": updated, "total": len(inventory.tools)}


def _probe_loopback_http_json(url: str, *, timeout_seconds: float = 2.0) -> dict[str, Any]:
    """Read-only loopback HTTP JSON probe (proxy-bypassed, never starts external services)."""
    import urllib.error
    import urllib.parse
    import urllib.request

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("only loopback http://127.0.0.1 or http://localhost endpoints are allowed")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout_seconds) as resp:
            raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
            return {
                "online": 200 <= resp.status < 300,
                "status_code": int(resp.status),
                "payload": json.loads(raw) if raw.strip() else {},
                "error": None,
            }
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        return {
            "online": False,
            "status_code": None,
            "payload": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


def sync_muse_builtin_capabilities(
    registry: CapabilityRegistry,
    workspace_root: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    lmstudio_endpoint: str = "http://127.0.0.1:1234",
) -> dict[str, Any]:
    """Probe and register core Muse capabilities with honest observed lifecycle stages."""
    ws = Path(workspace_root).resolve()
    from muse.media import discover_media_tools
    from muse.cantonese_tts import preflight_cantonese_tts_runtime

    inventory = discover_media_tools()
    media_sync = sync_media_capabilities(registry, inventory)
    has_ffmpeg = any(t.tool_id == "ffmpeg" for t in inventory.tools)
    has_ffprobe = any(t.tool_id == "ffprobe" for t in inventory.tools)

    # Probe local Cantonese TTS
    canto_pkg = ws / ".muse-canto-tts-py314"
    canto_model = ws / "data" / "models" / "canto-tts-nano"
    canto_ready = False
    canto_detail = "canto-tts-nano runtime or model directory missing"
    if canto_pkg.is_dir() and canto_model.is_dir():
        try:
            pf = preflight_cantonese_tts_runtime(canto_pkg, canto_model)
            canto_ready = pf.get("status") == "ready"
            canto_detail = f"preflight status={pf.get('status')}, python={pf.get('python_version')}"
        except Exception as exc:
            canto_detail = f"preflight error: {type(exc).__name__}"

    registry.register_standard_capability(
        capability_id="muse.cantonese_tts",
        domain="audio",
        name="Muse Local Cantonese TTS (canto-tts-nano)",
        description="Offline Hong Kong Cantonese 48kHz ONNX speech synthesis.",
        version="1.0.0",
        input_schema={"type": "object", "required": ["segments", "output_path"]},
        output_schema={"type": "object", "properties": {"audio_sha256": {"type": "string"}}},
        execution_mode="local_subprocess",
        dependencies=("python3.14", "canto-tts-nano-onnx"),
        permissions=("filesystem:write_artifact",),
        risk_level="low",
        resource_requirements={"cpu": True, "gpu": False, "ram_mb": 1024},
        timeout_seconds=180,
        cancel_policy="cooperative",
        artifact_types=("wav",),
        acceptance_rules=("wav_header_48khz_valid", "non_empty_pcm_frames"),
        lifecycle_stage="runnable" if canto_ready else "discovered",
        health_status="healthy" if canto_ready else "unavailable",
        capabilities=("cantonese_tts", "voiceover_generation"),
        trust="muse_builtin",
        license="Apache-2.0",
    )
    registry.record_health_check(
        "muse.cantonese_tts",
        health_status="healthy" if canto_ready else "unavailable",
        detail=canto_detail,
        observed_stage="runnable" if canto_ready else "discovered",
    )

    video_ready = has_ffmpeg and has_ffprobe and canto_ready
    registry.register_standard_capability(
        capability_id="muse.one_click_video",
        domain="video",
        name="Muse One-Click Video Production",
        description="Commander-governed end-to-end topic -> script -> Cantonese TTS -> FFmpeg -> QA -> MP4+ZIP pipeline.",
        version="1.0.0",
        input_schema={"type": "object", "required": ["topic", "platform", "language"]},
        output_schema={"type": "object", "properties": {"video_path": {"type": "string"}, "zip_path": {"type": "string"}}},
        execution_mode="commander_dag",
        dependencies=("media.ffmpeg", "media.ffprobe", "muse.cantonese_tts"),
        permissions=("filesystem:write_artifact", "memory:agent_track_write"),
        risk_level="medium",
        resource_requirements={"cpu": True, "gpu": False, "ram_mb": 2048},
        timeout_seconds=600,
        cancel_policy="cooperative",
        artifact_types=("mp4", "zip", "srt", "json"),
        acceptance_rules=("ffprobe_valid", "full_decode_zero_errors", "ebur128_loudness_ok", "zip_crc_ok", "dashboard_playable"),
        lifecycle_stage="runnable" if video_ready else "registered",
        health_status="healthy" if video_ready else "degraded",
        capabilities=("one_click_video", "video_assembly", "video_qa"),
        trust="muse_builtin",
        license="Apache-2.0",
    )
    registry.record_health_check(
        "muse.one_click_video",
        health_status="healthy" if video_ready else "degraded",
        detail=f"ffmpeg={has_ffmpeg}, ffprobe={has_ffprobe}, canto_tts={canto_ready}",
        observed_stage="runnable" if video_ready else "registered",
    )

    registry.register_standard_capability(
        capability_id="muse.autoresearch",
        domain="research",
        name="Muse Autoresearch Experiment Loop",
        description="Commander-governed isolated baseline vs candidate experiment runner with KEEP/DISCARD/INCONCLUSIVE evaluation.",
        version="1.0.0",
        input_schema={"type": "object", "required": ["title", "hypothesis", "baseline_script", "candidate_script", "objective_metric"]},
        output_schema={"type": "object", "properties": {"decision": {"type": "string"}}},
        execution_mode="commander_dag",
        dependencies=("python3.11", "muse.experiment_bridge", "muse.autoresearch_adapter"),
        permissions=("filesystem:isolated_workdir", "memory:agent_track_write"),
        risk_level="medium",
        resource_requirements={"cpu": True, "gpu": False, "ram_mb": 2048},
        timeout_seconds=300,
        cancel_policy="cooperative",
        artifact_types=("json",),
        acceptance_rules=("code_fingerprints_sha256", "guardrails_checked", "failed_runs_retained"),
        lifecycle_stage="runnable",
        health_status="healthy",
        capabilities=("autoresearch", "experiment_evaluation", "self_improvement_proposal"),
        trust="muse_builtin",
        license="Apache-2.0",
    )
    registry.record_health_check(
        "muse.autoresearch",
        health_status="healthy",
        detail="ExperimentBridge + AutoresearchEvaluator + MuseCommander ready",
        observed_stage="runnable",
    )

    # Probe local ComfyUI (:8188) read-only; register via standard contract without skipping lifecycle promotion
    comfy_stats = _probe_loopback_http_json(f"{comfyui_endpoint.rstrip('/')}/system_stats", timeout_seconds=2.0)
    comfy_online = bool(comfy_stats.get("online"))
    comfy_version = None
    comfy_ckpt_count = 0
    if comfy_online and isinstance(comfy_stats.get("payload"), dict):
        sys_info = comfy_stats["payload"].get("system")
        if isinstance(sys_info, dict) and isinstance(sys_info.get("comfyui_version"), str):
            comfy_version = sys_info["comfyui_version"]
        ckpt_probe = _probe_loopback_http_json(
            f"{comfyui_endpoint.rstrip('/')}/object_info/CheckpointLoaderSimple",
            timeout_seconds=2.0,
        )
        if ckpt_probe.get("online") and isinstance(ckpt_probe.get("payload"), dict):
            ckpts = (
                ckpt_probe["payload"]
                .get("CheckpointLoaderSimple", {})
                .get("input", {})
                .get("required", {})
                .get("ckpt_name", [[]])
            )
            if isinstance(ckpts, list) and ckpts and isinstance(ckpts[0], list):
                comfy_ckpt_count = len(ckpts[0])

    comfy_detail = (
        f"online version={comfy_version or 'unknown'} checkpoints={comfy_ckpt_count} endpoint=127.0.0.1:8188"
        if comfy_online
        else f"offline ({comfy_stats.get('error') or 'unreachable'})"
    )
    registry.register_standard_capability(
        capability_id="muse.comfyui_shot_source",
        domain="video",
        name="Muse ComfyUI Optional Shot Source",
        description="Optional local ComfyUI (:8188) visual shot generator with automatic PIL storyboard fallback and shared video QA gate.",
        version=comfy_version or "0.0.0",
        input_schema={"type": "object", "required": ["prompt", "width", "height", "output_png"]},
        output_schema={"type": "object", "properties": {"shot_source": {"type": "string"}, "image_path": {"type": "string"}}},
        execution_mode="local_http_loopback",
        dependencies=("local.comfyui:8188",),
        permissions=("network:loopback_only", "filesystem:write_artifact"),
        risk_level="medium",
        resource_requirements={"cpu": True, "gpu": True, "ram_mb": 4096},
        timeout_seconds=180,
        cancel_policy="cooperative",
        artifact_types=("png",),
        acceptance_rules=("comfyui_system_stats_ok", "fallback_to_pil_on_failure", "video_qa_gate_passed"),
        lifecycle_stage="registered",
        health_status="unknown",
        capabilities=("comfyui_shot_generation", "optional_video_visual_source"),
        trust="local_loopback_service",
        license="GPL-3.0",
    )
    registry.record_health_check(
        "muse.comfyui_shot_source",
        health_status="healthy" if comfy_online else "unavailable",
        detail=comfy_detail,
        observed_stage="registered" if comfy_online else "discovered",
    )

    # Probe LM Studio (:1234) read-only; NEVER auto-start external model server
    lms_probe = _probe_loopback_http_json(f"{lmstudio_endpoint.rstrip('/')}/v1/models", timeout_seconds=1.5)
    lms_online = bool(lms_probe.get("online"))
    lms_models = 0
    if lms_online and isinstance(lms_probe.get("payload"), dict):
        data = lms_probe["payload"].get("data")
        if isinstance(data, list):
            lms_models = len(data)
    lms_detail = (
        f"online models={lms_models} endpoint=127.0.0.1:1234"
        if lms_online
        else f"offline probe-only not started ({lms_probe.get('error') or 'unreachable'})"
    )
    registry.register_standard_capability(
        capability_id="muse.lmstudio_local",
        domain="llm",
        name="LM Studio Local Inference Server (Probe-Only)",
        description="Read-only probe for local LM Studio (:1234) OpenAI-compatible inference server; never auto-started.",
        version="1.0.0",
        input_schema={"type": "object", "required": ["messages"]},
        output_schema={"type": "object", "properties": {"choices": {"type": "array"}}},
        execution_mode="local_http_loopback",
        dependencies=("local.lmstudio:1234",),
        permissions=("network:loopback_only",),
        risk_level="low",
        resource_requirements={"cpu": True, "gpu": True, "ram_mb": 4096},
        timeout_seconds=120,
        cancel_policy="cooperative",
        artifact_types=("json",),
        acceptance_rules=("loopback_models_endpoint_ok",),
        lifecycle_stage="discovered",
        health_status="unknown",
        capabilities=("local_llm_inference",),
        trust="local_loopback_service",
        license="not_applicable",
    )
    registry.record_health_check(
        "muse.lmstudio_local",
        health_status="healthy" if lms_online else "unavailable",
        detail=lms_detail,
        observed_stage="runnable" if lms_online else "discovered",
    )

    return {
        "media_sync": media_sync,
        "comfyui": {"online": comfy_online, "version": comfy_version, "checkpoints": comfy_ckpt_count, "detail": comfy_detail},
        "lmstudio": {"online": lms_online, "models": lms_models, "detail": lms_detail},
        "summary": registry.lifecycle_summary(),
    }
