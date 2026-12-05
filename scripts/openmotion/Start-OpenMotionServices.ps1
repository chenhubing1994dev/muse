$ErrorActionPreference = 'Stop'
# Backlog G2: default unchanged when MUSE_OPENMOTION_SANDBOX_ROOT is unset.
$root = if ($env:MUSE_OPENMOTION_SANDBOX_ROOT) { $env:MUSE_OPENMOTION_SANDBOX_ROOT } else { Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))) '_sandbox\openmotion-studio' }
Set-Location $root
$svc = Join-Path $root 'local-services'
$envFile = Join-Path $svc '.env.local'
$envMap = @{}
foreach ($line in Get-Content -LiteralPath $envFile) { if ($line -match '^([^=]+)=(.*)$') { $envMap[$matches[1]] = $matches[2] } }

$pgBin = Join-Path $svc 'postgresql\pgsql\bin'
$pgData = Join-Path $svc 'data\postgres'
$pgCtl = Join-Path $pgBin 'pg_ctl.exe'
$pgReady = Join-Path $pgBin 'pg_isready.exe'
$pgStatus = & $pgCtl -D $pgData status 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Output "RUN: pg_ctl -D $pgData -o '-h 127.0.0.1 -p 5432' -w start"
    & $pgCtl -D $pgData -l (Join-Path $svc 'logs\postgres.log') -o '-h 127.0.0.1 -p 5432' -w start
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL start failed' }
}
& $pgReady -h 127.0.0.1 -p 5432
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL is not ready' }

$dbPass = $envMap['DATABASE_URL'] -replace '^postgresql://[^:]+:', '' -replace '@127\.0\.0\.1:5432/openmotion$', ''
$env:PGPASSWORD = $dbPass
$psql = Join-Path $pgBin 'psql.exe'
$createdb = Join-Path $pgBin 'createdb.exe'
$dbExists = & $psql -h 127.0.0.1 -p 5432 -U openmotion -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='openmotion'"
if ($dbExists.Trim() -ne '1') {
    Write-Output 'RUN: createdb -h 127.0.0.1 -p 5432 -U openmotion openmotion'
    & $createdb -h 127.0.0.1 -p 5432 -U openmotion openmotion
    if ($LASTEXITCODE -ne 0) { throw 'OpenMotion database creation failed' }
}
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue

$redisDir = Join-Path $svc 'redis'
if (-not (Get-NetTCPConnection -LocalPort 6379 -State Listen -ErrorAction SilentlyContinue)) {
    Write-Output 'RUN: redis-server.exe redis-local.conf (127.0.0.1:6379)'
    Start-Process -FilePath (Join-Path $redisDir 'redis-server.exe') -ArgumentList 'redis-local.conf' -WorkingDirectory $redisDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $svc 'logs\redis.stdout.log') -RedirectStandardError (Join-Path $svc 'logs\redis.stderr.log') | Out-Null
}
$env:REDISCLI_AUTH = $envMap['REDIS_URL'] -replace '^redis://:', '' -replace '@127\.0\.0\.1:6379$', ''
$redisCli = Join-Path $redisDir 'redis-cli.exe'
$redisReady = $false
for ($i = 0; $i -lt 30; $i++) {
    $pong = & $redisCli -h 127.0.0.1 -p 6379 ping 2>$null
    if ($pong -eq 'PONG') { $redisReady = $true; break }
    Start-Sleep -Seconds 1
}
Remove-Item Env:REDISCLI_AUTH -ErrorAction SilentlyContinue
if (-not $redisReady) { throw 'Redis is not ready on loopback' }

if (-not (Get-NetTCPConnection -LocalPort 9000 -State Listen -ErrorAction SilentlyContinue)) {
    $env:RUSTFS_ACCESS_KEY = $envMap['S3_ACCESS_KEY_ID']
    $env:RUSTFS_SECRET_KEY = $envMap['S3_SECRET_ACCESS_KEY']
    Write-Output 'RUN: rustfs.exe server --address 127.0.0.1:9000 --console-enable --console-address 127.0.0.1:9001 D:\OMSandbox\RustFSData'
    $rustDir = Join-Path $svc 'rustfs'
    Start-Process -FilePath (Join-Path $rustDir 'rustfs.exe') -ArgumentList 'server --address 127.0.0.1:9000 --console-enable --console-address 127.0.0.1:9001 D:\OMSandbox\RustFSData' -WorkingDirectory $rustDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $svc 'logs\rustfs.stdout.log') -RedirectStandardError (Join-Path $svc 'logs\rustfs.stderr.log') | Out-Null
    Remove-Item Env:RUSTFS_ACCESS_KEY, Env:RUSTFS_SECRET_KEY -ErrorAction SilentlyContinue
}
$rustReady = $false
for ($i = 0; $i -lt 45; $i++) {
    try { $response = Invoke-WebRequest -Uri 'http://127.0.0.1:9000/health' -TimeoutSec 2 -UseBasicParsing; if ($response.StatusCode -lt 500) { $rustReady = $true; break } } catch {}
    Start-Sleep -Seconds 1
}
if (-not $rustReady) { throw 'RustFS is not ready on loopback' }

Write-Output 'SERVICES_READY=postgres,redis,rustfs (127.0.0.1 only)'
Write-Output 'RUN: node --env-file=.env.development --env-file=local-services/.env.local --experimental-strip-types src/db/migrate.ts'
& node --env-file=.env.development --env-file=local-services/.env.local --experimental-strip-types src/db/migrate.ts
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL migrations failed' }
Write-Output 'DB_MIGRATIONS=PASS'

Write-Output 'RUN: node --env-file=.env.development --env-file=local-services/.env.local --experimental-strip-types scripts/init-s3.ts'
& node --env-file=.env.development --env-file=local-services/.env.local --experimental-strip-types scripts/init-s3.ts
if ($LASTEXITCODE -ne 0) { throw 'S3 bucket/CORS initialization failed' }
Write-Output 'S3_BUCKET_INIT=PASS'

foreach ($port in @(5432, 6379, 9000, 9001)) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if (-not $listeners) { throw "Required service port $port is not listening" }
    if (@($listeners | Where-Object { $_.LocalAddress -notin @('127.0.0.1', '::1') }).Count -gt 0) { throw "Service port $port is not loopback-only" }
}
Write-Output 'LOOPBACK_BINDINGS=PASS (5432,6379,9000,9001)'
