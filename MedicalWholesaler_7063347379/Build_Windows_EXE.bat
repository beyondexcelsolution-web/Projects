@echo off
title Build Medical Wholesaler Management Windows App and Setup Installer
cd /d "%~dp0"
echo [1/3] Building fast-launch onedir Windows app with bundled version.json...
if exist "dist\MedicalWholesalerManagement.exe" del /f /q "dist\MedicalWholesalerManagement.exe"
if exist "dist\MedicalWholesalerManagement" rmdir /s /q "dist\MedicalWholesalerManagement"
python -m PyInstaller --noconfirm --clean "MedicalWholesalerManagement.spec"

if not exist "dist\MedicalWholesalerManagement\MedicalWholesalerManagement.exe" (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

echo [2/3] Building Next-Next Setup Installer with Inno Setup 6...
if not exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" goto no_inno
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" "installer.iss"
if errorlevel 1 exit /b 1

echo [3/3] Updating exact installer filesize_bytes and filesize_mb in version.json...
python -c "import json, os, shutil; p='installer_output/MedicalWholesalerManagement_Setup.exe'; sz=os.path.getsize(p); f=open('version.json','r',encoding='utf-8'); d=json.load(f); f.close(); d['filesize_bytes']=sz; d['filesize_mb']=f'{sz/(1024*1024):.1f} MB'; fw=open('version.json','w',encoding='utf-8'); json.dump(d, fw, indent=2); fw.close(); shutil.copy2('version.json', 'dist/MedicalWholesalerManagement/_internal/version.json'); print(f'Updated version.json size: {sz} bytes ({d[\"filesize_mb\"]})')"
echo SUCCESS! Professional Windows Installer ready: installer_output\MedicalWholesalerManagement_Setup.exe
exit /b 0

:no_inno
echo [WARN] Inno Setup 6 not found. App folder ready at dist\MedicalWholesalerManagement\
