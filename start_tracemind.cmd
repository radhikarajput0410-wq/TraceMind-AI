@echo off
setlocal
cd /d "%~dp0"
python -m pip install -r investigation\requirements.txt
if errorlevel 1 exit /b 1
python -m investigation.start
