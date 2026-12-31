param()
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors
    $sm = Join-Path $env:ProgramFiles 'NVIDIA Corporation\NVSMI\nvidia-smi.exe'
    if (Test-Path -LiteralPath $sm) {& $sm} elseif (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {nvidia-smi}
    & $python -B scripts\environment.py
    if ($LASTEXITCODE) {throw 'DAI command failed. See the message above.'}
} finally {Pop-Location}
