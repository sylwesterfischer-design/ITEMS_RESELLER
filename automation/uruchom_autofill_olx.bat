@echo off
setlocal
set "ROOT=%~dp0"
set "DEFAULT_PAYLOAD=D:\Cursor_Agent\sprzedaz_przedmiotow\_SALE\monitory\draft_olx_payload.json"

if "%~1"=="" (
  set "PAYLOAD=%DEFAULT_PAYLOAD%"
) else (
  set "PAYLOAD=%~1"
)

python "%ROOT%autofill_olx_draft.py" --payload "%PAYLOAD%" --state "%ROOT%session\olx_storage_state.json" --browser brave
pause
endlocal
