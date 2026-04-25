#Requires -Version 5.1
<#
  Uruchamia lokalny serwer MVP (http.server :8765) i opcjonalnie API research (:8766).
  Zapisuje logi do _logs/mvp_launch.log oraz stdout/stderr procesow HTTP/API.
#>
param(
  [Parameter(Mandatory = $true)]
  [string] $Root
)

$ErrorActionPreference = 'Stop'
# CMD przy "-Root "%~dp0"" potrafi wstrzyknac koncowy " (backslash przed "). Usun cudzyslowy i koncowe separatory.
$Root = $Root.Trim().Replace('"', '').TrimEnd('\', '/')
if (-not $Root) {
  throw "Parametr -Root jest pusty po oczyszczeniu sciezki."
}
$AppDir = Join-Path $Root 'apps\szybka-wystawka-mvp'
$ApiScript = Join-Path $Root 'automation\local_offer_api.py'
$LogDir = Join-Path $Root '_logs'
$null = New-Item -ItemType Directory -Force -Path $LogDir

$LaunchLog = Join-Path $LogDir 'mvp_launch.log'
$HttpOut = Join-Path $LogDir 'http_8765.stdout.log'
$HttpErr = Join-Path $LogDir 'http_8765.stderr.log'
$ApiOut = Join-Path $LogDir 'api_8766.stdout.log'
$ApiErr = Join-Path $LogDir 'api_8766.stderr.log'

function Write-LaunchLog([string] $Message) {
  $line = "{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
  Add-Content -LiteralPath $LaunchLog -Value $line -Encoding UTF8
}

function Test-PortOpen {
  param([int] $Port, [int] $TimeoutMs = 350)
  $tcp = $null
  try {
    $tcp = New-Object System.Net.Sockets.TcpClient
    $iar = $tcp.BeginConnect('127.0.0.1', $Port, $null, $null)
    if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
      return $false
    }
    $tcp.EndConnect($iar)
    return $true
  }
  catch {
    return $false
  }
  finally {
    if ($null -ne $tcp) {
      try { $tcp.Close() } catch { }
    }
  }
}

function Get-PythonLaunchInfo {
  $python = Get-Command python -ErrorAction SilentlyContinue
  if ($python -and $python.Source) {
    return @{ Exe = $python.Source; PrefixArgs = @() }
  }
  $py = Get-Command py -ErrorAction SilentlyContinue
  if ($py -and $py.Source) {
    return @{ Exe = $py.Source; PrefixArgs = @('-3') }
  }
  return $null
}

function Invoke-SmokeChecks {
  Write-LaunchLog "SMOKE: sprawdzam HTTP 8765..."
  try {
    $resp = Invoke-WebRequest -Uri 'http://127.0.0.1:8765/index.html' -UseBasicParsing -TimeoutSec 8
    $code = [int]$resp.StatusCode
    if ($code -lt 200 -or $code -ge 400) {
      throw "HTTP 8765 zwrocil status $code"
    }
  }
  catch {
    Write-LaunchLog "SMOKE FAIL: HTTP 8765/index.html niedostepny. $_"
    throw "Smoke fail: UI na 8765 nie odpowiada poprawnie."
  }

  Write-LaunchLog "SMOKE: sprawdzam API 8766 health..."
  try {
    $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8766/api/health' -TimeoutSec 8
  }
  catch {
    Write-LaunchLog "SMOKE FAIL: brak odpowiedzi z API 8766 /api/health. $_"
    throw "Smoke fail: API 8766 nie odpowiada."
  }

  if (-not $h.ok) {
    Write-LaunchLog "SMOKE FAIL: /api/health ok=false"
    throw "Smoke fail: API /api/health zwrocilo ok=false."
  }
  if (-not $h.enrich_ready) {
    $detail = [string]$h.enrich_error
    Write-LaunchLog "SMOKE FAIL: enrich_ready=false detail=$detail"
    throw "Smoke fail: API dziala, ale OCR/research niegotowy: $detail"
  }
  Write-LaunchLog "SMOKE PASS: 8765 i 8766 gotowe."
}

Write-LaunchLog "=== start_mvp_servers Root=$Root"

if (-not (Test-Path -LiteralPath (Join-Path $AppDir 'index.html'))) {
  Write-LaunchLog "ERROR: brak index.html w $AppDir"
  throw "Brak pliku index.html w $AppDir"
}

