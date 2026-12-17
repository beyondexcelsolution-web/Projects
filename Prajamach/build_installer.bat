@echo off
setlocal
cd /d "%~dp0"
title Build Prajamach ERP Setup Installer (SQLite + Firebase)

echo ============================================================
echo   BUILDING PRAJAMACH ERP ONE-CLICK INSTALLER (SQLite)
echo ============================================================
echo.

call build_exe.bat
if errorlevel 1 exit /b 1

makensis installer.nsi
if errorlevel 1 (
    echo [ERROR] Installer build failed!
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   INSTALLER READY FOR CLIENT DELIVERY!
echo   Setup EXE : %CD%\dist\Prajamach_ERP_Setup.exe
echo ============================================================
echo.
