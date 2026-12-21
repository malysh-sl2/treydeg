@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - SETUP
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO - ВСТАНОВЛЕННЯ ЗАЛЕЖНОСТЕЙ
echo   Локально, без змін глобальних налаштувань.
echo ============================================================
echo.

set "FAILED=0"

where python >nul 2>nul
if errorlevel 1 (
  echo [ПОМИЛКА] Python не знайдено. Встановіть Python 3.11+ з python.org.
  set "FAILED=1"
) else (
  echo [OK] Python знайдено:
  python --version
)

where node >nul 2>nul
if errorlevel 1 (
  echo [ПОМИЛКА] Node.js не знайдено. Встановіть Node.js 22.x.
  set "FAILED=1"
) else (
  echo [OK] Node.js знайдено:
  node --version
)

if "%FAILED%"=="1" goto :failed

echo.
echo [1/3] Python virtual environment + backend залежності...
if not exist "backend\.venv" (
  python -m venv backend\.venv
  if errorlevel 1 (
    echo [ПОМИЛКА] Не вдалося створити venv
    goto :failed
  )
)
call backend\.venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r backend\requirements.txt
if errorlevel 1 (
  echo [ПОМИЛКА] Не вдалося встановити backend-залежності
  goto :failed
)
echo [OK] Backend залежності встановлено.

echo.
echo [2/3] Frontend залежності...
pushd frontend
call npm install --no-audit --no-fund
if errorlevel 1 (
  popd
  echo [ПОМИЛКА] npm install frontend failed
  goto :failed
)
popd
echo [OK] Frontend залежності встановлено.

echo.
echo [3/3] Desktop (Electron) залежності...
pushd desktop
if "%CAI_SKIP_ELECTRON_BINARY%"=="1" (
  set "ELECTRON_SKIP_BINARY_DOWNLOAD=1"
)
call npm install --no-audit --no-fund
if errorlevel 1 (
  popd
  echo [ПОМИЛКА] npm install desktop failed
  goto :failed
)
popd
echo [OK] Desktop залежності встановлено.
if not exist "desktop\node_modules\electron\dist" (
  echo [УВАГА] Бінарник Electron не завантажився ^(можливо, спрацював
  echo        ELECTRON_SKIP_BINARY_DOWNLOAD або збій мережі^).
  echo        Для вікна Electron пізніше запустіть: scripts\FIX_ELECTRON.bat
  echo        ^(браузерний режим працює без цього - це не помилка^).
)

echo.
echo ============================================================
echo   ВСТАНОВЛЕННЯ ЗАВЕРШЕНО. Наступний крок: scripts\START.bat
echo ============================================================
pause
exit /b 0

:failed
echo.
echo ВСТАНОВЛЕННЯ НЕ ВДАЛОСЯ - див. повідомлення вище.
pause
exit /b 1
