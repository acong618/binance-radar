@echo off
setlocal
title Binance Radar Pro - V1.1

cd /d "%~dp0" || goto path_error

echo ==================================================
echo             BINANCE RADAR PRO
echo ==================================================
echo.

if not exist "src\bot.py" goto source_error
if not exist ".env" goto config_error
if not exist ".venv\Scripts\python.exe" goto venv_error

echo [OK] Project directory found.
echo [OK] Configuration file found.
echo [OK] Virtual environment found.
echo.

".venv\Scripts\python.exe" -c "import aiohttp,pandas,numpy,dotenv" >nul 2>&1
if errorlevel 1 goto dependency_error

echo [OK] Dependencies verified.
echo.
echo Starting Binance Radar...
echo Press CTRL+C to stop.
echo.

".venv\Scripts\python.exe" -m src.bot

set "RESULT=%ERRORLEVEL%"

echo.
echo Radar stopped. Exit code: %RESULT%
pause
exit /b %RESULT%

:path_error
echo [ERROR] Cannot enter project directory.
goto failed

:source_error
echo [ERROR] Missing src\bot.py
goto failed

:config_error
echo [ERROR] Missing .env configuration file.
goto failed

:venv_error
echo [ERROR] Virtual environment is missing.
echo Please run the dependency installer first.
goto failed

:dependency_error
echo [ERROR] Python dependencies are missing.
echo Please run the dependency installer.
goto failed

:failed
echo.
echo Startup failed. Please check the message above.
pause
exit /b 1
