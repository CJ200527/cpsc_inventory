@echo off
title CPSC Inventory
cd /d "%~dp0"
python scripts\start_system.py
if errorlevel 1 (
    echo.
    echo The system did not start. Read the messages above, then try again.
    pause
)
