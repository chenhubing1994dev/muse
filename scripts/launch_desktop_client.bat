@echo off
setlocal
set "ROOT_DIR=%~dp0.."
for %%I in ("%ROOT_DIR%") do set "MUSE_PROJECT_ROOT=%%~fI"

if exist "%MUSE_PROJECT_ROOT%\desktop\src-tauri\target\release\muse-desktop.exe" (
    start "" "%MUSE_PROJECT_ROOT%\desktop\src-tauri\target\release\muse-desktop.exe"
    exit /b 0
)
if exist "%MUSE_PROJECT_ROOT%\desktop\src-tauri\target\debug\muse-desktop.exe" (
    start "" "%MUSE_PROJECT_ROOT%\desktop\src-tauri\target\debug\muse-desktop.exe"
    exit /b 0
)

set "PYTHONPATH=%MUSE_PROJECT_ROOT%\src"
if exist "%MUSE_PROJECT_ROOT%\.venv\Scripts\python.exe" (
    "%MUSE_PROJECT_ROOT%\.venv\Scripts\python.exe" -m muse.local_dashboard --root "%MUSE_PROJECT_ROOT%" --port 8787
) else (
    py -3.11 -m muse.local_dashboard --root "%MUSE_PROJECT_ROOT%" --port 8787
)
