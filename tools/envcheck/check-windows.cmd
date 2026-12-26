@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "VSROOT="
set "VSW=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSW%" goto fallback
for /f "usebackq tokens=*" %%I in (`"%VSW%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%I"
if not defined VSROOT goto fallback
call "%VSROOT%\Common7\Tools\VsDevCmd.bat" -no_logo -arch=x64 -host_arch=x64
if errorlevel 1 exit /b 1
:fallback
cd /d "%~dp0" || exit /b 1
where.exe cl.exe || exit /b 1
where.exe cmake.exe || exit /b 1
where.exe ninja.exe || exit /b 1
cmake --version
cmake --workflow --preset win-msvc
exit /b %ERRORLEVEL%
