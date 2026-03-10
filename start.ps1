param(
    [switch]$Web,
    [switch]$Desktop,
    [switch]$DesktopDev
)

# ============================================================================
#  J.A.R.V.I.S - One-Click Launcher
#  Activates venv, starts FastAPI backend (serves built-in frontend at /)
#  Usage: .\start.ps1
#         .\start.ps1 -Web
#         .\start.ps1 -Desktop
#         .\start.ps1 -DesktopDev
#
#  OPTIONAL - Remote access (free, HTTPS, access from phone/TV/anywhere):
#    1. Create free account at https://cloudflare.com → Zero Trust → Tunnels
#    2. Download cloudflared.exe: https://github.com/cloudflare/cloudflared/releases
#    3. Add to .env:  CLOUDFLARE_TUNNEL_TOKEN=<your token from Cloudflare dashboard>
#    4. Place cloudflared.exe in runtime/bin (or add it to PATH)
#
#  OPTIONAL - PIN protection (required when exposing to internet):
#    Add to .env:  JARVIS_PIN=1234
# ============================================================================

$ErrorActionPreference = "Stop"
# Get script directory - works whether run directly or via .\start.ps1
if ($PSScriptRoot) {
    $root = $PSScriptRoot
} elseif ($MyInvocation.MyCommand.Path) {
    $root = Split-Path -Parent $MyInvocation.MyCommand.Path
} else {
    # Fallback: assume script is in current directory
    $root = Get-Location | Select-Object -ExpandProperty Path
}

function Ensure-NpmDependencies {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Directory
    )

    $nodeModules = Join-Path $Directory "node_modules"
    if (-Not (Test-Path $nodeModules)) {
        Write-Host "        Installing npm dependencies in $Directory..." -ForegroundColor DarkGray
        Push-Location $Directory
        try {
            & npm install
        }
        finally {
            Pop-Location
        }
    }
}

if ((-Not $Web) -or $Desktop -or $DesktopDev) {
    Write-Host ""
    Write-Host "  +--------------------------------------------+" -ForegroundColor Cyan
    Write-Host "  |        J.A.R.V.I.S DESKTOP LAUNCHER        |" -ForegroundColor Cyan
    Write-Host "  +--------------------------------------------+" -ForegroundColor Cyan
    Write-Host ""

    $npmExe = Get-Command npm -ErrorAction SilentlyContinue
    if (-Not $npmExe) {
        Write-Host "  [!] npm not found in PATH." -ForegroundColor Red
        Write-Host "      Install Node.js before launching desktop mode." -ForegroundColor Yellow
        Read-Host "  Press Enter to exit"
        exit 1
    }

    $desktopDir = Join-Path $root "desktop"
    $frontendDir = Join-Path $root "new frontend"
    $pythonExe = Join-Path $root ".venv\\Scripts\\python.exe"

    if (-Not (Test-Path $desktopDir)) {
        Write-Host "  [!] Desktop shell not found at $desktopDir" -ForegroundColor Red
        Read-Host "  Press Enter to exit"
        exit 1
    }
    if (-Not (Test-Path $frontendDir)) {
        Write-Host "  [!] Frontend not found at $frontendDir" -ForegroundColor Red
        Read-Host "  Press Enter to exit"
        exit 1
    }
    if (-Not (Test-Path $pythonExe)) {
        Write-Host "  [!] Python executable not found in .venv" -ForegroundColor Red
        Write-Host "      Desktop mode expects the backend dependencies in .venv." -ForegroundColor Yellow
        Read-Host "  Press Enter to exit"
        exit 1
    }

    Write-Host "  [1/3] Checking desktop dependencies..." -ForegroundColor Yellow
    Ensure-NpmDependencies -Directory $frontendDir
    Ensure-NpmDependencies -Directory $desktopDir

    Write-Host "  [2/3] Checking Python environment..." -ForegroundColor Yellow
    Write-Host "        Using: $pythonExe" -ForegroundColor Green

    Write-Host "  [3/3] Launching desktop shell..." -ForegroundColor Yellow
    Push-Location $desktopDir
    try {
        if ($DesktopDev) {
            Write-Host "        Mode: development (Vite + Electron)" -ForegroundColor DarkGray
            & npm run dev
        } else {
            Write-Host "        Mode: local desktop shell" -ForegroundColor DarkGray
            & npm run start
        }
    }
    finally {
        Pop-Location
    }

    exit $LASTEXITCODE
}

