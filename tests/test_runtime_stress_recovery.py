"""Isolated stress and crash-recovery tests for TaskQueue leases, fencing, and MuseCommander safety."""
from __future__ import annotations

import concurrent.futures
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from muse.autonomous_runtime import _pid_alive
from muse.muse_commander import MuseCommander
from muse.task_queue import TaskQueue


class RuntimeStressRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)
        self.db = self.ws / "data" / "tasks" / "muse.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_concurrent_enqueue_idempotency_and_multi_worker_exclusive_claim(self) -> None:
        with TaskQueue(self.db) as q:
            q.enqueue("Seed", {"kind": "generic"})

        def enqueue_batch(worker_idx: int) -> list[str]:
            ids = []
            with TaskQueue(self.db) as q:
                for i in range(10):
                    # Shared idempotency keys across threads must deduplicate cleanly
                    row = q.enqueue(
                        f"Task-{i}",
                        {"kind": "generic", "i": i},
                        idempotency_key=f"idem-stress-{i}",
                    )
                    ids.append(row["id"])
            return ids

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(enqueue_batch, range(6)))

        # Every thread must observe the exact same 10 deduplicated IDs
        first = results[0]
        for r in results[1:]:
            self.assertEqual(r, first)

        # Multi-worker concurrent claim must never hand the same ticket to two workers
        claimed_by_worker: list[list[str]] = []

        def claim_loop(w_idx: int) -> list[str]:
            claimed = []
            with TaskQueue(self.db) as q:
                while True:
                    t = q.claim_next(worker_id=f"worker-{w_idx}", lease_seconds=30)
                    if t is None:
                        break
                    claimed.append(t["id"])
            return claimed

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            claimed_by_worker = list(pool.map(claim_loop, range(4)))

        all_claimed = [tid for group in claimed_by_worker for tid in group]
        self.assertEqual(len(all_claimed), len(set(all_claimed)))
        self.assertEqual(len(all_claimed), 11)  # 1 seed + 10 deduplicated

    def test_expired_lease_recovery_and_fencing_blocks_stale_worker(self) -> None:
        with TaskQueue(self.db) as q:
            tid = q.enqueue("Lease fencing task", {"kind": "generic"})["id"]
            claimed1 = q.claim_next(worker_id="worker-old", lease_seconds=1)
            self.assertIsNotNone(claimed1)
            old_owner = claimed1["lease_owner"]

            # Wait for 1s lease to expire, then recover and re-claim by new worker
            time.sleep(1.15)
            recovered = q.recover_expired()
            self.assertGreaterEqual(recovered, 1)

            claimed2 = q.claim_next(worker_id="worker-new", lease_seconds=30)
            self.assertIsNotNone(claimed2)
            self.assertEqual(claimed2["id"], tid)
            new_owner = claimed2["lease_owner"]
            self.assertNotEqual(old_owner, new_owner)

            # Stale worker trying to finish must be rejected by fencing (lease_owner mismatch)
            stale_res = q.finish(tid, status="succeeded", result={"from": "stale"}, worker_id=old_owner)
            self.assertIsNone(stale_res)
            self.assertEqual(q.get(tid)["status"], "running")

            # Active owner succeeds cleanly
            fresh_res = q.finish(tid, status="succeeded", result={"from": "fresh"}, worker_id=new_owner)
            self.assertIsNotNone(fresh_res)
            self.assertEqual(q.get(tid)["status"], "succeeded")

    def test_killed_child_process_pid_detected_dead_and_commander_kill_blocks_new_dispatch(self) -> None:
        # Launch a short isolated sleeping child process, verify alive, kill it, verify _pid_alive is False
        base_py = getattr(sys, "_base_executable", sys.executable)
        proc = subprocess.Popen([base_py, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(_pid_alive(proc.pid))
            proc.terminate()
            proc.wait(timeout=10)
            self.assertFalse(_pid_alive(proc.pid))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

        # Commander kill switch blocks new dispatch; two-step release (reset_kill_switch -> paused -> resume) restores it
        from muse.autonomy_safety import KILL_RESET_PHRASE

        cmd_root = self.ws / "data" / "commander"
        with MuseCommander(cmd_root, task_db=self.db) as cmd:
            cmd.kill(actor="user:owner", reason="stress-kill")
            blocked = cmd.dispatch_runtime_ticket("t-any", workspace=self.ws, approved=True)
            self.assertEqual(blocked["status"], "blocked")
            kill_file = cmd.root / "KILL_SWITCH"
            if kill_file.exists():
                kill_file.unlink()
            cmd.safety.reset_kill_switch(actor="user:owner", confirmation=KILL_RESET_PHRASE)
            self.assertFalse(cmd.safety.check()["allowed"])  # still paused until explicit resume
            cmd.safety.resume(actor="user:owner")
            self.assertTrue(cmd.safety.check()["allowed"])


if __name__ == "__main__":
    unittest.main()
