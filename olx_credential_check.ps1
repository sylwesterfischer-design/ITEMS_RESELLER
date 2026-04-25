param(
    [switch]$OpenCredentialManager = $true,
    [switch]$PauseAtEnd = $true
)

$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "=== OLX / Allegro credential diagnostic ===" -ForegroundColor Cyan
Write-Host "Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor DarkGray
Write-Host ""

$cmdkeyPath = Join-Path $env:WINDIR "System32\cmdkey.exe"
$controlPath = Join-Path $env:WINDIR "System32\control.exe"
$rundllPath = Join-Path $env:WINDIR "System32\rundll32.exe"

if (-not (Test-Path $cmdkeyPath)) {
    Write-Host "cmdkey.exe not found at: $cmdkeyPath" -ForegroundColor Red
    exit 1
}

Write-Host "[1/3] Listing Windows Credential Manager entries..." -ForegroundColor Yellow
$cmdkeyOutput = & $cmdkeyPath /list 2>&1
$cmdkeyOutput | Out-Host

Write-Host ""
Write-Host "[2/3] Filtering likely marketplace/browser entries (olx|allegro|chrome|edge)..." -ForegroundColor Yellow
$filtered = $cmdkeyOutput | Select-String -Pattern "olx|allegro|chrome|edge" -CaseSensitive:$false -Context 0,2
if ($filtered) {
    $filtered | Out-Host
} else {
    Write-Host "No matching entries found in cmdkey output." -ForegroundColor DarkYellow
}

Write-Host ""
Write-Host "[3/3] Quick note:" -ForegroundColor Yellow
Write-Host "- For OLX login, active browser session is usually stored in cookies, not in plain cmdkey credentials."
Write-Host "- cmdkey can show related entries, but typically not your web-session cookie value."

if ($OpenCredentialManager) {
    Write-Host ""
    if (Test-Path $controlPath) {
        Write-Host "Opening Credential Manager UI..." -ForegroundColor Green
        Start-Process -FilePath $controlPath -ArgumentList "/name Microsoft.CredentialManager" | Out-Null
    } elseif (Test-Path $rundllPath) {
        Write-Host "Opening legacy credential UI..." -ForegroundColor Green
        Start-Process -FilePath $rundllPath -ArgumentList "keymgr.dll,KRShowKeyMgr" | Out-Null
    } else {
        Write-Host "Could not open UI automatically (control.exe/rundll32.exe not found)." -ForegroundColor Red
    }
}

Write-Host ""
Write-Host "Done." -ForegroundColor Cyan

if ($PauseAtEnd) {
    Write-Host ""
    Pause
}
