$ErrorActionPreference = 'Stop'
# Backlog G2: default unchanged when MUSE_CHROME_EXE is unset.
$chrome = if ($env:MUSE_CHROME_EXE) { $env:MUSE_CHROME_EXE } else { 'C:\Program Files\Google\Chrome\Application\chrome.exe' }
$profile = 'D:\OMSandbox\ChromeCDP3'
New-Item -ItemType Directory -Force -Path $profile | Out-Null
$arguments = '--headless=new --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir=D:\OMSandbox\ChromeCDP3 --disable-gpu --disable-background-networking --disable-sync --disable-default-apps --disable-extensions --disable-component-update --disable-domain-reliability --no-first-run --no-default-browser-check http://127.0.0.1:4174/'
Write-Output "RUN: chrome.exe $arguments"
$process = Start-Process -FilePath $chrome -ArgumentList $arguments -WindowStyle Hidden -PassThru
Write-Output "CHROME_PID=$($process.Id)"
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $version = Invoke-RestMethod -Uri 'http://127.0.0.1:9222/json/version' -TimeoutSec 2
        if ($version.webSocketDebuggerUrl) { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 1
}
if (-not $ready) { throw 'Chrome DevTools did not bind to 127.0.0.1:9222' }
Write-Output 'CHROME_CDP=READY 127.0.0.1:9222'
while ((Test-NetConnection 127.0.0.1 -Port 9222 -WarningAction SilentlyContinue).TcpTestSucceeded) { Start-Sleep -Seconds 2 }
