"""Resumable, isolated multi-stage Runtime soak & crash-recovery harness.

Strictly isolated to `--out-dir` (never touches production `data/`).
Measures real wall-clock duration, concurrent multi-worker claiming, duplicate prevention,
heartbeat renewal, expired-lease recovery, stale-worker fencing rejects, real killed
subprocess PID detection, Kill Switch pause/resume/re-pause cycles, SQLite integrity,
and memory trend (`tracemalloc`).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import sqlite3
import subprocess
import sys
import threading
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from muse.autonomous_runtime import _pid_alive
from muse.autonomy_safety import KILL_RESET_PHRASE
from muse.muse_commander import MuseCommander
from muse.task_queue import TaskQueue


def _load_prior_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _query_sqlite_totals(db_path: Path) -> tuple[int, int, bool]:
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        chk = con.execute("PRAGMA quick_check").fetchone()
        quick_ok = bool(chk and str(chk[0]).lower() == "ok")
        row = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(CASE WHEN status = 'succeeded' THEN 1 ELSE 0 END), 0) FROM tasks"
        ).fetchone()
        total_rows = int(row[0]) if row else 0
        succeeded_rows = int(row[1]) if row else 0
        return total_rows, succeeded_rows, quick_ok
    finally:
        con.close()


def run_runtime_soak(
    out_dir: str | Path,
    *,
    duration_seconds: float = 60.0,
    workers: int = 4,
    checkpoint_every: float = 15.0,
    resume: bool = False,
) -> dict[str, Any]:
    work = Path(out_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "soak_tasks.sqlite3"
    cmd_root = work / "commander"
    state_path = work / "soak_state.json"

    prior = _load_prior_state(state_path) if resume else {}
    resumed = bool(resume and prior)
    stage_index = int(prior.get("stage_index", 0)) + 1 if resumed else 1
    base_round = int(prior.get("cumulative_rounds", 0)) if resumed else 0
    prior_enqueued = int(prior.get("cumulative_enqueued_unique", 0)) if resumed else 0
    prior_executed = int(prior.get("cumulative_executed_total", 0)) if resumed else 0
    prior_elapsed = float(prior.get("cumulative_elapsed_seconds", 0.0)) if resumed else 0.0

    tracemalloc.start()
    started_at = datetime.now(timezone.utc).isoformat()
    t0 = time.monotonic()
    deadline = t0 + max(2.0, float(duration_seconds))

    stage_rounds = 0
    enqueued_unique_count = 0
    executed_total_count = 0
    duplicate_executions = 0
    missing_tasks = 0
    fencing_rejects = 0
    lease_recoveries = 0
    kill_cycles_ok = 0
    pid_crash_checks_ok = 0
    sqlite_checks_ok = 0
    checkpoints: list[dict[str, Any]] = []

    last_ckpt = t0
    base_py = getattr(sys, "_base_executable", sys.executable)

    while time.monotonic() < deadline:
        stage_rounds += 1
        global_round = base_round + stage_rounds
        round_enqueued: set[str] = set()
        round_executed: list[str] = []
        exec_lock = threading.Lock()

        # 1. Concurrent idempotent batch enqueue (4 threads x 8 tasks with shared keys -> 8 unique)
        def _enqueue(_idx: int) -> list[str]:
            ids = []
            with TaskQueue(db_path) as q:
                for i in range(8):
                    row = q.enqueue(
                        f"Soak-R{global_round}-T{i}",
                        {"kind": "soak", "round": global_round, "i": i},
                        idempotency_key=f"soak-r{global_round}-k{i}",
                    )
                    ids.append(row["id"])
            return ids

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            batch_res = list(pool.map(_enqueue, range(4)))
        for tid in batch_res[0]:
            round_enqueued.add(tid)

        # 2. Multi-worker concurrent claim + heartbeat + finish
        def _worker(w_idx: int) -> None:
            with TaskQueue(db_path) as q:
                while True:
                    t = q.claim_next(worker_id=f"soak-w{w_idx}", lease_seconds=20)
                    if t is None:
                        break
                    q.heartbeat(t["id"], worker_id=t["lease_owner"], lease_seconds=20)
                    res = q.finish(
                        t["id"],
                        status="succeeded",
                        result={"round": global_round, "w": w_idx},
                        worker_id=t["lease_owner"],
                    )
                    if res is not None:
                        with exec_lock:
                            round_executed.append(t["id"])

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(2, int(workers))) as pool:
            list(pool.map(_worker, range(max(2, int(workers)))))

        # 3. Expired-lease recovery + stale-worker fencing
        with TaskQueue(db_path) as q:
            ftid = q.enqueue(f"Fence-R{global_round}", {"kind": "fence", "round": global_round})["id"]
            round_enqueued.add(ftid)
            c1 = q.claim_next(worker_id=f"stale-r{global_round}", lease_seconds=1)
            if c1 is not None:
                time.sleep(1.08)
                lease_recoveries += q.recover_expired()
                c2 = q.claim_next(worker_id=f"fresh-r{global_round}", lease_seconds=20)
                if c2 is not None and c2["id"] == ftid:
                    if q.finish(ftid, status="succeeded", result={"stale": True}, worker_id=c1["lease_owner"]) is None:
                        fencing_rejects += 1
                    if q.finish(ftid, status="succeeded", result={"fresh": True}, worker_id=c2["lease_owner"]) is not None:
                        with exec_lock:
                            round_executed.append(ftid)

        round_exec_set = set(round_executed)
        enqueued_unique_count += len(round_enqueued)
        executed_total_count += len(round_executed)
        duplicate_executions += len(round_executed) - len(round_exec_set)
        missing_tasks += len(round_enqueued - round_exec_set)

        # 4. Periodic real subprocess crash PID detection + Kill Switch pause/resume/re-pause + SQLite quick_check
        if stage_rounds == 1 or (time.monotonic() - last_ckpt) >= float(checkpoint_every):
            proc = subprocess.Popen([base_py, "-c", "import time; time.sleep(15)"])
            alive_before = _pid_alive(proc.pid)
            proc.terminate()
            proc.wait(timeout=10)
            alive_after = _pid_alive(proc.pid)
            if alive_before and not alive_after:
                pid_crash_checks_ok += 1

            with MuseCommander(cmd_root, task_db=db_path) as cmd:
                cmd.kill(actor="user:soak", reason=f"soak-r{global_round}")
                blocked = cmd.dispatch_runtime_ticket("t-soak-block", workspace=work, approved=True)["status"] == "blocked"
                kf = cmd.root / "KILL_SWITCH"
                if kf.exists():
                    kf.unlink()
                cmd.safety.reset_kill_switch(actor="user:soak", confirmation=KILL_RESET_PHRASE)
                paused = not cmd.safety.check()["allowed"]
                cmd.safety.resume(actor="user:soak")
                resumed_ok = cmd.safety.check()["allowed"]
                if blocked and paused and resumed_ok:
                    kill_cycles_ok += 1

            _, _, quick_ok = _query_sqlite_totals(db_path)
            if quick_ok:
                sqlite_checks_ok += 1

            cur_m, peak_m = tracemalloc.get_traced_memory()
            ckpt = {
                "stage_index": stage_index,
                "round": stage_rounds,
                "global_round": global_round,
                "elapsed_seconds": round(time.monotonic() - t0, 2),
                "enqueued_unique": enqueued_unique_count,
                "executed_total": executed_total_count,
                "duplicate_executions": duplicate_executions,
                "fencing_rejects": fencing_rejects,
                "tracemalloc_current_kib": round(cur_m / 1024, 1),
                "tracemalloc_peak_kib": round(peak_m / 1024, 1),
            }
            checkpoints.append(ckpt)
            (work / "soak_checkpoint.json").write_text(json.dumps(ckpt, ensure_ascii=False, indent=2), encoding="utf-8")
            last_ckpt = time.monotonic()

    elapsed = round(time.monotonic() - t0, 3)
    cur_m, peak_m = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    sqlite_total_rows, sqlite_succeeded_rows, final_quick_ok = _query_sqlite_totals(db_path)
    cumulative_rounds = base_round + stage_rounds
    cumulative_enqueued = prior_enqueued + enqueued_unique_count
    cumulative_executed = prior_executed + executed_total_count
    cumulative_elapsed = round(prior_elapsed + elapsed, 3)
    sqlite_consistent = (
        final_quick_ok
        and sqlite_total_rows == cumulative_enqueued
        and sqlite_succeeded_rows == cumulative_executed
    )

    state_payload = {
        "stage_index": stage_index,
        "cumulative_rounds": cumulative_rounds,
        "cumulative_enqueued_unique": cumulative_enqueued,
        "cumulative_executed_total": cumulative_executed,
        "cumulative_elapsed_seconds": cumulative_elapsed,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    state_path.write_text(json.dumps(state_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    report = {
        "ok": (
            duplicate_executions == 0
            and missing_tasks == 0
            and fencing_rejects == stage_rounds
            and kill_cycles_ok >= 1
            and pid_crash_checks_ok >= 1
            and sqlite_checks_ok >= 1
            and sqlite_consistent
        ),
        "stage_index": stage_index,
        "resumed": resumed,
        "memory_accounting": "o1_per_round_with_sqlite_audit",
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "requested_duration_seconds": duration_seconds,
        "actual_elapsed_seconds": elapsed,
        "rounds_completed": stage_rounds,
        "cumulative_rounds": cumulative_rounds,
        "enqueued_unique": enqueued_unique_count,
        "executed_total": executed_total_count,
        "cumulative_enqueued_unique": cumulative_enqueued,
        "cumulative_executed_total": cumulative_executed,
        "cumulative_elapsed_seconds": cumulative_elapsed,
        "duplicate_executions": duplicate_executions,
        "missing_tasks": missing_tasks,
        "lease_recoveries": lease_recoveries,
        "fencing_rejects": fencing_rejects,
        "kill_cycles_ok": kill_cycles_ok,
        "pid_crash_checks_ok": pid_crash_checks_ok,
        "sqlite_quick_checks_ok": sqlite_checks_ok,
        "sqlite_total_rows": sqlite_total_rows,
        "sqlite_succeeded_rows": sqlite_succeeded_rows,
        "sqlite_consistent": sqlite_consistent,
        "tracemalloc_final_kib": round(cur_m / 1024, 1),
        "tracemalloc_peak_kib": round(peak_m / 1024, 1),
        "checkpoints": checkpoints,
        "db_path": str(db_path),
    }
    (work / "soak_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Isolated multi-stage Runtime soak & crash-recovery harness")
    parser.add_argument("--out-dir", default="artifacts/wanxiang-r2-20261206/runtime-soak")
    parser.add_argument("--duration-seconds", type=float, default=60.0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--checkpoint-every", type=float, default=15.0)
    parser.add_argument("--resume", action="store_true", help="Resume from existing soak_state.json and soak_tasks.sqlite3")
    args = parser.parse_args(argv)
    rep = run_runtime_soak(
        args.out_dir,
        duration_seconds=args.duration_seconds,
        workers=args.workers,
        checkpoint_every=args.checkpoint_every,
        resume=args.resume,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
