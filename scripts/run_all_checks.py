#!/usr/bin/env python3
"""One-click aggregate checker (user-triggered via run_all_checks.bat).

Runs five independent checks and never lets one abort the rest:

  1. py_compile every .py file under scripts/ (pure syntax check, no imports).
  2. diag_rust_stage.run_rust_stage() -- cargo fmt/clippy/test for crates/muse-skill-core.
  3. pytest baseline using the project-external venv D:\\venvs\\muse_dev (QUICK_RULES.md's
     explicit exception), PYTHONPATH=<repo>/src, log to reports/qw_smoke/pytest_<ts>.log.
  4. ui-prototype build (`npm run build -- --outDir <tmp dir>`) so it never overwrites the
     existing dist/.
  5. scripts/muse_e2e.py (QUICK_RULES.md item (2)) -- sidecar subprocess self-test +
     serve-mode lifecycle; see that script's own docstring for its two-stage scope.

Each step is wrapped in its own try/except; a crash in one step is recorded as a FAILED
step, not a crashed script. Results land in:

  - reports/qw_smoke/run_all_checks_latest.json  (machine-readable, full detail)
  - reports/qw_smoke/run_all_checks_latest.log    (concatenated raw output, every step)

Deliberately NOT named latest.json/latest.log: those names are already the established
output of scripts/muse_smoke.py and scripts/muse_full_diag.py (see README.md, and
scripts/run_full_diag.ps1 / scripts/tts_hyperfusion/run_full_project_diag_b400.ps1, which
parses latest.log with a fixed Select-String pattern). Reusing the same filenames here
would silently clobber those and break that parser.

Per-step status is one of exactly three values, matching the user's requested vocabulary:
  "verified"  -- 已运行验证通过  (actually ran, and passed)
  "failed"    -- 失败            (actually ran, did not pass)
  "skipped"   -- 跳过（原因）    (did not run; reason always given)
"""
from __future__ import annotations

import json
import os
import py_compile
import tempfile
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT / "reports" / "qw_smoke"
PYTEST_VENV_PYTHON = Path(r"D:\venvs\muse_dev\Scripts\python.exe")  # QUICK_RULES.md explicit exception
UI_PROTOTYPE_DIR = ROOT / "ui-prototype"
# Child steps that drive loopback-only HTTP servers (pytest, muse_e2e) must bypass the
# developer machine's system proxy (e.g. Clash on 127.0.0.1:7890): a proxy that intercepts
# 127.0.0.1 traffic returns gateway/empty responses, which shows up as a bogus test failure.
LOOPBACK_NO_PROXY = {"NO_PROXY": "127.0.0.1,localhost,::1", "no_proxy": "127.0.0.1,localhost,::1"}


def _now_tag() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# --------------------------------------------------------------------------- step 1
def step_py_compile() -> dict[str, Any]:
    started = time.time()
    scripts_dir = ROOT / "scripts"
    files = sorted(p for p in scripts_dir.rglob("*.py") if "__pycache__" not in p.parts)
    failures: list[dict[str, str]] = []
    # 2026-12-01 bugfix (AWS Quick, batch 20261201-02): cfile=os.devnull ("nul" on
    # Windows, "/dev/null" elsewhere) is NOT a safe target for py_compile's bytecode
    # writer -- CPython's importlib._bootstrap_external explicitly refuses to write
    # bytecode onto an existing non-regular/special file and raises FileExistsError
    # ("... is a non-regular file and will be changed into a regular one ..."),
    # which previously made step_py_compile report "failed" on EVERY run regardless
    # of real syntax errors, masking this step's whole purpose. Reproduced and fixed
    # against a real file in a non-Windows sandbox (same stdlib behaviour, platform
    # independent); write to a throwaway temp file instead and always remove it.
    with tempfile.TemporaryDirectory(prefix="muse_py_compile_check_") as tmp_dir:
        cfile = os.path.join(tmp_dir, "_check.pyc")
        for path in files:
            try:
                py_compile.compile(str(path), cfile=cfile, doraise=True)
            except py_compile.PyCompileError as exc:
                failures.append({"file": str(path.relative_to(ROOT)), "error": str(exc)[:2000]})
            except (SyntaxError, ValueError) as exc:
                failures.append({"file": str(path.relative_to(ROOT)), "error": f"{type(exc).__name__}: {exc}"[:2000]})
    elapsed = round(time.time() - started, 1)
    status = "verified" if not failures else "failed"
    label = "已运行验证通过" if status == "verified" else "失败"
    summary = f"{len(files)} 个文件，{len(failures)} 个语法错误"
    return {
        "name": "py_compile（scripts/ 全量语法检查）", "status": status, "status_label": label,
        "elapsed_seconds": elapsed, "summary": summary, "reason": None if not failures else summary,
        "detail": {"files_checked": len(files), "failures": failures},
        "tail": "\n".join(f"{f['file']}: {f['error']}" for f in failures[:60]) or "(no failures)",
    }


