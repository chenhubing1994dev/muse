"""Thin governed Adapter for `fast-anything` (Muse Genesis Evolution X · Phase 2).

Design & Governance invariants:
- Never copies upstream source code; invokes only a locally installed pinned binary
  under `<worktree>/.tools/fast-anything/` (or explicit non-global executable path).
- Hard-blocks `go` and `--agent` so external coding agents can never bypass
  MuseCommander, TaskQueue, or ReviewGate, nor incur cloud API costs.
- Enforces `enforce_protected_surfaces` on any target module before `port` / `enable`.
- Treats `enable` as L3 (source mutation): requires explicit human approval metadata
  (never accepts bare `approved=True`).
- Strips credential environment variables from every subprocess and supports
  `FAST_ANYTHING_DISABLE=1` fallback verification.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from muse.capabilities import CapabilityRegistry
from muse.evolution_guard import enforce_protected_surfaces

PINNED_UPSTREAM_REPO = "https://github.com/EL4CTEO/fast-anything"
PINNED_UPSTREAM_VERSION = "1.8.2"
PINNED_UPSTREAM_COMMIT = "27cb75353acedd90265336cb78297d2052f60275"
PINNED_UPSTREAM_LICENSE = "MIT OR Apache-2.0"

ALLOWED_SUBCOMMANDS = frozenset({
    "doctor",
    "status",
    "languages",
    "scan",
    "port",
    "verify",
    "bench",
    "report",
    "enable",
    "disable",
})
FORBIDDEN_SUBCOMMANDS = frozenset({"go"})
FORBIDDEN_FLAGS = frozenset({"--agent", "-a"})
HUMAN_APPROVER_PREFIXES = ("user:", "human:")
_CREDENTIAL_ENV_RE = re.compile(r"(KEY|TOKEN|SECRET|PASS|AUTH|CREDENTIAL|COOKIE)", re.IGNORECASE)


def sanitized_subprocess_env(
    base_env: Mapping[str, str] | None = None,
    *,
    disable_fast_anything: bool = False,
    extra: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return a credential-stripped subprocess environment for safe local runs."""
    source = os.environ if base_env is None else base_env
    cleaned = {
        str(k): str(v)
        for k, v in source.items()
        if not _CREDENTIAL_ENV_RE.search(str(k))
    }
    cleaned["PYTHONUTF8"] = "1"
    cleaned["NO_PROXY"] = "127.0.0.1,localhost,::1"
    if disable_fast_anything:
        cleaned["FAST_ANYTHING_DISABLE"] = "1"
    if extra:
        for k, v in extra.items():
            if _CREDENTIAL_ENV_RE.search(str(k)):
                raise PermissionError(f"refusing to inject credential-like env var: {k}")
            cleaned[str(k)] = str(v)
    return cleaned


