# Run the API with its own environment, regardless of the shell's activated venv.
$ErrorActionPreference = 'Stop'
$backendPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $backendPython)) {
    throw 'Backend environment missing. Create backend/.venv and install requirements.txt plus requirements-ml.txt.'
}
Push-Location $PSScriptRoot
try {
    & $backendPython -c "import torch, transformers, uvicorn"
    if ($LASTEXITCODE -ne 0) { throw 'Install requirements.txt and requirements-ml.txt into backend/.venv before starting.' }
    & $backendPython -m uvicorn app.main:app --reload
} finally {
    Pop-Location
}
