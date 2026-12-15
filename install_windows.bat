@echo off
REM ===========================================================================
REM  Novecento+ acquisition GUI - one-time installation on Windows
REM
REM  Creates a private Python environment (.venv) in this folder and installs
REM  the required packages (numpy, scipy, PyQt5, pyqtgraph) from PyPI.
REM  Needs Python 3.9 - 3.12 from https://www.python.org (tick "Add python.exe
REM  to PATH" during its installation) and an internet connection.
REM
REM  Usage: double-click this file, or run   install_windows.bat
REM  Afterwards start the program with run_novecento.bat
REM ===========================================================================
setlocal
cd /d "%~dp0"

REM Prefer the Python launcher (py) installed by python.org, else python on PATH
set "PYTHON=py -3"
%PYTHON% --version >nul 2>&1 || set "PYTHON=python"
%PYTHON% --version >nul 2>&1 || (
    echo.
    echo [ERROR] Python was not found. Install Python 3.12 from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" in the installer, then run this file again.
    pause
    exit /b 1
)

echo Using:
%PYTHON% --version

if not exist ".venv\Scripts\python.exe" (
    echo Creating the virtual environment in .venv ...
    %PYTHON% -m venv .venv || goto :error
)

echo Installing / updating the required packages ...
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :error
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error

echo.
echo ===========================================================================
echo  Installation finished. Start the program with run_novecento.bat
echo  (or try it without hardware:  run_novecento.bat --simulate)
echo ===========================================================================
pause
exit /b 0

:error
echo.
echo [ERROR] The installation failed. Read the messages above.
pause
exit /b 1
