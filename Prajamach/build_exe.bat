@echo off
setlocal
cd /d "%~dp0"
title Build Console-less Prajamach_ERP.exe (SQLite + Zero-Storage RTDB Relay)

echo ============================================================
echo   BUILDING PRAJAMACH GLOBAL SOLUTION ERP (NO CMD WINDOW!)
echo ============================================================
echo.

python generate_installer_assets.py

pyinstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --noconsole ^
  --icon "installer_assets\prajamach.ico" ^
  --name "Prajamach_ERP" ^
  --add-data "templates;templates" ^
  --add-data "static;static" ^
  --add-data "employee_pwa;employee_pwa" ^
  --add-data "firebase_preset.json;." ^
  --add-data "installer_assets\prajamach.ico;." ^
  --hidden-import "sqlite3" ^
  --hidden-import "waitress" ^
  --hidden-import "openpyxl" ^
  --hidden-import "openpyxl.cell._writer" ^
  --hidden-import "requests" ^
  --hidden-import "werkzeug.security" ^
  --hidden-import "jinja2.ext" ^
  --hidden-import "tray_icon" ^
  --hidden-import "backup_service" ^
  --hidden-import "updater_service" ^
  --hidden-import "license_service" ^
  --hidden-import "invoice_renderer" ^
  --hidden-import "version" ^
  launcher.py

if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller build failed!
    pause
    exit /b 1
)

copy /Y firebase_preset.json dist\firebase_preset.json >nul

echo.
echo ============================================================
echo   CONSOLE-LESS EXE BUILD SUCCESS!
echo   EXE File : %CD%\dist\Prajamach_ERP.exe
echo ============================================================
echo.
