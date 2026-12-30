<#
.SYNOPSIS
    Installs any missing dependencies for Crosswire Parley, starts the FastAPI
    backend and React/Vite companion UI, waits until both are ready, and prints
    their URLs.

.EXAMPLE
    .\start.ps1
    .\start.ps1 -OpenBrowser
    .\start.ps1 -BackendPort 8001 -FrontendPort 5174
#>
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$VenvDir = Join-Path $BackendDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$EnvFile = Join-Path $Root ".env"
$EnvExample = Join-Path $Root ".env.example"

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}

function Ensure-Command([string]$Command, [string]$WingetId, [string]$InstallHint) {
    if (Get-Command $Command -ErrorAction SilentlyContinue) {
        return
    }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Step "$Command not found. Installing $WingetId via winget..."
        winget install --id $WingetId -e --accept-source-agreements --accept-package-agreements
        Refresh-Path
    }
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) {
        throw "$Command is required but was not found on PATH. $InstallHint"
    }
}

function Test-PortInUse([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if ($async.AsyncWaitHandle.WaitOne(150)) {
            $client.EndConnect($async)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Wait-ForUrl([string]$Url, [System.Diagnostics.Process]$Proc, [string]$Label, [int]$TimeoutSec = 45) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if ($Proc.HasExited) {
            throw "$Label exited early with code $($Proc.ExitCode)."
        }
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500) {
                return
            }
        } catch {
            Start-Sleep -Milliseconds 400
        }
    }
    throw "Timed out waiting for $Label at $Url after ${TimeoutSec}s."
}

function Stop-ProcessTree([System.Diagnostics.Process]$Proc) {
    if ($null -ne $Proc -and -not $Proc.HasExited) {
        & taskkill /T /F /PID $Proc.Id 2>$null | Out-Null
    }
}

# 1. Prerequisites
Ensure-Command -Command "python" -WingetId "Python.Python.3.12" -InstallHint "Install Python 3.11+ from https://www.python.org/downloads/."
$pyVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$pyParts = $pyVersion.Split(".")
if ([int]$pyParts[0] -lt 3 -or ([int]$pyParts[0] -eq 3 -and [int]$pyParts[1] -lt 11)) {
    throw "Python 3.11+ is required (found $pyVersion)."
}

Ensure-Command -Command "node" -WingetId "OpenJS.NodeJS.LTS" -InstallHint "Install Node.js 20+ from https://nodejs.org/."
Ensure-Command -Command "npm" -WingetId "OpenJS.NodeJS.LTS" -InstallHint "Install Node.js 20+ (includes npm) from https://nodejs.org/."
$nodeMajor = [int]((& node -p "process.versions.node.split('.')[0]").Trim())
if ($nodeMajor -lt 20) {
    Write-Warning "Node.js 20+ is recommended (found v$nodeMajor)."
}

# 2. Environment file
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Write-Step "Creating .env from .env.example (add your LLM/Twilio keys for live calls)..."
    Copy-Item $EnvExample $EnvFile
}

# 3. Backend virtual environment & dependencies
if (-not (Test-Path $VenvPython)) {
    Write-Step "Creating Python virtual environment in backend\.venv..."
    & python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create virtual environment."
    }
}

$expectedSrc = (Join-Path $BackendDir "src").ToLowerInvariant()
$backendCheck = "import importlib.util, os, sys; mods = ('app','uvicorn','fastapi','litellm','aiosqlite','twilio','rapidfuzz','pydantic_settings','httpx','multipart'); missing = [m for m in mods if importlib.util.find_spec(m) is None]; spec = None if missing else importlib.util.find_spec('app'); origin = '' if not spec or not spec.origin else os.path.realpath(os.path.dirname(os.path.dirname(spec.origin))).lower(); expected = os.path.realpath(sys.argv[1]).lower(); sys.exit(0 if (not missing and origin == expected) else 2)"
& $VenvPython -c $backendCheck $expectedSrc
if ($LASTEXITCODE -ne 0) {
    Write-Step "Installing backend dependencies (editable, including dev tools)..."
    Push-Location $BackendDir
    try {
        & $VenvPython -m pip install -e ".[dev]"
        if ($LASTEXITCODE -ne 0) {
            throw "pip install failed."
        }
    } finally {
        Pop-Location
    }
}

# 4. Frontend dependencies
$viteBin = Join-Path $FrontendDir "node_modules\.bin\vite.cmd"
if (-not (Test-Path $viteBin)) {
    Write-Step "Installing frontend dependencies (npm install)..."
    Push-Location $FrontendDir
    try {
        & npm install
        if ($LASTEXITCODE -ne 0) {
            throw "npm install failed."
        }
    } finally {
        Pop-Location
    }
}

# 5. Port checks
if (Test-PortInUse $BackendPort) {
    throw "Port $BackendPort is already in use. Stop the existing process or pass -BackendPort <port>."
}
if (Test-PortInUse $FrontendPort) {
    throw "Port $FrontendPort is already in use. Stop the existing process or pass -FrontendPort <port>."
}

# 6. Start backend & frontend
$backendUrl = "http://localhost:$BackendPort"
$frontendUrl = "http://localhost:$FrontendPort"
$healthUrl = "http://127.0.0.1:$BackendPort/health"
$frontendProbeUrl = "http://localhost:$FrontendPort/"

$backendProc = $null
$frontendProc = $null

try {
    Write-Step "Starting backend on $backendUrl..."
    $backendProc = Start-Process `
        -FilePath $VenvPython `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $BackendDir `
        -NoNewWindow `
        -PassThru

    Write-Step "Starting frontend on $frontendUrl..."
    $env:BROKER_BACKEND_URL = $backendUrl
    $frontendProc = Start-Process `
        -FilePath "cmd.exe" `
        -ArgumentList "/c", "npm", "run", "dev", "--", "--port", "$FrontendPort", "--strictPort" `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow `
        -PassThru

    Write-Step "Waiting for services to become ready..."
    Wait-ForUrl -Url $healthUrl -Proc $backendProc -Label "Backend"
    Wait-ForUrl -Url $frontendProbeUrl -Proc $frontendProc -Label "Frontend"

    Write-Host ""
    Write-Host "Crosswire Parley is running!" -ForegroundColor Green
    Write-Host "  App (UI):     $frontendUrl" -ForegroundColor Green
    Write-Host "  Backend API:  $backendUrl"
    Write-Host "  Health:       $backendUrl/health"
    Write-Host "  API Docs:     $backendUrl/docs"
    Write-Host ""
    Write-Host "Press Ctrl+C to stop both servers." -ForegroundColor Yellow

    if ($OpenBrowser) {
        Start-Process $frontendUrl
    }

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Milliseconds 500
    }
} finally {
    Write-Host ""
    Write-Step "Stopping servers..."
    Stop-ProcessTree $frontendProc
    Stop-ProcessTree $backendProc
}
