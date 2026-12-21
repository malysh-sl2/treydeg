@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro — START
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO — ЗАПУСК (Paper Trading)
echo   Реальні кошти не використовуються.
echo ============================================================
echo.

if not exist "backend\.venv\Scripts\python.exe" (
  echo [ПОМИЛКА] Backend venv не знайдено. Спочатку запустіть scripts\SETUP.bat
  pause
  exit /b 1
)

echo [1/3] Запуск backend (127.0.0.1:8420)...
start "CAI Backend" /min cmd /c "backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8420"

echo [2/3] Очікування готовності backend...
set /a TRIES=0
:WAIT_HEALTH
set /a TRIES+=1
curl -s -o nul -w "" http://127.0.0.1:8420/api/health >nul 2>nul
if not errorlevel 1 goto HEALTH_OK
if %TRIES% GEQ 50 (
  echo [ПОМИЛКА] Backend не відповідає за 15 с. Перевірте вікно "CAI Backend".
  pause
  exit /b 1
)
timeout /t 1 /nobreak >nul
goto WAIT_HEALTH
:HEALTH_OK
echo [OK] Backend відповідає: http://127.0.0.1:8420/api/health

echo [3/3] Запуск frontend dev server...
start "CAI Frontend" /min cmd /c "cd frontend && npm run dev"
echo.
echo ------------------------------------------------------------
echo   ВІДКРИЙТЕ У БРАУЗЕРІ: http://127.0.0.1:5173
echo   Для запуску Electron:  cd desktop ^&^& npm run build ^&^& npm start
echo   (Electron потребує попереднього зібрання desktop\dist)
echo ------------------------------------------------------------
echo.
echo Щоб зупинити: закрийте вікна "CAI Backend" та "CAI Frontend"
echo або виконайте scripts\stop_backend.sh / завершіть процеси python/node.
pause
endlocal
