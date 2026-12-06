"""Automated tests for the resumable O(1)-accounting Runtime soak harness."""
from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_soak_module():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "muse_runtime_soak.py"
    spec = importlib.util.spec_from_file_location("muse_runtime_soak", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_runtime_soak_o1_accounting_and_multistage_resume(tmp_path: Path) -> None:
    soak = _load_soak_module()
    out_dir = tmp_path / "soak-resume"

    stage1 = soak.run_runtime_soak(out_dir, duration_seconds=2.5, workers=2, checkpoint_every=2.0, resume=False)
    assert stage1["ok"] is True
    assert stage1["stage_index"] == 1
    assert stage1["resumed"] is False
    assert stage1["memory_accounting"] == "o1_per_round_with_sqlite_audit"
    assert stage1["duplicate_executions"] == 0
    assert stage1["missing_tasks"] == 0
    assert stage1["sqlite_consistent"] is True
    assert stage1["sqlite_total_rows"] == stage1["enqueued_unique"]
    assert stage1["sqlite_succeeded_rows"] == stage1["executed_total"]

    stage2 = soak.run_runtime_soak(out_dir, duration_seconds=2.5, workers=2, checkpoint_every=2.0, resume=True)
    assert stage2["ok"] is True
    assert stage2["stage_index"] == 2
    assert stage2["resumed"] is True
    assert stage2["duplicate_executions"] == 0
    assert stage2["missing_tasks"] == 0
    assert stage2["cumulative_rounds"] == stage1["rounds_completed"] + stage2["rounds_completed"]
    assert stage2["cumulative_enqueued_unique"] == stage1["enqueued_unique"] + stage2["enqueued_unique"]
    assert stage2["cumulative_executed_total"] == stage1["executed_total"] + stage2["executed_total"]
    assert stage2["sqlite_consistent"] is True
    assert stage2["sqlite_total_rows"] == stage2["cumulative_enqueued_unique"]
    assert stage2["sqlite_succeeded_rows"] == stage2["cumulative_executed_total"]
