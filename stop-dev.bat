@echo off
setlocal enabledelayedexpansion

echo === ZJU1 Appointment - Stop Admin + Backend + Frontend ===

set /a closed=0

rem 1) Kill process trees listening on ports 4000 (admin), 8000 (backend), 5000 (frontend)
for %%P in (4000 8000 5000) do (
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr /c:":%%P " ^| findstr /c:"LISTENING"') do (
        echo Killing port %%P process tree PID %%a
        taskkill /PID %%a /T /F >nul 2>&1
        set /a closed+=1
    )
)

rem 2) Sweep orphaned uvicorn --reload workers from earlier runs ONLY.
rem    An orphan is a multiprocessing.spawn child whose parent no longer exists.
rem    DSH harness / live children are skipped because their parents still exist.
powershell -NoProfile -Command "$orphans = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'multiprocessing.spawn' -and $_.CommandLine -match 'spawn_main' -and -not (Get-Process -Id $_.ParentProcessId -ErrorAction SilentlyContinue) }; foreach ($o in $orphans) { Stop-Process -Id $o.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

rem 3) Confirm all three ports are free
set /a remaining=0
for %%P in (4000 8000 5000) do (
    netstat -ano | findstr /c:":%%P " | findstr /c:"LISTENING" >nul
    if not errorlevel 1 (
        echo Warning: port %%P still listening.
        set /a remaining+=1
    )
)

echo Sent stop signal to %closed% process^(es^).
if %remaining%==0 (
    echo All ports 4000/8000/5000 are free.
) else (
    echo %remaining% port^(s^) still in use - run this script again or check Task Manager.
)
