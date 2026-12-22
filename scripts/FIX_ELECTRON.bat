@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Crypto AI Scalper Pro - FIX ELECTRON
cd /d "%~dp0.."

echo ============================================================
echo   ВІДНОВЛЕННЯ ELECTRON (бінарника), версія 4
echo ============================================================
echo.
echo   v4: діагностика кожної спроби; успіх вважається лише за
echo   НАЯВНОСТІ path.txt (код 0 сам по собі - не доказ); запасний
echo   шлях curl+tar завантажує zip напряму, без install.js.
echo.

echo [1/6] Діагностика...
echo   CAI_SKIP_ELECTRON_BINARY=%CAI_SKIP_ELECTRON_BINARY%
echo   ELECTRON_SKIP_BINARY_DOWNLOAD=%ELECTRON_SKIP_BINARY_DOWNLOAD%
node --version
set "CAI_SKIP_ELECTRON_BINARY="
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
set "ELECTRON_MIRROR="
if exist "desktop\node_modules\electron\path.txt" if exist "desktop\node_modules\electron\dist\electron.exe" (
  pushd desktop
  node -e "require('electron')" >nul 2>&1
  set "CHK=!ERRORLEVEL!"
  popd
  if "!CHK!"=="0" (
    echo [OK] Electron вже встановлено і працює.
    echo      Запускайте scripts\RUN_ELECTRON.bat
    pause
    exit /b 0
  )
)

echo.
echo [2/6] Схвалення postinstall у політиці npm + пакет electron...
pushd desktop
call npm install-scripts approve electron <nul >nul 2>&1
call npm install electron --ignore-scripts=false --no-audit --no-fund
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo [ПОМИЛКА] npm install завершився з кодом %RC%. Надішліть текст агенту.
  pause
  exit /b %RC%
)
if not exist "desktop\node_modules\electron\install.js" (
  echo [ПОМИЛКА] install.js не знайдено. Надішліть текст агенту.
  pause
  exit /b 1
)

echo.
echo [3/6] Стан бінарника...
if exist "desktop\node_modules\electron\dist\electron.exe" if exist "desktop\node_modules\electron\dist\version" (
  echo   dist\electron.exe вже є - вистачить відновити path.txt.
  powershell -NoProfile -ExecutionPolicy Bypass -Command "[IO.File]::WriteAllText('desktop\node_modules\electron\path.txt','electron.exe')"
  goto :verify
)
echo   Повного бінарника немає - очищаю залишки і завантажую повністю.
if exist "desktop\node_modules\electron\path.txt" del /q "desktop\node_modules\electron\path.txt"
if exist "desktop\node_modules\electron\dist" rd /s /q "desktop\node_modules\electron\dist"

echo.
echo [4/6] install.js, спроба A (GitHub)...
echo       Може тривати 30-120 с - зачекайте, не закривайте вікно.
call :fetch_binary
echo   install.js код: %RC%
if exist "desktop\node_modules\electron\path.txt" goto :verify

echo.
echo [4/6] install.js, спроба B (дзеркало npmmirror)...
set "ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/"
call :fetch_binary
echo   install.js код: %RC%
set "ELECTRON_MIRROR="
if exist "desktop\node_modules\electron\path.txt" goto :verify

echo.
echo [5/6] Прямий шлях: curl + tar, спроба C (GitHub zip)...
for /f "delims=" %%v in ('node -p "require('./desktop/node_modules/electron/package.json').version"') do set "EVERSION=%%v"
if not defined EVERSION (
  echo [ПОМИЛКА] Не вдалося визначити версію electron. Надішліть текст агенту.
  pause
  exit /b 1
)
set "EARCH=win32-x64"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "EARCH=win32-arm64"
echo   Версія: !EVERSION!, архітектура: !EARCH!
call :fetch_zip "https://github.com/electron/electron/releases/download/v!EVERSION!/electron-v!EVERSION!-!EARCH!.zip"
if exist "desktop\node_modules\electron\dist\electron.exe" goto :write_pathtxt

echo.
echo [5/6] Прямий шлях, спроба D (дзеркало npmmirror zip)...
call :fetch_zip "https://npmmirror.com/mirrors/electron/!EVERSION!/electron-v!EVERSION!-!EARCH!.zip"
if exist "desktop\node_modules\electron\dist\electron.exe" goto :write_pathtxt

echo.
echo ============================================================
echo   УСІ СПРОБИ ВИЧЕРПАНО. Діагностика:
echo ============================================================
node -p "JSON.stringify({skip: process.env.ELECTRON_SKIP_BINARY_DOWNLOAD || null, mirror: process.env.ELECTRON_MIRROR || null})"
echo   Пакет electron:
dir /b "desktop\node_modules\electron" 2>nul
echo   dist:
dir /b "desktop\node_modules\electron\dist" 2>nul
echo.
echo   Надішліть цей екран агенту. Ручний варіант у cmd:
echo     cd /d "%CD%"
echo     curl -L -o "%TEMP%\el.zip" https://github.com/electron/electron/releases/download/v!EVERSION!/electron-v!EVERSION!-!EARCH!.zip
echo     mkdir "desktop\node_modules\electron\dist" 2^>nul
echo     tar -xf "%TEMP%\el.zip" -C "desktop\node_modules\electron\dist"
echo     powershell -NoProfile -Command "[IO.File]::WriteAllText('desktop\node_modules\electron\path.txt','electron.exe')"
pause
exit /b 1

:write_pathtxt
echo   Бінарник розпаковано. Записую path.txt...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[IO.File]::WriteAllText('desktop\node_modules\electron\path.txt','electron.exe')"

:verify
echo.
echo [6/6] Верифікація...
if not exist "desktop\node_modules\electron\path.txt" (
  echo [ПОМИЛКА] path.txt немає. Надішліть текст вище агенту.
  pause
  exit /b 1
)
if not exist "desktop\node_modules\electron\dist\electron.exe" (
  echo [ПОМИЛКА] dist\electron.exe відсутній. Надішліть текст вище агенту.
  pause
  exit /b 1
)
pushd desktop
node -e "console.log('electron path:', require('electron'))"
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo [ПОМИЛКА] require^('electron'^) кидає помилку. Надішліть текст вище агенту.
  pause
  exit /b %RC%
)

echo.
echo [OK] Electron відновлено. Запускайте scripts\RUN_ELECTRON.bat
pause
exit /b 0

:fetch_binary
pushd desktop
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
node node_modules\electron\install.js
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%

:fetch_zip
echo   Завантаження: %~1
curl -L --fail --retry 2 --connect-timeout 20 -o "%TEMP%\cai-electron.zip" "%~1"
set "RC=%ERRORLEVEL%"
if not "!RC!"=="0" (
  echo   curl помилка: код !RC!
  exit /b !RC!
)
if not exist "desktop\node_modules\electron\dist" mkdir "desktop\node_modules\electron\dist"
tar -xf "%TEMP%\cai-electron.zip" -C "desktop\node_modules\electron\dist"
set "RC=%ERRORLEVEL%"
if not "!RC!"=="0" echo   tar помилка: код !RC!
exit /b %RC%
