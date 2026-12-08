@echo off
rem Stand-in speaker service (fake Teacher/Student labels) for trying the voice screens.
rem Leave this window open. Close it to stop.
if exist "%~dp0.venv\Scripts\activate.bat" call "%~dp0.venv\Scripts\activate.bat"
cd /d "%~dp0speaker_service"
python -m uvicorn fake_server:app --host 127.0.0.1 --port 8002
pause
