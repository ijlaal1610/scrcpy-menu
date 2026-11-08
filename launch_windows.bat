@echo off
title Scrcpy Control Center
cd /d "%~dp0"

echo ===================================================
echo       Scrcpy Control Center (Windows Launcher)
echo ===================================================

REM Check Python availability
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not found in your system PATH.
    echo Please install Python 3.10+ and check "Add python.exe to PATH".
    echo Download: https://www.python.org/downloads/
    pause
    exit /b 1
)

REM Check if PySide6 is installed, install if missing
python -c "import PySide6" >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] PySide6 GUI library not found. Installing requirements...
    pip install -r requirements.txt
)

REM Prioritize bundled Windows scrcpy and adb binaries if present
if exist "%~dp0bin\windows\scrcpy.exe" (
    set "PATH=%~dp0bin\windows;%PATH%"
    set "SCRCPY_SERVER_PATH=%~dp0scrcpy_menu\resources\scrcpy-server"
    echo [*] Using bundled Windows scrcpy and adb binaries.
)

echo [*] Starting Scrcpy Control Center...
python main.py %*
if %errorlevel% neq 0 (
    echo.
    echo Application exited with code %errorlevel%.
    pause
)
