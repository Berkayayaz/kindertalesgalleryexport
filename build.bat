@echo off
REM One-click build of KindertalesDownloader.exe.
REM Run this on the dev machine; hand the friend dist\KindertalesDownloader.exe
REM (plus an empty Photos folder, though the app creates one if missing).

echo Cleaning previous build...
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul

echo Building KindertalesDownloader.exe (this can take a minute)...
pyinstaller --noconfirm --onefile --windowed ^
  --name KindertalesDownloader ^
  --add-data "fetch_gallery.js;." ^
  --collect-all playwright ^
  app.py

if errorlevel 1 (
  echo.
  echo BUILD FAILED. See messages above.
  pause
  exit /b 1
)

echo.
echo BUILD OK. Output: dist\KindertalesDownloader.exe
pause
