[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) { throw 'Run .\setup.ps1 first.' }
    & .\.venv\Scripts\python.exe -m pytest tests -q --cov=app --cov-branch `
        --cov-report=term-missing --cov-report=html:reports/htmlcov
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally { Pop-Location }
