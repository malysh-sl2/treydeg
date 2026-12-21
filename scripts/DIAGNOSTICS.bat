@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro — DIAGNOSTICS
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO — ДІАГНОСТИКА СЕРЕДОВИЩА
echo   Результати нижче — фактичні. Не редагуйте їх вручну.
echo ============================================================
echo.

echo [ОС]
ver
echo.

echo [Python]
where python >nul 2>nul && python --version || echo НЕ ЗНАЙДЕНО
echo.

echo [Node.js / npm]
where node >nul 2>nul && node --version || echo НЕ ЗНАЙДЕНО
where npm >nul 2>nul && npm --version || echo npm НЕ ЗНАЙДЕНО
echo.

echo [GPU / NVIDIA]
where nvidia-smi >nul 2>nul && nvidia-smi || echo nvidia-smi НЕ ЗНАЙДЕНО (GPU недоступний або драйвер не встановлено)
echo.

echo [Мережа: Binance API]
curl -s -o nul -w "api.binance.com ping: HTTP %{http_code} (за 8 с)%n" --max-time 8 https://api.binance.com/api/v3/ping
if errorlevel 1 echo api.binance.com: НЕДОСТУПНИЙ або timeout
curl -s -o nul -w "data.binance.vision: HTTP %{http_code}%n" --max-time 8 https://data.binance.vision/
if errorlevel 1 echo data.binance.vision: НЕДОСТУПНИЙ або timeout
echo   Примітка: якщо недоступно — не обходьте регіональні обмеження (спец. розділ 11).
echo.

echo [Диск (системний)]
wmic logicaldisk where "DeviceID='C:'" get FreeSpace,Size /format:list 2>nul | findstr /r "FreeSpace Size"
echo.

echo [Каталог даних]
if defined APPDATA (
  echo APPDATA=%APPDATA%
  if exist "%APPDATA%\CryptoAIScalperPro" ( echo Каталог даних: існує ) else ( echo Каталог даних: буде створено при першому запуску )
) else (
  echo APPDATA не задано
)
echo.

echo [Файли проєкту]
if exist "PROJECT_SPEC.md" ( echo [OK] PROJECT_SPEC.md ) else ( echo [ВІДСУТНІЙ] PROJECT_SPEC.md )
if exist "backend\.venv\Scripts\python.exe" ( echo [OK] backend venv ) else ( echo [ВІДСУТНІЙ] backend venv — запустіть SETUP.bat )
if exist "frontend\node_modules" ( echo [OK] frontend node_modules ) else ( echo [ВІДСУТНІЙ] frontend node_modules — запустіть SETUP.bat )
if exist "desktop\node_modules" ( echo [ВІДСУТНІЙ] desktop node_modules — запустіть SETUP.bat ) else ( echo [OK] desktop node_modules )
echo.

echo ============================================================
echo   ДІАГНОСТИКУ ЗАВЕРШЕНО. Збережіть цей вивід для звіту.
echo ============================================================
pause
endlocal
