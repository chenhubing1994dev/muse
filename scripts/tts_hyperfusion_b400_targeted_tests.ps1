$log = Join-Path (Get-Location) 'reports/patches/tts_hyperfusion_b400_targeted_tests.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
& py -3.11 -m unittest tests.test_tts_hyperfusion tests.test_tts_hyperfusion_publish_gate tests.test_video_tts_adapter_routing -v *> $log
$code = $LASTEXITCODE
Get-Content -Raw $log
exit $code
