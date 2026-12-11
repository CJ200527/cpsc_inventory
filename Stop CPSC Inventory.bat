@echo off
title Stop CPSC Production Office Inventory
rem This file may sit at the project root or inside a subfolder such as
rem "Guides and Launchers". The project root is where App.py lives.
set "ROOT=%~dp0"
if not exist "%ROOT%App.py" set "ROOT=%~dp0..\"
cd /d "%ROOT%"

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "scripts\launcher.py" --stop
    exit /b 0
)

where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3 "scripts\launcher.py" --stop
    exit /b 0
)

where python >nul 2>nul
if not errorlevel 1 (
    python "scripts\launcher.py" --stop
    if not errorlevel 1 exit /b 0
)

echo.
echo The system could not be stopped. Start "CPSC Inventory.bat" and use
echo the Stop ^& Exit button in the app window instead.
echo.
pause
exit /b 1
