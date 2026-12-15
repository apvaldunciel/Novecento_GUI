@echo off
REM ===========================================================================
REM  Build the standalone Windows version (dist\NovecentoGUI\NovecentoGUI.exe)
REM
REM  Run install_windows.bat first (it creates .venv). This script installs
REM  PyInstaller in that environment and builds a one-folder application.
REM  Zip dist\NovecentoGUI and attach it to a GitHub Release.
REM ===========================================================================
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Run install_windows.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade "pyinstaller>=6" || goto :error
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean ^
    --distpath dist --workpath build packaging\novecento_gui.spec || goto :error

echo.
echo Done: dist\NovecentoGUI\NovecentoGUI.exe
echo To publish: zip the folder dist\NovecentoGUI and attach the zip to a GitHub Release.
pause
exit /b 0

:error
echo [ERROR] Build failed.
pause
exit /b 1
