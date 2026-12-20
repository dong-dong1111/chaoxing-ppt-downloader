@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
rem Find pythonw.exe: Anaconda / Miniconda common paths first, then PATH
set "PYW="
for %%P in (
    "%USERPROFILE%\anaconda3\pythonw.exe"
    "%USERPROFILE%\miniconda3\pythonw.exe"
    "%LOCALAPPDATA%\anaconda3\pythonw.exe"
    "%LOCALAPPDATA%\miniconda3\pythonw.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
    "C:/ProgramData/anaconda3/pythonw.exe"
    "C:/ProgramData/miniconda3/pythonw.exe"
) do (
    if not defined PYW if exist "%%~P" set "PYW=%%~P"
)
if not defined PYW (
    for /f "delims=" %%P in ('where pythonw 2^>nul') do (
        if not defined PYW set "PYW=%%P"
    )
)
if not defined PYW (
    echo [ERROR] Python not found. Please install Python 3 or Anaconda first.
    pause
    exit /b 1
)
start "" "%PYW%" "%~dp0cx_downloader.pyw"
