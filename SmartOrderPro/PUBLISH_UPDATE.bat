@echo off
echo ====================================================================
echo   SmartOrderPro - Build EXE + Installer & Push Update to Projects
echo ====================================================================
set /p VER="Enter new version number (e.g. 1.0.2): "
if "%VER%"=="" (
    echo Version cannot be empty!
    pause
    exit /b 1
)
set /p CODE="Enter numeric version code (e.g. 102): "
set /p MSG="Enter short release summary: "

python -c "import re, json, datetime; p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'APP_VERSION\s*=\s*\"[^\"]+\"', f'APP_VERSION = \"%VER%\"', t); t=re.sub(r'VERSION_CODE\s*=\s*\d+', f'VERSION_CODE = %CODE%', t) if '%CODE%' else t; open(p,'w',encoding='utf-8').write(t); vj=json.load(open('version.json','r',encoding='utf-8')); vj['history'].insert(0, {'version': vj['version'], 'release_date': vj['release_date'], 'title': vj['title'], 'summary': vj['summary']}); vj['version']='%VER%'; vj['version_code']=int('%CODE%') if '%CODE%' else vj['version_code']+1; vj['release_date']=datetime.datetime.now().strftime('%d-%b-%Y'); vj['title']=f'v%VER% - %MSG%'; vj['summary']='%MSG%'; json.dump(vj, open('version.json','w',encoding='utf-8'), indent=2)"

python -m PyInstaller --noconfirm SmartOrderPro.spec
copy /Y app_icon.ico dist\SmartOrderPro\app_icon.ico
python ci_prepare_release.py
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer_script.iss

python -c "import os, json; p='installer_output/SmartOrderPro_15Day_Demo_Setup.exe'; sz=os.path.getsize(p); vj=json.load(open('version.json','r',encoding='utf-8')); vj['filesize_bytes']=sz; vj['filesize_mb']=f'{round(sz/(1024*1024), 1)} MB'; json.dump(vj, open('version.json','w',encoding='utf-8'), indent=2); print('Updated version.json size:', vj['filesize_mb'])"

set PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects
cd /d "%PROJ_REPO%"
git pull origin main
robocopy "C:\Users\pramo\PycharmProjects\Order sheet" "%PROJ_REPO%\SmartOrderPro" /MIR /XD .git build dist installer_output backups _update_staging __pycache__ .pytest_cache /XF *.exe *.db *.db-journal *.db-wal *.db-shm *.sqlite .sync_state.json
if not exist "%PROJ_REPO%\SmartOrderPro\installer_output" mkdir "%PROJ_REPO%\SmartOrderPro\installer_output"
copy /Y "C:\Users\pramo\PycharmProjects\Order sheet\installer_output\SmartOrderPro_15Day_Demo_Setup.exe" "%PROJ_REPO%\SmartOrderPro\installer_output\SmartOrderPro_15Day_Demo_Setup.exe"
git add SmartOrderPro
git add -f SmartOrderPro/installer_output/SmartOrderPro_15Day_Demo_Setup.exe
git commit -m "SmartOrderPro v%VER%: %MSG%"
git push origin main

echo.
echo ====================================================================
echo   Published SmartOrderPro v%VER% (version.json + Setup EXE) to main!
echo ====================================================================
pause
