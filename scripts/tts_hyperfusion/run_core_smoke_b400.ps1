$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
Write-Output '=== MUSE MAIN CHECK (EXAMPLE CONFIG) ==='
& py -3.11 -m muse.main --check --config config/muse.example.toml
$checkCode = $LASTEXITCODE
if ($checkCode -ne 0) { exit $checkCode }
Write-Output '=== MUSE FULL-DEPTH QUICK SMOKE (TEMP WORKSPACE) ==='
& py -3.11 scripts/muse_smoke.py --quick
exit $LASTEXITCODE
