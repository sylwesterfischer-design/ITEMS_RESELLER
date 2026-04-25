@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "PS_SCRIPT=%SCRIPT_DIR%olx_credential_check.ps1"
set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"

if not exist "%PS_SCRIPT%" (
  echo [BLAD] Nie znaleziono pliku: %PS_SCRIPT%
  pause
  exit /b 1
)

if not exist "%PS_EXE%" (
  echo [BLAD] Nie znaleziono PowerShell: %PS_EXE%
  pause
  exit /b 1
)

echo Uruchamiam diagnostyke poswiadczen OLX/Allegro...
"%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%PS_SCRIPT%" -OpenCredentialManager -PauseAtEnd

endlocal
