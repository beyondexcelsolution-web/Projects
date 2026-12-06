@echo off
set "JAVA_HOME=C:\Program Files\Android\Android Studio\jbr"
set "PATH=%JAVA_HOME%\bin;C:\src\flutter\bin;C:\src\flutter\bin\mingit\cmd;%PATH%"
cd /d "c:\Users\pramo\PycharmProjects\Salon\mobile_app"
call flutter build apk --release
