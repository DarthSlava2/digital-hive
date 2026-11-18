[CmdletBinding()]
param(
    [string]$ApiHost = '127.0.0.1',
    [int]$ApiPort = 8000,
    [string]$WebHost = '127.0.0.1',
    [int]$WebPort = 3000
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$apiDir = Join-Path $repoRoot 'apps/api'
$webDir = Join-Path $repoRoot 'apps/web'
$venvPython = Join-Path $repoRoot '.venv/Scripts/python.exe'
$node = (Get-Command node -ErrorAction SilentlyContinue).Source
$nextCli = Join-Path $webDir 'node_modules/next/dist/bin/next'
$webNodeModules = Join-Path $webDir 'node_modules'
$webBuild = Join-Path $webDir '.next/BUILD_ID'
$envFile = Join-Path $repoRoot '.env'

if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) { throw "Missing repo-local Python environment: $venvPython" }
if (-not $node) { throw 'Node.js is required.' }
if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) { throw 'Missing .env. Copy .env.example and configure it first.' }
if (-not (Test-Path -LiteralPath $webNodeModules -PathType Container) -or -not (Test-Path -LiteralPath $nextCli -PathType Leaf)) { throw 'Frontend dependencies are missing; run scripts/build.ps1 first.' }
if (-not (Test-Path -LiteralPath $webBuild -PathType Leaf)) { throw 'Production frontend build is missing; run scripts/build.ps1 first.' }

foreach ($line in Get-Content -LiteralPath $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') {
        $name = $Matches[1]
        $value = $Matches[2].Trim()
        if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        [Environment]::SetEnvironmentVariable($name, $value, 'Process')
    }
}
if (-not $env:DATABASE_URL) { throw 'DATABASE_URL is required. Use a SQLite URL; the default is sqlite:///./data.db (apps/api/data.db).' }
if ($env:DATABASE_URL -notlike 'sqlite:*') { throw 'This deployment script supports SQLite only.' }
if (-not $env:NEXT_PUBLIC_API_BASE_URL -or $env:NEXT_PUBLIC_API_BASE_URL -like '*example.invalid*') { throw 'NEXT_PUBLIC_API_BASE_URL must be set to the API URL used for the production build.' }
if (-not $env:RENTAL_MODERATOR_TOKEN -or $env:RENTAL_MODERATOR_TOKEN -like 'ЗАДАЙТЕ_*') { throw 'Set a random RENTAL_MODERATOR_TOKEN before starting.' }
if ($ApiPort -lt 1 -or $ApiPort -gt 65535 -or $WebPort -lt 1 -or $WebPort -gt 65535) { throw 'Ports must be between 1 and 65535.' }

# Resolve relative SQLite paths against apps/api, matching the backend's normal data.db location.
$apiProcess = $null
$webProcess = $null
try {
    $apiProcess = Start-Process -FilePath $venvPython -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', $ApiHost, '--port', "$ApiPort", '--app-dir', $apiDir) -WorkingDirectory $apiDir -PassThru -NoNewWindow
    $webProcess = Start-Process -FilePath $node -ArgumentList @($nextCli, 'start', '--hostname', $WebHost, '--port', "$WebPort") -WorkingDirectory $webDir -PassThru -NoNewWindow
    Write-Host "API: http://${ApiHost}:${ApiPort}"
    Write-Host "Web: http://${WebHost}:${WebPort}"
    Write-Host 'Press Ctrl+C to stop both services.'
    while (-not $apiProcess.HasExited -and -not $webProcess.HasExited) {
        Start-Sleep -Seconds 1
        $apiProcess.Refresh()
        $webProcess.Refresh()
    }
    if ($apiProcess.HasExited) { throw "API exited with code $($apiProcess.ExitCode)." }
    if ($webProcess.HasExited) { throw "Web server exited with code $($webProcess.ExitCode)." }
}
finally {
    foreach ($process in @($webProcess, $apiProcess)) {
        if ($null -ne $process) {
            $process.Refresh()
            if (-not $process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
        }
    }
}
