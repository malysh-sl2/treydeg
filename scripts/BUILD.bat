@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro — BUILD
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO — ЗБІРКА
echo ============================================================
set "FAILED=0"

echo [1/3] Frontend production build...
pushd frontend
call npm run build
if errorlevel 1 ( set "FAILED=1" ) else echo [OK] frontend\dist створено.
popd

echo.
echo [2/3] Desktop TypeScript build...
pushd desktop
if exist "node_modules\.bin\tsc.cmd" (
  call npm run build
  if errorlevel 1 ( set "FAILED=1" ) else echo [OK] desktop\dist створено.
) else (
  echo [ПОМИЛКА] desktop\node_modules відсутні — запустіть SETUP.bat
  set "FAILED=1"
)
popd

echo.
echo [3/3] Packaging (NSIS/EXE)...
echo   [У РОЗРОБЦІ] Electron Builder + NSIS налаштування будуть додані
echo   на етапі 02/03 після підтвердження збірки на Windows.
echo   Цей крок не є помилкою для поточної версії.

echo.
if "%FAILED%"=="1" (
  echo ЗБІРКУ НЕ ЗАВЕРШЕНО (див. помилки вище).
  pause
  exit /b 1
)
echo ЗБІРКУ ЗАВЕРШЕНО: frontend\dist + desktop\dist
pause
endlocal
