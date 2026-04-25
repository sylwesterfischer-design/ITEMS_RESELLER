@echo off
setlocal

set "ROOT=%~dp0"
set "REQ=%ROOT%requirements.txt"

echo [1/4] Instalacja zaleznosci Python...
python -m pip install -r "%REQ%"
if errorlevel 1 (
  echo [BLAD] Nie udalo sie zainstalowac zaleznosci.
  pause
  exit /b 1
)

echo [2/4] Instalacja przegladarek Playwright...
python -m playwright install chromium
if errorlevel 1 (
  echo [BLAD] Nie udalo sie zainstalowac Chromium dla Playwright.
  pause
  exit /b 1
)

echo [3/4] OCR: pytesseract wymaga programu Tesseract OCR na Windows.
echo        Zainstaluj Tesseract i upewnij sie, ze jest na PATH ^(albo ustaw TESSERACT_CMD^).
echo        Przyklad ^(winget^): winget install --id UB-Mannheim.TesseractOCR

echo [4/4] Gotowe.
pause
endlocal
