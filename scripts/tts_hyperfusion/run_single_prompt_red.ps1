$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$log = Join-Path (Get-Location) 'reports/patches/tts_b400_single_prompt_red.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
& py -3.11 -m unittest tests.test_video_tts_adapter_routing.VideoTtsAdapterRoutingTests.test_build_from_prompt_exposes_explicit_tts_engine_configuration -v *> $log
$code = $LASTEXITCODE
Get-Content -Raw $log
exit $code
