@echo off
title KaamFlow
cd /d "%~dp0backend"
set PY=python
python --version >nul 2>&1 || set PY=py
%PY% -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>nul
if errorlevel 1 (
  echo KaamFlow needs Python 3.12 or newer. Get it from https://www.python.org/downloads/
  echo Tick "Add python.exe to PATH" when you install it, then run this again.
  pause
  exit /b 1
)
fc /b requirements.txt ".venv\ready" >nul 2>&1
if errorlevel 1 (
  echo Installing what KaamFlow needs. This can take a few minutes.
  %PY% -m venv .venv || goto failed
  .venv\Scripts\python -m pip install -r requirements.txt || goto failed
  copy /y requirements.txt ".venv\ready" >nul
)
echo.
echo KaamFlow opens at http://localhost:8000
echo Keep this window open. Press Ctrl+C to stop.
echo.
start "" cmd /c "timeout /t 12 >nul & start http://localhost:8000"
.venv\Scripts\python -m uvicorn app.main:app --port 8000
pause
exit /b
:failed
echo.
echo Setup did not finish. Copy the error above and share it.
pause