# --------------------------------------------------------------------------- step 2
def step_rust_stage() -> dict[str, Any]:
    started = time.time()
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import diag_rust_stage  # noqa: E402  (scripts/diag_rust_stage.py)
        rust = diag_rust_stage.run_rust_stage()
    except Exception as exc:  # a broken stage is a failure, never a silent pass
        elapsed = round(time.time() - started, 1)
        return {
            "name": "diag_rust_stage（cargo fmt + clippy + test）", "status": "failed",
            "status_label": "失败", "elapsed_seconds": elapsed,
            "summary": f"阶段本身崩溃：{type(exc).__name__}: {exc}"[:500],
            "reason": f"{type(exc).__name__}: {exc}"[:500], "detail": {}, "tail": str(exc)[:4000],
        }
    elapsed = round(time.time() - started, 1)
    if rust.get("overall") == "SKIPPED_ENV":
        status, label = "skipped", "跳过（原因）"
    elif rust.get("verified"):
        status, label = "verified", "已运行验证通过"
    else:
        status, label = "failed", "失败"
    crate_lines = []
    for c in rust.get("crates", []):
        crate_lines.append(f"{c.get('manifest')}: {c.get('overall')} / verified={c.get('verified')} "
                            f"/ {c.get('failure_category')} / {c.get('reason')}")
    tail = "\n".join(crate_lines) or (rust.get("reason") or "")
    return {
        "name": "diag_rust_stage（cargo fmt + clippy + test）", "status": status, "status_label": label,
        "elapsed_seconds": elapsed,
        "summary": f"{rust.get('overall')} · verified={rust.get('verified')} · {len(rust.get('crates', []))} 个 crate",
        "reason": rust.get("reason"), "detail": rust, "tail": tail[-4000:],
    }


# --------------------------------------------------------------------------- step 3
def step_pytest_baseline() -> dict[str, Any]:
    started = time.time()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = REPORTS_DIR / f"pytest_{_now_tag()}.log"

    if not PYTEST_VENV_PYTHON.is_file():
        elapsed = round(time.time() - started, 1)
        reason = f"{PYTEST_VENV_PYTHON} 不存在：项目外测试环境尚未创建（见 QUICK_RULES.md 例外授权）"
        return {
            "name": "pytest 基线（D:\\venvs\\muse_dev）", "status": "skipped", "status_label": "跳过（原因）",
            "elapsed_seconds": elapsed, "summary": reason, "reason": reason,
            "detail": {"venv_python": str(PYTEST_VENV_PYTHON)}, "tail": reason,
        }

    probe = subprocess.run(
        [str(PYTEST_VENV_PYTHON), "-c", "import pytest; print(pytest.__version__)"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        stdin=subprocess.DEVNULL,
    )
    if probe.returncode != 0:
        elapsed = round(time.time() - started, 1)
        reason = f"pytest 未安装在 {PYTEST_VENV_PYTHON} 中：{probe.stderr.strip()[-500:]}"
        return {
            "name": "pytest 基线（D:\\venvs\\muse_dev）", "status": "skipped", "status_label": "跳过（原因）",
            "elapsed_seconds": elapsed, "summary": reason, "reason": reason,
            "detail": {"venv_python": str(PYTEST_VENV_PYTHON)}, "tail": reason,
        }
    pytest_version = probe.stdout.strip()

    env = {**os.environ, **LOOPBACK_NO_PROXY, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT / "src")}
    cmd = [str(PYTEST_VENV_PYTHON), "-m", "pytest", "tests", "-v"]
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=1800, stdin=subprocess.DEVNULL,
        )
        rc, out, err = proc.returncode, proc.stdout, proc.stderr
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        rc, timed_out = 124, True
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")

    log_path.write_text(
        f"# cmd: {cmd}\n# cwd: {ROOT}\n# PYTHONPATH: {ROOT / 'src'}\n# pytest: {pytest_version}\n"
        f"# returncode: {rc}  timed_out: {timed_out}\n"
        f"===== STDOUT =====\n{out}\n===== STDERR =====\n{err}\n",
        encoding="utf-8",
    )
    elapsed = round(time.time() - started, 1)

    if timed_out:
        status, label, reason = "failed", "失败", "pytest 运行超过 1800s 超时"
    elif rc == 0:
        status, label, reason = "verified", "已运行验证通过", None
    elif rc == 5:
        status, label, reason = "skipped", "跳过（原因）", "pytest 返回码 5：没有收集到任何测试"
    else:
        status, label, reason = "failed", "失败", f"pytest 返回码 {rc}（见日志）"

    tail = "\n".join((out + "\n" + err).splitlines()[-60:])
    return {
        "name": "pytest 基线（D:\\venvs\\muse_dev）", "status": status, "status_label": label,
        "elapsed_seconds": elapsed,
        "summary": f"returncode={rc} · pytest {pytest_version} · 日志 {log_path.relative_to(ROOT)}",
        "reason": reason, "detail": {"returncode": rc, "timed_out": timed_out, "log_path": str(log_path)},
        "tail": tail,
    }


