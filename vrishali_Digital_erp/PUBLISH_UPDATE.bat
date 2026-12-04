@echo off
echo ====================================================================
echo   vrishali_Digital_erp - Push Update to Projects Repository
echo ====================================================================
set /p VER="Enter new version number (e.g. 2.2.0): "
if "%VER%"=="" (
    echo Version cannot be empty!
    pause
    exit /b 1
)
set /p MSG="Enter short What's New change note (e.g. Faster invoice printing): "

python -c "import re; p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=re.sub(r'APP_VERSION\s*=\s*\"[^\"]+\"', f'APP_VERSION = \"%VER%\"', t); open(p,'w',encoding='utf-8').write(t)"
if not "%MSG%"=="" (
    python -c "p='version.py'; t=open(p,'r',encoding='utf-8').read(); t=t.replace('CURRENT_VERSION_CHANGES = [', 'CURRENT_VERSION_CHANGES = [\n    \"%MSG%\",', 1); open(p,'w',encoding='utf-8').write(t)"
)

git add -A
git commit -m "Release v%VER%: %MSG%"

set PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects
if not exist "%PROJ_REPO%\.git" (
    git clone https://github.com/beyondexcelsolution-web/Projects.git "%PROJ_REPO%"
)

cd /d "%PROJ_REPO%"
git pull origin main
robocopy "C:\Users\pramo\PycharmProjects\Printer flex" "%PROJ_REPO%\vrishali_Digital_erp" /MIR /XD .git build dist installer_output __pycache__ .pytest_cache /XF *.exe *.db *.db-journal *.db-wal *.db-shm
git add vrishali_Digital_erp .github/workflows/vrishali_digital_erp_release.yml
git commit -m "vrishali_Digital_erp v%VER%: %MSG%"
git tag -f -a "vderp-v%VER%" -m "vrishali_Digital_erp v%VER%: %MSG%"
git push origin main --tags

echo.
echo ====================================================================
echo   Pushed vrishali_Digital_erp v%VER% to Projects!
echo   GitHub Actions is building the Windows Setup EXE and publishing
echo   the update automatically (~2-3 minutes).
echo   Users will receive an automatic Update Alert inside the app!
echo ====================================================================
pause
