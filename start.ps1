param()
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (!(Test-Path -LiteralPath 'work\dai\phase1\desk-8011.profile')) {throw 'Restore the working database first.'}
    & $python -B phase1.py --offline-analysis --port 8011
    if ($LASTEXITCODE) {throw 'DAI command failed. See the message above.'}
} finally {Pop-Location}
