@echo off
rem Starts the BOSES server. Leave this window open. Close it to stop.
if exist "%~dp0.venv\Scripts\activate.bat" call "%~dp0.venv\Scripts\activate.bat"
cd /d "%~dp0backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
pause
