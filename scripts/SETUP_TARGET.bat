@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - SETUP (цільовий ПК)
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO - ПІДГОТОВКА BACKEND (цільовий ПК)
echo   Створює backend\.venv і ставить залежності. Node.js НЕ потрібен.
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
  echo [ПОМИЛКА] Python не знайдено. Встановіть Python 3.11+ з python.org.
  pause
  exit /b 1
)
echo [OK] Python:
python --version

if not exist "backend\requirements.txt" (
  echo [ПОМИЛКА] backend\requirements.txt не знайдено поруч зі scripts.
  echo          Цей скрипт має бути в папці scripts встановленого застосунку.
  pause
  exit /b 1
)

if not exist "backend\.venv" (
  echo [1/2] Створення backend\.venv...
  python -m venv backend\.venv
  if errorlevel 1 (
    echo [ПОМИЛКА] Не вдалося створити venv
    pause
    exit /b 1
  )
) else (
  echo [OK] backend\.venv вже існує.
)

echo [2/2] Залежності backend (uvicorn, fastapi...)...
call backend\.venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r backend\requirements.txt
if errorlevel 1 (
  echo [ПОМИЛКА] Не вдалося встановити backend-залежності
  pause
  exit /b 1
)

echo.
echo [OK] Backend готовий. Запускайте застосунок - він сам підніме backend.
pause
exit /b 0
