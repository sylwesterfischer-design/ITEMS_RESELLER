@echo off
setlocal

set "ROOT=%~dp0"
set "PY_EXE=python"
set "SCRIPT=%ROOT%olx_draft_generator.py"
set "DEFAULT_INPUT=%ROOT%_SALE\monitory\offer_input.json"

if "%~1"=="" (
  set "INPUT=%DEFAULT_INPUT%"
) else (
  set "INPUT=%~1"
)

if not exist "%SCRIPT%" (
  echo [BLAD] Brak skryptu: %SCRIPT%
  pause
  exit /b 1
)

if not exist "%INPUT%" (
  echo [BLAD] Brak pliku input: %INPUT%
  echo Podaj sciezke jako argument, np:
  echo uruchom_draft_olx.bat "D:\sciezka\offer_input.json"
  pause
  exit /b 1
)

echo Generowanie draftu OLX...
%PY_EXE% "%SCRIPT%" --input "%INPUT%"
if errorlevel 1 (
  echo.
  echo [BLAD] Nie udalo sie wygenerowac draftu.
  pause
  exit /b 1
)

echo.
echo [OK] Draft wygenerowany.
pause
endlocal
