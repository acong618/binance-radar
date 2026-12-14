@echo off
setlocal
title Binance Radar Pro V1.1.2-A

cd /d "%~dp0" || goto failed

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment missing.
    goto failed
)

if not exist "src\scanner_v112.py" (
    echo [ERROR] Scanner module missing.
    goto failed
)

if not exist "src\quality_v112.py" (
    echo [ERROR] Quality module missing.
    goto failed
)

echo ==================================================
echo             BINANCE RADAR PRO V1.1.2-A
echo ==================================================
echo.
echo Starting market scanner...
echo Press CTRL+C to stop.
echo.

".venv\Scripts\python.exe" -m src.scanner_v112

set "RESULT=%ERRORLEVEL%"

echo.
echo Scanner stopped. Exit code: %RESULT%
pause
exit /b %RESULT%

:failed
echo.
echo Startup failed.
pause
exit /b 1
