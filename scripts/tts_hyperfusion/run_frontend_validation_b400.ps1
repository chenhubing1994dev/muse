$ErrorActionPreference = 'Continue'
$log = Join-Path (Get-Location) 'reports/patches/b400_frontend_validation.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$npmCmd = Join-Path (Split-Path (Get-Command node).Source) 'npm.cmd'
Push-Location 'ui-prototype'
$failed = 0
"=== NODE ===" | Set-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
& node --version 2>&1 | Tee-Object -FilePath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Append
"=== NPM TEST ===" | Add-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
$lines = & $npmCmd run test 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Add-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
if ($code -ne 0) { $failed = $failed + 1 }
"=== NPM CHECK ===" | Add-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
$lines = & $npmCmd run check 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Add-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
if ($code -ne 0) { $failed = $failed + 1 }
"=== NPM BUILD ===" | Add-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
$lines = & $npmCmd run build 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Add-Content -LiteralPath (Join-Path (Get-Location) '..\reports\patches\b400_frontend_validation.log') -Encoding utf8
if ($code -ne 0) { $failed = $failed + 1 }
Pop-Location
Get-Content -Raw $log
if ($failed -gt 0) { exit 1 }
exit 0
