#!/usr/bin/env python3
"""Rust crate verification stage for diag_auto (muse-skill-core, Slice 1).

Runs ``cargo fmt --check``, ``cargo clippy -- -D warnings`` and ``cargo test`` against
every manifest listed in ``CRATE_MANIFESTS`` with a fixed, non-shell argv (no user input
ever reaches the command line). Mirrors the existing ``diag_unit_stage.py`` contract:

* a missing ``cargo`` binary is an honest environment gap -> ``SKIPPED_ENV``. This does
  NOT fail the overall diagnostic run, the same treatment the existing nvidia-smi probe
  (AC-093 / L5.M1) already gets. A skip is never recorded as a pass.
* any other non-zero exit code, or a timeout, is ``FAIL`` and must never be reported as
  PASS -- diag_auto.py folds this into its own ``ok`` computation.
* ``verified`` (top-level bool, also per-crate) is ``True`` **only** when the command
  actually ran to completion with a real PASS. It is always ``False`` for
  ``SKIPPED_ENV`` and for ``FAIL``. Callers/docs must branch on ``verified``, never on
  ``overall in ("PASS", "SKIPPED_ENV")`` alone, when they mean to claim "this code has
  been compiled and tested" -- that distinction is the whole point of this field, so a
  missing toolchain can never be read back as "verification passed".

Per-command timeout defaults to 900s (``MUSE_DIAG_RUST_TIMEOUT`` env var overrides it).
900s, not 600s, because the *first* ``cargo clippy``/``cargo test`` invocation against a
crate using ``rusqlite`` with the ``bundled`` feature compiles SQLite's C amalgamation
from source in addition to the Rust dependency graph; on a modest multi-core CPU in
debug profile that first build has enough headroom risk to justify more margin.
Subsequent runs reuse the ``target/`` build cache and are far faster; the timeout only
needs to cover the worst case (first build), not the typical case.

When the result is not a clean PASS, ``failure_category`` names *why*, distinguishing:
``missing_cargo`` (top-level only) / ``missing_cargo_component`` (cargo present but the
``fmt``/``clippy`` rustup component isn't installed) / ``missing_c_compiler`` (the
output looks like a real compile failure and no C/C++ compiler was found on PATH --
rusqlite's ``bundled`` feature needs one to build SQLite) / ``compile_failed`` (looks
like a compile failure but a compiler *was* found, so the defect is probably in the
Rust source) / ``test_failed`` (compiled fine, assertions failed) /
``fmt_check_failed`` (only ``cargo fmt --check`` found formatting diffs -- not a
compile/test problem) / ``timeout`` / ``unclassified_failure`` (the heuristics below
could not confidently categorize it; read the raw output).

The compiler probe is read-only (``shutil.which``, equivalent to ``where cl`` /
``where gcc``) -- it never installs or invokes a compiler, and its absence from PATH is
not conclusive (MSVC's ``cl.exe`` is normally only on PATH inside a "Developer Command
Prompt"), so ``missing_c_compiler`` is reported as a plausible explanation, not a
certainty; the raw output is always included so a human can confirm.

This stage is purely additive: it does not touch the Python unit-test stage, the probe
matrix, or any existing AC. A new Rust crate registers by adding its manifest path to
``CRATE_MANIFESTS`` below -- no other file needs to change for that.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Additive on purpose: register a new Rust crate here, nothing else needs to change.
CRATE_MANIFESTS: tuple[Path, ...] = (
    ROOT / "crates" / "muse-skill-core" / "Cargo.toml",
)
PER_COMMAND_TIMEOUT = int(os.environ.get("MUSE_DIAG_RUST_TIMEOUT", "900"))
# 2026-12-01 (AWS Quick, batch 20261201-03): N3 mitigation attempt, UNVERIFIED on a real
# Windows machine -- this sandbox cannot run cargo at all, so this is L1 reasoning, not
# a reproduced-and-retested fix like the two fixes earlier this same day.
#
# Real 2026-12-01 13:42-13:51 full_check run observed `cargo test` failing with
# `Os { code: 5, kind: PermissionDenied, message: "拒绝访问。" }` while creating files under
# <MUSE_ROOT>\crates\muse-skill-core\target\debug\build\...\out\ -- this matches the
# "<MUSE_ROOT> carries a Mandatory Label\Low Mandatory Level integrity tag" root cause
# already documented in QUICK_RULES.md/PROGRESS.md for the unrelated venv/esbuild issue.
# CARGO_TARGET_DIR redirects cargo's entire build output tree outside the project, to the
# OS temp directory (generic, cross-platform, NOT part of this project's own ACL/label --
# unlike D:\venvs\muse_dev, which is Windows-specific and already an approved exception for
# Python venvs only, not Rust); this never touches any ACL or integrity label itself, it
# only changes where cargo decides to write. If the real root cause is something else
# (e.g. an EDR policy keyed on the cargo/rustc executable itself rather than the target
# path), this will NOT fix it -- the next real full_check run is the only way to know.
MUSE_DIAG_RUST_TARGET_DIR = os.environ.get(
    "MUSE_DIAG_RUST_TARGET_DIR", str(Path(tempfile.gettempdir()) / "muse-cargo-target"),
)

# Heuristic text markers used only to *explain* an already-failed run; they never decide
# PASS/FAIL themselves (that is always the real subprocess return code).
_COMPONENT_MISSING_MARKERS = (
    "no such subcommand",
    "is not installed for the toolchain",
    "error: 'rustfmt' is not installed",
    "error: 'clippy' is not installed",
    "error: 'cargo-clippy' is not installed",
)
_COMPILE_ERROR_MARKERS = (
    "error[e",  # matched lowercase against a lowercased haystack, e.g. error[E0433]
    "could not compile",
    "error: linking with",
    "fatal error",
)
_TEST_FAIL_RE = re.compile(r"\.\.\. FAILED|test result: FAILED", re.IGNORECASE)


def probe_toolchain() -> dict[str, Any]:
    """Read-only PATH probe (``shutil.which``, i.e. ``where cl`` / ``where gcc`` /
    ``where cc``). Never installs or runs anything; absence from PATH is informative,
    not conclusive (MSVC's cl.exe is often only reachable from a Developer Command
    Prompt that sets up PATH itself)."""
    return {
        "cargo": shutil.which("cargo"),
        "cl": shutil.which("cl") or shutil.which("cl.exe"),
        "gcc": shutil.which("gcc"),
        "cc": shutil.which("cc"),
    }


def _run(cargo: str, args: list[str], manifest: Path, *, target_dir: str) -> dict[str, Any]:
    # ``--manifest-path`` must come *before* any ``--`` separator: everything after
    # ``--`` is forwarded to clippy-driver/rustc, so a trailing ``--manifest-path``
    # would be swallowed and cargo would fall back to cwd (the repo root), where there
    # is no Cargo.toml. ``fmt``/``test`` have no ``--`` so their argv is unchanged.
    manifest_args = ["--manifest-path", str(manifest)]
    if "--" in args:
        split = args.index("--")
        cmd = [cargo, *args[:split], *manifest_args, *args[split:]]
    else:
        cmd = [cargo, *args, *manifest_args]
    started = time.time()
    env = {**os.environ, "CARGO_TARGET_DIR": target_dir}
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=PER_COMMAND_TIMEOUT, stdin=subprocess.DEVNULL,
            env=env,
        )
        return {
            "cmd": cmd, "returncode": proc.returncode, "stdout": proc.stdout[-8000:],
            "stderr": proc.stderr[-8000:], "elapsed_seconds": round(time.time() - started, 1),
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")
        return {
            "cmd": cmd, "returncode": 124, "stdout": out[-8000:], "stderr": err[-8000:],
            "elapsed_seconds": round(time.time() - started, 1), "timed_out": True,
        }


def _combined_text(stages: dict[str, dict[str, Any]]) -> str:
    return "\n".join(f"{s.get('stdout', '')}\n{s.get('stderr', '')}" for s in stages.values())


def classify_failure(toolchain: dict[str, Any], stages: dict[str, dict[str, Any]]) -> tuple[str, str]:
    """Return ``(failure_category, human_reason)`` for a crate that did not pass all
    three stages. Order matters: timeout masks everything else (the process was killed
    mid-way, so its partial output proves nothing); a missing rustup component is
    checked next because it produces compile-error-shaped text without being one."""
    for name, stage in stages.items():
        if stage.get("timed_out"):
            return "timeout", f"{name} 命令超时（>{PER_COMMAND_TIMEOUT}s 未结束，已终止）。"

    # 2026-12-01 bugfix (AWS Quick, batch 20261201-02): the OLD code combined every
    # stage's stdout+stderr into one blob before searching for a "missing rustup
    # component" marker. fmt/clippy fail near-instantly (<1s) when the component is
    # missing, which is a real, separate finding from `cargo test` actually compiling
    # and running (it can take many seconds) and then genuinely failing (return code
    # 101, the standard Rust "test harness reported failures" exit code) -- but
    # because the combined-blob search matched the fmt/clippy-only marker text, the
    # WHOLE crate got misclassified as "missing_cargo_component" and the real test
    # failure was silently swallowed; nobody would ever see it without manually
    # running `cargo test`. Reproduced by inspection of a real run_all_checks.py
    # output from 2026-12-01 13:18-13:27 (fmt rc=1 0.3s, clippy rc=1 0.3s, test
    # rc=101 16.6s -- test plainly ran to completion and failed on its own).
    # Fix: check the test stage's OWN output independently first. A test stage that
    # ran and returned non-zero WITHOUT a component-missing marker in its own output
    # is reported as test_failed even when fmt/clippy separately show a
    # missing-component marker; both reasons are then surfaced together.
    test_stage = stages.get("test")
    if test_stage is not None and test_stage.get("returncode") not in (0, None):
        test_text = f"{test_stage.get('stdout', '')}\n{test_stage.get('stderr', '')}".lower()
        has_compile_error = any(marker in test_text for marker in _COMPILE_ERROR_MARKERS)
        if not has_compile_error and not any(marker in test_text for marker in _COMPONENT_MISSING_MARKERS):
            other_markers = [
                name for name, stage in stages.items()
                if name != "test" and stage.get("returncode") not in (0, None)
                and any(marker in f"{stage.get('stdout', '')}\n{stage.get('stderr', '')}".lower()
                        for marker in _COMPONENT_MISSING_MARKERS)
            ]
            reason = ("代码编译通过，但 `cargo test` 本身返回了非零退出码（真实的测试失败/panic，不是环境问题）；"
                      "请看下方完整输出定位具体失败的用例。")
            if other_markers:
                reason += (f"（注意：{'/'.join(other_markers)} 阶段另外缺 rustup 组件，这是第二个独立问题，"
                           "与测试失败无关，两个问题都需处理）。")
            return "test_failed", reason

    combined = _combined_text(stages)
    lower = combined.lower()

    if any(marker in lower for marker in _COMPONENT_MISSING_MARKERS):
        return (
            "missing_cargo_component",
            "cargo 本身存在，但 fmt/clippy 所需的 rustup 组件似乎未安装（不是代码缺陷）。"
            "可能需要 `rustup component add clippy rustfmt`（本脚本不会自动安装任何东西，"
            "这只是基于错误文本的判断，请对照下方完整输出确认）。",
        )

    if any(marker in lower for marker in _COMPILE_ERROR_MARKERS):
        have_c_compiler = bool(toolchain.get("cl") or toolchain.get("gcc") or toolchain.get("cc"))
        if not have_c_compiler:
            return (
                "missing_c_compiler",
                "输出看起来是编译失败，且 PATH 中没有找到 cl.exe / gcc / cc：rusqlite 的 bundled "
                "SQLite 需要本机 C/C++ 编译器（MSVC 的 cl.exe 或 MinGW 的 gcc）。这很可能是缺编译器"
                "导致，但只是基于 PATH 探测的推断——MSVC 的 cl.exe 常只在 Developer Command Prompt 里"
                "才在 PATH 上，也可能是 Rust 源码本身的编译错误，请以下方完整输出为准核实。",
            )
        found = ", ".join(k for k in ("cl", "gcc", "cc") if toolchain.get(k))
        return (
            "compile_failed",
            f"输出看起来是编译失败；PATH 中已找到 C/C++ 编译器（{found}），所以缺编译器的可能性较低，"
            "错误大概率在 Rust 源码本身，请看下方完整输出定位。",
        )

    fmt = stages.get("fmt")
    if fmt is not None and fmt.get("returncode") != 0:
        only_fmt_failed = all(name == "fmt" or s.get("returncode") == 0 for name, s in stages.items())
        if only_fmt_failed:
            return (
                "fmt_check_failed",
                "只有 `cargo fmt --check` 未通过（发现未格式化的代码），不是编译或测试错误；"
                "本地运行 `cargo fmt` 后重新检查即可。",
            )

    if _TEST_FAIL_RE.search(combined):
        return (
            "test_failed",
            "代码编译通过，但测试断言未通过（是真实的测试失败，不是环境问题）；"
            "请看下方完整输出定位具体失败的用例。",
        )

    return (
        "unclassified_failure",
        "未通过，但本脚本的启发式规则没能识别出具体原因类别；请直接查看下方完整输出。",
    )


_STALE_OUT_DIR_RE = re.compile(
    r"couldn't find file `[^`]*[/\\]out[/\\][^`]+`.*?could not compile `([A-Za-z0-9_-]+)`",
    re.DOTALL,
)


def _stale_out_dir_packages(stages: dict[str, dict[str, Any]]) -> list[str]:
    pkgs: list[str] = []
    for stage in stages.values():
        if stage.get("returncode") in (0, None):
            continue
        blob = f"{stage.get('stdout', '')}\n{stage.get('stderr', '')}"
        for m in _STALE_OUT_DIR_RE.finditer(blob):
            pkg = m.group(1)
            if pkg not in pkgs:
                pkgs.append(pkg)
    return pkgs


def run_rust_stage() -> dict[str, Any]:
    toolchain = probe_toolchain()

    if toolchain["cargo"] is None:
        return {
            "overall": "SKIPPED_ENV",
            "verified": False,
            "failure_category": "missing_cargo",
            "reason": "缺少 cargo：PATH 中未找到 cargo 可执行文件，Rust crate 验证无法运行"
                      "（这是环境缺失，不是失败，不会拖垮整体诊断，也绝不会被算作通过）。",
            "toolchain_probe": toolchain,
            "crates": [],
        }

    crates: list[dict[str, Any]] = []
    overall_ok = True
    for manifest in CRATE_MANIFESTS:
        if not manifest.is_file():
            crates.append({
                "manifest": str(manifest.relative_to(ROOT)), "overall": "FAIL",
                "verified": False, "failure_category": "manifest_missing",
                "reason": f"manifest not found: {manifest}",
            })
            overall_ok = False
            continue

        fmt = _run(toolchain["cargo"], ["fmt", "--check"], manifest, target_dir=MUSE_DIAG_RUST_TARGET_DIR)
        clippy = _run(toolchain["cargo"], ["clippy", "--all-targets", "--", "-D", "warnings"], manifest, target_dir=MUSE_DIAG_RUST_TARGET_DIR)
        test = _run(toolchain["cargo"], ["test"], manifest, target_dir=MUSE_DIAG_RUST_TARGET_DIR)
        stages = {"fmt": fmt, "clippy": clippy, "test": test}

        stale_pkgs = _stale_out_dir_packages(stages)
        if stale_pkgs:
            for pkg in stale_pkgs:
                _run(toolchain["cargo"], ["clean", "-p", pkg], manifest, target_dir=MUSE_DIAG_RUST_TARGET_DIR)
            clippy = _run(toolchain["cargo"], ["clippy", "--all-targets", "--", "-D", "warnings"], manifest, target_dir=MUSE_DIAG_RUST_TARGET_DIR)
            test = _run(toolchain["cargo"], ["test"], manifest, target_dir=MUSE_DIAG_RUST_TARGET_DIR)
            stages = {"fmt": fmt, "clippy": clippy, "test": test}

        crate_ok = all(s["returncode"] == 0 and not s["timed_out"] for s in stages.values())
        overall_ok = overall_ok and crate_ok

        if crate_ok:
            failure_category, reason = None, None
        else:
            failure_category, reason = classify_failure(toolchain, stages)

        crates.append({
            "manifest": str(manifest.relative_to(ROOT)),
            "overall": "PASS" if crate_ok else "FAIL",
            "verified": crate_ok,
            "failure_category": failure_category,
            "reason": reason,
            "stages": {
                name: {
                    "returncode": s["returncode"], "timed_out": s["timed_out"],
                    "elapsed_seconds": s["elapsed_seconds"],
                    # 2026-12-01 (AWS Quick, batch 20261201-02): a failing stage's own
                    # raw output tail, so a human/next round can see a REAL cargo test
                    # panic/assertion text without re-running cargo manually -- this was
                    # previously discarded entirely (stdout/stderr were captured by
                    # _run() but never carried past this point).
                    "tail": ("\n".join((s.get("stdout", "") + "\n" + s.get("stderr", "")).splitlines()[-40:])
                             if s["returncode"] != 0 else ""),
                }
                for name, s in stages.items()
            },
        })

    return {
        "overall": "PASS" if overall_ok else "FAIL",
        "verified": overall_ok,
        "toolchain_probe": toolchain,
        "crates": crates,
        "cargo_target_dir": MUSE_DIAG_RUST_TARGET_DIR,
    }


if __name__ == "__main__":
    import json
    result = run_rust_stage()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["overall"] in ("PASS", "SKIPPED_ENV") else 1)
