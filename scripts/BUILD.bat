@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - BUILD
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO - ЗБІРКА
echo ============================================================
set "FAILED=0"

echo [1/3] Frontend production build...
if not exist "frontend\node_modules" (
  echo [ПОМИЛКА] frontend\node_modules не знайдено. Запустіть SETUP.bat
  set "FAILED=1"
) else (
  pushd frontend
  call npm run build
  if errorlevel 1 (
    set "FAILED=1"
  ) else (
    echo [OK] frontend\dist створено.
  )
  popd
)

echo.
echo [2/3] Desktop TypeScript build...
if not exist "desktop\node_modules\typescript" (
  echo [ПОМИЛКА] desktop\node_modules не знайдено. Запустіть SETUP.bat
  set "FAILED=1"
) else (
  pushd desktop
  call npm run build
  if errorlevel 1 (
    set "FAILED=1"
  ) else (
    echo [OK] desktop\dist створено.
  )
  popd
)

echo.
echo [3/3] Пакування NSIS/EXE - electron-builder...
if not "%FAILED%"=="0" goto :skip_pack
if exist "desktop\node_modules\electron-builder" goto :pack_now
echo   Встановлюю electron-builder - перший запуск може тривати кілька хвилин...
pushd desktop
call npm install --no-audit --no-fund
if errorlevel 1 set "FAILED=1"
popd
if not "%FAILED%"=="0" goto :skip_pack
:pack_now
pushd desktop
call npx electron-builder --win nsis
if errorlevel 1 (
  set "FAILED=1"
) else (
  echo [OK] Інсталятор: dist-electron\CryptoAIScalperPro-Setup-*.exe
)
popd
:skip_pack

echo.
if "%FAILED%"=="1" (
  echo ЗБІРКУ НЕ ЗАВЕРШЕНО - див. помилки вище.
  pause
  exit /b 1
)
echo ЗБІРКУ ЗАВЕРШЕНО: frontend\dist + desktop\dist
pause
exit /b 0
