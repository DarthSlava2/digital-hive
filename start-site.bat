@echo off
setlocal
set "ROOT=%~dp0"
set "DIGITAL_HIVE_LOCAL_DEMO=1"
set "RENTAL_MODERATOR_TOKEN=REDACTED"

if not exist "%ROOT%.venv\Scripts\python.exe" (
    echo Python virtual environment not found at .venv.
    echo Create it and install apps/api/requirements.txt before starting.
    pause
    exit /b 1
)

where npm.cmd >nul 2>nul
if errorlevel 1 (
    echo Node.js and npm are required to run the website.
    pause
    exit /b 1
)

echo Starting API at http://127.0.0.1:8000/docs
start "Digital Hive API" cmd /k "cd /d ""%ROOT%"" && ""%ROOT%.venv\Scripts\python.exe"" -m uvicorn app.main:app --reload --app-dir ""%ROOT%apps\api"""

echo Waiting for API startup...
set "API_READY="
for /l %%i in (1,1,30) do (
    "%ROOT%.venv\Scripts\python.exe" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=1)" >nul 2>nul && set "API_READY=1" && goto api_ready
    timeout /t 1 /nobreak >nul
)

:api_ready
if not defined API_READY (
    echo API did not become ready. Check the Digital Hive API window.
    pause
    exit /b 1
)

echo Loading demo data...
"%ROOT%.venv\Scripts\python.exe" -m apps.api.app.seed_demo
if errorlevel 1 (
    echo Demo data could not be loaded. Check the API window for details.
    pause
    exit /b 1
)

cd /d "%ROOT%apps\web"
if not exist "node_modules" (
    echo Installing website dependencies...
    call npm.cmd install
    if errorlevel 1 (
        echo Dependency installation failed.
        pause
        exit /b 1
    )
)

echo Starting the website at http://localhost:3000
call npm.cmd run dev
if errorlevel 1 (
    echo The website stopped with an error.
    pause
    exit /b 1
)

endlocal
