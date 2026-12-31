@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -B launch_dai.py --stop
if errorlevel 1 pause
