@echo off
if not exist "%~dp0build\BS2-Original.exe" (
    echo Build the original menu first with python verify_windows.py --verify-startup.
    pause
    exit /b 1
)
start "" "%~dp0build\BS2-Original.exe"
