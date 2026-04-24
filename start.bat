@echo off
cd /d "%~dp0"
echo Installing dependencies...
call npm install
echo Building React app...
call npm run build
echo Starting IntentOS...
start "Backend" cmd /k "python backend\app.py"
timeout /t 4 /nobreak
start "" node_modules\.bin\electron.cmd .
exit