# ── Load .env for tunnel tokens ────────────────────────────────────────────
$envFile = Join-Path $root ".env"
$tunnelToken  = $null
$ngrokToken   = $null
$jarvisPin    = $null
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*CLOUDFLARE_TUNNEL_TOKEN\s*=\s*(.+)') { $tunnelToken = $Matches[1].Trim() }
        if ($_ -match '^\s*NGROK_AUTH_TOKEN\s*=\s*(.+)')        { $ngrokToken  = $Matches[1].Trim() }
        if ($_ -match '^\s*JARVIS_PIN\s*=\s*(.+)')              { $jarvisPin   = $Matches[1].Trim() }
    }
}

Write-Host ""
Write-Host "  +--------------------------------------------+" -ForegroundColor Cyan
Write-Host "  |          J.A.R.V.I.S  LAUNCHER             |" -ForegroundColor Cyan
Write-Host "  |    Just A Rather Very Intelligent System    |" -ForegroundColor DarkCyan
Write-Host "  +--------------------------------------------+" -ForegroundColor Cyan
Write-Host ""

# -- 1. Activate virtual environment ------------------------------------------
$venvActivate = Join-Path $root ".venv\Scripts\Activate.ps1"
if (-Not (Test-Path $venvActivate)) {
    Write-Host "  [!] Virtual environment not found at .venv" -ForegroundColor Red
    Write-Host "      Run:  python -m venv .venv" -ForegroundColor Yellow
    Write-Host "      Then: pip install -r requirements.txt" -ForegroundColor Yellow
    Read-Host "  Press Enter to exit"
    exit 1
}

Write-Host "  [1/4] Checking virtual environment..." -ForegroundColor Yellow
$pythonExe = Join-Path $root ".venv\Scripts\python.exe"
if (-Not (Test-Path $pythonExe)) {
    Write-Host "  [!] Python executable not found in .venv" -ForegroundColor Red
    Write-Host "      Make sure .venv is properly set up." -ForegroundColor Yellow
    Read-Host "  Press Enter to exit"
    exit 1
}
Write-Host "        Using: $pythonExe" -ForegroundColor Green

# -- Set env vars for model loading -------------------------------------------
# Allow online download for first-time model fetch (large-v3, Silero, etc.)
$env:HF_HUB_OFFLINE = "0"
$env:TRANSFORMERS_OFFLINE = "0"

# -- 2. Start FastAPI backend (serves frontend at /) ---------------------------
Write-Host "  [2/4] Starting FastAPI backend..." -ForegroundColor Yellow

# Kill any stale Python processes holding port 8000 to prevent port-conflict crashes
Write-Host "        Checking for stale processes on port 8000..." -ForegroundColor DarkGray
$stalePids = @()
try {
    $netLines = netstat -ano 2>$null | Select-String ":8000\s" | Where-Object { $_ -match "LISTENING" }
    foreach ($line in $netLines) {
        $parts = ($line -split '\s+') | Where-Object { $_ -ne '' }
        if ($parts.Count -ge 5) { $stalePids += [int]$parts[-1] }
    }
} catch {}
if ($stalePids.Count -gt 0) {
    foreach ($spid in ($stalePids | Sort-Object -Unique)) {
        try { Stop-Process -Id $spid -Force -ErrorAction SilentlyContinue } catch {}
    }
    Start-Sleep -Seconds 2
    Write-Host "        Cleared stale processes on port 8000." -ForegroundColor DarkGray
}

try {
    $backendJob = Start-Process -PassThru -NoNewWindow -FilePath $pythonExe -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000" -WorkingDirectory $root -ErrorAction Stop
    Write-Host "        Backend PID: $($backendJob.Id)" -ForegroundColor Green
} catch {
    Write-Host "  [!] Failed to start backend: $_" -ForegroundColor Red
    Read-Host "  Press Enter to exit"
    exit 1
}

