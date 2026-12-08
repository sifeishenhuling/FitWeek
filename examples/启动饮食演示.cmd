@echo off
setlocal
cd /d "%~dp0.."
py -3 -m examples.diet_storage
if errorlevel 1 pause
