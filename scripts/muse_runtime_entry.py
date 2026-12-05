from __future__ import annotations
import os
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
LOGS = ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)
_LOG = (LOGS / "autonomous-runtime-task.log").open("a", encoding="utf-8", buffering=1)
sys.stdout = _LOG
sys.stderr = _LOG
SITE_PACKAGES = ROOT / ".venv" / "Lib" / "site-packages"
if SITE_PACKAGES.is_dir():
    site.addsitedir(str(SITE_PACKAGES))
sys.path.insert(0, str(ROOT / "src"))
# The background runtime may dispatch only persisted, Commander-approved video Tickets.
# Explicit MUSE_ENABLE_VIDEO_WORKER=0 remains an operator kill switch.
os.environ.setdefault("MUSE_ENABLE_VIDEO_WORKER", "1")

from muse.autonomous_runtime import main

raise SystemExit(main(["run", "--poll-seconds", "5"]))
