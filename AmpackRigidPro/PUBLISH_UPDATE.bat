@echo off
echo ====================================================================
echo   Ampack Rigid Pro - Push Update to Projects Repository
echo ====================================================================
set /p VER="Enter new version number (e.g. 1.0.1): "
if "%VER%"=="" (
    echo Version cannot be empty!
    pause
    exit /b 1
)
set /p MSG="Enter What's New change note (e.g. Added new packing report): "

python -c "import re; p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'APP_VERSION\s*=\s*\"[^\"]+\"', f'APP_VERSION = \"%VER%\"', t); open(p,'w',encoding='utf-8').write(t)"
python -c "import re; p='installer.iss'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'#define MyAppVersion\s+\"[^\"]+\"', f'#define MyAppVersion \"%VER%\"', t); open(p,'w',encoding='utf-8').write(t)"
if not "%MSG%"=="" (
    python -c "import re; p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'CURRENT_VERSION_CHANGES\s*=\s*\[[\s\S]*?\]', 'CURRENT_VERSION_CHANGES = [\n    \"%MSG%\",\n]', t, count=1); open(p,'w',encoding='utf-8').write(t)"
)

set PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects
if not exist "%PROJ_REPO%\.git" (
    git clone https://github.com/beyondexcelsolution-web/Projects.git "%PROJ_REPO%"
)

cd /d "%PROJ_REPO%"
git pull origin main
robocopy "C:\Users\pramo\PycharmProjects\Rigid" "%PROJ_REPO%\AmpackRigidPro" /MIR /XD .git build dist installer_output __pycache__ .pytest_cache scratch /XF *.exe *.zip *.db *.db-journal *.db-wal *.db-shm release_notes.txt key_generator.py GENERATE_KEY.bat
git add AmpackRigidPro .github/workflows/ampack_rigid_pro_release.yml
git commit -m "AmpackRigidPro v%VER%: %MSG%"
git tag -f -a "rigid-v%VER%" -m "Ampack Rigid Pro v%VER%: %MSG%"
git push origin main --tags

echo.
echo ====================================================================
echo   Pushed Ampack Rigid Pro v%VER% to Projects!
echo   GitHub Actions is automatically building Ampack_Rigid_Pro_Setup.exe
echo   and publishing the update (~2-3 minutes).
echo   Clients will see the update & Download button inside the Updates tab!
echo ====================================================================
pause
