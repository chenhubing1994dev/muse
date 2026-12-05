$ErrorActionPreference='Continue'
$env:TEMP='D:\MuseB400Temp';$env:TMP=$env:TEMP;$env:TMPDIR=$env:TEMP;$env:PYTHONPATH='.;src;tests';$env:PYTHONUTF8='1'
py -3.11 -m py_compile src/muse/status_api.py tests/test_status_api.py
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
py -3.11 -m unittest tests.test_status_api.StatusAPITests.test_video_product_listing_exposes_verified_quality_warnings_and_timestamps -v
exit $LASTEXITCODE