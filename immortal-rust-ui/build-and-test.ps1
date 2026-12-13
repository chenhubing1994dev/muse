$ErrorActionPreference = "Stop"

# 1. Strictly pin ALL caches, build targets, temp files, and test runtime data to D:\
$Root = "D:\muse-immortal-rust"
$CargoHome = Join-Path $Root "cargo-home"
$TargetDir = Join-Path $Root "target"
$TmpDir = Join-Path $Root "tmp"
$TestBuildDir = Join-Path $Root "test-build"
$TestDataDir = Join-Path $Root "test-data"

foreach ($d in @($Root, $CargoHome, $TargetDir, $TmpDir, $TestBuildDir, $TestDataDir)) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

$env:CARGO_HOME = $CargoHome
$env:CARGO_TARGET_DIR = $TargetDir
$env:TEMP = $TmpDir
$env:TMP = $TmpDir
$env:NO_PROXY = "127.0.0.1,localhost,::1"

Write-Host "=== D-Drive Paths ===" -ForegroundColor Cyan
Write-Host "CARGO_HOME       = $env:CARGO_HOME"
Write-Host "CARGO_TARGET_DIR = $env:CARGO_TARGET_DIR"
Write-Host "TEMP / TMP       = $env:TEMP"
Write-Host "TEST_BUILD_DIR   = $TestBuildDir"
Write-Host "TEST_DATA_DIR    = $TestDataDir"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Manifest = Join-Path $PSScriptRoot "Cargo.toml"
$Utf8NoBom = New-Object System.Text.UTF8Encoding $false

Write-Host "`n=== Step 1: cargo test ===" -ForegroundColor Cyan
cargo test --manifest-path $Manifest
if ($LASTEXITCODE -ne 0) { throw "cargo test failed" }

Write-Host "`n=== Step 2: cargo build --release ===" -ForegroundColor Cyan
cargo build --release --manifest-path $Manifest
if ($LASTEXITCODE -ne 0) { throw "cargo build --release failed" }

$ExeSrc = Join-Path $TargetDir "release\immortal-realm-ui.exe"
$ExeDst = Join-Path $TestBuildDir "immortal-realm-ui.exe"
Copy-Item -Force $ExeSrc $ExeDst

# 3. Write isolated D-drive backend runner script
$BackendPyPath = Join-Path $TestBuildDir "run_test_backend.py"
$BackendPyCode = @'
import sys
from pathlib import Path
from muse.status_api import create_status_server

ws = Path(sys.argv[1])
port = int(sys.argv[2]) if len(sys.argv) > 2 else 18765
(ws / "data" / "tasks").mkdir(parents=True, exist_ok=True)
srv, bearer = create_status_server(
    task_db=ws / "data" / "tasks" / "muse.sqlite3",
    progress_db=ws / "data" / "progress.sqlite3",
    capability_db=ws / "data" / "capabilities.sqlite3",
    port=port,
)
print(f"READY http://127.0.0.1:{srv.server_address[1]} {bearer}", flush=True)
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    srv.server_close()
'@
[System.IO.File]::WriteAllText($BackendPyPath, $BackendPyCode, $Utf8NoBom)

# 4. Generate 1-click launcher in D:\muse-immortal-rust\test-build\
$LauncherPath = Join-Path $TestBuildDir "launch-immortal-rust-test.ps1"
$LauncherBody = @"
`$ErrorActionPreference = "Stop"
`$env:PYTHONPATH = "$RepoRoot\src"
`$env:NO_PROXY = "127.0.0.1,localhost,::1"
`$env:TEMP = "$TmpDir"
`$env:TMP = "$TmpDir"
`$DataDir = "$TestDataDir"
New-Item -ItemType Directory -Force -Path `$DataDir | Out-Null
`$OutLog = Join-Path `$DataDir "server.out.log"
`$ErrLog = Join-Path `$DataDir "server.err.log"
if (Test-Path `$OutLog) { Remove-Item -Force `$OutLog }
if (Test-Path `$ErrLog) { Remove-Item -Force `$ErrLog }

`$proc = Start-Process -FilePath "D:\venvs\muse_dev\Scripts\python.exe" -ArgumentList @("$BackendPyPath", `$DataDir, "18765") -RedirectStandardOutput `$OutLog -RedirectStandardError `$ErrLog -PassThru -WindowStyle Hidden
try {
    `$url = ""
    `$tok = ""
    for (`$i = 0; `$i -lt 40; `$i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Path `$OutLog) {
            `$line = Get-Content `$OutLog -First 1 -ErrorAction SilentlyContinue
            if (`$line -match '^READY (http://\S+) (\S+)') {
                `$url = `$Matches[1]
                `$tok = `$Matches[2]
                break
            }
        }
    }
    if (-not `$url) { throw "Backend startup timed out. Check `$ErrLog" }
    Write-Host "Muse Immortal local test backend ready: `$url" -ForegroundColor Green
    & "$ExeDst" --api-url `$url --token `$tok
} finally {
    if (`$proc -and -not `$proc.HasExited) { Stop-Process -Id `$proc.Id -Force -ErrorAction SilentlyContinue }
}
"@
[System.IO.File]::WriteAllText($LauncherPath, $LauncherBody, $Utf8NoBom)

Write-Host "`n=== Step 3: End-to-End Smoke Test (Rust EXE <-> D-Drive Muse Backend) ===" -ForegroundColor Cyan
$env:PYTHONPATH = Join-Path $RepoRoot "src"
$SmokePy = Join-Path $TestDataDir "_smoke_e2e.py"
$SmokeCode = @"
import subprocess, sys, threading
from pathlib import Path
from muse.status_api import create_status_server

ws = Path(r"$TestDataDir")
(ws / "data" / "tasks").mkdir(parents=True, exist_ok=True)
srv, bearer = create_status_server(
    task_db=ws / "data" / "tasks" / "muse.sqlite3",
    progress_db=ws / "data" / "progress.sqlite3",
    capability_db=ws / "data" / "capabilities.sqlite3",
    port=0,
)
port = srv.server_address[1]
t = threading.Thread(target=srv.serve_forever, daemon=True)
t.start()
try:
    url = f"http://127.0.0.1:{port}"
    res = subprocess.run(
        [r"$ExeDst", "--smoke-test", "--api-url", url, "--token", bearer],
        capture_output=True,
        text=True,
        timeout=20,
    )
    print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    sys.exit(res.returncode)
finally:
    srv.shutdown()
    srv.server_close()
"@
[System.IO.File]::WriteAllText($SmokePy, $SmokeCode, $Utf8NoBom)
& "D:\venvs\muse_dev\Scripts\python.exe" $SmokePy
if ($LASTEXITCODE -ne 0) { throw "End-to-end smoke test failed" }

Write-Host "`n=== BUILD & TEST COMPLETE ===" -ForegroundColor Green
Get-Item $ExeDst | Select-Object FullName, Length, LastWriteTime | Format-Table -AutoSize
