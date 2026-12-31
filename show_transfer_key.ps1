param([Parameter(Mandatory=$true)][string]$Package)
$ErrorActionPreference = 'Stop'
$resolved = (Resolve-Path -LiteralPath $Package).Path
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    & $python -B scripts\transfer.py key --package $resolved
    if ($LASTEXITCODE) {throw 'DAI command failed. See the message above.'}
} finally {Pop-Location}
