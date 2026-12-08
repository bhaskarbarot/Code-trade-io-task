@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title Meridian Policy Assistant

echo.
echo ==============================================
echo   Meridian Policy Assistant - setup and start
echo ==============================================
echo.

where python >nul 2>nul
if errorlevel 1 goto :no_python

set "PY=%~dp0.venv\Scripts\python.exe"

if exist "%PY%" goto :venv_ready
echo [1/5] Creating virtual environment...
python -m venv .venv
if errorlevel 1 goto :failed
:venv_ready

if exist ".venv\installed.ok" goto :packages_ready
echo [2/5] Installing packages. The first time takes 3-5 minutes...
"%PY%" -m pip install --upgrade pip -q
"%PY%" -m pip install -r requirements.txt -q
if errorlevel 1 goto :failed
echo ok> ".venv\installed.ok"
:packages_ready
echo [2/5] Packages ready.

if not exist ".env" goto :ask_key
findstr /c:"your_groq_key_here" ".env" >nul 2>nul
if not errorlevel 1 goto :ask_key
findstr /r /c:"^GROQ_API_KEY=..*" ".env" >nul 2>nul
if errorlevel 1 goto :ask_key
goto :key_ready

:ask_key
echo.
echo [3/5] A Groq API key is needed. Get a free one at https://console.groq.com/keys
set "GROQ_KEY="
set /p "GROQ_KEY=Paste your Groq API key and press Enter: "
if "!GROQ_KEY!"=="" goto :ask_key
> ".env" echo GROQ_API_KEY=!GROQ_KEY!
>> ".env" echo GROQ_MODEL=openai/gpt-oss-120b
>> ".env" echo MOCK_API_URL=http://127.0.0.1:8001
echo Key saved in .env
:key_ready
echo [3/5] API key ready.

if exist "chroma_db\chunks.json" goto :index_ready
echo [4/5] Building the document index. The first time downloads a small model, needs internet...
"%PY%" ingest.py
if errorlevel 1 goto :failed
:index_ready
echo [4/5] Document index ready.

curl -s http://127.0.0.1:8001/health >nul 2>nul
if not errorlevel 1 goto :api_running
echo [5/5] Starting the mock HR/Finance API in a new window...
start "Meridian mock API - keep open" /D "%~dp0mock_api" "%PY%" -m uvicorn main:app --host 127.0.0.1 --port 8001
ping -n 5 127.0.0.1 >nul
:api_running
echo [5/5] Mock API running on http://127.0.0.1:8001

echo.
echo Opening the app at http://localhost:8501
echo Close this window to stop the app. Close the mock API window to stop the API.
echo.
start "" /b cmd /c "ping -n 7 127.0.0.1 >nul & start http://localhost:8501"
"%PY%" -m streamlit run app.py --server.headless true --browser.gatherUsageStats false --server.port 8501
goto :end

:no_python
echo Python was not found. Install Python 3.12 or 3.13 from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during install. Then run start.bat again.
pause
exit /b 1

:failed
echo.
echo Something went wrong in the step above. Read the error message, fix it, then run start.bat again.
pause
exit /b 1

:end
pause
