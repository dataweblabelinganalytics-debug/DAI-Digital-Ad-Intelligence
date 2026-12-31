param([Parameter(Mandatory=$true)][string]$Package, [switch]$StageOnly)
$ErrorActionPreference = 'Stop'
$resolved = (Resolve-Path -LiteralPath $Package).Path
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    $options = @('restore','--package',$resolved)
    if ($StageOnly) {$options += '--stage-only'}
    & $python -B scripts\transfer.py @options
    if ($LASTEXITCODE) {throw 'DAI command failed. See the message above.'}
} finally {Pop-Location}
