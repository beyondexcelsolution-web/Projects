@echo off
cd /d "%~dp0"
title Mahala Enterprises
if not exist venv (
  echo Pehli baar setup ho raha hai, thoda wait karein...
  python -m venv venv
  venv\Scripts\python -m pip install -q -r requirements.txt
)
venv\Scripts\python app.py
pause
