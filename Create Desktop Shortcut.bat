@echo off
title CPSC Shortcut Maker
rem This file may sit at the project root or inside a subfolder such as
rem "Guides and Launchers". The project root is where App.py lives.
set "ROOT=%~dp0"
if not exist "%ROOT%App.py" set "ROOT=%~dp0..\"
cd /d "%ROOT%"
rem %CD% has no trailing backslash. A trailing \" in the quoted argument
rem would escape PowerShell's closing quote and break Resolve-Path.
set "ROOT=%CD%"
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\tools\shortcut\CreateDesktopShortcut.ps1" -ProjectRoot "%ROOT%"
if errorlevel 1 echo.
if errorlevel 1 echo The shortcut could not be created. See the message above.
echo.
pause
