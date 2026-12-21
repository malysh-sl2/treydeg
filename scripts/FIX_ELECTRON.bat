@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Crypto AI Scalper Pro - FIX ELECTRON
cd /d "%~dp0.."

echo ============================================================
echo   ВІДНОВЛЕННЯ ELECTRON (бінарника), версія 3
echo ============================================================
echo.
echo   Причина (з логу npm): нова політика npm 11 allowScripts
echo   БЛОКУЄ postinstall-скрипт electron, тому install.js
echo   не виконується і бінарник не завантажується.
echo   Цей скрипт схвалить скрипт у політиці та виконає
echo   install.js напряму, минаючи блокування.
echo.

echo [1/6] Діагностика...
echo   CAI_SKIP_ELECTRON_BINARY=%CAI_SKIP_ELECTRON_BINARY%
echo   ELECTRON_SKIP_BINARY_DOWNLOAD=%ELECTRON_SKIP_BINARY_DOWNLOAD%
set "CAI_SKIP_ELECTRON_BINARY="
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
set "ELECTRON_MIRROR="
if exist "desktop\node_modules\electron\path.txt" (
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
  echo   Стан напівробочий - переустановлюю.
)

echo.
echo [2/6] Схвалення postinstall у політиці npm (allowScripts)...
echo       ^(обхідне, якщо команда відсутня у старішому npm^)
pushd desktop
call npm install-scripts approve electron <nul >nul 2>&1
popd

echo.
echo [3/6] Перевстановлення пакета electron (файли install.js тощо)...
pushd desktop
call npm install electron --ignore-scripts=false --no-audit --no-fund
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo [ПОМИЛКА] npm install завершився з кодом %RC%. Надішліть текст агенту.
  pause
  exit /b %RC%
)
if not exist "desktop\node_modules\electron\install.js" (
  echo [ПОМИЛКА] install.js не знайдено після встановлення. Надішліть текст агенту.
  pause
  exit /b 1
)

echo.
echo [4/6] Завантаження бінарника напряму ^(install.js^), спроба №1:
echo       GitHub, ~100-200 МБ, потрібен інтернет...
call :fetch_binary
if "%RC%"=="0" goto :verify

echo.
echo [4b/6] Спроба №1 не вдалась (код %RC%). Спроба №2: дзеркало npmmirror...
set "ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/"
call :fetch_binary
if not "%RC%"=="0" (
  echo.
  echo [ПОМИЛКА] Обидві спроби завершились помилкою (код %RC%).
  echo Надішліть цей екран агенту. Ручний варіант у cmd:
  echo   cd desktop
  echo   set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
  echo   node node_modules\electron\install.js
  pause
  exit /b %RC%
)

:verify
echo.
echo [5/6] Перевірка path.txt ^(його пише лише вдалий install.js^)...
if not exist "desktop\node_modules\electron\path.txt" (
  echo [ПОМИЛКА] path.txt немає - бінарник не завантажився.
  echo          Надішліть текст вище агенту.
  pause
  exit /b 1
)

echo [6/6] Тест реального запуску electron...
pushd desktop
node -e "console.log('electron path:', require('electron'))"
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo [ПОМИЛКА] Пакет досі не працює. Надішліть текст вище агенту.
  pause
  exit /b %RC%
)

echo.
echo [OK] Electron відновлено. Запускайте scripts\RUN_ELECTRON.bat
pause
exit /b 0

:fetch_binary
pushd desktop
node node_modules\electron\install.js
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
