@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo =====================================================
echo   DiscVault - PS4 ^& PS5 Game Price ^& Stock Tracker
echo =====================================================

if exist ".git" (
    where git >nul 2>nul
    if not errorlevel 1 (
        echo Syncing latest updates from Git...
        git pull --rebase --autostash
        if errorlevel 1 (
            echo [WARN] Git sync skipped ^(offline or merge conflict^). Continuing locally...
        )
    )
)

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    python -m venv .venv
)

echo [2/3] Checking Python dependencies...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo [WARN] Retrying pip install with verbose output...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

REM Ensure Playwright Chromium browser exists if not already cached
if not exist "%LOCALAPPDATA%\ms-playwright\chromium-1223" (
    if not exist "%LOCALAPPDATA%\ms-playwright\chromium_headless_shell-1223" (
        echo [2b/3] Installing Chromium browser for Playwright...
        ".venv\Scripts\playwright.exe" install chromium
    )
)

echo [3/3] Starting DiscVault FastAPI server on http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
