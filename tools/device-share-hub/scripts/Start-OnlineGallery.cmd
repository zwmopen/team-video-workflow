@echo off
setlocal
where py.exe >nul 2>nul
if errorlevel 1 (
    python "%~dp0gallery_desktop.py" --serve %*
) else (
    py -3 "%~dp0gallery_desktop.py" --serve %*
)
if errorlevel 1 pause
