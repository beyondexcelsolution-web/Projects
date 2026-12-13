@echo off
echo ====================================================================
echo   Ampack Papercup Pro - Push Update to Projects Repository
echo ====================================================================
set /p VER="Enter new version number (e.g. 1.2.0): "
if "%VER%"=="" (
    echo Version cannot be empty!
    pause
    exit /b 1
)
set /p MSG="Enter short What's New change note (e.g. Updated costing sheet): "

python -c "import re; p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'APP_VERSION\s*=\s*\"[^\"]+\"', f'APP_VERSION = \"%VER%\"', t); open(p,'w',encoding='utf-8').write(t)"
python -c "import re; p='installer.iss'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'#define MyAppVersion\s+\"[^\"]+\"', f'#define MyAppVersion \"%VER%\"', t); open(p,'w',encoding='utf-8').write(t)"
python -c "import re; p='mobile_app/lib/services/app_updater_service.dart'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r\"kMobileAppVersion\s*=\s*'[^']+'\", f\"kMobileAppVersion = '%VER%'\", t); open(p,'w',encoding='utf-8').write(t)"
if not "%MSG%"=="" (
    python -c "p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=t.replace('CURRENT_VERSION_CHANGES = [', 'CURRENT_VERSION_CHANGES = [\n    \"%MSG%\",', 1); open(p,'w',encoding='utf-8').write(t)"
)

set PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects
if not exist "%PROJ_REPO%\.git" (
    git clone https://github.com/beyondexcelsolution-web/Projects.git "%PROJ_REPO%"
)

cd /d "%PROJ_REPO%"
git pull origin main
robocopy "C:\Users\pramo\PycharmProjects\PaperCup" "%PROJ_REPO%\AmpackPapercupPro" /MIR /XD .git build dist installer_output __pycache__ .pytest_cache scratch mobile_app /XF *.exe *.apk *.zip *.db *.db-journal *.db-wal *.db-shm *.mp4 *.jpeg *.jpg *.xlsx gdrive_token.json gdrive_client_secret.json
robocopy "C:\Users\pramo\PycharmProjects\PaperCup\mobile_app" "%PROJ_REPO%\AmpackPapercupPro_Mobile" /MIR /XD .dart_tool build .gradle .idea /XF key.properties *.jks *.keystore
git add AmpackPapercupPro AmpackPapercupPro_Mobile .github/workflows/ampack_papercup_pro_release.yml
git commit -m "AmpackPapercupPro v%VER%: %MSG%"
git tag -f -a "ampack-v%VER%" -m "Ampack Papercup Pro v%VER%: %MSG%"
git push origin main --tags

echo.
echo ====================================================================
echo   Pushed Ampack Papercup Pro v%VER% to Projects!
echo   GitHub Actions is building the Windows Setup EXE and publishing
echo   the update automatically (~2-3 minutes).
echo   Clients will see the update & Download button inside the app!
echo ====================================================================
pause
