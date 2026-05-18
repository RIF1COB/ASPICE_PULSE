@echo off
echo Stopping ASPICE_PULSE ...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":80 " ^| findstr "LISTENING"') do (
    echo Killing PID %%a
    taskkill /PID %%a /F
)
echo Done.
pause
