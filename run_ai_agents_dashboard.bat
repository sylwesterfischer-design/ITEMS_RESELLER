@echo off
setlocal
set "APP_DIR=%~dp0apps\szybka-wystawka-mvp"
set "INDEX=%APP_DIR%\index.html"

if not exist "%INDEX%" (
  echo [BLAD] Brak pliku: %INDEX%
  pause
  exit /b 1
)

start "" "%INDEX%"
echo Dashboard AI Agents uruchomiony.
endlocal
