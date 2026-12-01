@echo off
rem Runs Dynamic Crosshair Overlay from source. The first run installs what it needs.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Setting up for the first time, please wait...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    if errorlevel 1 (
        echo Python 3.10 or newer is required: https://www.python.org/downloads/
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Installing the requirements failed.
        pause
        exit /b 1
    )
)
start "" ".venv\Scripts\pythonw.exe" run_overlay.py %*
