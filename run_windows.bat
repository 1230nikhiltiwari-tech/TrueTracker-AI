@echo off
setlocal
cd /d "%~dp0"
echo ========================================
echo          TRUE TRACKER - LAUNCHER
echo ========================================
where py >nul 2>nul
if %errorlevel%==0 (set PYTHON=py) else (set PYTHON=python)
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating Python virtual environment...
  %PYTHON% -m venv .venv
  if errorlevel 1 goto error
)
echo [2/3] Installing required packages...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto error
pip install -r requirements.txt
if errorlevel 1 goto error
echo [3/3] Starting True Tracker...
echo Open http://127.0.0.1:5000 in your browser.
echo Press CTRL+C to stop the server.
python app.py
goto end
:error
echo.
echo Setup failed. Check that Python 3.10+ is installed and internet is available for package installation.
pause
:end
endlocal
