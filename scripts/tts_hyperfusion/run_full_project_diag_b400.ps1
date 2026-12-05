$ErrorActionPreference = 'Continue'
$tempRoot = 'D:\MuseB400Temp'
New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null
$env:TEMP = $tempRoot
$env:TMP = $tempRoot
$env:TMPDIR = $tempRoot
$script = Join-Path (Get-Location) 'scripts/run_full_diag.ps1'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script -FullTests
$code = $LASTEXITCODE; Write-Output ("FULL_DIAG_EXIT=" + $code)if (Test-Path 'reports/qw_smoke/latest.log') {
  Write-Output '=== REPORT SUMMARY ==='
  Select-String -Path 'reports/qw_smoke/latest.log' -Pattern 'ran=|tests without failures|tests passed|RESULT:|stages [0-9]|module matrix|FAILED|ERROR|FAIL ' | Select-Object -Last 100
}
exit $code
