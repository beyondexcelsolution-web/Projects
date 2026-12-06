@echo off
setlocal EnableDelayedExpansion

echo ====================================================================
echo   AuraSalonPro - Build Signed APK ^& Push Update to GitHub Projects
echo ====================================================================
echo.

set /p VER="Enter new version number (e.g. 1.0.1): "
if "%VER%"=="" (
    echo Version cannot be empty!
    pause
    exit /b 1
)

set /p CODE="Enter numeric version code (higher than previous, e.g. 2): "
if "%CODE%"=="" (
    echo Version code cannot be empty!
    pause
    exit /b 1
)

set /p CHANGES_RAW="Enter changes list separated by | (e.g. New report | Speed fix): "
if "%CHANGES_RAW%"=="" (
    set "CHANGES_RAW=General improvements and bug fixes"
)

echo.
echo [1/4] Updating pubspec.yaml, app_update_service.dart ^& version.json...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ver = '%VER%'; $code = [int]'%CODE%'; $raw = '%CHANGES_RAW%'; " ^
  "$pub = Get-Content 'pubspec.yaml' -Raw; " ^
  "$pub = $pub -replace 'version:\s*[^\r\n]+', ('version: ' + $ver + '+' + $code); " ^
  "Set-Content 'pubspec.yaml' -Value $pub -NoNewline; " ^
  "$svcPath = 'lib\services\app_update_service.dart'; " ^
  "$svc = Get-Content $svcPath -Raw; " ^
  "$svc = $svc -replace 'fallbackVersion\s*=\s*''[^'']+''', ('fallbackVersion = ''' + $ver + ''''); " ^
  "$svc = $svc -replace 'fallbackVersionCode\s*=\s*\d+', ('fallbackVersionCode = ' + $code); " ^
  "Set-Content $svcPath -Value $svc -NoNewline; " ^
  "$changes = @($raw.Split('|') | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' }); " ^
  "$vj = Get-Content 'version.json' -Raw | ConvertFrom-Json; " ^
  "$vj.version = $ver; " ^
  "$vj.version_code = $code; " ^
  "$vj.release_date = (Get-Date -Format 'dd-MMM-yyyy'); " ^
  "$vj.changes = $changes; " ^
  "$vj | ConvertTo-Json -Depth 5 | ForEach-Object { [System.IO.File]::WriteAllText((Resolve-Path 'version.json').Path, $_, [System.Text.UTF8Encoding]::new($false)) }"

if errorlevel 1 (
    echo Failed updating version files!
    pause
    exit /b 1
)

echo.
echo [2/4] Building Signed Release APK (same keystore - database 100%% preserved)...
call build_apk.bat
if errorlevel 1 (
    echo APK build failed!
    pause
    exit /b 1
)

copy /Y "build\app\outputs\flutter-apk\app-release.apk" "Aura_Salon_Pro.apk" >nul

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$sz = (Get-Item 'Aura_Salon_Pro.apk').Length; " ^
  "$mb = [math]::Round($sz / 1MB, 1).ToString() + ' MB'; " ^
  "$vj = Get-Content 'version.json' -Raw | ConvertFrom-Json; " ^
  "$vj.filesize_bytes = $sz; " ^
  "$vj.filesize_mb = $mb; " ^
  "$vj | ConvertTo-Json -Depth 5 | ForEach-Object { [System.IO.File]::WriteAllText((Resolve-Path 'version.json').Path, $_, [System.Text.UTF8Encoding]::new($false)) }; " ^
  "Write-Host ('Updated version.json APK size: ' + $mb)"

echo.
echo [3/4] Syncing project to C:\Users\pramo\PycharmProjects\Projects\AuraSalonPro ...
set "PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects"
set "TARGET_DIR=%PROJ_REPO%\AuraSalonPro"

cd /d "%PROJ_REPO%"
git pull origin main

if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
robocopy "c:\Users\pramo\PycharmProjects\Salon\mobile_app" "%TARGET_DIR%" /MIR /XD .git .gradle build .dart_tool .idea installer_output /XF *.apk
if %ERRORLEVEL% GEQ 8 (
    echo Robocopy failed with exit code %ERRORLEVEL%!
    pause
    exit /b 1
)

if not exist "%TARGET_DIR%\backend" mkdir "%TARGET_DIR%\backend"
robocopy "c:\Users\pramo\PycharmProjects\Salon\backend" "%TARGET_DIR%\backend" /MIR /XD __pycache__ .pytest_cache /XF *.db

if not exist "%TARGET_DIR%\installer_output" mkdir "%TARGET_DIR%\installer_output"
copy /Y "c:\Users\pramo\PycharmProjects\Salon\mobile_app\Aura_Salon_Pro.apk" "%TARGET_DIR%\installer_output\Aura_Salon_Pro.apk" >nul

echo.
echo [4/4] Pushing AuraSalonPro v%VER% to GitHub Projects repo...
git add AuraSalonPro
git add -f AuraSalonPro/installer_output/Aura_Salon_Pro.apk
git commit -m "AuraSalonPro v%VER%: %CHANGES_RAW%"
git push origin main

if errorlevel 1 (
    echo Git push failed! Please check internet/credentials.
    pause
    exit /b 1
)

echo.
echo ====================================================================
echo   SUCCESS! AuraSalonPro v%VER% pushed to GitHub!
echo   Users can tap App Updates ^> Backup Data, Download ^& Install!
echo ====================================================================
pause
