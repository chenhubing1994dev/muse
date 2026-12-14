# Build script for Muse Unified Fascon v1.0.0 Native Core (`muse_fascon_core.dll`)
#
# Stages Fascon compiler, stdlib (`lib/`), runtime header (`fascon2_rt.h`),
# and C shims under %TEMP%\muse-fascon-core-build (avoiding Windows ACL locks)
# and compiles both `muse_compute_core.fsc` and `muse_pqc_crypto.fsc` into ONE
# standalone zero-external-MinGW-DLL shared library:
#   %TEMP%\muse-cargo-target\release\muse_fascon_core.dll

$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$fasconRoot = Join-Path $repoRoot 'artifacts\fascon_eval\Fascon-programming-language'
$fasconExe = Join-Path $fasconRoot 'target\release\fascon.exe'
$fasconRt = Join-Path $fasconRoot 'runtime\fascon2_rt.h'
$fasconLib = Join-Path $fasconRoot 'lib'

if (-not (Test-Path $fasconExe)) {
    throw "Fascon binary not found: $fasconExe"
}

$gcc = (Get-Command gcc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1)
if (-not $gcc) {
    $candidates = @()
    if ($env:MUSE_MINGW_BIN) { $candidates += (Join-Path $env:MUSE_MINGW_BIN 'gcc.exe') }
    if ($env:SCOOP) { $candidates += (Join-Path $env:SCOOP 'apps\mingw\current\bin\gcc.exe') }
    if ($env:USERPROFILE) { $candidates += (Join-Path $env:USERPROFILE 'scoop\apps\mingw\current\bin\gcc.exe') }
    foreach ($cand in $candidates) {
        if ($cand -and (Test-Path $cand)) { $gcc = $cand; break }
    }
    if (-not $gcc) {
        throw "MinGW-w64 gcc not found on PATH or in MUSE_MINGW_BIN / SCOOP"
    }
}

$stage = Join-Path $env:TEMP 'muse-fascon-core-build'
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Path $stage | Out-Null

Copy-Item $fasconExe (Join-Path $stage 'fascon.exe')
Copy-Item $fasconRt (Join-Path $stage 'fascon2_rt.h')
Copy-Item -Recurse $fasconLib (Join-Path $stage 'lib')
Copy-Item (Join-Path $PSScriptRoot 'muse_compute_core.fsc') (Join-Path $stage 'muse_compute_core.fsc')
Copy-Item (Join-Path $PSScriptRoot 'muse_pqc_crypto.fsc') (Join-Path $stage 'muse_pqc_crypto.fsc')
Copy-Item (Join-Path $PSScriptRoot 'muse_core_plat.c') (Join-Path $stage 'muse_core_plat.c')
Copy-Item (Join-Path $PSScriptRoot 'muse_core_compute_shim.c') (Join-Path $stage 'muse_core_compute_shim.c')
Copy-Item (Join-Path $PSScriptRoot 'muse_core_crypto_shim.c') (Join-Path $stage 'muse_core_crypto_shim.c')

Push-Location $stage
try {
    Write-Output "=== [1/4] fascon check + regions (muse_compute_core.fsc) ==="
    & '.\fascon.exe' check muse_compute_core.fsc
    if ($LASTEXITCODE -ne 0) { throw "fascon check failed for muse_compute_core.fsc" }
    & '.\fascon.exe' regions muse_compute_core.fsc
    if ($LASTEXITCODE -ne 0) { throw "fascon regions failed for muse_compute_core.fsc" }
    & '.\fascon.exe' build muse_compute_core.fsc
    if ($LASTEXITCODE -ne 0) { throw "fascon build failed for muse_compute_core.fsc" }

    Write-Output "=== [2/4] fascon check + build (muse_pqc_crypto.fsc) ==="
    & '.\fascon.exe' check muse_pqc_crypto.fsc
    if ($LASTEXITCODE -ne 0) { throw "fascon check failed for muse_pqc_crypto.fsc" }
    & '.\fascon.exe' build muse_pqc_crypto.fsc
    if ($LASTEXITCODE -ne 0) { throw "fascon build failed for muse_pqc_crypto.fsc" }

    Copy-Item 'build\muse_compute_core.fascon.c' 'muse_compute_core.fascon.c'
    $cryptoText = Get-Content 'build\muse_pqc_crypto.fascon.c' -Raw
    $cryptoDecl = $cryptoText -replace '(?m)^#define FASCON2_RT_IMPLEMENTATION\r?$', '/* FASCON2_RT_IMPLEMENTATION provided by compute unit */'
    Set-Content -Path 'muse_pqc_crypto.decl.c' -Value $cryptoDecl -Encoding UTF8

    $outDir = Join-Path $env:TEMP 'muse-cargo-target\release'
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
    $outDll = Join-Path $outDir 'muse_fascon_core.dll'

    Write-Output "=== [3/4] Compiling unified C11 objects with GCC ($gcc) ==="
    & $gcc -O3 -std=c11 -march=native -I. -c muse_core_plat.c -o muse_core_plat.o
    if ($LASTEXITCODE -ne 0) { throw "gcc failed on muse_core_plat.c" }

    & $gcc -O3 -std=c11 -march=native -I. -c muse_core_compute_shim.c -o muse_core_compute_shim.o
    if ($LASTEXITCODE -ne 0) { throw "gcc failed on muse_core_compute_shim.c" }

    & $gcc -O3 -std=c11 -march=native -I. -c muse_core_crypto_shim.c -o muse_core_crypto_shim.o
    if ($LASTEXITCODE -ne 0) { throw "gcc failed on muse_core_crypto_shim.c" }

    Write-Output "=== [4/4] Linking standalone $outDll ==="
    & $gcc -O3 -shared -static-libgcc -o $outDll muse_core_plat.o muse_core_compute_shim.o muse_core_crypto_shim.o -ladvapi32 -lm
    if ($LASTEXITCODE -ne 0) { throw "gcc link failed for muse_fascon_core.dll" }

    $item = Get-Item $outDll
    Write-Output "BUILT: $($item.FullName) ($($item.Length) bytes)"
} finally {
    Pop-Location
}
