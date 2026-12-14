@echo off
setlocal
title Binance Radar - Environment Check

cd /d "%~dp0" || (
    echo [ERROR] Cannot enter project directory.
    pause
    exit /b 1
)

echo ==================================================
echo         BINANCE RADAR - ENVIRONMENT CHECK
echo ==================================================
echo.

echo [01] Project directory
echo %CD%
echo.

echo [02] System Python
where python
python --version
echo.

echo [03] Project files

if exist "src\bot.py" (
    echo [OK] src\bot.py
) else (
    echo [MISSING] src\bot.py
)

if exist "src\binance.py" (
    echo [OK] src\binance.py
) else (
    echo [MISSING] src\binance.py
)

if exist "src\strategy.py" (
    echo [OK] src\strategy.py
) else (
    echo [MISSING] src\strategy.py
)

if exist "src\indicators.py" (
    echo [OK] src\indicators.py
) else (
    echo [MISSING] src\indicators.py
)

if exist "requirements.txt" (
    echo [OK] requirements.txt
) else (
    echo [MISSING] requirements.txt
)

echo.
echo [04] Configuration files

if exist ".env" (
    echo [OK] .env exists
) else (
    echo [MISSING] .env
)

if exist ".env.example" (
    echo [OK] .env.example exists
) else (
    echo [MISSING] .env.example
)

echo.
echo [05] Virtual environment

if exist ".venv\Scripts\python.exe" (
    echo [OK] Virtual environment Python exists
    ".venv\Scripts\python.exe" --version
) else (
    echo [MISSING] .venv\Scripts\python.exe
)

if exist ".venv\Scripts\activate.bat" (
    echo [OK] activate.bat exists
) else (
    echo [MISSING] activate.bat
)

echo.
echo [06] System Python dependencies

python -c "import aiohttp; print('[OK] aiohttp', aiohttp.__version__)"
python -c "import pandas; print('[OK] pandas', pandas.__version__)"
python -c "import numpy; print('[OK] numpy', numpy.__version__)"
python -c "import dotenv; print('[OK] python-dotenv')"
python -c "import sqlite3; print('[OK] SQLite', sqlite3.sqlite_version)"

echo.
echo [07] Virtual environment dependencies

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import aiohttp; print('[OK] aiohttp', aiohttp.__version__)"
    ".venv\Scripts\python.exe" -c "import pandas; print('[OK] pandas', pandas.__version__)"
    ".venv\Scripts\python.exe" -c "import numpy; print('[OK] numpy', numpy.__version__)"
    ".venv\Scripts\python.exe" -c "import dotenv; print('[OK] python-dotenv')"
) else (
    echo [SKIP] No virtual environment detected.
)

echo.
echo [08] Source syntax check

python -c "from pathlib import Path; files=list(Path('src').glob('*.py')); assert files, 'No Python source files found'; [compile(p.read_bytes(),str(p),'exec') for p in files]; print('[OK] Syntax checked:',len(files),'files')"

if errorlevel 1 (
    echo [ERROR] Source syntax check failed.
)

echo.
echo ==================================================
echo              CHECK FINISHED
echo ==================================================
echo.
echo No project source or configuration has been changed.
echo No Telegram credentials have been displayed.
echo.

pause
endlocal
