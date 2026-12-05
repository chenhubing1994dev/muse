@echo off
rem Muse one-click aggregate checker: py_compile + Rust crate verification +
rem pytest baseline (D:\venvs\muse_dev) + ui-prototype build (temp dir, dist untouched).
rem Each step is independent; one failing/skipping step never stops the rest.
rem Results: reports\qw_smoke\run_all_checks_latest.json and .log (NOT latest.json/latest.log --
rem those names already belong to scripts\muse_smoke.py / muse_full_diag.py).
rem Window stays open after the run (pause) so you can read the summary table before closing.
cd /d "%~dp0"
chcp 65001 >nul
setlocal EnableExtensions
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
title Muse run_all_checks（py_compile / Rust crate / pytest / ui-prototype build）

rem This driver interpreter only needs the standard library (py_compile, subprocess,
rem pathlib, json, shutil) -- it is NOT the D:\venvs\muse_dev pytest environment, which
rem scripts\run_all_checks.py launches itself, separately, for step 3 only.
set "PY="
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && set "PY=.venv\Scripts\python.exe"
)
if not defined PY ( py -3.11 -c "import sys" >nul 2>&1 && set "PY=py -3.11" )
if not defined PY ( python -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo [Muse] 没有找到可用的 Python 3.11+，无法运行 run_all_checks.py。
  pause
  endlocal & exit /b 2
)

echo [Muse] 使用的 Python：%PY%
if not exist "reports\qw_smoke" mkdir "reports\qw_smoke"

if "%PY%"==".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "scripts\run_all_checks.py"
) else (
  %PY% "scripts\run_all_checks.py"
)
set "RC=%ERRORLEVEL%"

echo.
echo [Muse] 完整结果："%CD%\reports\qw_smoke\run_all_checks_latest.json"
echo [Muse] 完整日志："%CD%\reports\qw_smoke\run_all_checks_latest.log"
if "%RC%"=="0" (
  echo [Muse] 全部步骤已运行，没有标记为失败的步骤（仍可能有跳过项，详见上方汇总表）。
) else (
  echo [Muse] 存在失败步骤，回复 AWS Quick 时请附上 verified 字段、每项状态，以及失败项日志的最后 60 行。
)
pause
endlocal & exit /b %RC%
