@echo off
setlocal
REM %~dp0 konczy sie na \ — przy wywolaniu -Root "%ROOT%" znak \ ucieka zamykajacy cudzyslow w cmd (psuje sciezke w PowerShell).
set "ROOT=%~dp0"
set "ROOT_ARG=%ROOT:~0,-1%"

set "APP_DIR=%ROOT%apps\szybka-wystawka-mvp"
set "INDEX=%APP_DIR%\index.html"
set "START_PS=%ROOT%tools\start_mvp_servers.ps1"

set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%PS_EXE%" (
  set "PS_EXE=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
)

if not exist "%INDEX%" (
  echo [BLAD] Brak pliku: %INDEX%
  pause
  exit /b 1
)

if not exist "%START_PS%" (
  echo [BLAD] Brak skryptu: %START_PS%
  pause
  exit /b 1
)

if not exist "%PS_EXE%" (
  echo [BLAD] Nie znaleziono PowerShell. Oczekiwana sciezka:
  echo   %SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe
  pause
  exit /b 1
)

echo Uruchamiam serwery MVP + logi w: "%ROOT%_logs"
echo Uzywam: "%PS_EXE%"
echo Root dla PowerShell: "%ROOT_ARG%"

"%PS_EXE%" -NoProfile -ExecutionPolicy Bypass -File "%START_PS%" -Root "%ROOT_ARG%"
if errorlevel 1 (
  echo.
  echo [BLAD] Nie udalo sie uruchomic MVP. Zobacz log: "%ROOT%_logs\mvp_launch.log"
  echo oraz: "%ROOT%_logs\http_8765.stderr.log"
  pause
  exit /b 1
)

echo Otworzono: http://127.0.0.1:8765/index.html
echo Log startu: "%ROOT%_logs\mvp_launch.log"
endlocal
