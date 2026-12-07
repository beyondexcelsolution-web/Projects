@echo off
setlocal EnableDelayedExpansion

echo ====================================================================
echo   ShriShyamPlywood - Build APK & Push Update to GitHub + Firebase
echo ====================================================================
echo.

set /p VER="Enter new version number (e.g. 1.3.1): "
if "%VER%"=="" (
    echo Version cannot be empty!
    pause
    exit /b 1
)

set /p CODE="Enter numeric version code (higher than previous, e.g. 6): "
if "%CODE%"=="" (
    echo Version code cannot be empty!
    pause
    exit /b 1
)

set /p CHANGES_RAW="Enter changes list separated by | (e.g. Rate fix | Fast search): "
if "%CHANGES_RAW%"=="" (
    set "CHANGES_RAW=General improvements and bug fixes"
)

echo.
echo [1/5] Updating pubspec.yaml, app_update_service.dart & version.json...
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
echo [2/5] Building Release APK (same package & signing key - client DB 100%% safe)...
call flutter build apk --release
if errorlevel 1 (
    echo APK build failed!
    pause
    exit /b 1
)

copy /Y "build\app\outputs\flutter-apk\app-release.apk" "ShriShyamPly.apk" >nul

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$sz = (Get-Item 'ShriShyamPly.apk').Length; " ^
  "$mb = [math]::Round($sz / 1MB, 1).ToString() + ' MB'; " ^
  "$vj = Get-Content 'version.json' -Raw | ConvertFrom-Json; " ^
  "$vj.filesize_bytes = $sz; " ^
  "$vj.filesize_mb = $mb; " ^
  "$jsonOut = $vj | ConvertTo-Json -Depth 5; " ^
  "[System.IO.File]::WriteAllText((Resolve-Path 'version.json').Path, $jsonOut, [System.Text.UTF8Encoding]::new($false)); " ^
  "Write-Host ('Updated version.json APK size: ' + $mb); " ^
  "try { Invoke-RestMethod -Uri 'https://shri-shyam-plywood-default-rtdb.firebaseio.com/godowns/_app_update.json' -Method Put -ContentType 'application/json' -Body $jsonOut | Out-Null; Write-Host 'Firebase _app_update manifest synced!' } catch { Write-Host ('Warning: Firebase manifest sync failed: ' + $_.Exception.Message) }"

echo.
echo [3/5] Syncing project to C:\Users\pramo\PycharmProjects\Projects\ShriShyamPlywood ...
set "PROJ_REPO=C:\Users\pramo\PycharmProjects\Projects"
set "TARGET_DIR=%PROJ_REPO%\ShriShyamPlywood"

cd /d "%PROJ_REPO%"
git pull origin main

if not exist "%TARGET_DIR%" mkdir "%TARGET_DIR%"
robocopy "c:\Users\pramo\PycharmProjects\Plywoodapp" "%TARGET_DIR%" /MIR /XD .git .gradle build .dart_tool .idea installer_output /XF *.apk *.mp4
if %ERRORLEVEL% GEQ 8 (
    echo Robocopy failed!
    pause
    exit /b 1
)

if not exist "%TARGET_DIR%\installer_output" mkdir "%TARGET_DIR%\installer_output"
copy /Y "c:\Users\pramo\PycharmProjects\Plywoodapp\ShriShyamPly.apk" "%TARGET_DIR%\installer_output\ShriShyamPly.apk" >nul

echo.
echo [4/5] Pushing ShriShyamPlywood v%VER% to GitHub Projects repo...
git add ShriShyamPlywood .gitignore
git add -f ShriShyamPlywood/installer_output/ShriShyamPly.apk
git commit -m "ShriShyamPlywood v%VER%: %CHANGES_RAW%"
git push origin main

if errorlevel 1 (
    echo Git push failed! Please check internet/credentials.
    pause
    exit /b 1
)

echo.
echo [5/5] SUCCESS! ShriShyamPlywood v%VER% pushed to GitHub + Firebase!
echo   Client will see instant alert on Dashboard & can tap Backup + Update!
pause
