@echo off
setlocal
title Blackspot Zero Launcher
cd /d "%~dp0"

rem One click: installs what is missing (first run only), starts both servers, opens the website.

echo.
echo  Blackspot Zero
echo  --------------
echo.

rem --- 1. Node.js -----------------------------------------------------------
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit(a>22||(a===22&&b>=12)||(a===20&&b>=19)?0:1)" >nul 2>&1
if errorlevel 1 goto no_node

rem --- 2. Python packages, kept in .venv inside this folder ------------------
rem Windows stops at 260 characters per path and some packages use 150, so a project
rem in a long folder path keeps its packages in the user's local app data instead.
set "VENV=.venv"
if not "%CD:~95,1%"=="" set "VENV=%LOCALAPPDATA%\SafeWay-Twin\venv"
if exist "%VENV%\Scripts\python.exe" goto have_venv
set "PY="
for %%V in (3.14 3.13 3.12) do if not defined PY py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1 && set "PY=python"
if not defined PY goto no_python
echo  First run: creating the Python environment...
%PY% -m venv "%VENV%"
if errorlevel 1 goto failed

:have_venv
fc /b requirements.txt "%VENV%\installed-requirements.txt" >nul 2>&1
if not errorlevel 1 goto have_packages
echo  First run: installing Python packages. This can take 5 to 10 minutes...
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt "%VENV%\installed-requirements.txt" >nul

:have_packages
rem --- 3. Website packages ----------------------------------------------------
fc /b "frontend\package-lock.json" "frontend\node_modules\installed-lock.json" >nul 2>&1
if not errorlevel 1 goto have_modules
echo  First run: installing website packages...
pushd frontend
call npm ci --no-audit --no-fund
if errorlevel 1 (popd & goto failed)
popd
copy /y "frontend\package-lock.json" "frontend\node_modules\installed-lock.json" >nul

:have_modules
rem --- 4. Backend: start it, then wait until it answers -----------------------
curl -s -f -o nul http://127.0.0.1:8000/api/health
if not errorlevel 1 goto backend_ready
echo  Starting the backend and loading 71,049 road sections...
start "Blackspot Zero Backend" cmd /k ""%VENV%\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
set /a TRIES=0

:wait_backend
curl -s -f -o nul http://127.0.0.1:8000/api/health
if not errorlevel 1 goto backend_ready
set /a TRIES+=1
if %TRIES% geq 90 goto no_backend
ping -n 3 127.0.0.1 >nul
goto wait_backend

:backend_ready
rem --- 5. Website: Vite opens the browser itself once it is ready -------------
curl -s -f -o nul http://localhost:5173/
if not errorlevel 1 goto already_open
echo  Starting the website...
start "Blackspot Zero Website" /d frontend cmd /k "npm run dev -- --open"
goto running

:already_open
start "" http://localhost:5173

:running
echo.
echo  Blackspot Zero is running at http://localhost:5173
echo  To stop it, close the Backend and Website windows.
ping -n 6 127.0.0.1 >nul
exit /b 0

:no_node
echo  Node.js 22.12 or newer is needed. Install it from https://nodejs.org and run this file again.
goto stop

:no_python
echo  Python 3.12 or newer is needed. Install it from https://www.python.org/downloads
echo  (tick "Add python.exe to PATH") and run this file again.
goto stop

:no_backend
echo  The backend did not start. Read the message in the "Blackspot Zero Backend" window.
goto stop

:failed
echo.
echo  Setup did not finish. Read the message above, check your internet connection, and run this file again.

:stop
echo.
pause
exit /b 1
