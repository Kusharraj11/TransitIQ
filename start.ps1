[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$Port = 8000,
    [ValidateRange(5, 600)][int]$StartupTimeoutSeconds = 120,
    [switch]$Foreground
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run .\setup.ps1 first.' }
$serverArgs = '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port", '--no-access-log'
if ($Foreground) {
    Push-Location $PSScriptRoot
    try {
        & $python @serverArgs
        if ($LASTEXITCODE -ne 0) { throw "Uvicorn exited with code $LASTEXITCODE." }
    }
    finally { Pop-Location }
    return
}

$run = Join-Path $PSScriptRoot '.run'
$record = Join-Path $run 'server.json'
if (Test-Path -LiteralPath $record) {
    $saved = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
    $existing = Get-Process -Id $saved.pid -ErrorAction SilentlyContinue
    if ($existing -and $existing.StartTime.ToUniversalTime().Ticks -eq $saved.started) {
        throw "TransitIQ is already running on port $($saved.port). Use .\stop.ps1 first."
    }
}
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    throw "Port $Port is already in use. Choose a different port with -Port."
}
New-Item -ItemType Directory -Path $run -Force | Out-Null
$stderr = Join-Path $run 'uvicorn.log'
$stdout = Join-Path $run 'stdout.log'
$server = Start-Process -FilePath $python -ArgumentList $serverArgs -WorkingDirectory $PSScriptRoot -WindowStyle Hidden `
    -RedirectStandardError $stderr -RedirectStandardOutput $stdout -PassThru
@{ pid = $server.Id; started = $server.StartTime.ToUniversalTime().Ticks; port = $Port } |
    ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath $record

$url = "http://127.0.0.1:$Port"
$startup = [System.Diagnostics.Stopwatch]::StartNew()
while ($startup.Elapsed.TotalSeconds -lt $StartupTimeoutSeconds) {
    if ($server.HasExited) { throw "The server exited. See $stderr" }
    try {
        $response = Invoke-WebRequest "$url/health" -TimeoutSec 2 -UseBasicParsing
        if ($response.StatusCode -eq 200) {
            Write-Host "Dashboard $url/dashboard"
            Write-Host "Swagger   $url/docs"
            return
        }
    }
    catch {
        if ($_.Exception.Response.StatusCode -eq 503) {
            throw "The server started but the dataset could not load. See $stderr"
        }
    }
    Start-Sleep -Milliseconds 250
}
throw "The server did not become ready within $StartupTimeoutSeconds seconds. See $stderr"
