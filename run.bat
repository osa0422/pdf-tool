@echo off
title PDF Tool

REM --- Activate venv if exists ---
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

REM --- Check libraries ---
python -c "import customtkinter; import fitz" >nul 2>&1
if errorlevel 1 (
    echo Installing libraries...
    pip install -r requirements.txt
)

REM --- Launch ---
python main.py
