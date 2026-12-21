@echo off
title P&L Manager — DSA Finance PWA (Flask + SQLite)
cd /d "%~dp0"
echo ============================================================
echo   Starting P&L Manager PWA (Laptop + Mobile Access)
echo   Laptop URL:  http://localhost:5055
echo   Mobile URL:  Use your PC Wi-Fi IPv4 shown below on port 5055
echo ============================================================
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do echo   Mobile PWA:  http:%%a:5055
echo ============================================================
python app.py
pause
