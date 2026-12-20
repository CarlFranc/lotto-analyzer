@echo off
title PCSO Lotto Analyzer
cd /d "%~dp0"

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
  echo.
  echo  Python is not installed.
  echo  Install it from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during setup. Then run this file again.
  echo.
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo  First run: installing what the app needs. This takes a minute and needs internet.
  echo.
  %PY% -m venv .venv
  if errorlevel 1 goto fail
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
  if errorlevel 1 goto fail
)

".venv\Scripts\python.exe" server.py
pause
exit /b 0

:fail
echo.
echo  Setup failed. Check your internet connection, delete the ".venv" folder and try again.
if exist ".venv" rmdir /s /q ".venv"
pause
exit /b 1
