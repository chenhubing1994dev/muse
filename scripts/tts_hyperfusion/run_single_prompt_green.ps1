$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$log = Join-Path (Get-Location) 'reports/patches/tts_b400_single_prompt_green.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$compileLines = & py -3.11 -m py_compile src/muse/video_product_builder.py src/muse/tts_hyperfusion.py src/muse/tts_index_mlx.py src/muse/tts_soulx_podcast.py tests/test_video_tts_adapter_routing.py 2>&1
$compileCode = $LASTEXITCODE
if ($compileCode -ne 0) {
    $compileLines | Out-String | Set-Content -LiteralPath $log -Encoding utf8
    Get-Content -Raw $log
    exit $compileCode
}
$testLines = & py -3.11 -m unittest tests.test_video_tts_adapter_routing tests.test_tts_hyperfusion tests.test_tts_hyperfusion_publish_gate -v 2>&1
$testCode = $LASTEXITCODE
$testLines | Out-String | Set-Content -LiteralPath $log -Encoding utf8
Get-Content -Raw $log
exit $testCode
