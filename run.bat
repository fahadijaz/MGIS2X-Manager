@echo off
rem MGIS2X Manager launcher (run from source).
rem First run: creates a private Python environment in .venv, installs pip and
rem every package the app needs, then starts the app. Later runs start at once.
rem Arguments are passed on, e.g.:  run.bat layers --project D:\p\season.mgis2x
rem No Python on this PC? Use the portable build instead (see README.md).
setlocal EnableExtensions
cd /d "%~dp0"
title MGIS2X Manager

rem --- Python 3.12 or newer -------------------------------------------------
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY goto :nopython

rem --- private environment ---------------------------------------------------
if exist ".venv\Scripts\python.exe" goto :haveenv
echo Creating the Python environment in .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :fail
:haveenv
set "VPY=.venv\Scripts\python.exe"

rem --- packages: installed on first run and whenever pyproject.toml changes ---
fc /b pyproject.toml ".venv\installed-pyproject.toml" >nul 2>&1
if not errorlevel 1 goto :installed
echo Installing packages. The first time this takes a few minutes ...
"%VPY%" -m ensurepip --upgrade >nul 2>&1
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 goto :fail
"%VPY%" -m pip install -e .
if errorlevel 1 goto :fail
copy /y pyproject.toml ".venv\installed-pyproject.toml" >nul
:installed

rem --- .NET runtime 7 or newer (needed to read MiniGIS projects) --------------
dotnet --list-runtimes 2>nul | findstr /r /c:"Microsoft\.NETCore\.App [7-9]\." /c:"Microsoft\.NETCore\.App [1-9][0-9]\." >nul
if errorlevel 1 call :needdotnet

rem --- run ---------------------------------------------------------------------
"%VPY%" -m mgis2x_manager %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" if "%~1"=="" if not defined MGIS2X_NO_PROMPT pause
exit /b %RC%

:needdotnet
echo.
echo The .NET runtime (version 7 or newer) was not found. The app needs it to read MiniGIS projects.
if defined MGIS2X_NO_PROMPT exit /b 0
where winget >nul 2>&1
if errorlevel 1 (
  echo Install ".NET Runtime 8" from https://dotnet.microsoft.com/download and start this file again.
  exit /b 0
)
choice /c YN /m "Install .NET Runtime 8 now with winget"
if errorlevel 2 exit /b 0
winget install -e --id Microsoft.DotNet.Runtime.8
exit /b 0

:nopython
echo.
echo Python 3.12 or newer was not found on this PC.
echo.
echo   - To run without installing Python, use the portable build: see README.md.
echo   - Or install Python 3.12 from https://www.python.org/downloads/ and start this file again.
if defined MGIS2X_NO_PROMPT exit /b 1
where winget >nul 2>&1
if errorlevel 1 goto :nopython_end
choice /c YN /m "Install Python 3.12 now with winget"
if errorlevel 2 goto :nopython_end
winget install -e --id Python.Python.3.12
echo Close this window and start run.bat again.
:nopython_end
pause
exit /b 1

:fail
echo.
echo Setup failed. Read the messages above; the usual cause is no internet connection.
if not defined MGIS2X_NO_PROMPT pause
exit /b 1
