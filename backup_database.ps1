param()
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    & $python -B scripts\transfer.py backup
    if ($LASTEXITCODE) {throw 'DAI command failed. See the message above.'}
} finally {Pop-Location}
