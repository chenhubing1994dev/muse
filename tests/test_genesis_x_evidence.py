"""Unit tests for scripts/genesis_x_evidence.py."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "genesis_x_evidence.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("genesis_x_evidence", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _init_temp_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@muse.local"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Muse Test"], check=True)
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "a.py"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "init"], check=True, capture_output=True)
    return repo


def test_generate_and_verify_evidence_for_modified_and_new_files(tmp_path: Path) -> None:
    mod = _load_module()
    repo = _init_temp_repo(tmp_path)
    (repo / "a.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "b.py").write_text("y = 3\n", encoding="utf-8")

    doc = mod.generate_evidence(
        repo,
        ticket_id="GX-TEST-01",
        reason="unit test evidence generation",
        test_evidence="pytest 1 passed",
    )
    assert doc["ticket_id"] == "GX-TEST-01"
    assert doc["review_evidence"] == "独立审查未完成"
    assert doc["files_count"] == 2
    by_path = {f["path"]: f for f in doc["files"]}
    assert by_path["a.py"]["tracked_in_base"] is True
    assert by_path["a.py"]["original_sha256"] != by_path["a.py"]["candidate_sha256"]
    assert by_path["b.py"]["tracked_in_base"] is False
    assert by_path["b.py"]["original_sha256"] is None
    assert by_path["b.py"]["candidate_sha256"] is not None

    out = tmp_path / "evidence.json"
    out.write_text(json.dumps(doc), encoding="utf-8")
    ok, mismatches = mod.verify_evidence(out)
    assert ok is True
    assert mismatches == []

    # Mutate file after evidence generation -> verify must fail closed
    (repo / "a.py").write_text("x = 999\n", encoding="utf-8")
    ok2, mismatches2 = mod.verify_evidence(out)
    assert ok2 is False
    assert len(mismatches2) == 1
    assert mismatches2[0]["path"] == "a.py"