# --------------------------------------------------------------------------- step 4
def step_ui_build() -> dict[str, Any]:
    started = time.time()
    npm = shutil.which("npm")
    if npm is None:
        elapsed = round(time.time() - started, 1)
        reason = "PATH 中未找到 npm：无法构建 ui-prototype"
        return {
            "name": "ui-prototype 构建（临时目录，不覆盖 dist）", "status": "skipped",
            "status_label": "跳过（原因）", "elapsed_seconds": elapsed, "summary": reason,
            "reason": reason, "detail": {}, "tail": reason,
        }
    if not UI_PROTOTYPE_DIR.is_dir():
        elapsed = round(time.time() - started, 1)
        reason = f"{UI_PROTOTYPE_DIR} 不存在"
        return {
            "name": "ui-prototype 构建（临时目录，不覆盖 dist）", "status": "skipped",
            "status_label": "跳过（原因）", "elapsed_seconds": elapsed, "summary": reason,
            "reason": reason, "detail": {}, "tail": reason,
        }

    out_dir = ROOT / "tmp" / f"ui_build_check_{_now_tag()}"
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    # 2026-12-01 bugfix (AWS Quick, batch 20261201-02; UNVERIFIED on a real Windows
    # machine yet -- this sandbox cannot run Windows cmd.exe, so this is an L1 fix
    # based on documented Windows/Python quoting semantics, not a reproduced-and-
    # retested bug like the other two fixes in this batch):
    # The OLD code was `cmd = ["cmd", "/c", npm, "run", "build", "--", "--outDir",
    # str(out_dir)]`. Both `npm` (e.g. "C:\\Program Files\\nodejs\\npm.cmd") and this
    # project's own root ("<MUSE_ROOT>\\...") contain spaces. With a list and
    # shell=False, Python's list2cmdline quotes npm as one argument, but cmd.exe's
    # own `/c` parsing has a documented special case: when the remainder of the
    # command line looks like exactly one quoted executable name followed by
    # arguments, cmd.exe strips THOSE outer quotes before re-tokenizing -- which
    # splits "C:\Program Files\nodejs\npm.cmd" back apart on its internal space,
    # producing exactly the observed real-run failure: "'C:\\Program' is not
    # recognized as an internal or external command". The documented fix is to pass
    # the whole already-quoted command as ONE string with shell=True: Python's own
    # Windows subprocess implementation then wraps it in one more pair of quotes
    # before handing it to cmd.exe, which is the standard, intentional workaround
    # for this exact pitfall (not a loosening of quoting safety -- out_dir is always
    # a path this script built itself, never user input).
    node = shutil.which("node")
    npm_cli = Path(node).resolve().parent / "node_modules" / "npm" / "bin" / "npm-cli.js" if node else None
    vite_cli = UI_PROTOTYPE_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    if node and npm_cli and npm_cli.is_file():
        build_argv = [node, str(npm_cli), "run", "build", "--", "--outDir", str(out_dir)]
    elif node and vite_cli.is_file():
        build_argv = [node, str(vite_cli), "build", "--configLoader", "native", "--outDir", str(out_dir)]
    else:
        build_argv = [npm, "run", "build", "--", "--outDir", str(out_dir)]
    try:
        proc = subprocess.run(
            build_argv, cwd=str(UI_PROTOTYPE_DIR), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=600, stdin=subprocess.DEVNULL,
        )
        rc, out, err, timed_out = proc.returncode, proc.stdout, proc.stderr, False
    except subprocess.TimeoutExpired as exc:
        rc, timed_out = 124, True
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")
    except OSError as exc:
        # e.g. the Windows .cmd-launch quirk (WinError 193); report, don't crash the suite.
        elapsed = round(time.time() - started, 1)
        reason = f"启动 npm 失败：{type(exc).__name__}: {exc}"
        return {
            "name": "ui-prototype 构建（临时目录，不覆盖 dist）", "status": "failed", "status_label": "失败",
            "elapsed_seconds": elapsed, "summary": reason, "reason": reason, "detail": {}, "tail": reason,
        }

    elapsed = round(time.time() - started, 1)
    if timed_out:
        status, label, reason = "failed", "失败", "npm run build 超过 600s 超时"
    elif rc == 0:
        status, label, reason = "verified", "已运行验证通过", None
    else:
        status, label, reason = "failed", "失败", f"npm run build 返回码 {rc}（见输出）"

    tail = "\n".join((out + "\n" + err).splitlines()[-60:])
    return {
        "name": "ui-prototype 构建（临时目录，不覆盖 dist）", "status": status, "status_label": label,
        "elapsed_seconds": elapsed,
        "summary": f"returncode={rc} · 输出目录 {out_dir.relative_to(ROOT)}（未删除，供检查；未动 ui-prototype/dist）",
        "reason": reason, "detail": {"returncode": rc, "timed_out": timed_out, "out_dir": str(out_dir)},
        "tail": tail,
    }


