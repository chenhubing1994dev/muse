$ErrorActionPreference = 'Continue'
$env:RUSTUP_HOME = 'D:\Tools\rustup'
$env:CARGO_HOME = 'D:\Tools\Cargo'
$env:PATH = "$env:CARGO_HOME\bin;$env:PATH"
$cargo = Join-Path $env:CARGO_HOME 'bin\cargo.exe'
$log = Join-Path (Get-Location) 'reports/patches/b400_rust_validation.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
"=== TOOLCHAIN ===" | Set-Content -LiteralPath $log -Encoding utf8
& $cargo --version 2>&1 | Out-String | Add-Content -LiteralPath $log -Encoding utf8
& rustc --version 2>&1 | Out-String | Add-Content -LiteralPath $log -Encoding utf8
$failed = 0
"=== CARGO TEST OFFLINE ===" | Add-Content -LiteralPath $log -Encoding utf8
$lines = & $cargo test --manifest-path desktop/src-tauri/Cargo.toml --offline 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Add-Content -LiteralPath $log -Encoding utf8
if ($code -ne 0) { $failed = $failed + 1 }
"=== CARGO CLIPPY OFFLINE ===" | Add-Content -LiteralPath $log -Encoding utf8
$lines = & $cargo clippy --manifest-path desktop/src-tauri/Cargo.toml --offline -- -D warnings 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Add-Content -LiteralPath $log -Encoding utf8
if ($code -ne 0) { $failed = $failed + 1 }
"=== CARGO RELEASE BUILD OFFLINE ===" | Add-Content -LiteralPath $log -Encoding utf8
$lines = & $cargo build --manifest-path desktop/src-tauri/Cargo.toml --release --offline --features custom-protocol 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Add-Content -LiteralPath $log -Encoding utf8
if ($code -ne 0) { $failed = $failed + 1 }
"=== EXECUTABLE ===" | Add-Content -LiteralPath $log -Encoding utf8
$exe = 'desktop/src-tauri/target/release/muse-desktop.exe'
if (Test-Path $exe) {
    $file = Get-Item $exe
    ("exists=true bytes=" + $file.Length + " modified=" + $file.LastWriteTimeUtc.ToString('o')) | Add-Content -LiteralPath $log -Encoding utf8
} else {
    "exists=false" | Add-Content -LiteralPath $log -Encoding utf8
    $failed = $failed + 1
}
Get-Content -Raw $log
if ($failed -gt 0) { exit 1 }
exit 0
