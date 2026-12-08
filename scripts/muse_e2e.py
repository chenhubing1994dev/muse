#!/usr/bin/env python3
"""Muse end-to-end script (``scripts\\muse_e2e.py``, required by QUICK_RULES.md item (2)).

Scope (defined 2026-11-30, AWS Quick): this script exists to cover exactly what
``pytest``/``scripts/muse_smoke.py`` do **not** cover -- real OS process boundaries for
the ``muse-engine`` sidecar (``src/muse_sidecar_main.py``), because QUICK_RULES.md
describes this project as "Tauri 外壳 + muse-engine Python sidecar + ui-prototype 前端"
and the sidecar is what the real Tauri shell spawns as an external child process, not
as an in-process Python call.

* ``muse_smoke.py``'s S4-S8 flows call ``TaskQueue``/``AutonomousSupervisor`` Python
  objects directly in the same process -- useful, but it never actually launches
  ``muse_sidecar_main.py`` as a subprocess the way ``src-tauri/src/sidecar.rs`` does,
  and it never exercises the session-token/launch-nonce environment contract, the
  JSON "ready" stdout event, or clean process shutdown + port release.
* ``muse_sidecar_main.run_self_test()`` already builds a real ``MuseEngine`` and makes
  real HTTP calls against it -- but it does so **in-process** (calling the Python class
  directly), not through a subprocess boundary, and it never tests shutdown/port
  release because the engine never actually exits a child process.

Two independent stages, each with its own bounded timeout; a failure in one does not
skip the other:

  E1  Launch ``python -m muse_sidecar_main --self-test`` as a REAL subprocess (not an
      in-process call) and require exit code 0 and ``{"self_test": "passed"}`` in its
      stdout. This proves the module is correctly invokable the exact way an external
      supervisor (Tauri's sidecar.rs, or a human running the packaged binary) would
      invoke it -- argument parsing, ``python -m`` resolution under the project's own
      ``PYTHONPATH=src`` contract, and the full self-test's 10 checks (health, the
      ten-dimension consciousness API, the symbolic Xuanshu fallback, cookie
      bootstrap, CSP, auth/origin/host rejection, path-traversal rejection) -- all
      running inside that real child process.

  E2  Launch ``python -m muse_sidecar_main --serve --port 0`` as a real subprocess with
      the documented ``MUSE_SESSION_TOKEN``/``MUSE_LAUNCH_NONCE`` environment contract
      (the same one the Tauri shell uses, never passed via argv), wait for its JSON
      "ready" stdout line, then make REAL HTTP calls over an actual socket (not
      ``http.client`` called in-process -- ``urllib.request`` against the real
      127.0.0.1:<port> the child process bound) to confirm the same contract
      (authenticated health OK, unauthenticated 401, cross-origin 403, quick-note
      201). This is new coverage, not a duplicate of E1: it then terminates the
      child process, requires it to exit cleanly within a bounded timeout (escalating
      to ``kill()`` and FAILING the stage if it does not -- QUICK_RULES.md rule 4
      requires "只结束自己启动的进程...用完关闭并确认端口释放"), and finally proves the
      dynamic port was actually released by successfully re-binding a fresh socket to
      it.

Both stages record the real PID they started (QUICK_RULES.md rule 4) and this script
only ever terminates processes it itself spawned -- it never touches any PID it did
not create.

Report: ``reports/muse_e2e_latest.json`` + ``.log`` (deliberately not ``latest.json``/
``latest.log`` or ``run_all_checks_latest.*`` -- those names already belong to other
scripts in this project; see CHANGELOG.md 2026-11-30 for the same reasoning applied to
``run_all_checks.py``).

Exit code 0 only when both stages pass. This script has never been run by the agent
that wrote it (no shell/subprocess execution rights in that session) -- it is, by the
project's own three-state rule (QUICK_RULES.md rule 8), "仅静态确认" until a human or an
agent with real execution rights runs it once and the report lands on disk.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
REPORTS = ROOT / "reports"
SELF_TEST_TIMEOUT = 120
READY_WAIT_TIMEOUT = 20
HTTP_TIMEOUT = 10
TERMINATE_TIMEOUT = 10
KILL_WAIT_TIMEOUT = 5


def _resolve_sidecar_python(executable: str | None = None) -> tuple[str, Path | None]:
    """Resolve a Windows venv launcher (pyvenv.cfg) to its real base interpreter so child PID matches."""
    raw_exe = executable or sys.executable
    if os.name != "nt":
        return raw_exe, None
    source = Path(raw_exe)
    if source.name.casefold() not in {"python.exe", "pythonw.exe"}:
        return raw_exe, None
    candidates = [source.parent / "pyvenv.cfg"]
    if source.parent.name.casefold() in {"scripts", "bin"}:
        candidates.append(source.parent.parent / "pyvenv.cfg")
    cfg_path = next((item for item in candidates if item.is_file() and not item.is_symlink()), None)
    if cfg_path is None:
        return raw_exe, None
    home_raw: str | None = None
    for line in cfg_path.read_text(encoding="utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip().casefold() == "home":
            home_raw = value.strip()
            break
    if not home_raw:
        return raw_exe, None
    base_candidate = Path(home_raw) / source.name
    if not base_candidate.is_file() or base_candidate.is_symlink():
        return raw_exe, None
    site_packages = cfg_path.parent / "Lib" / "site-packages"
    return str(base_candidate.resolve()), (site_packages if site_packages.is_dir() else None)


def _ready_pid_matches(ready: dict[str, Any] | None, expected_pid: int) -> bool:
    if not isinstance(ready, dict):
        return False
    reported = ready.get("pid")
    return isinstance(reported, int) and not isinstance(reported, bool) and reported == expected_pid


def _env(extra_site_packages: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    python_paths = [str(SRC)]
    if extra_site_packages is not None:
        python_paths.append(str(extra_site_packages))
    env["PYTHONPATH"] = os.pathsep.join(python_paths)
    return env


def _last_json_line(text: str) -> dict[str, Any] | None:
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


# --------------------------------------------------------------------------- E1
def stage_self_test() -> dict[str, Any]:
    started = time.time()
    sidecar_python, venv_site = _resolve_sidecar_python()
    cmd = [sidecar_python, "-m", "muse_sidecar_main", "--self-test"]
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), env=_env(venv_site), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=SELF_TEST_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
        rc, out, err, timed_out = proc.returncode, proc.stdout, proc.stderr, False
    except subprocess.TimeoutExpired as exc:
        rc, timed_out = 124, True
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")

    elapsed = round(time.time() - started, 1)
    parsed = _last_json_line(out)
    passed = (not timed_out) and rc == 0 and bool(parsed) and parsed.get("self_test") == "passed"

    return {
        "stage": "E1_self_test_subprocess", "passed": passed, "elapsed_seconds": elapsed,
        "returncode": rc, "timed_out": timed_out, "cmd": cmd,
        "self_test_report": parsed, "stdout_tail": out[-4000:], "stderr_tail": err[-4000:],
    }


# --------------------------------------------------------------------------- E2
def _read_stdout_lines(proc: subprocess.Popen, line_queue: "queue.Queue[str | None]") -> None:
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            line_queue.put(line)
    finally:
        line_queue.put(None)


def _http_request(port: int, method: str, path: str, *, headers: dict[str, str] | None = None,
                   body: dict[str, Any] | None = None) -> tuple[int, dict[str, str], bytes]:
    url = f"http://127.0.0.1:{port}{path}"
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as resp:
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}, exc.read()


def _port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1.0)
        # On POSIX a closed listener can leave accepted connections in TIME_WAIT;
        # SO_REUSEADDR distinguishes that from a process still listening on the port.
        if os.name != "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
            return True
        except OSError:
            if os.name != "nt":
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conn:
                    conn.settimeout(0.5)
                    return conn.connect_ex(("127.0.0.1", port)) != 0
            return False


def stage_serve_lifecycle() -> dict[str, Any]:
    started = time.time()
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:300]})

    token = secrets.token_hex(32)
    nonce = secrets.token_hex(16)
    sidecar_python, venv_site = _resolve_sidecar_python()
    env = _env(venv_site)
    env["MUSE_SESSION_TOKEN"] = token
    env["MUSE_LAUNCH_NONCE"] = nonce

    with tempfile.TemporaryDirectory(prefix="muse-e2e-serve-") as tmp:
        cmd = [sidecar_python, "-m", "muse_sidecar_main", "--serve", "--port", "0", "--data-dir", tmp]
        proc = subprocess.Popen(
            cmd, cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1, stdin=subprocess.DEVNULL,
        )
        pid = proc.pid  # QUICK_RULES.md rule 4: record the PID of every process we start.

        line_queue: "queue.Queue[str | None]" = queue.Queue()
        reader = threading.Thread(target=_read_stdout_lines, args=(proc, line_queue), daemon=True)
        reader.start()

        ready: dict[str, Any] | None = None
        deadline = time.monotonic() + READY_WAIT_TIMEOUT
        while time.monotonic() < deadline and ready is None:
            if proc.poll() is not None:
                break  # process exited before announcing readiness -- a failure, handled below
            try:
                line = line_queue.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                continue
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and parsed.get("event") == "ready":
                ready = parsed

        check("subprocess_announced_ready", ready is not None, ready or "no ready event observed")

        port = ready.get("port") if ready else None
        if port is not None:
            check("ready_reports_own_pid", _ready_pid_matches(ready, pid), f"ready.pid={ready.get('pid')} actual_pid={pid}")

            bearer = {"Authorization": f"Bearer {token}"}
            status, _, raw = _http_request(port, "GET", "/api/v1/health", headers=bearer)
            check("health_authenticated", status == 200, f"HTTP {status} {raw[:200]!r}")

            status, _, store_raw = _http_request(port, "GET", "/api/v1/store-health", headers=bearer)
            try:
                store_payload = json.loads(store_raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                store_payload = {}
            stores = store_payload.get("stores") if isinstance(store_payload, dict) else None
            required_stores = {"feedback", "inspiration", "artifacts", "agents"}
            stores_ok = (
                status == 200
                and store_payload.get("stores_configured") is True
                and store_payload.get("stores_healthy") is True
                and isinstance(stores, dict)
                and required_stores.issubset(stores)
                and all(isinstance(stores[name], dict) and stores[name].get("status") == "healthy" for name in required_stores)
            )
            check("four_required_stores_healthy", stores_ok, f"HTTP {status}; stores={sorted(stores) if isinstance(stores, dict) else 'unavailable'}")

            status, _, agents_raw = _http_request(port, "GET", "/api/v1/agents", headers=bearer)
            try:
                agents_payload = json.loads(agents_raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                agents_payload = {}
            agents_ok = status == 200 and isinstance(agents_payload, dict) and agents_payload.get("registry_configured") is True
            check("agent_registry_endpoint", agents_ok, f"HTTP {status}; registry_configured={agents_payload.get('registry_configured') if isinstance(agents_payload, dict) else None}")

            status, _, _ = _http_request(port, "GET", "/api/v1/health")
            check("health_rejects_unauthenticated", status == 401, f"HTTP {status}")

            status, _, _ = _http_request(
                port, "GET", "/api/v1/health",
                headers={**bearer, "Origin": "https://evil.example"},
            )
            check("health_rejects_cross_origin", status == 403, f"HTTP {status}")

            session_cookie = {"Cookie": f"muse_session={token}"}
            status, _, _ = _http_request(
                port, "POST", "/__muse/quick-note", headers=session_cookie,
                body={"text": "muse_e2e stage E2 round-trip", "tags": ["e2e"]},
            )
            check("quick_note_round_trip", status == 201, f"HTTP {status}")
        else:
            for name in ("ready_reports_own_pid", "health_authenticated", "four_required_stores_healthy",
                         "agent_registry_endpoint", "health_rejects_unauthenticated", "health_rejects_cross_origin",
                         "quick_note_round_trip"):
                check(name, False, "skipped: no ready event / no port")

        # Clean shutdown: QUICK_RULES.md rule 4 -- end only what we started, confirm it actually exits.
        proc.terminate()
        try:
            proc.wait(timeout=TERMINATE_TIMEOUT)
            terminated_cleanly = True
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=KILL_WAIT_TIMEOUT)
            except subprocess.TimeoutExpired:
                pass
            terminated_cleanly = False
        check("clean_shutdown_within_timeout", terminated_cleanly,
              "process did not exit after terminate(); had to kill() it" if not terminated_cleanly else "")

        reader.join(timeout=2)
        stderr_tail = ""
        if proc.stderr is not None:
            try:
                stderr_tail = proc.stderr.read()[-4000:]
            except (OSError, ValueError):
                pass
            proc.stdout.close() if proc.stdout else None
            proc.stderr.close()

        if port is not None:
            # Give the OS a brief moment to actually release the socket before probing.
            released = False
            for _ in range(20):
                if _port_is_free(port):
                    released = True
                    break
                time.sleep(0.25)
            check("port_released_after_shutdown", released, "" if released else f"port {port} still bound after shutdown")
        else:
            check("port_released_after_shutdown", False, "skipped: no port was ever bound")

    elapsed = round(time.time() - started, 1)
    passed = bool(checks) and all(item["ok"] for item in checks)
    return {
        "stage": "E2_serve_lifecycle_subprocess", "passed": passed, "elapsed_seconds": elapsed,
        "pid": pid, "ready_event": ready, "checks": checks, "stderr_tail": stderr_tail,
    }


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    started_wall = datetime.now().astimezone()

    stages = [stage_self_test(), stage_serve_lifecycle()]

    overall_pass = all(s["passed"] for s in stages)
    result = {
        "schema": "muse.muse_e2e.v1",
        "started_at": started_wall.isoformat(),
        "finished_at": datetime.now().astimezone().isoformat(),
        "overall": "PASS" if overall_pass else "FAIL",
        "stages": stages,
    }

    (REPORTS / "muse_e2e_latest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    lines = [f"# Muse end-to-end ({result['finished_at']})", "", f"总体：**{result['overall']}**", ""]
    for stage in stages:
        label = "PASS" if stage["passed"] else "FAIL"
        lines.append(f"## {stage['stage']} — {label} ({stage['elapsed_seconds']}s)")
        if "checks" in stage:
            for c in stage["checks"]:
                lines.append(f"- [{'x' if c['ok'] else ' '}] {c['name']}: {c['detail']}")
        else:
            lines.append(f"- returncode={stage.get('returncode')} timed_out={stage.get('timed_out')}")
            if stage.get("self_test_report"):
                lines.append(f"- self_test_report: {json.dumps(stage['self_test_report'], ensure_ascii=False)}")
        lines.append("")
    (REPORTS / "muse_e2e_latest.log").write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines))
    print(f"完整结果：{(REPORTS / 'muse_e2e_latest.json').relative_to(ROOT)}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
