$ErrorActionPreference = 'Continue'
Set-Location 'ui-prototype'
$nodeProbe = 'const fs=require("fs");const p="node_modules/svelte/src/internal/index.js";try{console.log("NODE_READ_OK",fs.readFileSync(p).length)}catch(e){console.log("NODE_READ_FAIL",e.code,e.message)};const esbuild=require("esbuild");console.log("ESBUILD_VERSION",esbuild.version);esbuild.build({entryPoints:[p],bundle:true,write:false,platform:"browser"}).then(r=>console.log("ESBUILD_BUILD_OK",r.outputFiles[0].contents.length)).catch(e=>{console.error("ESBUILD_BUILD_FAIL",e.message);process.exitCode=1});'
& node -e $nodeProbe
Write-Output ('NODE_AND_ESBUILD_EXIT=' + $LASTEXITCODE)
& .\node_modules\.bin\esbuild.cmd --version
Write-Output ('ESBUILD_CLI_EXIT=' + $LASTEXITCODE)
& icacls node_modules /verify
Write-Output ('ACL_VERIFY_EXIT=' + $LASTEXITCODE)
