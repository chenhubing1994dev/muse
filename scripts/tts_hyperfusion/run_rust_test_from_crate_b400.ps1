$ErrorActionPreference = 'Continue'
$env:RUSTUP_HOME = 'D:\Tools\rustup'
$env:CARGO_HOME = 'D:\Tools\Cargo'
$env:PATH = "$env:CARGO_HOME\bin;$env:PATH"
$cargo = Join-Path $env:CARGO_HOME 'bin\cargo.exe'
$configPath = (Resolve-Path 'desktop/src-tauri/tauri.conf.json').Path
Write-Output ("CONFIG_PATH=" + $configPath)
Write-Output ("CONFIG_EXISTS=" + (Test-Path -LiteralPath $configPath))
Write-Output ("CONFIG_BYTES=" + (Get-Item -LiteralPath $configPath).Length)
Push-Location 'desktop/src-tauri'
Write-Output ("PWD=" + (Get-Location).Path)
& $cargo test --offline 2>&1
$code=$LASTEXITCODE
Write-Output ("CARGO_TEST_EXIT=" + $code)
Pop-Location
exit $code
