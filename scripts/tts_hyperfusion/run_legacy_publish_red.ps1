$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$log = Join-Path (Get-Location) 'reports/patches/tts_b400_legacy_publish_red.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$lines = & py -3.11 -m unittest tests.test_tts_hyperfusion_publish_gate.TtsHyperfusionPublishGateTests.test_video_package_publish_bridge_reads_legacy_nested_index_license_and_blocks -v 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Set-Content -LiteralPath $log -Encoding utf8
Get-Content -Raw $log
exit $code
