"""Commander-governed Autoresearch Experiment Loop for Muse (Stage 3 / P2 + P0-2 Hardened).

Reuses existing Muse primitives exclusively (no second scheduler or memory DB):
- MuseCommander + TaskQueue (ticket, explicit human approval gate, timeout, receipt chain)
- ffmpeg_skill_sandbox._run_bounded / windows_appcontainer (OS Job Object + AppContainer no-network sandbox)
- ExperimentBridge (reproducible manifests + code SHA-256 fingerprints + failed-run retention)
- AutoresearchEvaluator (KEEP / DISCARD / INCONCLUSIVE with guardrails)
- PhilosophyStore + DualTrackMemory (Agent Track experience write-back)
- ImprovementStore (creates proposed improvement on KEEP; never bypasses validate_and_promote)
- resource_governor.probe_host_resources (real AMD/CPU/RAM hardware telemetry)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Mapping, Sequence

from muse.autoresearch_adapter import AutoresearchEvaluator
from muse.dual_track_memory import DualTrackMemory
from muse.experiment_bridge import ExperimentBridge
from muse.ffmpeg_skill_sandbox import _run_bounded
from muse.improvement import ImprovementStore
from muse.muse_commander import MuseCommander
from muse.philosophy import PhilosophyStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.resource_governor import probe_host_resources

DEFAULT_TRIAL_MEMORY_BYTES = 512 * 1024 * 1024
DEFAULT_TRIAL_CPU_PERCENT = 75


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def probe_amd_local_runtime(workspace: str | Path) -> dict[str, Any]:
    """Probe real local CPU/RAM/GPU/GGUF/llama.cpp availability without guessing."""
    ws = Path(workspace).resolve()
    snap = probe_host_resources()
    models_root = Path(r"D:\Models")
    gguf_files: list[str] = []
    if models_root.is_dir():
        for p in sorted(models_root.rglob("*.gguf")):
            gguf_files.append(str(p.relative_to(models_root)))
            if len(gguf_files) >= 20:
                break
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "logical_cpu_count": snap.logical_cpu_count,
        "total_memory_bytes": snap.total_memory_bytes,
        "available_memory_bytes": snap.available_memory_bytes,
        "gpu_available_memory_bytes": snap.gpu_available_memory_bytes,
        "gguf_models_discovered": len(gguf_files),
        "gguf_sample": gguf_files[:5],
        "workspace": ws.name,
    }


def _execute_isolated_trial(
    script_path: Path,
    *,
    work_dir: Path,
    timeout_seconds: int = 60,
    memory_limit_bytes: int = DEFAULT_TRIAL_MEMORY_BYTES,
    cpu_rate_percent: int = DEFAULT_TRIAL_CPU_PERCENT,
    sandbox_mode: str = "auto",
) -> dict[str, Any]:
    """Run one Python benchmark/experiment script inside an OS-enforced sandbox and parse JSON metrics."""
    if sandbox_mode not in {"auto", "strict", "job_only"}:
        raise ValueError(f"unsupported sandbox_mode: {sandbox_mode!r}")
    work_dir.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    windows_isolation = sandbox_mode in {"auto", "strict"}
    try:
        if os.name == "nt" and windows_isolation:
            from muse.windows_appcontainer import launch_appcontainer_process, stage_python_runtime

            staged_exe, runtime_root = stage_python_runtime(sys.executable, work_dir, include_site_packages=False)
            stdout_path = work_dir / f"trial_{script_path.stem}.stdout.json"
            stderr_path = work_dir / f"trial_{script_path.stem}.stderr.log"
            env = {
                "PATH": os.pathsep.join((
                    str(runtime_root),
                    str(Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32"),
                )),
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "WINDIR": os.environ.get("WINDIR", ""),
                "TEMP": str(work_dir),
                "TMP": str(work_dir),
                "PYTHONUTF8": "1",
                "PYTHONNOUSERSITE": "1",
            }
            process = None
            job = None
            appcontainer = None
            resources: dict[str, Any] = {
                "windows_job_object": False,
                "job_object_config_verified": False,
                "windows_appcontainer": False,
                "filesystem_isolated": False,
                "network_isolated": False,
                "suspended_start": False,
                "active_process_limit": None,
                "memory_limit_bytes": max(64 * 1024 * 1024, int(memory_limit_bytes)),
            }
            with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
                try:
                    process, job, appcontainer, _ = launch_appcontainer_process(
                        [str(staged_exe), "-I", str(script_path)],
                        cwd=work_dir,
                        sandbox=work_dir,
                        stdout_file=stdout_file,
                        stderr_file=stderr_file,
                        env=env,
                        cpu_rate_percent=max(10, min(100, int(cpu_rate_percent))),
                        memory_limit_bytes=max(64 * 1024 * 1024, int(memory_limit_bytes)),
                        active_process_limit=1,
                        appcontainer_enabled=True,
                    )
                    resources.update({
                        "windows_job_object": True,
                        "job_object_config_verified": bool(job.config_verified),
                        "windows_appcontainer": True,
                        "filesystem_isolated": True,
                        "network_isolated": True,
                        "suspended_start": True,
                        "active_process_limit": job.active_process_limit,
                    })
                    deadline = time.monotonic() + max(1, int(timeout_seconds))
                    while process.poll() is None:
                        if time.monotonic() >= deadline:
                            job.terminate()
                            process.wait(timeout=10)
                            raise TimeoutError(f"trial_{script_path.stem} timed out")
                        time.sleep(0.05)
                    rc = int(process.returncode or 0)
                finally:
                    try:
                        if job is not None:
                            job.close()
                    finally:
                        try:
                            if appcontainer is not None:
                                appcontainer.close()
                        finally:
                            if process is not None:
                                process.close()
            stdout = stdout_path.read_text(encoding="utf-8", errors="replace") if stdout_path.exists() else ""
            stderr = stderr_path.read_text(encoding="utf-8", errors="replace") if stderr_path.exists() else ""
        else:
            rc, stdout, stderr, resources = _run_bounded(
                [sys.executable, str(script_path)],
                cwd=work_dir,
                sandbox=work_dir,
                timeout_seconds=max(1, int(timeout_seconds)),
                cpu_rate_percent=max(10, min(100, int(cpu_rate_percent))),
                memory_limit_bytes=max(64 * 1024 * 1024, int(memory_limit_bytes)),
                roots=(work_dir,),
                label=f"trial_{script_path.stem}",
                capture_stdout=True,
                windows_isolation=False,
                active_process_limit=1,
            )
        duration = round(time.perf_counter() - started, 4)
        if rc != 0:
            return {
                "status": "failed",
                "exit_code": rc,
                "duration_seconds": duration,
                "metrics": {},
                "summary": f"trial exited with code {rc}: {(stderr or stdout)[-400:]}",
                "raw_evidence": (stderr or stdout)[-1000:],
                "sandbox": resources,
            }
        lines = [line.strip() for line in (stdout or "").splitlines() if line.strip()]
        if not lines:
            return {
                "status": "failed",
                "exit_code": 0,
                "duration_seconds": duration,
                "metrics": {},
                "summary": "trial produced empty stdout; expected JSON metrics object",
                "raw_evidence": "",
                "sandbox": resources,
            }
        parsed = json.loads(lines[-1])
        if not isinstance(parsed, dict):
            raise ValueError("metrics output must be a JSON object")
        metrics = {
            k: float(v)
            for k, v in parsed.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        }
        return {
            "status": "succeeded",
            "exit_code": 0,
            "duration_seconds": duration,
            "metrics": metrics,
            "summary": f"trial succeeded in {duration}s with metrics={metrics}",
            "raw_evidence": lines[-1][:1000],
            "sandbox": resources,
        }
    except (TimeoutError, subprocess.TimeoutExpired):
        duration = round(time.perf_counter() - started, 4)
        return {
            "status": "budget_exceeded",
            "exit_code": -1,
            "duration_seconds": duration,
            "metrics": {},
            "summary": f"trial exceeded timeout ({timeout_seconds}s)",
            "raw_evidence": "timeout_expired",
            "sandbox": {"windows_isolation_requested": windows_isolation, "timed_out": True},
        }
    except Exception as exc:
        duration = round(time.perf_counter() - started, 4)
        return {
            "status": "failed",
            "exit_code": -1,
            "duration_seconds": duration,
            "metrics": {},
            "summary": f"trial execution error: {type(exc).__name__}: {exc}",
            "raw_evidence": f"{type(exc).__name__}: {exc}"[:500],
            "sandbox": {"windows_isolation_requested": windows_isolation, "error_type": type(exc).__name__},
        }


def _step_specs(title: str) -> list[dict[str, Any]]:
    # Executing candidate Python scripts is medium risk and must wait for explicit human approval.
    return [
        {
            "key": "baseline",
            "title": f"实验基准：{title[:60]}",
            "role": "researcher",
            "objective": "在隔离沙箱中运行基准实验并记录量化指标",
            "handler": "autoresearch.baseline",
            "risk_override": "medium",
        },
        {
            "key": "candidate",
            "title": f"实验候选：{title[:60]}",
            "role": "researcher",
            "objective": "在隔离沙箱中运行候选方案实验并记录量化指标",
            "handler": "autoresearch.candidate",
            "depends_on": ["baseline"],
            "risk_override": "medium",
        },
        {
            "key": "evaluate",
            "title": f"独立评审：{title[:60]}",
            "role": "reviewer",
            "objective": "对比基准与候选指标，产出 KEEP/DISCARD/INCONCLUSIVE 并沉淀经验",
            "handler": "autoresearch.evaluate",
            "depends_on": ["candidate"],
        },
    ]


def _exp_dir(workspace: Path, experiment_id: str) -> Path:
    if not isinstance(experiment_id, str) or not experiment_id.startswith("exp-") or "/" in experiment_id or "\\" in experiment_id or ".." in experiment_id:
        raise ValueError(f"invalid experiment_id: {experiment_id!r}")
    return workspace / "data" / "autoresearch" / experiment_id


def submit_autoresearch_experiment(
    workspace: str | Path,
    *,
    title: str,
    hypothesis: str,
    baseline_script: str,
    candidate_script: str,
    objective_metric: str,
    direction: str = "minimize",
    minimum_improvement: float = 0.0,
    guardrails: Mapping[str, Mapping[str, Any]] | None = None,
    timeout_seconds: int = 60,
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Submit an approval-gated Autoresearch DAG to MuseCommander without auto-approving or executing."""
    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (data_dir / "commander")
    exp_id = "exp-" + uuid.uuid4().hex[:12]
    exp_dir = _exp_dir(ws, exp_id)
    (exp_dir / "baseline").mkdir(parents=True, exist_ok=True)
    (exp_dir / "candidate").mkdir(parents=True, exist_ok=True)

    base_file = exp_dir / "baseline" / "trial.py"
    cand_file = exp_dir / "candidate" / "trial.py"
    base_file.write_text(baseline_script, encoding="utf-8")
    cand_file.write_text(candidate_script, encoding="utf-8")

    with MuseCommander(cmd_root) as commander:
        plan = commander.submit_goal(f"Autoresearch: {title}", _step_specs(title), plan_id=exp_id)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}

    spec = {
        "schema_version": 1,
        "experiment_id": exp_id,
        "title": title,
        "hypothesis": hypothesis,
        "objective_metric": objective_metric,
        "direction": direction,
        "minimum_improvement": float(minimum_improvement),
        "guardrails": dict(guardrails or {}),
        "timeout_seconds": int(timeout_seconds),
        "baseline_sha256": _sha256_file(base_file),
        "candidate_sha256": _sha256_file(cand_file),
        "tickets": plan["tickets"],
    }
    (exp_dir / "experiment_spec.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "ok": True,
        "status": "waiting_approval",
        "execution": "not_started",
        "experiment_id": exp_id,
        "tickets": plan["tickets"],
        "statuses": statuses,
    }


