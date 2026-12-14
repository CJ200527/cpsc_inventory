@echo off
title Setup CPSC Production Office Inventory
rem This file may sit at the project root, inside "Guides and Launchers",
rem or inside "1. System Set-up" / "1. Setup" beside the system folder.
rem The project root is the folder where App.py lives.
set "ROOT=%~dp0"
if exist "%ROOT%App.py" goto rooted
set "ROOT=%~dp0..\"
if exist "%ROOT%App.py" goto rooted
for /d %%D in ("%~dp0..\2.*") do if exist "%%D\App.py" set "ROOT=%%D\"
:rooted
if not exist "%ROOT%App.py" (
    echo.
    echo App.py was not found next to this setup file.
    echo Keep this file inside the deployment kit, in folder 1 next to the
    echo "2. System" folder, then run it again.
    echo.
    pause
    exit /b 1
)
cd /d "%ROOT%"
set "PYTHON_CMD="

where py >/dev/null 2>/dev/null
if not errorlevel 1 (
    py -3 -c "import sys" >/dev/null 2>/dev/null
    if not errorlevel 1 set "PYTHON_CMD=py -3"
)
if not defined PYTHON_CMD (
    where python >/dev/null 2>/dev/null
    if not errorlevel 1 set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
    echo.
    echo Python 3.8 or newer was not found on this computer.
    echo Install Python from https://www.python.org/downloads/ first, then run this setup again.
    echo.
    pause
    exit /b 1
)

%PYTHON_CMD% -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"
if errorlevel 1 (
    echo.
    echo The Python on this computer is older than 3.8. Install Python 3.8 or newer, then run this setup again.
    echo.
    pause
    exit /b 1
)

echo Installing the libraries this system needs. This can take a few minutes...
set "REQ_FILE=%~dp0requirements.txt"
if not exist "%REQ_FILE%" set "REQ_FILE=%ROOT%requirements.txt"
if not exist "%REQ_FILE%" set "REQ_FILE=%ROOT%Guides and Launchers\requirements.txt"
if not exist "%REQ_FILE%" (
    echo.
    echo requirements.txt was not found. Keep the "Guides and Launchers"
    echo folder next to App.py, then run this setup again.
    echo.
    pause
    exit /b 1
)
%PYTHON_CMD% -m pip install --disable-pip-version-check --upgrade -r "%REQ_FILE%"
if errorlevel 1 (
    echo.
    echo The library installation did not finish. Check the internet connection and run this setup again.
    echo.
    pause
    exit /b 1
)

echo.
echo Creating the desktop shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%tools\shortcut\CreateDesktopShortcut.ps1" -ProjectRoot "%ROOT%"
if errorlevel 1 (
    echo.
    echo Setup finished, but the desktop shortcuts could not be created.
    echo You can still start the system with "CPSC Inventory.bat".
    echo.
    pause
    exit /b 1
)

echo.
echo Setup is complete.
echo Use the "CPSC Production Office Inventory System (Admin)" shortcut on
echo the desktop to start the system. When it is already running, the same
echo shortcut opens the dashboard again. To stop, use the Stop ^& Exit button
echo in the app window.
echo.
pause
exit /b 0
