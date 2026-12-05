$paths = @(
(Join-Path $env:LOCALAPPDATA 'Muse\psmux-jobs\2f44fc333eeb41e3ab37f6f4eeef9fab\result.txt'),
(Join-Path $env:LOCALAPPDATA 'Muse\psmux-jobs\2f44fc333eeb41e3ab37f6f4eeef9fab\output.log')
)
foreach ($p in $paths) { Write-Output ("===== " + $p + " ====="); if (Test-Path $p) { Get-Content -Raw $p } }