# -- 3. Build React frontend (while backend initializes in parallel) -----------
$frontendDir = Join-Path $root "new frontend"
$npmExe = Get-Command npm -ErrorAction SilentlyContinue
if ((Test-Path $frontendDir) -and $npmExe) {
    Write-Host "  [3/4] Building React frontend (backend loading in background)..." -ForegroundColor Yellow
    $distDir = Join-Path $frontendDir "dist"
    $nodeModules = Join-Path $frontendDir "node_modules"

    $savedEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"

    if (-Not (Test-Path $nodeModules)) {
        Write-Host "        Installing npm dependencies (first run)..." -ForegroundColor DarkGray
        Push-Location $frontendDir
        & npm install --silent 2>&1 | Out-Null
        Pop-Location
    }

    Push-Location $frontendDir
    & npm run build 2>&1 | Out-Null
    Pop-Location

    $ErrorActionPreference = $savedEAP

    if (Test-Path (Join-Path $distDir "index.html")) {
        Write-Host "        React build OK -> new frontend/dist/" -ForegroundColor Green
    } else {
        Write-Host "        [!] React build failed, falling back to legacy frontend" -ForegroundColor Yellow
    }
} elseif (Test-Path $frontendDir) {
    Write-Host "  [3/4] npm not found — skipping React build (using cached dist/)" -ForegroundColor Yellow
} else {
    Write-Host "  [3/4] No React frontend found — using legacy frontend" -ForegroundColor Yellow
}

Write-Host "        Waiting for backend to finish initializing..." -ForegroundColor DarkGray
Start-Sleep -Seconds 3

# -- 4. Optional: Start Cloudflare Tunnel (free HTTPS + remote access) ---------
$tunnelJob = $null
$tunnelUrl = $null

