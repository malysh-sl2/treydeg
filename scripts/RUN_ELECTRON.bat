@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - ELECTRON
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO - ЗАПУСК ELECTRON
echo ============================================================

if not exist "frontend\dist\index.html" (
  echo [ПОМИЛКА] frontend\dist\index.html не знайдено.
  echo          Спочатку запустіть scripts\BUILD.bat
  pause
  exit /b 1
)
if not exist "desktop\dist\main.js" (
  echo [ПОМИЛКА] desktop\dist\main.js не знайдено.
  echo          Спочатку запустіть scripts\BUILD.bat
  pause
  exit /b 1
)
if not exist "desktop\node_modules\electron\dist\electron.exe" (
  echo [ПОМИЛКА] Файл dist\electron.exe відсутній - бінарник не завантажено.
  echo          Запустіть scripts\FIX_ELECTRON.bat, а потім повторіть цей скрипт.
  pause
  exit /b 1
)
pushd desktop
node -e "require('electron')" >nul 2>&1
set "CHK=%ERRORLEVEL%"
popd
if not "%CHK%"=="0" (
  echo [ПОМИЛКА] Electron встановлено не повністю ^(помилка при запуску^).
  echo          Запустіть scripts\FIX_ELECTRON.bat, а потім повторіть цей скрипт.
  pause
  exit /b 1
)

echo [OK] Збірки знайдено. Запуск вікна Electron...
echo      Вікно працюватиме, поки ви його не закриєте.
pushd desktop
call npm start
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo.
  echo [ПОМИЛКА] npm start завершився з кодом %RC%. Текст помилки вище.
  pause
  exit /b %RC%
)
exit /b 0
