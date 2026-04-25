@echo off
setlocal
set "ROOT=%~dp0"
python "%ROOT%login_once_olx.py" --state "%ROOT%session\olx_storage_state.json" --browser brave
pause
endlocal
