@echo off
echo ====================================================================
echo   SmartOrderPro - Push Update to Projects Repository
echo ====================================================================
set /p VER="Enter version (or press Enter to keep current): "
set /p MSG="Enter short change note (e.g. Added new report filter): "

if not "%VER%"=="" (
    python -c "import re; p='app/version.py'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'APP_VERSION\s*=\s*\"[^\"]+\"', f'APP_VERSION = \"%VER%\"', t); open(p,'w',encoding='utf-8').write(t)"
)
if not "%MSG%"=="" (
    python -c "p='app/version.py'; t=open(p,'r',encoding='utf-8').read(); t=t.replace('CURRENT_VERSION_CHANGES = [', 'CURRENT_VERSION_CHANGES = [\n    \"%MSG%\",', 1); open(p,'w',encoding='utf-8').write(t)"
)

git add -A
if "%MSG%"=="" set MSG=Update SmartOrderPro
git commit -m "SmartOrderPro: %MSG%"

set PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects
if not exist "%PROJ_REPO%\.git" (
    git clone https://github.com/beyondexcelsolution-web/Projects.git "%PROJ_REPO%"
)

cd /d "%PROJ_REPO%"
git pull origin main
robocopy "C:\Users\pramo\PycharmProjects\Order sheet" "%PROJ_REPO%\SmartOrderPro" /MIR /XD .git build dist installer_output backups _update_staging __pycache__ .pytest_cache /XF *.exe *.db *.db-journal *.db-wal *.db-shm *.sqlite .sync_state.json
git add SmartOrderPro
git commit -m "SmartOrderPro: %MSG%"
if not "%VER%"=="" (
    git tag -f -a "smartorder-v%VER%" -m "SmartOrderPro v%VER%: %MSG%"
)
git push origin main --tags

echo.
echo ====================================================================
echo   Pushed SmartOrderPro to Projects repository!
echo   Users will see these changes on the in-app Updates page.
echo ====================================================================
pause
