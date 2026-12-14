@echo off
setlocal
title Binance Radar Pro - Installer

cd /d "%~dp0" || goto path_error

echo ==================================================
echo          BINANCE RADAR PRO - INSTALLER
echo ==================================================
echo.

python --version
if errorlevel 1 goto python_error

python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3,12) else 1)"
if errorlevel 1 goto version_error

if not exist "requirements.txt" goto requirements_error

echo.
echo [1/4] Creating virtual environment...

python -m venv ".venv"
if errorlevel 1 goto venv_error

if not exist ".venv\Scripts\python.exe" goto venv_error

echo [OK] Virtual environment ready.

echo.
echo [2/4] Updating pip...

".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto pip_error

echo.
echo [3/4] Installing dependencies...

".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if errorlevel 1 goto install_error

echo.
echo [4/4] Verifying dependencies...

".venv\Scripts\python.exe" -c "import aiohttp,pandas,numpy,dotenv,sqlite3; print('[OK] All required modules imported successfully.')"
if errorlevel 1 goto verify_error

".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto verify_error

echo.
if exist ".env" (
    echo [OK] Existing .env preserved.
) else (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        if errorlevel 1 goto config_error
        echo [OK] Configuration template created.
        echo Please edit .env before starting.
    ) else (
        echo [WARNING] No configuration template found.
        echo A valid .env file is required before starting.
    )
)

echo.
echo ==================================================
echo        DEPENDENCY INSTALLATION COMPLETED
echo ==================================================
echo.

pause
exit /b 0

:path_error
echo [ERROR] Cannot enter project directory.
goto failed

:python_error
echo [ERROR] Python is not available.
goto failed

:version_error
echo [ERROR] This project requires Python 3.12.
goto failed

:requirements_error
echo [ERROR] requirements.txt not found.
goto failed

:venv_error
echo [ERROR] Cannot create virtual environment.
goto failed

:pip_error
echo [ERROR] Cannot update pip.
goto failed

:install_error
echo [ERROR] Dependency installation failed.
goto failed

:verify_error
echo [ERROR] Dependency verification failed.
goto failed

:config_error
echo [ERROR] Cannot create configuration file.
goto failed

:failed
echo.
echo Installation failed. Review the error above.
pause
exit /b 1
