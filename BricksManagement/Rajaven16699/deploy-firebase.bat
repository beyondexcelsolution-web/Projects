@echo off
title RS Construction - Firebase Employee PWA Deploy
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy-firebase.ps1" -NonInteractive
echo.
pause
