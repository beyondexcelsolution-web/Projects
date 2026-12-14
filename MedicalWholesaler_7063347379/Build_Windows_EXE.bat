@echo off
title Build Medical Wholesaler Management Windows EXE and Setup Installer
cd /d "%~dp0"
echo [1/2] Building standalone Windows EXE with custom icon...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "MedicalWholesalerManagement" ^
  --icon "static\img\app_logo.ico" ^
  --add-data "templates;templates" ^
  --add-data "static;static" ^
  --hidden-import waitress ^
  --hidden-import reportlab ^
  --hidden-import PIL ^
  --hidden-import qrcode ^
  --hidden-import qrcode.image.svg ^
  --hidden-import requests ^
  --hidden-import tkinter ^
  --hidden-import tkinter.filedialog ^
  desktop_app.py

if not exist "dist\MedicalWholesalerManagement.exe" (
    echo [ERROR] PyInstaller EXE build failed.
    exit /b 1
)

echo [2/2] Building Next-Next Setup Installer with Inno Setup 6...
if not exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" goto no_inno
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" "installer.iss"
if errorlevel 1 exit /b 1
echo SUCCESS! Professional Windows Installer ready: dist\MedicalWholesalerManagement_Setup.exe
exit /b 0

:no_inno
echo [WARN] Inno Setup 6 not found. Standalone EXE is ready at dist\MedicalWholesalerManagement.exe
