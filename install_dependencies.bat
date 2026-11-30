@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "FIAI_CHECK_PYTHON=import sys, sysconfig; sys.exit(not (sys.version_info[:2] == (3, 12) and sysconfig.get_platform() == 'win-amd64'))"
if exist ".venv\Scripts\python.exe" goto :check_environment

py -3.12 -c "%FIAI_CHECK_PYTHON%" >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv || exit /b 1
) else (
    python -c "%FIAI_CHECK_PYTHON%" >nul 2>&1
    if errorlevel 1 (
        echo [FIAI] Python 3.12 x64 is required. Install it with the Python Launcher or add it to PATH.
        exit /b 1
    )
    python -m venv .venv || exit /b 1
)

:check_environment
".venv\Scripts\python.exe" -c "%FIAI_CHECK_PYTHON%"
if errorlevel 1 (
    echo [FIAI] The existing .venv does not use a working Python 3.12 x64.
    echo [FIAI] Rename .venv and run the build again.
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || exit /b 1
".venv\Scripts\python.exe" -m pip check
exit /b %ERRORLEVEL%
