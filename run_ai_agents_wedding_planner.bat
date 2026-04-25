@echo off
setlocal
set "INDEX=D:\Cursor_Agent\wedding\index.html"

if not exist "%INDEX%" (
  echo [BLAD] Brak pliku: %INDEX%
  pause
  exit /b 1
)

start "" "%INDEX%"
echo Wedding Planner uruchomiony.
endlocal
