@echo off
title SafeWay Twin Launcher
cd /d "%~dp0"

echo Starting SafeWay Twin Backend (http://127.0.0.1:8000)...
start "SafeWay Twin Backend" cmd /k "python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

echo Starting SafeWay Twin Frontend (http://localhost:5173)...
start "SafeWay Twin Frontend" cmd /k "cd /d ""%~dp0frontend"" && npm run dev"

echo Waiting a few seconds for servers to start...
timeout /t 4 /nobreak >nul

echo Opening SafeWay Twin in your browser...
start http://localhost:5173

echo.
echo SafeWay Twin is running!
echo Close the Backend and Frontend terminal windows to stop the servers.
timeout /t 3 >nul
