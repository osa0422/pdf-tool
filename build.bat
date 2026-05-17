@echo off
title PDF Tool - Setup and Build

echo ============================================
echo   PDF Tool - Auto Setup and Build
echo ============================================
echo.

REM --- Check Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found.
    echo Please install from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during install.
    pause
    exit /b 1
)

echo [1/4] Python found.
python --version

REM --- Create venv ---
echo.
echo [2/4] Creating virtual environment...
if not exist "venv" (
    python -m venv venv
)
call venv\Scripts\activate.bat

REM --- Install libraries ---
echo.
echo [3/4] Installing required libraries...
pip install --upgrade pip >nul 2>&1
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install libraries.
    pause
    exit /b 1
)

REM --- Build exe ---
echo.
echo [4/4] Building exe file...
echo This may take a few minutes.
echo.

pyinstaller --noconfirm PDF_Tool.spec --clean

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Build complete!
echo   Output: dist\PDF_Tool.exe
echo ============================================
echo.

explorer dist

pause
