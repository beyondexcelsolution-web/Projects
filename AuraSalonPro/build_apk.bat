@echo off
set "JAVA_HOME=C:\Program Files\Android\Android Studio\jbr"
set "PATH=%JAVA_HOME%\bin;C:\src\flutter\bin;C:\src\flutter\bin\mingit\cmd;%PATH%"
cd /d "c:\Users\pramo\PycharmProjects\Salon\mobile_app"
call flutter build apk --release
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$pub = Get-Content 'pubspec.yaml' -Raw; " ^
  "if ($pub -match 'version:\s*([^\+\r\n]+)') { $ver = $matches[1].Trim() } else { $ver = '1.0.1' }; " ^
  "Copy-Item 'build\app\outputs\flutter-apk\app-release.apk' ('Aura_Salon_Pro_v' + $ver + '.apk') -Force; " ^
  "Copy-Item 'build\app\outputs\flutter-apk\app-release.apk' 'Aura_Salon_Pro.apk' -Force; " ^
  "Write-Host ('Created clean APK: Aura_Salon_Pro_v' + $ver + '.apk')"
