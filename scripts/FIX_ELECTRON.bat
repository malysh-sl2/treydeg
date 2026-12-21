@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Crypto AI Scalper Pro - FIX ELECTRON
cd /d "%~dp0.."

echo ============================================================
echo   ВІДНОВЛЕННЯ ELECTRON (бінарника), версія 2
echo ============================================================
echo.
echo   Причина помилки "Electron failed to install correctly":
echo   пакет npm встановився, але бінарник не завантажився
echo   (ELECTRON_SKIP_BINARY_DOWNLOAD або збій мережі до GitHub).
echo.

echo [1/5] Перевірка поточного стану...
echo   CAI_SKIP_ELECTRON_BINARY=%CAI_SKIP_ELECTRON_BINARY%
echo   ELECTRON_SKIP_BINARY_DOWNLOAD=%ELECTRON_SKIP_BINARY_DOWNLOAD%
set "CAI_SKIP_ELECTRON_BINARY="
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
set "ELECTRON_MIRROR="
if exist "desktop\node_modules\electron\dist" (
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
  echo   Стан напівробочий ^(папка є, але пакет кидає помилку^) -
  echo   переустановлюю.
)
echo   (skip-флаги знімаються на цю сесію)

echo.
echo [2/5] Видалення пакета desktop\node_modules\electron ...
call :remove_electron
if exist "desktop\node_modules\electron" (
  echo [ПОМИЛКА] Не вдалося видалити папку - закрийте всі вікна node/electron
  echo          і запустіть цей скрипт ще раз.
  pause
  exit /b 1
)

echo.
echo [3/5] Спроба №1: бінарник напряму з GitHub (~100-200 МБ, інтернет)...
pushd desktop
call npm install electron --ignore-scripts=false --no-audit --no-fund
set "RC=%ERRORLEVEL%"
popd
if "%RC%"=="0" goto :verify

echo.
echo [3b/5] Спроба №1 не вдалась (код %RC%)...
echo        Спроба №2: дзеркало npmmirror.com.
call :remove_electron
set "ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/"
pushd desktop
call npm install electron --ignore-scripts=false --no-audit --no-fund
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo.
  echo [ПОМИЛКА] Обидві спроби завершились помилкою (код %RC%).
  echo Надішліть цей екран агенту. Ручний варіант у cmd:
  echo   cd desktop
  echo   set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
  echo   npm install electron --ignore-scripts=false
  pause
  exit /b %RC%
)

:verify
echo.
echo [4/5] Перевірка наявності бінарника...
if not exist "desktop\node_modules\electron\dist" (
  echo [ПОМИЛКА] Папки electron\dist немає. Надішліть текст вище агенту.
  pause
  exit /b 1
)

echo [5/5] Перевірка, що electron реально запускається...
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

:remove_electron
if exist "desktop\node_modules\electron" rd /s /q "desktop\node_modules\electron"
exit /b 0
