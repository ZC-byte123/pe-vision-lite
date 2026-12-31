@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto check
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if errorlevel 1 goto fail
:check
"%PY%" -c "import cv2, numpy, PyQt5.QtWidgets; assert cv2.aruco.ArucoDetector" >nul 2>&1
if not errorlevel 1 goto launch
"%PY%" -m pip install --only-binary=:all: -r requirements.txt
if errorlevel 1 goto fail
:launch
"%PY%" desktop.py %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Please install Python 3.12 x64 and check your network on first setup.
pause
exit /b 1
