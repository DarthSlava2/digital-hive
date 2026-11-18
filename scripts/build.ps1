[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$apiDir = Join-Path $repoRoot 'apps/api'
$webDir = Join-Path $repoRoot 'apps/web'
$venvPython = Join-Path $repoRoot '.venv/Scripts/python.exe'

if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    throw "Repository virtual environment not found: $venvPython. Create .venv and install apps/api/requirements.txt first."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw 'Node.js and npm are required to build the frontend.'
}
if (-not (Test-Path -LiteralPath (Join-Path $webDir 'package-lock.json'))) {
    throw 'apps/web/package-lock.json is required for a reproducible install.'
}

$envFile = Join-Path $repoRoot '.env'
if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
    throw 'Missing .env. Copy .env.example to .env and configure deployment values first.'
}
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
if (-not $env:NEXT_PUBLIC_API_BASE_URL -or $env:NEXT_PUBLIC_API_BASE_URL -like '*example.invalid*') {
    throw 'Set NEXT_PUBLIC_API_BASE_URL in .env to the deployed API URL before building.'
}

Push-Location $repoRoot
try {
    & $venvPython -m pip install -r (Join-Path $apiDir 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }
    Push-Location $webDir
    try {
        & npm.cmd ci
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Next.js production build failed.' }
    }
    finally { Pop-Location }
}
finally { Pop-Location }

Write-Host 'Production build completed. Generated .venv, node_modules, .next, and SQLite data are local artifacts.'
