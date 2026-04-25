@echo off
setlocal
set "ROOT=%~dp0"
set "PY=python"
set "SCRIPT=%ROOT%automation\enrich_offer.py"

set "FOLDER=%~1"
set "NOTES=%~2"
set "OUT=%~3"
if "%OUT%"=="" set "OUT=%ROOT%_logs\enriched_latest.json"

%PY% "%SCRIPT%" --folder "%FOLDER%" --notes "%NOTES%" --out "%OUT%"
endlocal
