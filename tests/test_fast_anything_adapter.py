"""Phase 2 tests for the governed fast-anything Adapter and CapabilityRegistry wiring."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import pytest

from muse.capabilities import CapabilityRegistry
from muse.fast_anything_adapter import (
    CommandResult,
    FastAnythingAdapter,
    PINNED_UPSTREAM_COMMIT,
    PINNED_UPSTREAM_LICENSE,
    PINNED_UPSTREAM_VERSION,
    register_fast_anything_capability,
    sanitized_subprocess_env,
)


def _make_fake_binary(tmp_path: Path) -> tuple[Path, Path]:
    ws = tmp_path / "ws"
    bin_dir = ws / ".tools" / "fast-anything" / "bin"
    bin_dir.mkdir(parents=True)
    exe = bin_dir / "fast-anything.exe"
    exe.write_bytes(b"fake-binary")
    return ws, exe


def test_capability_registration_missing_vs_ready(tmp_path: Path) -> None:
    ws = tmp_path / "empty_ws"
    ws.mkdir()
    with CapabilityRegistry(tmp_path / "caps.sqlite3") as reg:
        rec = register_fast_anything_capability(reg, workspace=ws)
        assert rec["capability_id"] == "perf.fast_anything"
        assert rec["status"] == "missing"
        assert rec["license"] == PINNED_UPSTREAM_LICENSE
        assert rec["version"] == PINNED_UPSTREAM_VERSION
        assert rec["metadata"]["pinned_commit_sha"] == PINNED_UPSTREAM_COMMIT

    ws2, exe = _make_fake_binary(tmp_path)
    with CapabilityRegistry(tmp_path / "caps2.sqlite3") as reg2:
        rec2 = register_fast_anything_capability(reg2, workspace=ws2)
        assert rec2["status"] == "ready"
        assert rec2["executable"] == str(exe.resolve())


def test_go_and_agent_flags_hard_blocked(tmp_path: Path) -> None:
    ws, _ = _make_fake_binary(tmp_path)
    adapter = FastAnythingAdapter(ws)

    with pytest.raises(PermissionError, match="forbidden"):
        adapter.run("go", ["--", "python", "app.py"])

    with pytest.raises(PermissionError, match="--agent flag is forbidden"):
        adapter.run("scan", ["--agent", "claude", "--", "python", "app.py"])

    with pytest.raises(PermissionError, match="--agent flag is forbidden"):
        adapter.run("scan", ["--agent=codex", "--", "python", "app.py"])


def test_protected_surface_blocked_for_port_and_enable(tmp_path: Path) -> None:
    ws, _ = _make_fake_binary(tmp_path)
    adapter = FastAnythingAdapter(ws)
    valid_approval = {
        "approved_by": "user:owner",
        "ticket_id": "GX-P2-ENABLE-1",
        "diff_sha256": "a" * 64,
    }

    with pytest.raises(PermissionError):
        adapter.port("fn-1", target_module="src/muse/review_gate.py")

    with pytest.raises(PermissionError):
        adapter.enable("fn-1", target_module="src/muse/task_queue.py", approval=valid_approval)


def test_enable_requires_explicit_human_approval(tmp_path: Path) -> None:
    ws, _ = _make_fake_binary(tmp_path)
    calls: list[tuple[Sequence[str], Mapping[str, str]]] = []

    def _fake_runner(
        argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int
    ) -> CommandResult:
        calls.append((argv, env))
        return CommandResult(tuple(argv), 0, "enabled", "", None)

    adapter = FastAnythingAdapter(ws, runner=_fake_runner)

    # Boolean bypass rejected
    with pytest.raises(PermissionError, match="boolean approved=True is rejected"):
        adapter.enable("fn-1", target_module="src/muse/video_hyperfusion_engine.py", approval=True)

    # Non-human approver rejected
    with pytest.raises(PermissionError, match="explicit human identity"):
        adapter.enable(
            "fn-1",
            target_module="src/muse/video_hyperfusion_engine.py",
            approval={"approved_by": "builder:bot", "ticket_id": "T1", "diff_sha256": "b" * 64},
        )

    # Valid human approval succeeds
    res = adapter.enable(
        "fn-1",
        target_module="src/muse/video_hyperfusion_engine.py",
        approval={"approved_by": "user:owner", "ticket_id": "GX-P2-1", "diff_sha256": "c" * 64},
    )
    assert res.returncode == 0
    assert len(calls) == 1
    assert list(calls[0][0][1:3]) == ["enable", "fn-1"]


def test_sanitized_env_strips_credentials_and_supports_disable_toggle() -> None:
    env = sanitized_subprocess_env(
        {
            "PATH": "C:\\Windows",
            "OPENAI_API_KEY": "sk-secret",
            "GITHUB_TOKEN": "ghp_secret",
            "MY_SAFE_VAR": "ok",
        },
        disable_fast_anything=True,
    )
    assert "OPENAI_API_KEY" not in env
    assert "GITHUB_TOKEN" not in env
    assert env["MY_SAFE_VAR"] == "ok"
    assert env["FAST_ANYTHING_DISABLE"] == "1"
    assert env["PYTHONUTF8"] == "1"


def test_scan_and_bench_pass_json_flag_and_missing_binary_raises(tmp_path: Path) -> None:
    ws_empty = tmp_path / "no_bin"
    ws_empty.mkdir()
    missing_adapter = FastAnythingAdapter(ws_empty)
    assert missing_adapter.is_available() is False
    with pytest.raises(FileNotFoundError, match="PERM-02"):
        missing_adapter.doctor()

    ws, _ = _make_fake_binary(tmp_path)
    recorded: list[tuple[str, ...]] = []

    def _runner(
        argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int
    ) -> CommandResult:
        recorded.append(tuple(argv))
        payload = json.dumps({"ok": True, "candidates": []})
        return CommandResult(tuple(argv), 0, payload, "", json.loads(payload))

    adapter = FastAnythingAdapter(ws, runner=_runner)
    res = adapter.scan(["python", "scripts/muse_cpu_workload.py"])
    assert res.parsed_json == {"ok": True, "candidates": []}
    assert "--json" in recorded[0]
    assert recorded[0][-3:] == ("--", "python", "scripts/muse_cpu_workload.py")
