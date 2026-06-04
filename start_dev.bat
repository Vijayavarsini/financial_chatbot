@echo off
REM FinCopilot - Quick Start Script
REM Starts the development server and opens the UI

echo.
echo ========================================
echo FinCopilot - Quick Start
echo ========================================
echo.

REM Check if virtual environment exists
if not exist ".venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    python -m venv .venv
    call .venv\Scripts\activate.bat
    echo Installing dependencies...
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)

echo.
echo Starting API server...
echo.
echo ✓ API Server starting on http://localhost:8000
echo.

REM Start the server
python api_server.py
