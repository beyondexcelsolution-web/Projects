@echo off
title Bricks Management System (Eent Bhatta Manager)
cd /d "%~dp0"

echo ======================================================
echo   Bricks Management System (Eent Bhatta Manager)
echo ======================================================

set "PY_EXE=%~dp0.venv\Scripts\python.exe"

if not exist "%PY_EXE%" (
    echo Setting up Python environment for first time...
    where python >nul 2>nul
    if errorlevel 1 (
        py -m venv "%~dp0.venv"
    ) else (
        python -m venv "%~dp0.venv"
    )
)

"%PY_EXE%" -c "import flask, openpyxl, reportlab" >nul 2>nul
if errorlevel 1 (
    echo Installing required packages...
    "%PY_EXE%" -m pip install -r "%~dp0requirements.txt"
)

echo.
echo Starting server at http://127.0.0.1:5000 ...
echo Keep this window open while using the app.
echo.
"%PY_EXE%" "%~dp0run.py"
pause
