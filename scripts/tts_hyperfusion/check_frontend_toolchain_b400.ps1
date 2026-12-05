$ErrorActionPreference = 'Continue'
foreach ($name in @('node','npm','cargo','rustc','rustup')) {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    if ($command) { Write-Output ("TOOL " + $name + " " + $command.Source) }
    else { Write-Output ("TOOL " + $name + " MISSING") }
}
foreach ($path in @(
    'ui-prototype/node_modules',
    'ui-prototype/package-lock.json',
    'ui-prototype/dist/index.html',
    'desktop/src-tauri/Cargo.lock',
    'desktop/src-tauri/target/release/muse-desktop.exe',
    'D:/Tools/Cargo/bin/cargo.exe',
    'D:/Tools/rustup/toolchains'
)) {
    Write-Output ("PATH " + $path + " " + (Test-Path -LiteralPath $path))
}
