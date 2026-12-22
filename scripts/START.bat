@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - START
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO - ЗАПУСК (Paper Trading)
echo   Реальні кошти не використовуються.
echo ============================================================
echo.

if not exist "backend\.venv\Scripts\python.exe" (
  echo [ПОМИЛКА] Backend venv не знайдено. Спочатку запустіть scripts\SETUP.bat
  pause
  exit /b 1
)

if not exist ".data" mkdir ".data"
del /q ".data\backend_exited.flag" 2>nul

rem --- per-run random session token (loopback only, audit AUD-002) ---
rem A fresh token is generated for EVERY launch via secrets.token_urlsafe(32)
rem and handed to the backend and vite through the environment: no literal
rem secret exists in the repo, and the token is never echoed or logged.
rem Backend and the vite frontend MUST share one token - otherwise every
rem protected API call from the UI returns an irrecoverable 401.
rem Electron ignores these values and generates a per-session token in its
rem main process instead.
set "CAI_SESSION_TOKEN="
for /f "delims=" %%i in ('"backend\.venv\Scripts\python.exe" -c "import secrets;print(secrets.token_urlsafe(32))"') do set "CAI_SESSION_TOKEN=%%i"
if not defined CAI_SESSION_TOKEN (
  echo [ПОМИЛКА] Не вдалося згенерувати токен сесії.
  pause
  exit /b 1
)
set "VITE_SESSION_TOKEN=%CAI_SESSION_TOKEN%"

echo [1/3] Запуск backend (127.0.0.1:8420)...
rem uvicorn MUST run with cwd=backend (the app package lives in backend/app).
rem If the child exits early it writes a flag and keeps its window open so
rem the real error stays visible (audit AUD-START-001).
start "CAI Backend" /min cmd /c "cd /d backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8420 & echo [ERROR] Backend process exited early - read the error above. & echo. > ..\.data\backend_exited.flag & pause"

set "MAX_TRIES=30"
echo [2/3] Очікування готовності backend (до %MAX_TRIES% с)...
set /a TRIES=0
:WAIT_HEALTH
timeout /t 1 /nobreak >nul
set /a TRIES+=1
if exist ".data\backend_exited.flag" (
  echo [ПОМИЛКА] Backend завершився до готовності. Причина - у вікні "CAI Backend".
  echo Якщо вікно закрилось, запустіть команду вручну, щоб побачити вивід:
  echo   cd /d backend ^&^& .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8420
  pause
  exit /b 1
)
curl -s -o nul http://127.0.0.1:8420/api/health
if not errorlevel 1 goto HEALTH_OK
if %TRIES% GEQ %MAX_TRIES% (
  echo [ПОМИЛКА] Backend не відповідає за %MAX_TRIES% с. Перевірте вікно "CAI Backend".
  pause
  exit /b 1
)
goto WAIT_HEALTH

:HEALTH_OK
echo [OK] Backend відповідає: http://127.0.0.1:8420/api/health

echo [3/3] Запуск frontend dev server...
start "CAI Frontend" /min cmd /c "cd frontend && npm run dev"
echo.
echo ------------------------------------------------------------
echo   ВІДКРИЙТЕ У БРАУЗЕРІ: http://127.0.0.1:5173
echo   Для Electron:    cd desktop ^&^& npm run build ^&^& npm start
echo ------------------------------------------------------------
echo.
echo Щоб зупинити: закрийте вікна "CAI Backend" та "CAI Frontend".
pause
exit /b 0
