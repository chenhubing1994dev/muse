"""Tests for scripts/muse_self_improve.py governed self-improvement CLI."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_muse_self_improve_cli_runs_cleanly_in_isolated_state(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    state_dir = tmp_path / "self_improve_state"
    proc = subprocess.run(
        [
            sys.executable,
            str(repo / "scripts" / "muse_self_improve.py"),
            "--workspace",
            str(repo),
            "--state-dir",
            str(state_dir),
            "--mode",
            "all",
            "--json",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["mode"] == "all"
    assert payload["meta_architect"]["read_only"] is True
    assert payload["meta_architect"]["module_count"] > 0
    assert payload["dashboard_overview"]["agent_memory_clean"] is True
    assert payload["control"]["status"] == "active"