# --------------------------------------------------------------------------- step 5
def step_muse_e2e() -> dict[str, Any]:
    """Thin wrapper around scripts/muse_e2e.py (QUICK_RULES.md item (2)); that script
    owns its own two subprocess-boundary stages (sidecar self-test + serve lifecycle),
    this step just runs it and folds its report into the aggregate."""
    started = time.time()
    cmd = [sys.executable, str(ROOT / "scripts" / "muse_e2e.py")]
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), env={**os.environ, **LOOPBACK_NO_PROXY}, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300, stdin=subprocess.DEVNULL,
        )
        rc, out, err, timed_out = proc.returncode, proc.stdout, proc.stderr, False
    except subprocess.TimeoutExpired as exc:
        rc, timed_out = 124, True
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")
    elapsed = round(time.time() - started, 1)
    status = "verified" if (not timed_out and rc == 0) else "failed"
    label = "已运行验证通过" if status == "verified" else "失败"
    tail = "\n".join((out + "\n" + err).splitlines()[-60:])
    return {
        "name": "muse_e2e（sidecar 子进程端到端）", "status": status, "status_label": label,
        "elapsed_seconds": elapsed,
        "summary": f"returncode={rc} timed_out={timed_out} · 完整报告见 reports/muse_e2e_latest.json",
        "reason": None if status == "verified" else f"returncode={rc} timed_out={timed_out}（见下方 tail）",
        "detail": {"returncode": rc, "timed_out": timed_out}, "tail": tail,
    }


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    started_wall = datetime.now().astimezone()

    steps_fns = (step_py_compile, step_rust_stage, step_pytest_baseline, step_ui_build, step_muse_e2e)
    results: list[dict[str, Any]] = []
    for fn in steps_fns:
        try:
            results.append(fn())
        except Exception as exc:  # absolute last resort: one step crashing never stops the rest
            results.append({
                "name": fn.__name__, "status": "failed", "status_label": "失败",
                "elapsed_seconds": 0.0, "summary": f"步骤本身抛出异常：{type(exc).__name__}: {exc}"[:500],
                "reason": f"{type(exc).__name__}: {exc}"[:500], "detail": {}, "tail": str(exc)[:2000],
            })

    finished_wall = datetime.now().astimezone()
    overall = {
        "verified": sum(1 for r in results if r["status"] == "verified"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
        "skipped": sum(1 for r in results if r["status"] == "skipped"),
    }
    payload = {
        "schema": "muse.run_all_checks.v1",
        "started_at": started_wall.isoformat(), "finished_at": finished_wall.isoformat(),
        "counts": overall, "steps": results,
    }

    json_path = REPORTS_DIR / "run_all_checks_latest.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    log_lines = [f"# Muse run_all_checks（{finished_wall.isoformat()}）", ""]
    for r in results:
        log_lines += [
            f"## {r['name']} — {r['status_label']}", f"耗时：{r['elapsed_seconds']}s",
            f"摘要：{r['summary']}", "", "最后 60 行输出：", r["tail"], "",
        ]
    log_path = REPORTS_DIR / "run_all_checks_latest.log"
    log_path.write_text("\n".join(log_lines), encoding="utf-8")

    print(f"\n{'=' * 70}\nMuse run_all_checks 汇总（{finished_wall.isoformat()}）\n{'=' * 70}")
    print(f"{'步骤':<42} {'状态':<14} 耗时")
    print("-" * 70)
    for r in results:
        label = r["status_label"] + (f"（{r['reason']}）" if r["status"] != "verified" and r["reason"] else "")
        print(f"{r['name']:<42} {label:<14} {r['elapsed_seconds']}s")
    print("-" * 70)
    print(f"已运行验证通过 {overall['verified']} · 失败 {overall['failed']} · 跳过 {overall['skipped']}")
    print(f"\n完整结果：{json_path.relative_to(ROOT)}")
    print(f"完整日志：{log_path.relative_to(ROOT)}")

    return 1 if overall["failed"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
