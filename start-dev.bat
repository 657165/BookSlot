@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

rem =====================================================================
rem  BookSlot - start all services (no absolute paths)
rem
rem  Prerequisites (must be in PATH):
rem    - Node.js  : https://nodejs.org/
rem    - pnpm     : npm i -g pnpm
rem    - Python   : https://www.python.org/  3.10+
rem
rem  On first run this script will:
rem    1) pnpm install
rem    2) python -m venv .venv
rem    3) pip install -r requirements.txt
rem =====================================================================

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "PY=%BACKEND%\.venv\Scripts\python.exe"
set "LOGDIR=%ROOT%logs"

echo === BookSlot - Start All Services ===
echo.

rem ---------- 1. environment check ----------
echo Checking environment...

where node >nul 2>&1
if errorlevel 1 (
  echo   [ERROR] Node.js not found in PATH.
  echo   Install from https://nodejs.org/ and reopen this window.
  goto :fail
)
where pnpm >nul 2>&1
if errorlevel 1 (
  echo   [ERROR] pnpm not found in PATH.
  echo   Run: npm i -g pnpm
  goto :fail
)
where python >nul 2>&1
if errorlevel 1 (
  echo   [ERROR] Python not found in PATH.
  echo   Install Python 3.10+ from https://www.python.org/
  goto :fail
)

for /f "delims=" %%v in ('node --version 2^>nul') do echo   node   : %%v
for /f "delims=" %%v in ('pnpm --version 2^>nul') do echo   pnpm   : %%v
for /f "tokens=2" %%v in ('python --version 2^>^&1') do echo   python : %%v

rem ---------- 2. frontend dependencies ----------
if not exist "%ROOT%node_modules" (
  echo.
  echo [SETUP] Installing frontend dependencies with pnpm...
  pushd "%ROOT%"
  call pnpm install
  popd
  rem NOTE: pnpm returns exit code 1 when a successful install has
  rem unapproved build scripts (ERR_PNPM_IGNORED_BUILDS). That is a warning,
  rem not a failure, so verify the actual artifacts instead of the exit code.
  if not exist "%ROOT%node_modules\@dcloudio\vite-plugin-uni" (
    echo   [ERROR] pnpm install failed - vite-plugin-uni missing.
    echo   Try running "pnpm install" manually to see details.
    goto :fail
  )
  if not exist "%ROOT%node_modules\vue" (
    echo   [ERROR] pnpm install failed - vue missing.
    goto :fail
  )
  echo   [OK] Frontend dependencies installed.
)

rem ---------- 3. backend virtualenv ----------
if not exist "%PY%" (
  echo.
  echo [SETUP] Creating Python virtual environment...
  python -m venv "%BACKEND%\.venv"
  if errorlevel 1 (
    echo   [ERROR] Failed to create virtual environment.
    goto :fail
  )
  echo [SETUP] Installing backend dependencies...
  "%PY%" -m pip install --upgrade pip
  "%PY%" -m pip install -r "%BACKEND%\requirements.txt"
  if errorlevel 1 (
    echo   [ERROR] pip install failed.
    goto :fail
  )
)

rem ---------- 4. port precheck ----------
for %%P in (4000 8000 5000) do (
  netstat -ano | findstr /c:":%%P " | findstr /c:"LISTENING" >nul
  if not errorlevel 1 goto :occupied
)

if not exist "%LOGDIR%" mkdir "%LOGDIR%"

rem ---------- 5. start services in background ----------
echo.
echo Starting services in background (bind 0.0.0.0)...
echo   Admin    :4000  starting...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList '-m','uvicorn','admin_app:app','--host','0.0.0.0','--port','4000' -WorkingDirectory '%BACKEND%' -WindowStyle Hidden -RedirectStandardOutput '%LOGDIR%\admin.log' -RedirectStandardError '%LOGDIR%\admin.err.log'"

echo   API      :8000  starting...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList '-m','uvicorn','app:app','--host','0.0.0.0','--port','8000' -WorkingDirectory '%BACKEND%' -WindowStyle Hidden -RedirectStandardOutput '%LOGDIR%\api.log' -RedirectStandardError '%LOGDIR%\api.err.log'"

echo   Frontend :5000  starting... (first compile 40-60s)
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'node' -ArgumentList '%ROOT%node_modules\@dcloudio\vite-plugin-uni\bin\uni.js','-p','h5' -WorkingDirectory '%ROOT%' -WindowStyle Hidden -RedirectStandardOutput '%LOGDIR%\frontend.log' -RedirectStandardError '%LOGDIR%\frontend.err.log'"

echo.
echo Waiting for ports (max 90s):
set "P4000=0"
set "P8000=0"
set "P5000=0"
set /a waited=0
set /a MAXWAIT=90

:waitloop
set /a allup=1
for %%P in (4000 8000 5000) do (
  if "!P%%P!"=="0" (
    netstat -ano | findstr /c:":%%P " | findstr /c:"LISTENING" >nul
    if not errorlevel 1 (
      echo   [UP]   Port %%P is listening
      set "P%%P=1"
    ) else (
      set /a allup=0
    )
  )
)
if "!allup!"=="1" goto :allready
set /a waited+=2
if !waited! GEQ !MAXWAIT! goto :timeout
ping -n 3 127.0.0.1 >nul
goto :waitloop

:allready
echo.
echo All 3 ports are up.
goto :summary

:timeout
echo.
echo Timed out after !MAXWAIT!s. Ports still NOT listening:
for %%P in (4000 8000 5000) do if "!P%%P!"=="0" echo   [DOWN] Port %%P - see %LOGDIR%\
goto :summary

:summary
echo.
echo === Access ===
echo   Admin    http://127.0.0.1:4000/admin
echo   API      http://127.0.0.1:8000/docs
echo   Frontend http://localhost:5000/
echo   Logs     %LOGDIR%\
echo   Stop     run stop-dev.bat
echo.
pause
goto :eof

:occupied
echo.
echo Port 4000/8000/5000 is already in use; services may be running.
echo Run stop-dev.bat first, or kill the process holding the port.
pause
exit /b 1

:fail
echo.
echo Setup failed. See messages above.
pause
exit /b 1
