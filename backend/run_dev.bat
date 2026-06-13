@echo off
REM Windows dev launcher for the Inbox backend.
REM Activates the venv in backend\.venv and runs uvicorn on 127.0.0.1:8000.
setlocal
set ROOT=%~dp0
set VENV_PY=%ROOT%.venv\Scripts\python.exe
if not exist "%VENV_PY%" (
    echo [inbox] venv not found at %ROOT%.venv
    echo [inbox] run: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    exit /b 1
)
if not defined INBOX_BASE_URL set INBOX_BASE_URL=http://localhost:8000
cd /d "%ROOT%"
"%VENV_PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
endlocal
