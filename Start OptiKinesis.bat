@echo off
title OptiKinesis Launcher
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo Python 3.10+ is required to run from source.
    echo Opening python.org download page...
    start https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Setting up OptiKinesis environment for first launch...
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install --upgrade pip >nul
    .venv\Scripts\pip.exe install -r requirements.txt
)

start "" ".venv\Scripts\pythonw.exe" run_optikinesis.py
exit /b 0
