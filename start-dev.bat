@echo off
setlocal enabledelayedexpansion

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "NODE=C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"
set "PNPM=C:\Users\657165\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs"
set "PY=%BACKEND%\.venv\Scripts\python.exe"
set "LOGDIR=%ROOT%logs"

echo === ZJU1 Appointment - Start All Services ===
echo.

if not exist "%NODE%"  (echo Missing Node runtime: %NODE% & goto :fail)
if not exist "%PNPM%"  (echo Missing PNPM script: %PNPM% & goto :fail)
if not exist "%PY%"    (echo Missing backend venv: %PY% & goto :fail)
if not exist "%ROOT%node_modules" (echo Missing node_modules, run pnpm install first & goto :fail)

for %%P in (4000 8000 5000) do (
  netstat -ano | findstr /c:":%%P " | findstr /c:"LISTENING" >nul
  if not errorlevel 1 goto :occupied
)

if not exist "%LOGDIR%" mkdir "%LOGDIR%"

echo Starting services in background (no service windows)...
echo   Admin    :4000  starting...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList '-m','uvicorn','admin_app:app','--port','4000' -WorkingDirectory '%BACKEND%' -WindowStyle Hidden -RedirectStandardOutput '%LOGDIR%\admin.log' -RedirectStandardError '%LOGDIR%\admin.err.log'"
echo   API      :8000  starting...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList '-m','uvicorn','app:app','--port','8000' -WorkingDirectory '%BACKEND%' -WindowStyle Hidden -RedirectStandardOutput '%LOGDIR%\api.log' -RedirectStandardError '%LOGDIR%\api.err.log'"
echo   Frontend :5000  starting... (first compile ~40-60s)
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%NODE%' -ArgumentList '%PNPM%','run','dev:h5' -WorkingDirectory '%ROOT%' -WindowStyle Hidden -RedirectStandardOutput '%LOGDIR%\frontend.log' -RedirectStandardError '%LOGDIR%\frontend.err.log'"
echo.
echo Waiting for ports to come up (max 90s):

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
if !allup!==1 goto :allready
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
echo Port 4000/8000/5000 is already in use; services may be running.
echo Run stop-dev.bat first, or kill the process holding the port.
exit /b 1

:fail
exit /b 1
