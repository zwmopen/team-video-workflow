@echo off
setlocal
set "SCRIPT=%~dp0gallery_desktop.py"
if not exist "%SCRIPT%" set "SCRIPT=%~dp0src\gallery_desktop.py"
if exist "%~dp0runtime\pythonw.exe" (
    if "%~1"=="" (
        start "" "%~dp0runtime\pythonw.exe" "%SCRIPT%"
    ) else (
        "%~dp0runtime\python.exe" "%SCRIPT%" %*
    )
    exit /b
)
where py.exe >nul 2>nul
if not errorlevel 1 (
    py -3.11 "%SCRIPT%" %*
) else (
    python "%SCRIPT%" %*
)
if errorlevel 1 pause
