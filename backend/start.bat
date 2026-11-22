@echo off
REM WorthJob API - Development Startup Script (Windows)
REM Run from the backend\ folder: start.bat

echo WorthJob API - Development Setup
echo ================================

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo Python is not installed. Please install Python 3.12+ and try again.
    pause
    exit /b 1
)
python --version

REM Create the virtual environment if needed
if not exist ".venv" (
    echo Creating virtual environment ^(.venv^)...
    python -m venv .venv
)

echo Activating virtual environment...
call .venv\Scripts\activate.bat

echo Installing dependencies...
pip install -q -r requirements-dev.txt

REM Create .env from .env.example on first run
if not exist ".env" (
    echo Creating .env from .env.example - fill in your values ^(see documentation\DEVELOPMENT.md^)
    copy .env.example .env
)

if not exist "logs" mkdir logs

echo.
echo Setup complete. Choose how to run:
echo 1. Development mode (with reload)
echo 2. Production mode
echo 3. Docker mode
echo.
set /p choice="Enter choice (1-3): "

if "%choice%"=="2" (
    echo Starting in production mode...
    python main.py
) else if "%choice%"=="3" (
    echo Starting with Docker...
    docker compose up --build
) else (
    echo Starting in development mode with hot reload...
    python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload --loop asyncio:SelectorEventLoop
)

pause
