"""Automated Sidecar port-conflict detection, fallback, and post-release recovery tests."""
from __future__ import annotations

import inspect
import socket
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from muse.status_api import create_status_server


def _start_status_server(ws: Path, *, port: int, token: str):
    sig = inspect.signature(create_status_server)
    cand = {
        "database": ws / "data" / "tasks" / "muse.sqlite3",
        "task_db": ws / "data" / "tasks" / "muse.sqlite3",
        "tasks_db": ws / "data" / "tasks" / "muse.sqlite3",
        "progress_db": ws / "data" / "progress" / "muse.sqlite3",
        "capability_db": ws / "data" / "capabilities" / "muse.sqlite3",
        "bind_host": "127.0.0.1",
        "port": port,
        "token": token,
        "auth_token": token,
        "workspace_root": ws,
        "products_dir": ws / "data" / "products",
        "products_root": ws / "data" / "products",
    }
    res = create_status_server(**{k: v for k, v in cand.items() if k in sig.parameters})
    return res[0] if isinstance(res, tuple) else res


class SidecarPortConflictRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)
        self.token = "port-conflict-recovery-test-token-20261206"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_port_conflict_detected_auto_port_fallback_and_post_release_recovery(self) -> None:
        # 1. Occupy a loopback TCP port to simulate an existing conflicting process
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]

        try:
            # Fixed-port bind on busy_port must fail explicitly with OSError (never silently hang)
            with self.assertRaises(OSError):
                _start_status_server(self.ws, port=busy_port, token=self.token)

            # Ephemeral fallback (port=0) selects a free port cleanly while busy_port is occupied
            fb_srv = _start_status_server(self.ws, port=0, token=self.token)
            fb_port = fb_srv.server_address[1]
            self.assertNotEqual(fb_port, busy_port)
            t = threading.Thread(target=fb_srv.serve_forever, daemon=True)
            t.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{fb_port}/api/v1/health",
                    headers={"Authorization": f"Bearer {self.token}", "Host": f"127.0.0.1:{fb_port}"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    self.assertEqual(resp.status, 200)
            finally:
                fb_srv.shutdown()
                fb_srv.server_close()
        finally:
            blocker.close()

        # 2. After releasing busy_port, Sidecar recovers cleanly on that exact port
        rec_srv = _start_status_server(self.ws, port=busy_port, token=self.token)
        self.assertEqual(rec_srv.server_address[1], busy_port)
        t2 = threading.Thread(target=rec_srv.serve_forever, daemon=True)
        t2.start()
        try:
            req2 = urllib.request.Request(
                f"http://127.0.0.1:{busy_port}/api/v1/health",
                headers={"Authorization": f"Bearer {self.token}", "Host": f"127.0.0.1:{busy_port}"},
            )
            with urllib.request.urlopen(req2, timeout=10) as resp2:
                self.assertEqual(resp2.status, 200)
        finally:
            rec_srv.shutdown()
            rec_srv.server_close()


if __name__ == "__main__":
    unittest.main()
