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

:: Свіжість збірки: попереджаємо, якщо джерело новіше за зібрані файли.
:: Ознака застарілої збірки (лог 22.12.2026 20:02 - запуск без pull/BUILD):
:: ERR_CONNECTION_REFUSED замість fallback-рядка і data_dir=Roaming\Electron.
node -e "const fs=require('fs'),p=require('path');function nw(d){let t=0;for(const f of fs.readdirSync(d,{withFileTypes:true})){const q=p.join(d,f.name);t=Math.max(t,f.isDirectory()?nw(q):fs.statSync(q).mtimeMs)}return t}const s=Math.max(nw('desktop/src'),nw('frontend/src'));if(s>fs.statSync('desktop/dist/main.js').mtimeMs||s>fs.statSync('frontend/dist/index.html').mtimeMs){console.log('[!] УВАГА: джерело новіше за зібрані файли - запустіть scripts\\BUILD.bat,');console.log('    інакше вікно Electron працюватиме зі старим кодом.');console.log('')}"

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
