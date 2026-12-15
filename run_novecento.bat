@echo off
REM ===========================================================================
REM  Start the Novecento+ acquisition GUI using the environment created by
REM  install_windows.bat. Extra arguments are passed on, e.g.:
REM      run_novecento.bat --simulate
REM ===========================================================================
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The environment is not installed yet. Run install_windows.bat first.
    pause
    exit /b 1
)
REM pythonw = no console window; errors are still shown in dialog boxes
start "" ".venv\Scripts\pythonw.exe" main.py %*
