@echo off
rem Builds CPSC Staff Inventory.exe from CPSC Staff Inventory.cs with the
rem in-box .NET Framework compiler (no Visual Studio or SDK needed).
rem Output lands in installer\staff\dist, which cpsc_staff_setup.iss ships.
setlocal
set "HERE=%~dp0"
cd /d "%HERE%" || exit /b 1
set "ROOT=%CD%"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo The .NET Framework compiler was not found on this PC.
  exit /b 1
)
set "OUT=%~dp0..\installer\staff\dist"
if not exist "%OUT%" mkdir "%OUT%"
"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ ^
  /win32icon:"%ROOT%\staff_app.ico" ^
  /resource:"%ROOT%\splash_logo.png" ^
  /resource:"%ROOT%\splash_chime.wav" ^
  /out:"%OUT%\CPSC Staff Inventory.exe" ^
  "%ROOT%\CPSC Staff Inventory.cs"
if errorlevel 1 exit /b 1
copy /y "%ROOT%\staff_app.ico" "%OUT%\staff_app.ico" >nul
echo Built "%OUT%\CPSC Staff Inventory.exe"
