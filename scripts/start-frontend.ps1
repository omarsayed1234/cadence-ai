$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath (Join-Path $projectRoot 'frontend')
$env:NEXT_TELEMETRY_DISABLED='1'
node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 3000

