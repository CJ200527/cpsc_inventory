@echo off
title CPSC Shortcut Maker
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\shortcut\CreateDesktopShortcut.ps1" -ProjectRoot "%~dp0."
echo.
pause
