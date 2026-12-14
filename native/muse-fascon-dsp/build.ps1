# Build script for Muse Fascon v1.0.0 Native DSP DLL (`muse_fascon_dsp.dll`)
# Requires: fascon.exe (v1.0.0) + MinGW-w64 gcc (UCRT64)
$ErrorActionPreference = "Stop"

$gccCmd = Get-Command gcc -ErrorAction SilentlyContinue
if (-not $gccCmd) {
    $extraDirs = @()
    if ($env:MUSE_MINGW_BIN) { $extraDirs += $env:MUSE_MINGW_BIN }
    if ($env:SCOOP) { $extraDirs += (Join-Path $env:SCOOP 'apps\mingw\current\bin') }
    if ($env:USERPROFILE) { $extraDirs += (Join-Path $env:USERPROFILE 'scoop\apps\mingw\current\bin') }
    foreach ($dir in $extraDirs) {
        if ($dir -and (Test-Path (Join-Path $dir 'gcc.exe'))) {
            $env:PATH = "$dir;$env:PATH"
            break
        }
    }
}

$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$fasconSrc = Join-Path $repoRoot "artifacts\fascon_eval\Fascon-programming-language\target\release\fascon.exe"
$buildDir = Join-Path $env:TEMP "muse-fascon-build"
$genDir = Join-Path $buildDir "gen"
$outDir = Join-Path $env:TEMP "muse-cargo-target\release"

New-Item -ItemType Directory -Force -Path $buildDir | Out-Null
New-Item -ItemType Directory -Force -Path $genDir | Out-Null
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$fasconBin = Join-Path $buildDir "fascon.exe"
if (-not (Test-Path $fasconBin)) {
    Copy-Item $fasconSrc $fasconBin -Force
}

$fscPath = Join-Path $buildDir "muse_dsp.fsc"
$abiPath = Join-Path $buildDir "muse_fascon_abi.c"
Copy-Item (Join-Path $PSScriptRoot "muse_dsp.fsc") $fscPath -Force
Copy-Item (Join-Path $PSScriptRoot "muse_fascon_abi.c") $abiPath -Force

Write-Output "=== [1/3] Fascon check & regions ==="
& $fasconBin check $fscPath
& $fasconBin regions $fscPath --lang en

Write-Output "=== [2/3] Fascon transpile -> C ==="
& $fasconBin build $fscPath --out-dir $genDir

$dllOut = Join-Path $outDir "muse_fascon_dsp.dll"
Write-Output "=== [3/3] GCC 16.2 compile -> $dllOut ==="
& gcc -O3 -std=c11 -march=native -shared -static-libgcc `
    -I $genDir `
    $abiPath `
    -lm `
    -o $dllOut

Get-Item $dllOut | Select-Object FullName, Length, LastWriteTime
