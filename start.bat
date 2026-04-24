@echo off
setlocal
cd /d "%~dp0"

echo Starting IntentOS backend...
start "IntentOS Backend" cmd /k python backend\app.py

echo Starting IntentOS React frontend...
start "IntentOS Frontend" cmd /k npm start

echo Waiting for services to warm up...
timeout /t 5 /nobreak >nul

echo Starting IntentOS Electron shell...
start "IntentOS Desktop" cmd /k npx electron .

endlocal
