$ErrorActionPreference = 'Continue'
& py -3.11 -m unittest tests.test_tts_hyperfusion -v
exit $LASTEXITCODE
