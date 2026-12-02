# Run the API with its own environment, regardless of the shell's activated venv.
$ErrorActionPreference = 'Stop'
$backendPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $backendPython)) {
    throw 'Backend environment missing. Create backend/.venv and install requirements.txt plus requirements-ml.txt.'
}
Push-Location $PSScriptRoot
try {
    if (-not $env:OMP_NUM_THREADS) { $env:OMP_NUM_THREADS = '2' }
    if (-not $env:MKL_NUM_THREADS) { $env:MKL_NUM_THREADS = '2' }
    & $backendPython -c "import uvicorn"
    if ($LASTEXITCODE -ne 0) { throw 'Install API dependencies into backend/.venv before starting.' }
    & $backendPython -m uvicorn app.main:app --reload
} finally {
    Pop-Location
}
