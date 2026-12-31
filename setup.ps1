[CmdletBinding()]
param([switch]$DownloadModel)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (!(Test-Path -LiteralPath $python)) {
        if (Test-Path -LiteralPath '.venv') {throw 'Incomplete .venv. Inspect it before proceeding.'}
        if (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv .venv }
        else { python -m venv .venv }
        if ($LASTEXITCODE) {throw 'Install Python 3.12 x64 and its Windows launcher.'}
    }
    & $python -B -c "import sys;sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 else 1)"
    if ($LASTEXITCODE) {throw 'Python 3.12 x64 required.'}
    & $python -B -m pip install --disable-pip-version-check --no-compile -r requirements-dai.txt
    if ($LASTEXITCODE) {throw 'Dependency install failed.'}
    & $python -B -m pip install --disable-pip-version-check --no-compile --no-deps -e .
    if ($LASTEXITCODE) {throw 'Local package install failed.'}
    if (!(Test-Path -LiteralPath 'templates\Template.xlsx')) {
        [IO.File]::Copy((Join-Path $PSScriptRoot 'templates\Portable.xlsx'), (Join-Path $PSScriptRoot 'templates\Template.xlsx'), $false)
    }
    if (!(Test-Path -LiteralPath '.env')) {
        [IO.File]::Copy((Join-Path $PSScriptRoot '.env.example'), (Join-Path $PSScriptRoot '.env'), $false)
    }
    if ($DownloadModel) {
        & $python -B scripts\environment.py download
        if ($LASTEXITCODE) {throw 'Large V3 download or verification failed.'}
    }
    Write-Host 'Setup complete. Run verify_environment.ps1 before processing.'
} finally {Pop-Location}
