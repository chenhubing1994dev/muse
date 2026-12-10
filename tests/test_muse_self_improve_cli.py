"""Tests for scripts/muse_self_improve.py governed self-improvement CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def _run_cli(repo: Path, state_dir: Path, mode: str) -> dict:
    proc = subprocess.run(
        [
            sys.executable,
            str(repo / "scripts" / "muse_self_improve.py"),
            "--workspace",
            str(repo),
            "--state-dir",
            str(state_dir),
            "--mode",
            mode,
            "--json",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_muse_self_improve_cli_runs_cleanly_in_isolated_state(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    payload = _run_cli(repo, tmp_path / "self_improve_state", "all")
    assert payload["mode"] == "all"
    assert payload["meta_architect"]["read_only"] is True
    assert payload["meta_architect"]["module_count"] > 0
    assert payload["sql_hotspot_scan"]["read_only"] is True
    assert payload["sql_hotspot_scan"]["scanned_files"] > 0
    assert payload["benchmark"]["ass_chars"] > 0
    assert len(payload["benchmark"]["ass_sha256"]) == 16
    assert payload["dashboard_overview"]["agent_memory_clean"] is True
    assert payload["control"]["status"] == "active"


def test_muse_self_improve_cli_benchmark_mode_is_deterministic(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    p1 = _run_cli(repo, tmp_path / "bench_1", "benchmark")
    p2 = _run_cli(repo, tmp_path / "bench_2", "benchmark")
    assert p1["benchmark"]["ass_sha256"] == p2["benchmark"]["ass_sha256"]
    assert p1["benchmark"]["split_lines_count"] == p2["benchmark"]["split_lines_count"]
    assert p1["benchmark"]["cuts_detected"] == p2["benchmark"]["cuts_detected"]


def test_muse_self_improve_cli_evolve_mode_creates_waiting_approval_tickets(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    state_dir = tmp_path / "evolve_state"
    payload = _run_cli(repo, state_dir, "evolve")
    assert payload["mode"] == "evolve"
    disc = payload["evolution_discovery"]
    assert disc["human_approval_required"] is True
    assert disc["candidate_count"] >= 1
    assert disc["knowledge_node_id"]
    # Tickets must be queued for human approval, never auto-approved or applied
    scheduled = disc["scheduled"]
    assert len(scheduled.get("scheduled", [])) >= 1
    for t in scheduled["scheduled"]:
        assert t["ticket_status"] == "waiting_approval"
    assert (state_dir / "research_knowledge.sqlite3").is_file()

def test_muse_self_improve_cli_dna_mode_registers_verified_capabilities(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    payload = _run_cli(repo, tmp_path / "dna_state", "dna")
    assert payload["mode"] == "dna"
    assert payload["capability_dna"]["count"] >= 1
    assert "muse-video-hyperfusion-cpu" in payload["capability_dna"]["ids"]
    assert payload["capability_dna"]["dependency_audit"]["ok"] is True

def test_muse_self_improve_cli_guard_mode_passes(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    payload = _run_cli(repo, tmp_path / "guard_state", "guard")
    assert payload["mode"] == "guard"
    assert payload["guard"]["passed"] is True
    assert payload["guard"]["checks"]["benchmark_deterministic"] is True
def test_muse_self_improve_cli_report_mode(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    payload = _run_cli(repo, tmp_path / "report_state", "report")
    assert payload["mode"] == "report"
    report = payload["report"]
    assert isinstance(report["rounds"], list)
    assert report["live_guard"]["passed"] is True
    assert report["live_guard"]["checks"]["benchmark_deterministic"] is True
def test_muse_self_improve_cli_report_markdown(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    env = {
        k: v
        for k, v in os.environ.items()
        if not any(tok in k.upper() for tok in ("KEY", "TOKEN", "SECRET", "PASS", "AUTH", "CREDENTIAL", "COOKIE"))
    }
    env["PYTHONPATH"] = str(repo / "src")
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            str(repo / "scripts" / "muse_self_improve.py"),
            "--workspace",
            str(repo),
            "--state-dir",
            str(tmp_path / "report_md_state"),
            "--mode",
            "report",
            "--markdown",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    assert "# Muse Genesis Evolution X — Cross-Round Trend Report" in proc.stdout
    assert "| Round | Evidence File | OK | Focus |" in proc.stdout
    assert "SQL actionable hotspots" in proc.stdout
    assert "## Top Largest Modules" in proc.stdout


def test_muse_self_improve_sql_scanner_ignores_iter_only_queries(tmp_path: Path) -> None:
    import sys

    repo = Path(__file__).resolve().parents[1]
    scripts_dir = str(repo / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import muse_self_improve

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "sample.py").write_text(
        "def ok_iter(con):\n"
        "    for row in con.execute('SELECT id FROM items').fetchall():\n"
        "        pass\n\n"
        "def bad_body(con, ids):\n"
        "    for item_id in ids:\n"
        "        con.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()\n",
        encoding="utf-8",
    )
    res = muse_self_improve.scan_sql_n_plus_one_hotspots(pkg)
    assert res["filtered_iter_queries"] == 1
    assert res["actionable_count"] == 1
    assert res["top_hotspots"][0]["function"] == "bad_body"
