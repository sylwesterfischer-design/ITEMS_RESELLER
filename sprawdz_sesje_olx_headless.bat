@echo off
setlocal

set "ROOT=%~dp0"
set "PY=python"
set "SCRIPT=%ROOT%automation\check_olx_session_headless.py"
set "STATE=%ROOT%automation\session\olx_storage_state.json"
set "OUT=%ROOT%automation\session\olx_session_status.json"

if not exist "%SCRIPT%" (
  echo [BLAD] Brak skryptu: %SCRIPT%
  pause
  exit /b 1
)

%PY% "%SCRIPT%" --state "%STATE%" --out "%OUT%"
echo.
if errorlevel 1 (
  echo Sesja OLX: NIEAKTYWNA albo brak danych.
) else (
  echo Sesja OLX: AKTYWNA.
)
pause
endlocal
