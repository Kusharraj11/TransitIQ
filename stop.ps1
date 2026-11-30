[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$record = Join-Path $PSScriptRoot '.run\server.json'
if (-not (Test-Path -LiteralPath $record)) {
    Write-Host 'No background TransitIQ server is registered.'
    return
}
$saved = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
$process = Get-Process -Id $saved.pid -ErrorAction SilentlyContinue
if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq $saved.started) {
    # The Windows venv launcher starts a child Python process. Stop the owned tree.
    & taskkill.exe /PID $process.Id /T /F
    if ($LASTEXITCODE -ne 0 -and -not $process.HasExited) { throw 'Could not stop TransitIQ.' }
}
Remove-Item -LiteralPath $record
Write-Host 'TransitIQ is stopped.'
