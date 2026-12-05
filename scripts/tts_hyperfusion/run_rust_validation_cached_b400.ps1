$ErrorActionPreference = 'Continue'
$root = (Resolve-Path '.').Path
$tempBase = 'D:\MuseTauriB400'
$tempRoot = Join-Path $tempBase ('source-' + [Guid]::NewGuid().ToString('N'))
$projectTarget = Join-Path $root 'desktop/src-tauri/target'
$cacheDir = Join-Path $tempBase 'target-cache'
$log = Join-Path $root 'reports/patches/b400_rust_temp_copy_validation.log'
New-Item -ItemType Directory -Force -Path $tempBase,(Split-Path $log) | Out-Null
$env:RUSTUP_HOME = 'D:\Tools\rustup'
$env:CARGO_HOME = 'D:\Tools\Cargo'
$env:CARGO_TARGET_DIR = $cacheDir
$env:PATH = "$env:CARGO_HOME\bin;$env:PATH"
$failed = 0
try {
    if (-not (Test-Path -LiteralPath $cacheDir)) {
        "COPYING_TARGET_CACHE=$projectTarget" | Set-Content -LiteralPath $log -Encoding utf8
        & robocopy $projectTarget $cacheDir /E /COPY:DAT /R:0 /W:0 /MT:8 /NFL /NDL /NJH /NJS /NP 2>&1 | Out-String | Add-Content -LiteralPath $log -Encoding utf8
        $copyCode = $LASTEXITCODE
        ("ROBOCOPY_EXIT=" + $copyCode) | Add-Content -LiteralPath $log -Encoding utf8
        if ($copyCode -ge 8) { throw "target cache copy failed with robocopy exit $copyCode" }
    }
    $crate = Join-Path $tempRoot 'desktop/src-tauri'
    New-Item -ItemType Directory -Force -Path $crate,(Join-Path $tempRoot 'src'),(Join-Path $tempRoot 'ui-prototype') | Out-Null
    foreach ($file in @('Cargo.lock','Cargo.toml','build.rs','tauri.conf.json')) {
        Copy-Item -LiteralPath (Join-Path $root "desktop/src-tauri/$file") -Destination (Join-Path $crate $file)
    }
    foreach ($directory in @('src','capabilities','gen','icons')) {
        $source = Join-Path $root "desktop/src-tauri/$directory"
        if (Test-Path -LiteralPath $source) {
            Copy-Item -LiteralPath $source -Destination (Join-Path $crate $directory) -Recurse
        }
    }
    Copy-Item -LiteralPath (Join-Path $root 'src/muse') -Destination (Join-Path $tempRoot 'src/muse') -Recurse
    Copy-Item -LiteralPath (Join-Path $root 'pyproject.toml') -Destination (Join-Path $tempRoot 'pyproject.toml')
    Copy-Item -LiteralPath (Join-Path $root 'ui-prototype/dist') -Destination (Join-Path $tempRoot 'ui-prototype/dist') -Recurse
    ("TEMP_SOURCE=" + $tempRoot) | Add-Content -LiteralPath $log -Encoding utf8
    ("TARGET_CACHE=" + $cacheDir) | Add-Content -LiteralPath $log -Encoding utf8
    Push-Location $crate
    $cargo = Join-Path $env:CARGO_HOME 'bin\cargo.exe'
    foreach ($step in @(
        @{name='CARGO TEST OFFLINE'; args=@('test','--offline')},
        @{name='CARGO CLIPPY OFFLINE'; args=@('clippy','--offline','--','-D','warnings')},
        @{name='CARGO RELEASE BUILD OFFLINE'; args=@('build','--release','--offline','--features','custom-protocol')}
    )) {
        ("=== " + $step.name + " ===") | Add-Content -LiteralPath $log -Encoding utf8
        $lines = & $cargo @($step.args) 2>&1
        $code = $LASTEXITCODE
        $lines | Out-String | Add-Content -LiteralPath $log -Encoding utf8
        ("EXIT=" + $code) | Add-Content -LiteralPath $log -Encoding utf8
        if ($code -ne 0) { $failed = $failed + 1; break }
    }
    Pop-Location
    $builtExe = Join-Path $cacheDir 'release/muse-desktop.exe'
    $projectExe = Join-Path $projectTarget 'release/muse-desktop.exe'
    if ($failed -eq 0 -and (Test-Path -LiteralPath $builtExe)) {
        if (Test-Path -LiteralPath $projectExe) {
            Copy-Item -LiteralPath $projectExe -Destination (Join-Path $root 'reports/patches/B400_BACKUP_muse-desktop.exe')
        }
        Copy-Item -LiteralPath $builtExe -Destination $projectExe -Force
        $item = Get-Item -LiteralPath $projectExe
        ("EXE_PROMOTED=true BYTES=" + $item.Length + " MODIFIED_UTC=" + $item.LastWriteTimeUtc.ToString('o')) | Add-Content -LiteralPath $log -Encoding utf8
    } else {
        "EXE_PROMOTED=false" | Add-Content -LiteralPath $log -Encoding utf8
        $failed = $failed + 1
    }
} catch {
    ("TEMP_VALIDATION_EXCEPTION=" + $_.Exception.ToString()) | Add-Content -LiteralPath $log -Encoding utf8
    $failed = $failed + 1
} finally {
    if ((Get-Location).Path -like "$tempRoot*") { Pop-Location }
    if (Test-Path -LiteralPath $tempRoot) { Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue }
}
Get-Content -Raw $log
if ($failed -gt 0) { exit 1 }
exit 0
