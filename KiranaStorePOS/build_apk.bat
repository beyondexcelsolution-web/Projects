@echo off
if exist "C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot\bin\java.exe" (
    set "JAVA_HOME=C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot"
) else (
    set "JAVA_HOME=C:\Program Files\Android\Android Studio\jbr"
)
set "PATH=%JAVA_HOME%\bin;C:\src\flutter\bin;C:\src\flutter\bin\mingit\cmd;%PATH%"
cd /d "c:\Users\pramo\PycharmProjects\Kirana store"
call flutter build apk --release
