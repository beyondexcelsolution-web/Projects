@echo off
title Build Medical Wholesaler Management Windows App and Setup Installer
cd /d "%~dp0"
echo [1/2] Building fast-launch onedir Windows app with custom icon...
if exist "dist\MedicalWholesalerManagement.exe" del /f /q "dist\MedicalWholesalerManagement.exe"
if exist "dist\MedicalWholesalerManagement" rmdir /s /q "dist\MedicalWholesalerManagement"
python -m PyInstaller --noconfirm --clean "MedicalWholesalerManagement.spec"

if not exist "dist\MedicalWholesalerManagement\MedicalWholesalerManagement.exe" (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

echo [2/2] Building Next-Next Setup Installer with Inno Setup 6...
if not exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" goto no_inno
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" "installer.iss"
if errorlevel 1 exit /b 1
echo SUCCESS! Professional Windows Installer ready: dist\MedicalWholesalerManagement_Setup.exe
exit /b 0

:no_inno
echo [WARN] Inno Setup 6 not found. App folder ready at dist\MedicalWholesalerManagement\