def resolve_local_binary(workspace: str | Path) -> Path | None:
    """Locate a locally installed (non-global) fast-anything binary inside the worktree."""
    root = Path(workspace).resolve()
    candidates = [
        root / ".tools" / "fast-anything" / "bin" / "fast-anything.exe",
        root / ".tools" / "fast-anything" / "bin" / "fast-anything",
        root / ".tools" / "fast-anything" / "node_modules" / ".bin" / "fast-anything.cmd",
        root / ".tools" / "fast-anything" / "node_modules" / ".bin" / "fast-anything",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


@dataclass(frozen=True)
class CommandResult:
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    parsed_json: Any = None


SubprocessRunner = Callable[[Sequence[str], Path, Mapping[str, str], int], CommandResult]


def _default_runner(
    argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout_seconds: int
) -> CommandResult:
    proc = subprocess.run(
        list(argv),
        cwd=str(cwd),
        env=dict(env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        shell=False,
    )
    parsed = None
    out = proc.stdout.strip()
    if out.startswith("{") or out.startswith("["):
        try:
            parsed = json.loads(out)
        except json.JSONDecodeError:
            parsed = None
    return CommandResult(
        argv=tuple(argv),
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        parsed_json=parsed,
    )


def register_fast_anything_capability(
    registry: CapabilityRegistry,
    *,
    workspace: str | Path,
    executable: str | Path | None = None,
) -> dict[str, Any]:
    """Register `perf.fast_anything` in Muse's existing CapabilityRegistry."""
    resolved = Path(executable).resolve() if executable else resolve_local_binary(workspace)
    is_ready = resolved is not None and resolved.is_file()
    return registry.register(
        capability_id="perf.fast_anything",
        domain="performance",
        name="fast-anything (governed local CLI adapter)",
        description=(
            "Profile pure-CPU hotspots, generate isolated Rust port scaffolds, replay recorded "
            "calls for equivalence, benchmark interleaved runs, and toggle reversible Rust ports."
        ),
        status="ready" if is_ready else "missing",
        executable=str(resolved) if is_ready else None,
        capabilities=(
            "perf.scan",
            "perf.port",
            "perf.verify",
            "perf.bench",
            "perf.report",
            "perf.enable",
            "perf.disable",
        ),
        requirements=("rust>=1.88", "msvc_build_tools_on_windows"),
        trust="local_tool" if is_ready else "unverified",
        license=PINNED_UPSTREAM_LICENSE,
        version=PINNED_UPSTREAM_VERSION,
        metadata={
            "upstream_repo": PINNED_UPSTREAM_REPO,
            "pinned_commit_sha": PINNED_UPSTREAM_COMMIT,
            "blocked_subcommands": sorted(FORBIDDEN_SUBCOMMANDS),
            "blocked_flags": sorted(FORBIDDEN_FLAGS),
            "install_policy": "local_only_no_global",
        },
    )


class FastAnythingAdapter:
    """Governed Muse wrapper over a locally installed pinned `fast-anything` binary."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        executable: str | Path | None = None,
        runner: SubprocessRunner | None = None,
        timeout_seconds: int = 180,
    ) -> None:
        self.workspace = Path(workspace).resolve(strict=True)
        self.executable = Path(executable).resolve() if executable else resolve_local_binary(self.workspace)
        self._runner = runner or _default_runner
        self.timeout_seconds = max(1, int(timeout_seconds))

    def is_available(self) -> bool:
        return self.executable is not None and self.executable.is_file()

    @staticmethod
    def _validate_subcommand_and_args(subcommand: str, args: Sequence[str]) -> None:
        sub = subcommand.strip().lower()
        if sub in FORBIDDEN_SUBCOMMANDS:
            raise PermissionError(
                f"fast-anything subcommand {sub!r} is forbidden: external agents may not bypass MuseCommander"
            )
        if sub not in ALLOWED_SUBCOMMANDS:
            raise ValueError(f"unsupported fast-anything subcommand: {sub!r}")
        for arg in args:
            token = str(arg).strip()
            if token in FORBIDDEN_FLAGS or token.startswith("--agent="):
                raise PermissionError(
                    "fast-anything --agent flag is forbidden: Rust ports must be written by Muse Builder"
                )

    @staticmethod
    def _validate_target_module(target_rel_path: str | None) -> None:
        if not target_rel_path:
            return
        rel = str(target_rel_path).replace("\\", "/").strip()
        if not rel:
            return
        enforce_protected_surfaces([{"path": rel}])

    @staticmethod
    def _validate_enable_approval(approval: Any) -> dict[str, str]:
        if isinstance(approval, bool) or not isinstance(approval, Mapping):
            raise PermissionError(
                "enable modifies source files (L3) and requires an explicit human approval record; "
                "boolean approved=True is rejected"
            )
        approver = str(approval.get("approved_by") or "").strip()
        ticket_id = str(approval.get("ticket_id") or "").strip()
        diff_sha = str(approval.get("diff_sha256") or "").strip()
        if not approver.startswith(HUMAN_APPROVER_PREFIXES):
            raise PermissionError("enable approver must be an explicit human identity (user:/human:)")
        if not ticket_id:
            raise PermissionError("enable approval must bind a non-empty ticket_id")
        if not re.fullmatch(r"[0-9a-f]{64}", diff_sha):
            raise PermissionError("enable approval must bind a 64-hex SHA-256 diff_sha256")
        return {"approved_by": approver, "ticket_id": ticket_id, "diff_sha256": diff_sha}

    def run(
        self,
        subcommand: str,
        args: Sequence[str] = (),
        *,
        target_module: str | None = None,
        approval: Any = None,
        json_output: bool = True,
        disable_fast_anything: bool = False,
    ) -> CommandResult:
        self._validate_subcommand_and_args(subcommand, args)
        self._validate_target_module(target_module)
        sub = subcommand.strip().lower()
        if sub == "enable":
            self._validate_enable_approval(approval)
        if not self.is_available():
            raise FileNotFoundError(
                f"local fast-anything binary not installed under {self.workspace / '.tools' / 'fast-anything'} "
                f"(awaiting PERM-02 approval for pinned v{PINNED_UPSTREAM_VERSION} / {PINNED_UPSTREAM_COMMIT[:12]})"
            )
        argv: list[str] = [str(self.executable), sub]
        if json_output and "--json" not in args and sub not in {"enable", "disable"}:
            argv.append("--json")
        argv.extend(str(a) for a in args)
        env = sanitized_subprocess_env(disable_fast_anything=disable_fast_anything)
        return self._runner(argv, self.workspace, env, self.timeout_seconds)

    def doctor(self) -> CommandResult:
        return self.run("doctor", json_output=True)

    def status(self) -> CommandResult:
        return self.run("status", json_output=True)

    def scan(self, workload_argv: Sequence[str]) -> CommandResult:
        if not workload_argv:
            raise ValueError("workload_argv is required for fast-anything scan")
        return self.run("scan", ["--", *workload_argv], json_output=True)

    def port(self, candidate_id: str, *, target_module: str) -> CommandResult:
        if not candidate_id.strip():
            raise ValueError("candidate_id is required")
        return self.run("port", [candidate_id.strip()], target_module=target_module, json_output=True)

    def verify(self, candidate_id: str | None = None) -> CommandResult:
        args = [candidate_id.strip()] if candidate_id and candidate_id.strip() else []
        return self.run("verify", args, json_output=True)

    def bench(self, *, runs: int = 5) -> CommandResult:
        n = max(1, min(int(runs), 50))
        return self.run("bench", ["--runs", str(n)], json_output=True)

    def report(self) -> CommandResult:
        return self.run("report", json_output=True)

    def enable(self, candidate_id: str, *, target_module: str, approval: Any) -> CommandResult:
        if not candidate_id.strip():
            raise ValueError("candidate_id is required")
        return self.run(
            "enable",
            [candidate_id.strip()],
            target_module=target_module,
            approval=approval,
            json_output=False,
        )

    def disable(self, candidate_id: str) -> CommandResult:
        if not candidate_id.strip():
            raise ValueError("candidate_id is required")
        return self.run("disable", [candidate_id.strip()], json_output=False)