$pyInfo = Get-PythonLaunchInfo
if (-not $pyInfo) {
  Write-LaunchLog "ERROR: nie znaleziono python ani py w PATH"
  throw "Brak polecenia python/py w PATH. Zainstaluj Python 3 i dodaj do PATH, potem uruchom ponownie."
}
Write-LaunchLog "Python: $($pyInfo.Exe) PrefixArgs=$($pyInfo.PrefixArgs -join ' ')"

# --- HTTP 8765 ---
if (Test-PortOpen -Port 8765) {
  Write-LaunchLog "Port 8765 juz otwarty - pomijam start http.server."
}
else {
  Write-LaunchLog "Startuje http.server na 8765, katalog=$AppDir"
  $httpArgs = @()
  $httpArgs += $pyInfo.PrefixArgs
  $httpArgs += @('-m', 'http.server', '8765', '--directory', $AppDir)
  try {
    $p = Start-Process -FilePath $pyInfo.Exe -ArgumentList $httpArgs -WindowStyle Hidden `
      -RedirectStandardOutput $HttpOut -RedirectStandardError $HttpErr -PassThru
    Write-LaunchLog "http.server PID=$($p.Id)"
  }
  catch {
    Write-LaunchLog "ERROR Start-Process http.server: $_"
    throw
  }

  $deadline = (Get-Date).AddSeconds(30)
  $ok = $false
  while ((Get-Date) -lt $deadline) {
    if (Test-PortOpen -Port 8765) {
      $ok = $true
      break
    }
    Start-Sleep -Milliseconds 250
  }
  if (-not $ok) {
    Write-LaunchLog "ERROR: port 8765 nie nasluchuje po 30s. Zobacz: $HttpErr / $HttpOut"
    throw "Serwer HTTP (8765) nie wystartowal. Logi: $HttpErr"
  }
  Write-LaunchLog "Port 8765 OK (nasluch)."
}

# --- API 8766 ---
# Zawsze restartuj local_offer_api na starcie MVP, zeby nie wisial stary kod.
if (-not (Test-Path -LiteralPath $ApiScript)) {
  Write-LaunchLog "ERROR: brak $ApiScript - API research nie moze wystartowac."
  throw "Brak pliku API: $ApiScript"
}

if (Test-PortOpen -Port 8766) {
  try {
    $conn = Get-NetTCPConnection -LocalPort 8766 -State Listen -ErrorAction Stop | Select-Object -First 1
    $ownerPid = [int]$conn.OwningProcess
    $ownerProc = Get-CimInstance Win32_Process -Filter "ProcessId=$ownerPid" -ErrorAction SilentlyContinue
    $cmd = [string]$ownerProc.CommandLine
    if ($cmd -match 'local_offer_api\.py') {
      Write-LaunchLog "Port 8766 zajety przez stare local_offer_api (PID=$ownerPid). Restart procesu."
      Stop-Process -Id $ownerPid -Force -ErrorAction Stop
      Start-Sleep -Milliseconds 400
    }
    else {
      Write-LaunchLog "Port 8766 zajety przez inny proces PID=$ownerPid. CommandLine=$cmd"
      throw "Port 8766 jest zajety przez inny proces. Zamknij go i uruchom ponownie MVP."
    }
  }
  catch {
    Write-LaunchLog "ERROR podczas restartu procesu na 8766: $_"
    throw
  }
}

Write-LaunchLog "Startuje local_offer_api.py na 8766"
$apiArgs = @()
$apiArgs += $pyInfo.PrefixArgs
$apiArgs += @($ApiScript)
try {
  $p2 = Start-Process -FilePath $pyInfo.Exe -ArgumentList $apiArgs -WindowStyle Hidden `
    -RedirectStandardOutput $ApiOut -RedirectStandardError $ApiErr -PassThru
  Write-LaunchLog "API PID=$($p2.Id)"
}
catch {
  Write-LaunchLog "ERROR Start-Process API: $_"
  throw
}

$deadline = (Get-Date).AddSeconds(25)
$ok2 = $false
while ((Get-Date) -lt $deadline) {
  if (Test-PortOpen -Port 8766) {
    $ok2 = $true
    break
  }
  Start-Sleep -Milliseconds 250
}
if (-not $ok2) {
  Write-LaunchLog "ERROR: port 8766 nie nasluchuje po 25s. Logi: $ApiErr"
  throw "API (8766) nie wystartowalo. Logi: $ApiErr"
}
else {
  Write-LaunchLog "Port 8766 OK (nasluch)."
}

Invoke-SmokeChecks
Write-LaunchLog "Gotowe po smoke testach. Otwieram przegladarke."
Start-Process 'http://127.0.0.1:8765/index.html'
