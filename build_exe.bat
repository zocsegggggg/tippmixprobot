@echo off
setlocal
cd /d "%~dp0" || goto :missing_source
if not exist "FootballIntelligence.spec" goto :missing_source
if not exist "requirements-dev.txt" goto :missing_source

set "FIAI_BUILD_LOG=%CD%\build_exe.log"
> "%FIAI_BUILD_LOG%" echo [FIAI] Windows build %DATE% %TIME% || goto :log_error
echo [FIAI] Building... The first run may take several minutes.
echo [FIAI] Log: "%FIAI_BUILD_LOG%"
call :build >> "%FIAI_BUILD_LOG%" 2>&1
set "FIAI_BUILD_STATUS=%ERRORLEVEL%"
type "%FIAI_BUILD_LOG%"
if not "%FIAI_BUILD_STATUS%"=="0" goto :failed
echo [FIAI] EXE: "%CD%\dist\FootballIntelligence\FootballIntelligence.exe"
echo [FIAI] Portable ZIP: "%CD%\release\FootballIntelligencePortable.zip"
exit /b 0

:build
echo [1/6] Installing dependencies
call install_dependencies.bat || exit /b 1
echo [2/6] Running tests
".venv\Scripts\python.exe" -m pytest -q || exit /b 1
echo [3/6] Testing application startup
".venv\Scripts\python.exe" main.py --smoke-test || exit /b 1
echo [4/6] Building the EXE
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean FootballIntelligence.spec || exit /b 1
if not exist "dist\FootballIntelligence\FootballIntelligence.exe" (
    echo [FIAI] PyInstaller did not produce the expected EXE.
    exit /b 1
)
echo [5/6] Testing the packaged EXE
start "" /wait "dist\FootballIntelligence\FootballIntelligence.exe" --smoke-test
if errorlevel 1 (
    echo [FIAI] The packaged EXE failed its startup test.
    exit /b 1
)
echo [6/6] Creating the portable ZIP
".venv\Scripts\python.exe" scripts\portable.py
exit /b %ERRORLEVEL%

:missing_source
echo [FIAI] Extract the entire source ZIP to a writable folder and run build_exe.bat there.
goto :pause_and_exit

:log_error
echo [FIAI] Cannot write build_exe.log. Extract the project to a writable folder.
goto :pause_and_exit

:failed
echo [FIAI] Build failed. See the last step and error in "%FIAI_BUILD_LOG%".

:pause_and_exit
if not defined CI if /i not "%~1"=="--no-pause" pause
exit /b 1
