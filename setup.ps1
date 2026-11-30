[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        & python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the project virtual environment.' }
    }
    $python = '.\.venv\Scripts\python.exe'
    & $python -c "import sys; assert sys.version_info[:2] == (3, 14), 'TransitIQ uses Python 3.14'"
    if ($LASTEXITCODE -ne 0) { throw 'Use Python 3.14 for the TransitIQ virtual environment.' }
    & $python -m pip install --disable-pip-version-check -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'The environment has incompatible dependencies.' }
    Write-Host 'TransitIQ is ready. Use .\start.ps1 to start it.'
}
finally { Pop-Location }
