$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$repairedPython=Join-Path $projectRoot '.venv\runtime\Scripts\python.exe'
if(Test-Path -LiteralPath $repairedPython){$python=$repairedPython}
if(-not(Test-Path -LiteralPath $python)){throw 'Create .venv and install backend/requirements.txt first.'}
if(Test-Path -LiteralPath '.env'){
 & $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --env-file .env --no-access-log
}else{
 & $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
}

