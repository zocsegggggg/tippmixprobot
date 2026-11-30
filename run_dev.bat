@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    call install_dependencies.bat || exit /b 1
)
".venv\Scripts\python.exe" main.py %*
exit /b %errorlevel%
