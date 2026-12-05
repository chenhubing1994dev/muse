$ErrorActionPreference = 'Stop'
# Backlog G2: default unchanged when MUSE_CHROME_EXE is unset.
$chrome = if ($env:MUSE_CHROME_EXE) { $env:MUSE_CHROME_EXE } else { 'C:\Program Files\Google\Chrome\Application\chrome.exe' }
$profile = 'D:\OMSandbox\ChromeCDP'
New-Item -ItemType Directory -Force -Path $profile | Out-Null
$arguments = '--headless=new --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir=D:\OMSandbox\ChromeCDP --disable-gpu --disable-background-networking --disable-sync --disable-default-apps --disable-extensions --disable-component-update --disable-domain-reliability --no-first-run --no-default-browser-check http://127.0.0.1:4174/'
Write-Output "RUN: chrome.exe $arguments"
$process = Start-Process -FilePath $chrome -ArgumentList $arguments -WindowStyle Hidden -PassThru
Write-Output "CHROME_PID=$($process.Id)"
Wait-Process -Id $process.Id
