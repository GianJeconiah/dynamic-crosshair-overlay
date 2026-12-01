@echo off
rem Builds dist\DynamicCrosshair.exe (a single file you can copy anywhere).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv 2>nul || python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller || goto :fail
".venv\Scripts\python.exe" tools\build.py || goto :fail
echo.
echo Built dist\DynamicCrosshair.exe
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
