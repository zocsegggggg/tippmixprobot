@echo off
setlocal
cd /d "%~dp0"
call install_dependencies.bat || exit /b 1
".venv\Scripts\python.exe" -m pytest -q || exit /b 1
".venv\Scripts\python.exe" main.py --smoke-test || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean FootballIntelligence.spec || exit /b 1
if not exist "dist\FootballIntelligence\FootballIntelligence.exe" exit /b 1
start "" /wait "dist\FootballIntelligence\FootballIntelligence.exe" --smoke-test
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\portable.py
exit /b %errorlevel%
