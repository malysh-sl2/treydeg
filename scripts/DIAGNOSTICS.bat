@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - DIAGNOSTICS
cd /d "%~dp0.."

call :main

echo.
echo ============================================================
echo   ДІАГНОСТИКУ ЗАВЕРШЕНО. Збережіть цей вивід для звіту.
echo ============================================================
pause
exit /b 0

:main
echo ============================================================
echo   CRYPTO AI SCALPER PRO - ДІАГНОСТИКА СЕРЕДОВИЩА
echo   Результати нижче - фактичні. Не редагуйте їх вручну.
echo ============================================================
echo.

echo [OS]
ver
echo.

echo [Python]
where python >nul 2>nul
if errorlevel 1 (
  echo НЕ ЗНАЙДЕНО
) else (
  python --version
)
echo.

echo [Node.js / npm]
where node >nul 2>nul
if errorlevel 1 (
  echo node НЕ ЗНАЙДЕНО
) else (
  node --version
)
where npm >nul 2>nul
if errorlevel 1 (
  echo npm НЕ ЗНАЙДЕНО
) else (
  npm --version
)
echo.

echo [GPU / NVIDIA]
where nvidia-smi >nul 2>nul
if errorlevel 1 (
  echo nvidia-smi НЕ ЗНАЙДЕНО - GPU недоступний або драйвер не встановлено
) else (
  nvidia-smi
)
echo.

echo [Network: Binance API]
curl -s -o nul --max-time 8 https://api.binance.com/api/v3/ping
if errorlevel 1 (
  echo [НЕДОСТУПНО] api.binance.com - блокування або timeout
) else (
  echo [ДОСТУПНО] api.binance.com
)
curl -s -o nul --max-time 8 https://data.binance.vision/
if errorlevel 1 (
  echo [НЕДОСТУПНО] data.binance.vision - блокування або timeout
) else (
  echo [ДОСТУПНО] data.binance.vision
)
echo   Примітка: якщо недоступно - не обходьте регіональні обмеження (спец. розділ 11).
echo.

echo [Диск (системний)]
powershell -NoProfile -Command "Get-PSDrive -Name C | Select-Object -Property Free,Used | Format-List" 2>nul
if errorlevel 1 echo Запит диска через PowerShell недоступний
echo.

echo [Каталог даних]
if defined APPDATA (
  echo APPDATA=%APPDATA%
  if exist "%APPDATA%\CryptoAIScalperPro" (
    echo Каталог даних: існує
  ) else (
    echo Каталог даних: буде створено при першому запуску
  )
) else (
  echo APPDATA не задано
)
echo.

echo [Файли проєкту]
if exist "PROJECT_SPEC.md" (
  echo [OK] PROJECT_SPEC.md
) else (
  echo [ВІДСУТНІЙ] PROJECT_SPEC.md
)
if exist "backend\.venv\Scripts\python.exe" (
  echo [OK] backend venv
) else (
  echo [ВІДСУТНІЙ] backend venv - запустіть SETUP.bat
)
if exist "frontend\node_modules" (
  echo [OK] frontend node_modules
) else (
  echo [ВІДСУТНІЙ] frontend node_modules - запустіть SETUP.bat
)
if exist "desktop\node_modules" (
  echo [OK] desktop node_modules
) else (
  echo [ВІДСУТНІЙ] desktop node_modules - запустіть SETUP.bat
)
echo.
exit /b 0
