$ErrorActionPreference='Continue'
$env:TEMP='D:\MuseB400Temp'
$env:TMP=$env:TEMP
$env:TMPDIR=$env:TEMP
$env:PYTHONPATH='.;src;tests'
$env:PYTHONUTF8='1'
py -3.11 -m py_compile src/muse/video_product_builder.py src/muse/video_task_worker.py src/muse/tts_soulx_podcast.py tests/test_video_task_worker.py
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
py -3.11 -m unittest tests.test_tts_hyperfusion tests.test_tts_hyperfusion_publish_gate tests.test_video_tts_adapter_routing tests.test_video_product_builder tests.test_video_task_worker -q
exit $LASTEXITCODE