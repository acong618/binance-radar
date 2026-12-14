@echo off
setlocal
title Binance Radar Pro - Market Scanner V1.1.1

cd /d "%~dp0" || goto failed

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found.
    goto failed
)

if not exist "src\market_data.py" (
    echo [ERROR] market_data.py not found.
    goto failed
)

if not exist "src\market_scan.py" (
    echo [ERROR] market_scan.py not found.
    goto failed
)

echo ==============================================
echo       BINANCE RADAR PRO V1.1.1
echo       FULL MARKET MONITOR
echo ==============================================
echo.

".venv\Scripts\python.exe" -m src.market_scan

echo.
echo Market scanner stopped.
pause
exit /b 0

:failed
echo Startup failed.
pause
exit /b 1
