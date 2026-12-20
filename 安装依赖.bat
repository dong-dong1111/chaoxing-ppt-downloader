@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
set "PY="
for %%P in (
    "%USERPROFILE%\anaconda3\python.exe"
    "%USERPROFILE%\miniconda3\python.exe"
    "%LOCALAPPDATA%\anaconda3\python.exe"
    "%LOCALAPPDATA%\miniconda3\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "C:/ProgramData/anaconda3/python.exe"
    "C:/ProgramData/miniconda3/python.exe"
) do (
    if not defined PY if exist "%%~P" set "PY=%%~P"
)
if not defined PY (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        if not defined PY set "PY=%%P"
    )
)
if not defined PY (
    echo [ERROR] Python not found. Please install Python 3 or Anaconda first.
    pause
    exit /b 1
)
echo Using: "%PY%"
"%PY%" -m pip install -r "%~dp0requirements.txt"
echo.
echo Done. You can now double-click the downloader bat file.
pause
