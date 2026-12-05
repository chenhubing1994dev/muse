#!/usr/bin/env python3
"""Optional one-shot-started diagnostic watcher (lets an agent request a diagnostic run).

Started once by the human (``start_diag_watcher.bat``). It polls for two fixed flag
files; when either appears it deletes it and runs exactly one fixed command for that
flag, with the current interpreter:

* ``reports/diag_request.flag``       -> ``scripts/diag_auto.py``      (AC probe matrix)
* ``reports/full_check_request.flag`` -> ``scripts/run_all_checks.py`` (py_compile + Rust
  crate check + pytest baseline + ui-prototype build + muse_e2e; see that script's own
  docstring for its five independent steps)

Neither flag's content is ever read: no command, argument or path comes from the flag
file, so the watcher cannot be used to run arbitrary code -- only these two fixed
scripts. Results land in ``reports/diag_latest.json|md`` and
``reports/qw_smoke/run_all_checks_latest.json|log`` respectively, plus this watcher's
own ``reports/diag_watcher.log``.
Stop with Ctrl+C or by closing the window.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLAG = ROOT / "reports" / "diag_request.flag"
FULL_CHECK_FLAG = ROOT / "reports" / "full_check_request.flag"
LOCK = ROOT / "reports" / "diag_watcher.lock"
LOG = ROOT / "reports" / "diag_watcher.log"


def log(line: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().astimezone().isoformat()} {line}\n")
    print(line, flush=True)


def _run_diag_auto() -> None:
    log("[Muse] request received -> running scripts/diag_auto.py")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")}
    rc = subprocess.run([sys.executable, str(ROOT / "scripts" / "diag_auto.py")], cwd=str(ROOT), env=env,
                        stdin=subprocess.DEVNULL, timeout=1500).returncode
    log(f"[Muse] diagnostic finished rc={rc}")


def _run_all_checks() -> None:
    log("[Muse] full-check request received -> running scripts/run_all_checks.py")
    # run_all_checks.py's own docstring: the *driver* process only needs the standard
    # library (py_compile/subprocess/pathlib/json/shutil); it launches the pytest venv,
    # npm and muse_e2e.py itself, each with its own env. No PYTHONPATH needed here.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    # Generous ceiling: sum of run_all_checks.py's own per-step timeouts (1500s pytest +
    # 600s npm build + 300s muse_e2e + py_compile/rust which are fast) plus headroom.
    rc = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_all_checks.py")], cwd=str(ROOT), env=env,
                        stdin=subprocess.DEVNULL, timeout=3000).returncode
    log(f"[Muse] full check finished rc={rc} "
        f"(see reports/qw_smoke/run_all_checks_latest.json|log)")


def main() -> int:
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        print(f"[Muse] watcher already running (lock: {LOCK}); delete the lock if it is stale.")
        return 3
    os.write(fd, str(os.getpid()).encode("ascii"))
    os.close(fd)
    log(f"[Muse] diag watcher started pid={os.getpid()}; waiting for {FLAG} or {FULL_CHECK_FLAG}")
    try:
        while True:
            if FLAG.exists():
                FLAG.unlink()
                _run_diag_auto()
            if FULL_CHECK_FLAG.exists():
                FULL_CHECK_FLAG.unlink()
                _run_all_checks()
            time.sleep(3)
    except KeyboardInterrupt:
        log("[Muse] watcher stopped by user")
    finally:
        LOCK.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
