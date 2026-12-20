@echo off
chcp 65001 >nul
rem 重新打包 exe（需要：pip install pyinstaller pillow）
rem 产物：dist\ChaoxingPPTDownloader.exe
cd /d "%~dp0"

python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "ChaoxingPPTDownloader" ^
  --icon "%~dp0app.ico" ^
  --collect-all browser_cookie3 ^
  --hidden-import lz4.block ^
  --hidden-import Crypto.Cipher.AES ^
  --distpath "%~dp0dist" ^
  --workpath "%~dp0build" ^
  --specpath "%~dp0" ^
  "%~dp0cx_downloader.pyw"

if errorlevel 1 (
  echo.
  echo [失败] 打包出错，请看上面的提示
) else (
  echo.
  echo [完成] 已生成 dist\ChaoxingPPTDownloader.exe
)
pause
