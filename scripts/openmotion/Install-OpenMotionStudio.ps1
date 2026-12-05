[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))) 'OpenMotion-05a28737'),
    [switch]$StartStudio,
    [string]$BackendOrigin = $env:OPENMOTION_STUDIO_BACKEND
)

$ErrorActionPreference = 'Stop'
$PinnedRepository = 'https://github.com/nexu-io/openmotion.git'
$PinnedCommit = '05a28737dc8e12da3909219b81eda812c99a112e'
$PinnedPackageLockBlob = 'c9a562752f994e6299577642880ca573076010e2'
$MinimumNode = [version]'22.18.0'
$RecommendedNode = [version]'26.11.1'

function Format-CommandPart([string]$Value) {
    if ($Value -match '[\s"]') {
        return '"' + ($Value -replace '"', '\"') + '"'
    }
    return $Value
}

function Invoke-Checked(
    [string]$Executable,
    [string[]]$Arguments,
    [string]$WorkingDirectory
) {
    $display = (@($Executable) + $Arguments | ForEach-Object { Format-CommandPart $_ }) -join ' '
    Write-Host "RUN: $display"
    Push-Location $WorkingDirectory
    try {
        & $Executable @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed with exit code $LASTEXITCODE : $display"
        }
    }
    finally {
        Pop-Location
    }
}

function Invoke-Captured(
    [string]$Executable,
    [string[]]$Arguments,
    [string]$WorkingDirectory
) {
    $display = (@($Executable) + $Arguments | ForEach-Object { Format-CommandPart $_ }) -join ' '
    Write-Host "RUN: $display"
    Push-Location $WorkingDirectory
    try {
        $output = & $Executable @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed with exit code $LASTEXITCODE : $display"
        }
        return (($output | Out-String).Trim())
    }
    finally {
        Pop-Location
    }
}

$git = (Get-Command git -ErrorAction Stop).Source
$node = (Get-Command node -ErrorAction Stop).Source
$npm = (Get-Command npm.cmd -ErrorAction Stop).Source
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)
$parent = Split-Path -Parent $InstallRoot

if (Test-Path -LiteralPath $InstallRoot) {
    $existing = Get-ChildItem -LiteralPath $InstallRoot -Force
    if ($existing.Count -gt 0) {
        throw "InstallRoot is not empty; refusing to overwrite local files: $InstallRoot"
    }
}
else {
    Write-Host "RUN: New-Item -ItemType Directory -Force -Path $(Format-CommandPart $parent)"
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    Write-Host "RUN: New-Item -ItemType Directory -Path $(Format-CommandPart $InstallRoot)"
    New-Item -ItemType Directory -Path $InstallRoot | Out-Null
}

Invoke-Checked $git @('init', $InstallRoot) (Get-Location).Path
Invoke-Checked $git @('-C', $InstallRoot, 'remote', 'add', 'origin', $PinnedRepository) (Get-Location).Path
Invoke-Checked $git @('-C', $InstallRoot, 'config', 'filter.lfs.process', '') (Get-Location).Path
Invoke-Checked $git @('-C', $InstallRoot, 'config', 'filter.lfs.smudge', '') (Get-Location).Path
Invoke-Checked $git @('-C', $InstallRoot, 'config', 'filter.lfs.required', 'false') (Get-Location).Path
Invoke-Checked $git @('-c', 'filter.lfs.process=', '-c', 'filter.lfs.smudge=', '-c', 'filter.lfs.required=false', '-C', $InstallRoot, 'fetch', '--depth', '1', 'origin', $PinnedCommit) (Get-Location).Path
Invoke-Checked $git @('-C', $InstallRoot, 'checkout', '--detach', 'FETCH_HEAD') (Get-Location).Path

$actualCommit = Invoke-Captured $git @('-C', $InstallRoot, 'rev-parse', 'HEAD') (Get-Location).Path
if ($actualCommit -ne $PinnedCommit) {
    throw "Commit pin mismatch. Expected $PinnedCommit, received $actualCommit"
}

$actualLockBlob = Invoke-Captured $git @('-C', $InstallRoot, 'hash-object', 'package-lock.json') $InstallRoot
if ($actualLockBlob -ne $PinnedPackageLockBlob) {
    throw "package-lock.json does not match the audited lockfile blob. npm ci has not been run."
}

$nodeText = Invoke-Captured $node @('--version') (Get-Location).Path
$nodeVersion = [version]($nodeText.Trim().TrimStart('v'))
if ($nodeVersion -lt $MinimumNode) {
    throw "Node $nodeVersion is below OpenMotion's package.json engines.node >= $MinimumNode"
}
if ($nodeVersion -lt $RecommendedNode) {
    Write-Warning "Node $nodeVersion satisfies package.json engines.node, but the pinned README/CI baseline is Node $RecommendedNode. Runtime compatibility is not guaranteed by the engines field alone."
}

Invoke-Captured $npm @('--version') (Get-Location).Path | Out-Host

# npm ci is the only dependency-install command. No npm install/update is used.
Invoke-Checked $npm @('ci') $InstallRoot
Invoke-Checked $npm @('run', 'build:studio') $InstallRoot

if ($StartStudio) {
    if (-not $BackendOrigin) {
        throw 'StartStudio requires -BackendOrigin http://127.0.0.1:<port> for an already running local API. This script does not start PostgreSQL, Redis, S3, workers or the OpenMotion API.'
    }
    $backend = $null
    if (-not [Uri]::TryCreate($BackendOrigin, [UriKind]::Absolute, [ref]$backend)) {
        throw 'BackendOrigin must be an absolute URL.'
    }
    if ($backend.Scheme -ne 'http' -or $backend.Host -ne '127.0.0.1' -or
        $backend.Port -lt 1 -or $backend.AbsolutePath -ne '/' -or
        $backend.UserInfo -or $backend.Query -or $backend.Fragment) {
        throw 'BackendOrigin must be an uncredentialed http://127.0.0.1:<port>/ loopback origin.'
    }
    $env:OPENMOTION_STUDIO_BACKEND = $backend.GetLeftPart([UriPartial]::Authority)
    Write-Host 'Studio frontend will bind only to 127.0.0.1. The API backend must already be running on the loopback origin above.'
    Invoke-Checked $npm @('run', 'studio:dev', '--', '--host', '127.0.0.1') $InstallRoot
}
else {
    Write-Host 'Install and Studio build complete. To start the Studio frontend, rerun with -StartStudio -BackendOrigin http://127.0.0.1:<existing-api-port>.'
}

Write-Host "Pinned OpenMotion commit: $actualCommit"
Write-Host "Verified package-lock Git blob: $actualLockBlob"
Write-Host "Install location: $InstallRoot"
