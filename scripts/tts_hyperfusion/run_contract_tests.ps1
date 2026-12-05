$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$log = Join-Path (Get-Location) 'reports/patches/tts_hyperfusion_b400_targeted_tests.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$lines = & py -3.11 -m unittest tests.test_tts_hyperfusion tests.test_tts_hyperfusion_publish_gate tests.test_video_tts_adapter_routing tests.test_cantonese_tts tests.test_cantonese_tts_runtime tests.test_narration_pipeline tests.test_narration_prosody_bridge tests.test_narration_evidence_contract tests.test_video_qa tests.test_video_product_builder tests.test_video_publish_package -v 2>&1
$code = $LASTEXITCODE
$lines | Out-String | Set-Content -LiteralPath $log -Encoding utf8
Get-Content -Raw $log
exit $code
