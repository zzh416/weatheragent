[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8502,
    [string]$PythonPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Resolve-CompatiblePython {
    param([string]$Executable, [string[]]$LauncherArgs = @())

    if (-not $Executable -or $Executable -like '*\Microsoft\WindowsApps\*' -or
        -not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return
    }

    try {
        $resolved = & $Executable @LauncherArgs -I -B -c 'import sys; print(sys.executable) if sys.version_info >= (3, 10) else sys.exit(1)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $resolved -is [string] -and $resolved) {
            return $resolved
        }
    } catch {
        # An existing virtual environment may refer to a Python that was removed.
    }
}

function Find-BasePython {
    if ($PythonPath) {
        $selected = Resolve-CompatiblePython -Executable $PythonPath
        if (-not $selected) {
            throw 'PythonPath must point to a working Python 3.10 or newer executable.'
        }
        return $selected
    }

    foreach ($name in @('python.exe', 'python3.exe', 'py.exe')) {
        foreach ($command in @(Get-Command $name -All -CommandType Application -ErrorAction SilentlyContinue)) {
            $launcherArgs = if ($name -eq 'py.exe') { @('-3') } else { @() }
            $selected = Resolve-CompatiblePython -Executable $command.Source -LauncherArgs $launcherArgs
            if ($selected) { return $selected }
        }
    }
    throw 'Install Python 3.10 or newer, or provide its executable with -PythonPath.'
}

function Start-LocalPostgres {
    $docker = Get-Command 'docker.exe' -CommandType Application -ErrorAction SilentlyContinue
    if (-not $docker) {
        throw 'PostgreSQL is required. Set DATABASE_URL in .env or install and start Docker Desktop.'
    }

    Write-Host 'Starting the local PostgreSQL service.'
    & $docker.Source compose up -d --wait --wait-timeout 60 db
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not start PostgreSQL. Check that Docker Desktop is running, or set DATABASE_URL in .env.'
    }

    $binding = & $docker.Source compose port db 5432
    if ($LASTEXITCODE -ne 0 -or -not ($binding -match '^127\.0\.0\.1:(\d+)$')) {
        throw 'Could not determine the local PostgreSQL port.'
    }
    $databasePort = $Matches[1]
    $env:DATABASE_URL = "postgresql://travel:travel123@127.0.0.1:$databasePort/travel_agent"
    Write-Host "PostgreSQL is ready at 127.0.0.1:$databasePort."
}

$previousPath = $env:PATH
$previousPythonPath = $env:PYTHONPATH
$previousDatabaseUrl = $env:DATABASE_URL
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:PYTHONPATH = $null
    $environment = Join-Path $PSScriptRoot '.venv'
    $environmentPython = Resolve-CompatiblePython -Executable (Join-Path $environment 'Scripts\python.exe')

    if (-not $environmentPython -and (Test-Path -LiteralPath $environment)) {
        $environment = Join-Path $PSScriptRoot '.venv-start'
        $environmentPython = Resolve-CompatiblePython -Executable (Join-Path $environment 'Scripts\python.exe')
        Write-Host 'The existing .venv is unavailable. Using .venv-start.'
    }

    if (-not $environmentPython) {
        if (Test-Path -LiteralPath $environment) {
            throw "The startup environment is unusable: $environment. Rename it and run the script again."
        }
        $basePython = Find-BasePython
        Write-Host "Creating virtual environment at $environment"
        & $basePython -I -B -m venv $environment
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
        $environmentPython = Resolve-CompatiblePython -Executable (Join-Path $environment 'Scripts\python.exe')
        if (-not $environmentPython) { throw 'Python could not be started in the new environment.' }
    }

    $scripts = Join-Path $environment 'Scripts'
    $env:PATH = "$scripts;$previousPath"
    $requirements = Join-Path $PSScriptRoot 'travel_agent\requirements.txt'
    $stamp = Join-Path $environment '.weatheragent-requirements.sha256'
    $requiredHash = (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash
    $installedHash = if (Test-Path -LiteralPath $stamp -PathType Leaf) {
        ([string](Get-Content -LiteralPath $stamp -Raw)).Trim()
    }
    $needsUvx = -not (Get-Command 'uvx.exe' -CommandType Application -ErrorAction SilentlyContinue)

    if ($installedHash -ne $requiredHash -or $needsUvx) {
        $pipReady = $false
        try {
            & $environmentPython -I -B -m pip --version *> $null
            $pipReady = $LASTEXITCODE -eq 0
        } catch {
            # A virtual environment created by another tool may not include pip.
        }
        if (-not $pipReady) {
            & $environmentPython -I -B -m ensurepip --upgrade
            if ($LASTEXITCODE -ne 0) { throw 'Could not prepare pip in the project environment.' }
        }

        Write-Host 'Installing project dependencies.'
        $installArgs = @('-I', '-B', '-m', 'pip', 'install', '--disable-pip-version-check', '-r', $requirements)
        if ($needsUvx) { $installArgs += 'uv' }
        & $environmentPython @installArgs
        if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
        Set-Content -LiteralPath $stamp -Value $requiredHash -Encoding Ascii
    }

    if (-not (Test-Path -LiteralPath '.env' -PathType Leaf)) {
        Write-Host 'For trip planning, copy .env.example to .env and configure the required API keys.'
    }

    $databaseSetting = @'
import os
from dotenv import load_dotenv

load_dotenv(".env")
print("configured" if os.getenv("DATABASE_URL", "").strip() else "missing")
'@ | & $environmentPython -I -B -
    if ($LASTEXITCODE -ne 0) { throw 'Could not read the PostgreSQL setting.' }
    if ($databaseSetting -eq 'missing') { Start-LocalPostgres }

    Write-Host "Open http://127.0.0.1:$Port/ in your browser. Press Ctrl+C to stop the server."
    & $environmentPython -B -X utf8 -m uvicorn 'travel_agent.api.server:app' --host '127.0.0.1' --port $Port
    if ($LASTEXITCODE -ne 0) { throw "The server exited with code $LASTEXITCODE." }
} finally {
    $env:PATH = $previousPath
    $env:PYTHONPATH = $previousPythonPath
    $env:DATABASE_URL = $previousDatabaseUrl
    Pop-Location
}
