@echo off
title Stop CPSC Inventory
cd /d "%~dp0"
python scripts\stop_system.py --all
echo.
pause