if ($tunnelToken) {
    # Find cloudflared executable (local folder first, then PATH)
    $cloudflaredExe = $null
    $localExe = Join-Path $root "runtime\bin\cloudflared.exe"
    $legacyLocalExe = Join-Path $root "cloudflared.exe"
    if (Test-Path $localExe) {
        $cloudflaredExe = $localExe
    } elseif (Test-Path $legacyLocalExe) {
        $cloudflaredExe = $legacyLocalExe
    } else {
        $found = Get-Command cloudflared -ErrorAction SilentlyContinue
        if ($found) { $cloudflaredExe = $found.Source }
    }

    if ($cloudflaredExe) {
        Write-Host "  [4] Starting Cloudflare Tunnel..." -ForegroundColor Yellow
        try {
            $tunnelJob = Start-Process -PassThru -NoNewWindow -FilePath $cloudflaredExe `
                -ArgumentList "tunnel", "--no-autoupdate", "run", "--token", $tunnelToken `
                -WorkingDirectory $root -ErrorAction Stop
            Write-Host "        Tunnel PID: $($tunnelJob.Id)" -ForegroundColor Green
            Start-Sleep -Seconds 3
            Write-Host "        Your public URL is in the Cloudflare dashboard." -ForegroundColor Cyan
            Write-Host "        (Zero Trust → Tunnels → your tunnel → Hostname)" -ForegroundColor DarkGray
        } catch {
            Write-Host "  [!] Failed to start Cloudflare Tunnel: $_" -ForegroundColor Red
        }
    } else {
        Write-Host "  [!] cloudflared.exe not found." -ForegroundColor Yellow
        Write-Host "      Download from https://github.com/cloudflare/cloudflared/releases" -ForegroundColor Yellow
        Write-Host "      and place it in: $(Join-Path $root 'runtime\bin')" -ForegroundColor Yellow
    }
} elseif ($ngrokToken) {
    # ── ngrok tunnel (free, no credit card required) ───────────────────────
    $ngrokExe = $null
    $localNgrok = Join-Path $root "runtime\bin\ngrok.exe"
    $legacyLocalNgrok = Join-Path $root "ngrok.exe"
    if (Test-Path $localNgrok) {
        $ngrokExe = $localNgrok
    } elseif (Test-Path $legacyLocalNgrok) {
        $ngrokExe = $legacyLocalNgrok
    } else {
        $found = Get-Command ngrok -ErrorAction SilentlyContinue
        if ($found) { $ngrokExe = $found.Source }
    }

    if ($ngrokExe) {
        Write-Host "  [4] Configuring & starting ngrok tunnel..." -ForegroundColor Yellow

        # One-time auth token setup
        & $ngrokExe config add-authtoken $ngrokToken 2>&1 | Out-Null

        try {
            $tunnelJob = Start-Process -PassThru -NoNewWindow -FilePath $ngrokExe `
                -ArgumentList "http", "8000", "--log=stdout" `
                -WorkingDirectory $root -ErrorAction Stop
            Write-Host "        ngrok PID: $($tunnelJob.Id)" -ForegroundColor Green

            # Wait and query the ngrok local API for the public URL
            $ngrokUrl = $null
            for ($i = 0; $i -lt 10; $i++) {
                Start-Sleep -Seconds 2
                try {
                    $resp = Invoke-RestMethod -Uri "http://localhost:4040/api/tunnels" -ErrorAction Stop
                    $ngrokUrl = ($resp.tunnels | Where-Object { $_.proto -eq "https" } | Select-Object -First 1).public_url
                    if ($ngrokUrl) { break }
                } catch {}
            }

            if ($ngrokUrl) {
                $script:tunnelUrl = $ngrokUrl
                Write-Host "        Public URL: $ngrokUrl" -ForegroundColor Cyan
            } else {
                Write-Host "        Tunnel started. Check http://localhost:4040 for your URL." -ForegroundColor Cyan
            }
        } catch {
            Write-Host "  [!] Failed to start ngrok: $_" -ForegroundColor Red
        }
    } else {
        Write-Host "  [!] ngrok.exe not found." -ForegroundColor Yellow
        Write-Host "      Download from https://ngrok.com/download" -ForegroundColor Yellow
        Write-Host "      and place ngrok.exe in: $(Join-Path $root 'runtime\bin')" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [TIP] Add NGROK_AUTH_TOKEN=<token> to .env for free remote access" -ForegroundColor DarkGray
    Write-Host "        Get a free token at https://ngrok.com (no credit card)" -ForegroundColor DarkGray
}

# -- Ready ---------------------------------------------------------------------
Write-Host ""
Write-Host "  +--------------------------------------------+" -ForegroundColor Green
Write-Host "  |         J.A.R.V.I.S IS ONLINE              |" -ForegroundColor Green
Write-Host "  |                                            |" -ForegroundColor Green
Write-Host "  |  Local:    http://localhost:8000            |" -ForegroundColor White
if ($tunnelJob -and $tunnelToken) {
Write-Host "  |  Remote:   Check Cloudflare dashboard       |" -ForegroundColor Cyan
} elseif ($tunnelJob -and $ngrokToken) {
    if ($script:tunnelUrl) {
Write-Host "  |  Remote:   $($script:tunnelUrl.PadRight(30)) |" -ForegroundColor Cyan
    } else {
Write-Host "  |  Remote:   http://localhost:4040 (ngrok UI) |" -ForegroundColor Cyan
    }
}
Write-Host "  |  API Docs: http://localhost:8000/docs       |" -ForegroundColor White
if ($jarvisPin) {
Write-Host "  |  PIN:      Enabled                         |" -ForegroundColor Yellow
} else {
Write-Host "  |  PIN:      Not set (localhost only)         |" -ForegroundColor DarkGray
}
Write-Host "  |                                            |" -ForegroundColor Green
Write-Host "  |  Press Ctrl+C to shut down                 |" -ForegroundColor DarkGray
Write-Host "  +--------------------------------------------+" -ForegroundColor Green
Write-Host ""

# Open browser automatically
Start-Process "http://localhost:8000"

# -- Keep alive and cleanup on Ctrl+C -----------------------------------------
try {
    Write-Host "  Jarvis is running. Press Ctrl+C to stop." -ForegroundColor DarkGray
    while ($true) {
        if ($backendJob.HasExited) {
            Write-Host "  [!] Backend process exited unexpectedly." -ForegroundColor Red
            break
        }
        Start-Sleep -Seconds 2
    }
}
finally {
    Write-Host ""
    Write-Host "  Shutting down J.A.R.V.I.S..." -ForegroundColor Yellow

    if ($backendJob -and -Not $backendJob.HasExited) {
        Stop-Process -Id $backendJob.Id -Force -ErrorAction SilentlyContinue
        Write-Host "    Backend stopped." -ForegroundColor DarkGray
    }
    if ($tunnelJob -and -Not $tunnelJob.HasExited) {
        Stop-Process -Id $tunnelJob.Id -Force -ErrorAction SilentlyContinue
        Write-Host "    Tunnel stopped." -ForegroundColor DarkGray
    }
    Write-Host "  Done." -ForegroundColor Cyan
}
