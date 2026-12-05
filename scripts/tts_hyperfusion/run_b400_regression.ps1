$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
$log = Join-Path (Get-Location) 'reports/patches/tts_hyperfusion_b400_regression.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
$compileFiles = @(
'src/muse/tts_hyperfusion.py',
'src/muse/tts_index_mlx.py',
'src/muse/tts_soulx_podcast.py',
'src/muse/video_product_builder.py',
'src/muse/publish_gate.py',
'tests/test_tts_hyperfusion.py',
'tests/test_tts_hyperfusion_publish_gate.py',
'tests/test_video_tts_adapter_routing.py'
)
$compileLines = & py -3.11 -m py_compile @compileFiles 2>&1
$compileCode = $LASTEXITCODE
if ($compileCode -ne 0) {
    $compileLines | Out-String | Set-Content -LiteralPath $log -Encoding utf8
    Get-Content -Raw $log
    exit $compileCode
}
$modules = @(
'tests.test_tts_hyperfusion',
'tests.test_tts_hyperfusion_publish_gate',
'tests.test_video_tts_adapter_routing',
'tests.test_cantonese_tts',
'tests.test_cantonese_tts_runtime',
'tests.test_narration_pipeline',
'tests.test_narration_prosody_bridge',
'tests.test_narration_evidence_contract',
'tests.test_video_qa',
'tests.test_video_product_builder',
'tests.test_video_publish_package',
'tests.test_publish_gate'
)
$testLines = & py -3.11 -m unittest @modules -v 2>&1
$testCode = $LASTEXITCODE
$testLines | Out-String | Set-Content -LiteralPath $log -Encoding utf8
Get-Content -Raw $log
exit $testCode
