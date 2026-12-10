@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python main.py
) else (
    py -3 main.py
)
if errorlevel 1 (
    echo FitWeek requires Python 3.10 or later with Tkinter.
    pause
)
