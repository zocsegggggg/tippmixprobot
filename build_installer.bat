@echo off
setlocal
cd /d "%~dp0"
if not exist "dist\FootballIntelligence\README.md" (
    call build_exe.bat || exit /b 1
)
if not exist "dist\FootballIntelligence\FootballIntelligence.exe" exit /b 1
if not defined FIAI_ISCC set "FIAI_ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%FIAI_ISCC%" (
    "%FIAI_ISCC%" installer.iss
) else (
    ISCC.exe installer.iss
)
exit /b %errorlevel%
