param([ValidateSet('production','dev')][string]$Mode='production',[switch]$Rebuild,[switch]$Restart)
$ErrorActionPreference='Stop'
$cadenceRoot=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $cadenceRoot
$cadenceLogs=Join-Path $cadenceRoot '.tmp'
New-Item -ItemType Directory -Force -Path $cadenceLogs | Out-Null
$cadencePython=Join-Path $cadenceRoot '.venv/runtime/Scripts/python.exe'
if(-not(Test-Path -LiteralPath $cadencePython)){$cadencePython=Join-Path $cadenceRoot '.venv/Scripts/python.exe'}
if(-not(Test-Path -LiteralPath $cadencePython)){throw 'Create a local Python environment and install backend/requirements.txt first.'}
$cadenceNode=(Get-Command node -ErrorAction Stop).Source
$env:NEXT_TELEMETRY_DISABLED='1'
$env:CADENCE_BACKEND_URL='http://127.0.0.1:8000'
function Get-CadenceHealth {
 try{return Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2}catch{return $null}
}
function Stop-CadencePort([int]$Port){
 $listener=Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
 if(-not $listener){return}
 $proc=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener[0].OwningProcess)"
 if($Port -eq 8000 -and ($proc.CommandLine -notmatch 'uvicorn.*app.main:app' -or (Get-CadenceHealth).service -ne 'cadence')){throw 'Port 8000 cannot be confirmed as Cadence; no process was stopped.'}
 if($Port -eq 3000){
  try{$html=(Invoke-WebRequest -Uri 'http://127.0.0.1:3000' -TimeoutSec 3 -UseBasicParsing).Content}catch{$html=''}
  if($proc.CommandLine -notmatch 'next.*(start|dev)' -or $html -notmatch 'Cadence'){throw 'Port 3000 cannot be confirmed as Cadence; no process was stopped.'}
 }
 Stop-Process -Id $proc.ProcessId
}
if($Restart){Stop-CadencePort 3000;Stop-CadencePort 8000}
$stamp=[Guid]::NewGuid().ToString('N').Substring(0,8)
if(-not(Get-CadenceHealth)){
 $backendArgs=@('-m','uvicorn','app.main:app','--app-dir','backend','--host','127.0.0.1','--port','8000','--no-access-log')
 if(Test-Path -LiteralPath '.env'){$backendArgs+=@('--env-file','.env')}
 Start-Process -FilePath $cadencePython -ArgumentList $backendArgs -WorkingDirectory $cadenceRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $cadenceLogs "api-$stamp.log") -RedirectStandardError (Join-Path $cadenceLogs "api-$stamp-error.log") | Out-Null
}
$ready=$false
for($i=0;$i -lt 30;$i++){if((Get-CadenceHealth).service -eq 'cadence'){$ready=$true;break};Start-Sleep -Seconds 1}
if(-not $ready){throw 'Cadence API did not become ready. Inspect the local .tmp startup error log. No provider key is printed.'}
$uiReady=$false
try{$h=Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/health' -TimeoutSec 3;$uiReady=$h.service -eq 'cadence'}catch{}
if(-not $uiReady){
 if(Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue){throw 'Port 3000 is occupied or running an old build. Use -Restart after saving any interview.'}
 Push-Location (Join-Path $cadenceRoot 'frontend')
 try{
  if($Mode -eq 'production' -and ($Rebuild -or -not(Test-Path -LiteralPath '.next/BUILD_ID'))){& $cadenceNode 'node_modules/next/dist/bin/next' build;if($LASTEXITCODE -ne 0){throw 'Frontend build failed.'}}
  $frontArgs=@('node_modules/next/dist/bin/next',$(if($Mode -eq 'dev'){'dev'}else{'start'}),'--hostname','127.0.0.1','--port','3000')
  Start-Process -FilePath $cadenceNode -ArgumentList $frontArgs -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -RedirectStandardOutput (Join-Path $cadenceLogs "ui-$stamp.log") -RedirectStandardError (Join-Path $cadenceLogs "ui-$stamp-error.log") | Out-Null
 }finally{Pop-Location}
}
$ready=$false
for($i=0;$i -lt 60;$i++){try{$h=Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/health' -TimeoutSec 3;if($h.service -eq 'cadence'){$ready=$true;break}}catch{};Start-Sleep -Seconds 1}
if(-not $ready){throw 'Interface/proxy readiness failed. Inspect the local startup logs.'}
Write-Output 'Cadence ready: http://127.0.0.1:3000/'
Write-Output 'Same-origin API healthy: http://127.0.0.1:3000/api/health'
Write-Output 'Backend healthy: http://127.0.0.1:8000/health'
