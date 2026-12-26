@echo off
setlocal EnableExtensions DisableDelayedExpansion
if /i "%VSCMD_ARG_TGT_ARCH%"=="x64" goto ready
set "VSROOT="
set "VSW=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSW%" goto missing
for /f "usebackq tokens=*" %%I in (`"%VSW%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSROOT=%%I"
if not defined VSROOT goto missing
call "%VSROOT%\Common7\Tools\VsDevCmd.bat" -no_logo -arch=x64 -host_arch=x64
if errorlevel 1 exit /b 1

:ready
where.exe cl.exe || exit /b 1
where.exe cmake.exe || exit /b 1
where.exe ninja.exe || exit /b 1
pushd "%~dp0.." || exit /b 1
cmake --workflow --preset win-msvc
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:missing
echo Could not locate MSVC. Run this script from an x64 Native Tools Command Prompt. 1>&2
exit /b 1
