@echo off
setlocal
set "ROOT=%~dp0"
set "DIGITAL_HIVE_LOCAL_DEMO=1"
set "RENTAL_MODERATOR_TOKEN=REDACTED"

if exist "%ROOT%.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%ROOT%.env") do if not "%%A"=="" set "%%A=%%B"
    set "DIGITAL_HIVE_LOCAL_DEMO=1"
    set "RENTAL_MODERATOR_TOKEN=REDACTED"
)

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

set "API_READY="
"%ROOT%.venv\Scripts\python.exe" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" >nul 2>nul && set "API_READY=1"

if defined API_READY (
    set "API_REUSED=1"
    echo Reusing API already running at http://127.0.0.1:8000/docs
) else (
    set "API_REUSED="
    echo Starting API at http://127.0.0.1:8000/docs
    start "Digital Hive API" cmd /k "cd /d ""%ROOT%"" && ""%ROOT%.venv\Scripts\python.exe"" -m uvicorn app.main:app --app-dir ""%ROOT%apps\api"""
    echo Waiting for API startup...
)

if not defined API_READY (
for /l %%i in (1,1,30) do (
    "%ROOT%.venv\Scripts\python.exe" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=1)" >nul 2>nul && set "API_READY=1" && goto api_ready
    timeout /t 1 /nobreak >nul
)
)

:api_ready
if not defined API_READY (
    echo API is unavailable at http://127.0.0.1:8000.
    echo Port 8000 may be occupied by another program. Close it or free the port, then retry.
    pause
    exit /b 1
)

if defined API_REUSED (
    echo Skipping demo seed: the running API keeps its own startup configuration.
) else (
    echo Loading demo data...
    "%ROOT%.venv\Scripts\python.exe" -m apps.api.app.seed_demo
    if errorlevel 1 (
        echo Demo data could not be loaded. Check the API window for details.
        pause
        exit /b 1
    )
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

cd /d "%ROOT%apps\worker-web"
if not exist "node_modules" (
    echo Installing worker portal dependencies...
    call npm.cmd install
    if errorlevel 1 (
        echo Worker portal dependency installation failed.
        pause
        exit /b 1
    )
)

echo Starting the website at http://localhost:3000
start "Digital Hive Worker Portal" cmd /k "cd /d ""%ROOT%apps\worker-web"" && npm.cmd run dev -- -p 3002"
echo Starting the worker portal at http://localhost:3002
cd /d "%ROOT%apps\web"
call npm.cmd run dev -- -p 3000
if errorlevel 1 (
    echo The website stopped with an error.
    pause
    exit /b 1
)

endlocal
