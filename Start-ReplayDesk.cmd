@echo off
setlocal
cd /d "%~dp0"
if not exist "launch.py" goto extract
py -3 -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>nul
if not errorlevel 1 (
  py -3 launch.py
  if errorlevel 1 goto offline
  exit /b 0
)
python -c "import sys;sys.exit(sys.version_info[:2] < (3,10))" >nul 2>nul
if errorlevel 1 goto offline
python launch.py
if not errorlevel 1 exit /b 0
:offline
echo Opening the browser-only demo. The server needs Python 3.10+ and an available local port.
start "" "%~dp0START-HERE.html"
pause
exit /b 0
:extract
echo Extract the whole ZIP, then open START-HERE.html from the ReplayDesk folder.
pause
exit /b 1