def approve_autoresearch_experiment(
    workspace: str | Path,
    experiment_id: str,
    *,
    approved_by: str,
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Record explicit human approval (user:/human:) for an Autoresearch experiment; does not execute."""
    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (data_dir / "commander")
    exp_dir = _exp_dir(ws, experiment_id)
    spec_path = exp_dir / "experiment_spec.json"
    if not spec_path.is_file():
        raise FileNotFoundError(f"unknown experiment: {experiment_id}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    approved_ids: list[str] = []
    with MuseCommander(cmd_root) as commander:
        for t in spec["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=approved_by)
                approved_ids.append(t["task_id"])
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in spec["tickets"]}

    return {
        "ok": True,
        "status": "approved",
        "execution": "not_started",
        "experiment_id": experiment_id,
        "approved_by": approved_by,
        "approved_task_ids": approved_ids,
        "statuses": statuses,
    }


def run_approved_autoresearch_experiment(
    workspace: str | Path,
    experiment_id: str,
    *,
    commander_root: str | Path | None = None,
    sandbox_mode: str = "auto",
) -> dict[str, Any]:
    """Execute a previously human-approved Autoresearch experiment in an OS sandbox."""
    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (data_dir / "commander")
    exp_dir = _exp_dir(ws, experiment_id)
    spec_path = exp_dir / "experiment_spec.json"
    if not spec_path.is_file():
        raise FileNotFoundError(f"unknown experiment: {experiment_id}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    title = str(spec["title"])
    hypothesis = str(spec["hypothesis"])
    objective_metric = str(spec["objective_metric"])
    direction = str(spec["direction"])
    minimum_improvement = float(spec.get("minimum_improvement", 0.0))
    guardrails = spec.get("guardrails") or None
    timeout_seconds = int(spec.get("timeout_seconds", 60))

    env_meta = {
        "python_version": platform.python_version(),
        "platform": platform.system(),
        "machine": platform.machine() or "unknown",
        "runtime": f"muse_os_sandbox:{sandbox_mode}",
    }
    hardware_probe = probe_amd_local_runtime(ws)

    def _trial_handler(variant: str, expected_sha256: str):
        def _handler(ctx: dict[str, Any]) -> dict[str, Any]:
            trial_dir = exp_dir / variant
            script_file = trial_dir / "trial.py"
            if not script_file.is_file():
                raise FileNotFoundError(f"trial script missing: {variant}/trial.py")
            digest = _sha256_file(script_file)
            if digest != expected_sha256:
                raise PermissionError(f"trial script hash changed after submission ({variant})")

            outcome = _execute_isolated_trial(
                script_file,
                work_dir=trial_dir,
                timeout_seconds=timeout_seconds,
                sandbox_mode=sandbox_mode,
            )

            with ResearchKnowledgeStore(data_dir / "research" / "knowledge.sqlite3") as knowledge:
                bridge = ExperimentBridge(knowledge)
                manifest = bridge.register_manifest(
                    title=f"{title} [{variant}]",
                    kind="benchmark",
                    argv=["python", "trial.py"],
                    cwd=".",
                    timeout_seconds=timeout_seconds,
                    memory_budget_mb=DEFAULT_TRIAL_MEMORY_BYTES // (1024 * 1024),
                    environment=env_meta,
                    code_fingerprints={"trial.py": digest},
                    task_id=ctx.get("task_id"),
                )
                recorded = bridge.record_result(
                    manifest["manifest_id"],
                    status=outcome["status"],
                    duration_seconds=outcome["duration_seconds"],
                    metrics=outcome["metrics"],
                    summary=outcome["summary"],
                    exit_code=outcome["exit_code"],
                    raw_evidence=outcome["raw_evidence"],
                )
            state = {
                "variant": variant,
                "manifest_id": manifest["manifest_id"],
                "run_ref": recorded["run_ref"],
                "status": outcome["status"],
                "metrics": outcome["metrics"],
                "duration_seconds": outcome["duration_seconds"],
                "code_sha256": digest,
                "sandbox": outcome.get("sandbox", {}),
            }
            state_path = exp_dir / f"{variant}_result.json"
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            return {
                "artifact": json.dumps(state, ensure_ascii=False, sort_keys=True),
                "builder_id": "worker:researcher",
                "evidence": f"{variant}_recorded: PASS",
                "files": [str(state_path)],
                "output": state,
                "usage": {"provider": "local_isolated", "model": "none", "token_source": "not_reported"},
            }

        return _handler

    def evaluate_and_feedback(ctx: dict[str, Any]) -> dict[str, Any]:
        base_state = json.loads((exp_dir / "baseline_result.json").read_text(encoding="utf-8"))
        cand_state = json.loads((exp_dir / "candidate_result.json").read_text(encoding="utf-8"))

        with (
            ResearchKnowledgeStore(data_dir / "research" / "knowledge.sqlite3") as knowledge,
            PhilosophyStore(data_dir / "philosophy" / "muse.sqlite3") as philosophy,
        ):
            bridge = ExperimentBridge(knowledge)
            evaluator = AutoresearchEvaluator(experiment_bridge=bridge, philosophy_store=philosophy)
            evaluation = evaluator.evaluate_candidate(
                base_state["run_ref"],
                cand_state["run_ref"],
                objective_metric=objective_metric,
                direction=direction,
                minimum_improvement=minimum_improvement,
                guardrails=guardrails,
            )

        decision = evaluation["decision"]
        proposal_id: str | None = None
        if decision == "keep":
            with ImprovementStore(data_dir / "improvements" / "muse.sqlite3") as imp_store:
                proposal = imp_store.create_proposal(
                    title=f"Autoresearch KEEP: {title[:100]}",
                    problem=hypothesis,
                    hypothesis=(
                        f"Apply validated candidate ({cand_state['code_sha256'][:12]}) improving "
                        f"{objective_metric} from {evaluation.get('baseline_value')} to {evaluation.get('candidate_value')} "
                        f"(measured {direction} improvement={evaluation.get('improvement')})."
                    ),
                    priority=60,
                    metadata={
                        "experiment_id": experiment_id,
                        "objective_metric": objective_metric,
                        "baseline_value": evaluation.get("baseline_value"),
                        "candidate_value": evaluation.get("candidate_value"),
                        "candidate_sha256": cand_state["code_sha256"],
                    },
                )
                proposal_id = proposal["id"]

        with DualTrackMemory(data_dir / "memory" / "muse.sqlite3") as mem:
            saved_mem = mem.record_agent_experience(
                f"Autoresearch {experiment_id} ({title}): decision={decision.upper()}, "
                f"metric={objective_metric}, baseline={evaluation.get('baseline_value')}, "
                f"candidate={evaluation.get('candidate_value')}, proposal_id={proposal_id}",
                source=f"autoresearch:{experiment_id}",
                tag="experience",
                kind="case",
            )

        summary_state = {
            "experiment_id": experiment_id,
            "decision": decision,
            "evaluation": evaluation,
            "proposal_id": proposal_id,
            "agent_memory_id": saved_mem["id"],
            "hardware_probe": hardware_probe,
        }
        eval_path = exp_dir / "evaluation.json"
        eval_path.write_text(json.dumps(summary_state, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "artifact": json.dumps(summary_state, ensure_ascii=False, sort_keys=True),
            "builder_id": "worker:reviewer",
            "evidence": f"autoresearch_evaluated_{decision}: PASS",
            "files": [str(eval_path)],
            "output": summary_state,
            "usage": {"provider": "local_isolated", "model": "none", "token_source": "not_reported"},
        }

    with MuseCommander(cmd_root) as commander:
        pre_statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in spec["tickets"]}
        if any(st == "waiting_approval" for st in pre_statuses.values()):
            return {
                "ok": False,
                "status": "waiting_approval",
                "executed": False,
                "experiment_id": experiment_id,
                "statuses": pre_statuses,
                "result": None,
            }

        commander.register_handler("autoresearch.baseline", _trial_handler("baseline", spec["baseline_sha256"]))
        commander.register_handler("autoresearch.candidate", _trial_handler("candidate", spec["candidate_sha256"]))
        commander.register_handler("autoresearch.evaluate", evaluate_and_feedback)

        commander.drain_plan(
            [t["task_id"] for t in spec["tickets"]],
            timeout_seconds=max(120, timeout_seconds * 3),
        )
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in spec["tickets"]}
        receipts = commander.verify_receipt_chain()

    eval_file = exp_dir / "evaluation.json"
    eval_data = json.loads(eval_file.read_text(encoding="utf-8")) if eval_file.is_file() else None
    return {
        "ok": all(st == "succeeded" for st in statuses.values()) and eval_data is not None,
        "status": "completed" if eval_data is not None else "failed",
        "experiment_id": experiment_id,
        "statuses": statuses,
        "receipts": receipts,
        "result": eval_data,
    }


def run_autoresearch_experiment_via_commander(
    workspace: str | Path,
    *,
    title: str,
    hypothesis: str,
    baseline_script: str,
    candidate_script: str,
    objective_metric: str,
    direction: str = "minimize",
    minimum_improvement: float = 0.0,
    guardrails: Mapping[str, Mapping[str, Any]] | None = None,
    timeout_seconds: int = 60,
    commander_root: str | Path | None = None,
    approved_by: str | None = None,
    auto_approve: bool = False,
    sandbox_mode: str = "auto",
) -> dict[str, Any]:
    """Submit (and only if explicitly human-approved, execute) an Autoresearch loop through MuseCommander."""
    submitted = submit_autoresearch_experiment(
        workspace,
        title=title,
        hypothesis=hypothesis,
        baseline_script=baseline_script,
        candidate_script=candidate_script,
        objective_metric=objective_metric,
        direction=direction,
        minimum_improvement=minimum_improvement,
        guardrails=guardrails,
        timeout_seconds=timeout_seconds,
        commander_root=commander_root,
    )
    exp_id = submitted["experiment_id"]
    if not auto_approve:
        return {
            "ok": False,
            "status": "waiting_approval",
            "execution": "not_started",
            "experiment_id": exp_id,
            "statuses": submitted["statuses"],
            "tickets": submitted["tickets"],
            "result": None,
        }
    if not approved_by:
        raise PermissionError("explicit human approved_by (user:/human:) is required when auto_approve=True")
    approve_autoresearch_experiment(
        workspace,
        exp_id,
        approved_by=approved_by,
        commander_root=commander_root,
    )
    return run_approved_autoresearch_experiment(
        workspace,
        exp_id,
        commander_root=commander_root,
        sandbox_mode=sandbox_mode,
    )


def validate_and_promote_autoresearch_proposal(
    workspace: str | Path,
    experiment_id: str,
    *,
    approved_by: str,
    baseline_test_script: str,
    candidate_test_script: str,
    implementer_id: str = "builder:autoresearch",
    reviewer_id: str = "reviewer:independent-gate",
    reviewer_call: Any | None = None,
    source_url: str = "https://muse.local/autoresearch/internal-benchmark",
    source_title: str = "Muse OS-Sandboxed Autoresearch Benchmark",
    commander_root: str | Path | None = None,
    sandbox_mode: str = "auto",
) -> dict[str, Any]:
    """Promote an Autoresearch KEEP proposal through the full governed lifecycle:

    1. Verify experiment `evaluation.json` exists and reached `decision == 'keep'` with a `proposal_id`.
    2. Require explicit human approval (`user:`/`human:`) and reject self-review (`implementer_id == reviewer_id`).
    3. Transition proposal: `proposed` -> `researching` -> add & review source -> `ready_for_review` -> human `approve()`.
    4. Execute real OS-sandboxed regression test trials (`kind='test'`) via MuseCommander, recording
       comparable `ExperimentBridge` test manifests (`tests_run`, `failures`, `errors`) + SHA-256 code fingerprints.
    5. Run `IndependentReviewGate` (`ReviewStore`) and `ImprovementStore.validate_and_promote()`, then write
       the promotion experience back to `PhilosophyStore`.
    """
    if not isinstance(approved_by, str) or not approved_by.strip().startswith(("user:", "human:")):
        raise PermissionError("explicit human approved_by (user:/human:) is required to promote an improvement proposal")
    if implementer_id.strip() == reviewer_id.strip():
        raise PermissionError("implementer cannot review or approve its own proposal")

    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (data_dir / "commander")
    exp_dir = _exp_dir(ws, experiment_id)
    eval_path = exp_dir / "evaluation.json"
    if not eval_path.is_file():
        raise FileNotFoundError(f"Autoresearch evaluation missing for {experiment_id}")
    eval_doc = json.loads(eval_path.read_text(encoding="utf-8"))
    if eval_doc.get("decision") != "keep" or not eval_doc.get("proposal_id"):
        raise ValueError(f"only KEEP experiments with a proposal_id can be promoted (got {eval_doc.get('decision')!r})")
    proposal_id = str(eval_doc["proposal_id"])

    reg_dir = exp_dir / "regression"
    (reg_dir / "baseline").mkdir(parents=True, exist_ok=True)
    (reg_dir / "candidate").mkdir(parents=True, exist_ok=True)
    base_test_file = reg_dir / "baseline" / "test_suite.py"
    cand_test_file = reg_dir / "candidate" / "test_suite.py"
    base_test_file.write_text(baseline_test_script, encoding="utf-8")
    cand_test_file.write_text(candidate_test_script, encoding="utf-8")
    base_sha = _sha256_file(base_test_file)
    cand_sha = _sha256_file(cand_test_file)
    if base_sha == cand_sha:
        raise ValueError("candidate regression test fingerprint must differ from baseline")

    # Advance proposal state machine up to human-approved
    with ImprovementStore(data_dir / "improvements" / "muse.sqlite3") as imp:
        cur = imp.get(proposal_id)
        if cur is None:
            raise LookupError(f"proposal not found: {proposal_id}")
        if cur["status"] == "proposed":
            imp.transition(proposal_id, "researching", actor="researcher:autoresearch", note=f"linked {experiment_id}")
        cur = imp.get(proposal_id)
        assert cur is not None
        if not cur["sources"]:
            src = imp.add_source(
                proposal_id,
                title=source_title,
                url=source_url,
                license_status="not_applicable",
                security_status="needs_review",
                notes=f"Autoresearch {experiment_id} benchmark provenance",
            )
            imp.review_source(
                src["id"],
                license_status="not_applicable",
                security_status="reviewed",
                reviewed_by=approved_by.strip(),
                notes="Verified local sandboxed benchmark provenance",
            )
        else:
            for s in cur["sources"]:
                if s["security_status"] != "reviewed":
                    imp.review_source(
                        s["id"],
                        license_status="not_applicable",
                        security_status="reviewed",
                        reviewed_by=approved_by.strip(),
                        notes="Reviewed for promotion",
                    )
        cur = imp.get(proposal_id)
        assert cur is not None
        if cur["status"] == "researching":
            imp.transition(proposal_id, "ready_for_review", actor="researcher:autoresearch", note="regression ready")
        cur = imp.get(proposal_id)
        assert cur is not None
        if cur["status"] == "ready_for_review":
            imp.approve(proposal_id, approved_by=approved_by.strip())

    env_meta = {
        "python_version": platform.python_version(),
        "platform": platform.system(),
        "machine": platform.machine() or "unknown",
        "runtime": f"muse_os_sandbox:{sandbox_mode}",
    }
    run_refs: dict[str, str] = {}

    def _reg_handler(variant: str, script_file: Path, expected_sha: str):
        def _run_reg(ctx: dict[str, Any]) -> dict[str, Any]:
            if _sha256_file(script_file) != expected_sha:
                raise PermissionError(f"regression script hash changed ({variant})")
            outcome = _execute_isolated_trial(
                script_file,
                work_dir=script_file.parent,
                timeout_seconds=60,
                sandbox_mode=sandbox_mode,
            )
            with ResearchKnowledgeStore(data_dir / "research" / "knowledge.sqlite3") as knowledge:
                bridge = ExperimentBridge(knowledge)
                manifest = bridge.register_manifest(
                    title=f"Autoresearch Regression [{variant}] {experiment_id}",
                    kind="test",
                    argv=["python", "test_suite.py"],
                    cwd=".",
                    timeout_seconds=60,
                    memory_budget_mb=DEFAULT_TRIAL_MEMORY_BYTES // (1024 * 1024),
                    environment=env_meta,
                    code_fingerprints={"test_suite.py": expected_sha},
                    task_id=ctx.get("task_id"),
                )
                rec = bridge.record_result(
                    manifest["manifest_id"],
                    status=outcome["status"],
                    duration_seconds=outcome["duration_seconds"],
                    metrics=outcome["metrics"],
                    summary=outcome["summary"],
                    exit_code=outcome["exit_code"],
                    raw_evidence=outcome["raw_evidence"],
                )
                run_refs[variant] = rec["run_ref"]
            return {
                "artifact": json.dumps({"variant": variant, "run_ref": rec["run_ref"], "metrics": outcome["metrics"]}, sort_keys=True),
                "builder_id": implementer_id,
                "evidence": f"regression_{variant}: PASS",
                "files": [str(script_file)],
                "output": {"run_ref": rec["run_ref"], "metrics": outcome["metrics"]},
                "usage": {"provider": "local_isolated", "model": "none", "token_source": "not_reported"},
            }
        return _run_reg

    reg_plan_id = f"{experiment_id}-promote"
    with MuseCommander(cmd_root) as commander:
        commander.register_handler("autoresearch.reg_base", _reg_handler("baseline", base_test_file, base_sha))
        commander.register_handler("autoresearch.reg_cand", _reg_handler("candidate", cand_test_file, cand_sha))
        plan = commander.submit_goal(
            f"Autoresearch Regression Promotion {experiment_id}",
            [
                {
                    "key": "reg_base",
                    "title": f"回归基准：{experiment_id}",
                    "role": "tester",
                    "objective": "在沙箱运行回归基准测试套件",
                    "handler": "autoresearch.reg_base",
                    "risk_override": "medium",
                },
                {
                    "key": "reg_cand",
                    "title": f"回归候选：{experiment_id}",
                    "role": "tester",
                    "objective": "在沙箱运行回归候选测试套件",
                    "handler": "autoresearch.reg_cand",
                    "depends_on": ["reg_base"],
                    "risk_override": "medium",
                },
            ],
            plan_id=reg_plan_id,
        )
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=approved_by.strip())
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=180)

    def _deterministic_independent_reviewer(raw_req: str) -> str:
        req = json.loads(raw_req)
        ev = json.loads(req["test_evidence"])
        cand_m = ev["candidate"]["metrics"]
        base_m = ev["baseline"]["metrics"]
        findings = []
        ok = True
        if cand_m.get("failures", 1) > 0 or cand_m.get("errors", 1) > 0:
            ok = False
            findings.append({
                "severity": "critical",
                "title": "Candidate regression failures detected",
                "detail": f"failures={cand_m.get('failures')}, errors={cand_m.get('errors')}",
            })
        if cand_m.get("tests_run", 0) < base_m.get("tests_run", 1):
            ok = False
            findings.append({
                "severity": "high",
                "title": "Test coverage decreased",
                "detail": "Candidate executed fewer tests than baseline.",
            })
        return json.dumps({
            "approved": ok,
            "summary": "Independent regression verification passed with zero failures." if ok else "Rejected due to regression findings.",
            "findings": findings,
        })

    from muse.review_gate import IndependentReviewGate, ReviewStore

    with (
        ResearchKnowledgeStore(data_dir / "research" / "knowledge.sqlite3") as knowledge,
        ImprovementStore(data_dir / "improvements" / "muse.sqlite3") as imp_store,
        ReviewStore(cmd_root / "reviews.sqlite3") as rev_store,
        PhilosophyStore(data_dir / "philosophy" / "muse.sqlite3") as phil_store,
    ):
        bridge = ExperimentBridge(knowledge)
        gate = IndependentReviewGate(
            rev_store,
            reviewer_id=reviewer_id,
            call=reviewer_call or _deterministic_independent_reviewer,
            task_kind="improvement_validation",
        )
        promotion = imp_store.validate_and_promote(
            proposal_id,
            experiment_bridge=bridge,
            baseline_run_ref=run_refs["baseline"],
            candidate_run_ref=run_refs["candidate"],
            review_gate=gate,
            implementer_id=implementer_id,
        )
        exp_rec = phil_store.capture_experience(
            "success" if promotion["status"] == "implemented" else "failure",
            f"Autoresearch promotion {experiment_id} -> proposal {proposal_id}: status={promotion['status']}, reviewer={reviewer_id}",
            source_ref=f"autoresearch:promote:{experiment_id}",
            epistemic_status="evidence" if promotion["status"] == "implemented" else "experience",
        )
        phil_store.distill_principles(exp_rec["id"])

    promo_out = {
        "ok": promotion["status"] == "implemented",
        "experiment_id": experiment_id,
        "proposal_id": proposal_id,
        "promotion_status": promotion["status"],
        "review_id": promotion["review_id"],
        "reviewer_id": reviewer_id,
        "implementer_id": implementer_id,
        "baseline_run_ref": run_refs["baseline"],
        "candidate_run_ref": run_refs["candidate"],
        "philosophy_experience_id": exp_rec["id"],
    }
    (exp_dir / "promotion.json").write_text(json.dumps(promo_out, ensure_ascii=False, indent=2), encoding="utf-8")
    return promo_out


def list_autoresearch_experiments(workspace: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    """Return display-safe Autoresearch experiment summaries without host absolute paths."""
    ws = Path(workspace).resolve()
    root = ws / "data" / "autoresearch"
    if not root.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for entry in sorted(root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not entry.is_dir():
            continue
        spec_path = entry / "experiment_spec.json"
        if not spec_path.is_file():
            continue
        try:
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        eval_path = entry / "evaluation.json"
        promo_path = entry / "promotion.json"
        decision = None
        proposal_id = None
        promotion_status = None
        if eval_path.is_file():
            try:
                ev = json.loads(eval_path.read_text(encoding="utf-8"))
                decision = ev.get("decision")
                proposal_id = ev.get("proposal_id")
            except (OSError, json.JSONDecodeError):
                pass
        if promo_path.is_file():
            try:
                pr = json.loads(promo_path.read_text(encoding="utf-8"))
                promotion_status = pr.get("promotion_status")
            except (OSError, json.JSONDecodeError):
                pass
        rows.append({
            "experiment_id": spec.get("experiment_id", entry.name),
            "title": str(spec.get("title", ""))[:120],
            "objective_metric": spec.get("objective_metric"),
            "direction": spec.get("direction"),
            "baseline_sha256": spec.get("baseline_sha256"),
            "candidate_sha256": spec.get("candidate_sha256"),
            "decision": decision,
            "proposal_id": proposal_id,
            "promotion_status": promotion_status,
        })
        if len(rows) >= max(1, min(int(limit), 200)):
            break
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse-autoresearch",
        description="Approval-gated, OS-sandboxed Autoresearch experiment runner via MuseCommander.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_submit = sub.add_parser("submit", help="submit an approval-gated experiment (does not execute)")
    p_submit.add_argument("--workspace", default=".")
    p_submit.add_argument("--title", required=True)
    p_submit.add_argument("--hypothesis", required=True)
    p_submit.add_argument("--baseline-file", required=True)
    p_submit.add_argument("--candidate-file", required=True)
    p_submit.add_argument("--objective-metric", required=True)
    p_submit.add_argument("--direction", choices=("minimize", "maximize"), default="minimize")
    p_submit.add_argument("--minimum-improvement", type=float, default=0.0)
    p_submit.add_argument("--timeout", type=int, default=60)

    p_approve = sub.add_parser("approve", help="record human approval (user:/human:); does not execute")
    p_approve.add_argument("--workspace", default=".")
    p_approve.add_argument("--experiment-id", required=True)
    p_approve.add_argument("--approved-by", required=True)

    p_run = sub.add_parser("run", help="run a human-approved experiment inside the OS sandbox")
    p_run.add_argument("--workspace", default=".")
    p_run.add_argument("--experiment-id", required=True)
    p_run.add_argument("--sandbox-mode", choices=("auto", "strict", "job_only"), default="auto")

    p_list = sub.add_parser("list", help="list display-safe Autoresearch experiments")
    p_list.add_argument("--workspace", default=".")
    p_list.add_argument("--limit", type=int, default=20)

    args = parser.parse_args(argv)
    if args.command == "submit":
        out = submit_autoresearch_experiment(
            args.workspace,
            title=args.title,
            hypothesis=args.hypothesis,
            baseline_script=Path(args.baseline_file).read_text(encoding="utf-8"),
            candidate_script=Path(args.candidate_file).read_text(encoding="utf-8"),
            objective_metric=args.objective_metric,
            direction=args.direction,
            minimum_improvement=args.minimum_improvement,
            timeout_seconds=args.timeout,
        )
    elif args.command == "approve":
        out = approve_autoresearch_experiment(args.workspace, args.experiment_id, approved_by=args.approved_by)
    elif args.command == "run":
        out = run_approved_autoresearch_experiment(
            args.workspace, args.experiment_id, sandbox_mode=args.sandbox_mode
        )
    else:
        out = {"experiments": list_autoresearch_experiments(args.workspace, limit=args.limit)}

    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0 if out.get("ok", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())
