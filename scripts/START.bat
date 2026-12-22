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
rem
rem Parsing safety (two user failures on Windows 11, 2026-12-22): do NOT
rem generate the token with an inline `python -c "..."` and do NOT read it
rem with `set /p VAR<file` or `for /f ('command')` - cmd mangled the quotes
rem ("python.exe\" -c \"import" is not recognized) or reported
rem "The syntax of the command is incorrect.". The current form (plain
rem python scripts\gen_token.py > temp, then for /f over the temp FILE)
rem uses no nested quote parsing at all. Keep it.
rem
rem Backend and the vite frontend MUST share one token - otherwise every
rem protected API call from the UI returns an irrecoverable 401.
rem Electron ignores these values and generates a per-session token in its
rem main process instead.
set "CAI_SESSION_TOKEN="
del /q ".data\token.tmp" 2>nul
rem Generation lives in scripts\gen_token.py - NO inline python -c here:
rem cmd used to choke on the nested quotes/parens of an inline command
rem (user report 2026-12-22: "The syntax of the command is incorrect.").
rem The token is written to a temp file and read with for /f (no set /p
rem redirect parsing either), then the file is deleted immediately.
backend\.venv\Scripts\python.exe scripts\gen_token.py > ".data\token.tmp"
if errorlevel 1 (
  echo [ПОМИЛКА] Не вдалося ЗАПУСТИТИ генерацію токена: python scripts\gen_token.py
  echo          Див. повідомлення python вище цього рядка.
  pause
  exit /b 1
)
for /f "usebackq delims=" %%i in (".data\token.tmp") do set "CAI_SESSION_TOKEN=%%i"
del /q ".data\token.tmp" 2>nul
if not defined CAI_SESSION_TOKEN (
  echo [ПОМИЛКА] Токен не ПРОЧИТАНО з .data\token.tmp - файл порожній або відсутній.
  echo          Перевірте, що scripts\gen_token.py виводить символи у stdout.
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

rem Wait until vite answers, then OPEN THE BROWSER automatically - the UI
rem must appear without anyone typing the URL (user report 2026-12-22:
rem "only two black windows" - the launcher printed the URL but nothing
rem opened by itself).
set "VITE_TRIES=0"
:WAIT_VITE
curl -s -o nul http://127.0.0.1:5173/
if not errorlevel 1 goto VITE_OK
set /a VITE_TRIES+=1
if %VITE_TRIES% GEQ %MAX_TRIES% (
  echo [ПОМИЛКА] Frontend не відповідає після %MAX_TRIES% спроб. Перевірте вікно "CAI Frontend".
  pause
  exit /b 1
)
timeout /t 1 /nobreak >nul
goto WAIT_VITE

:VITE_OK
echo [OK] Frontend відповідає: http://127.0.0.1:5173
start "" http://127.0.0.1:5173
echo.
echo ------------------------------------------------------------
echo   Браузер відкривається сам: http://127.0.0.1:5173
echo   Якщо вікно не зявилося - відкрийте URL вручну.
echo   Для Electron:    cd desktop ^&^& npm run build ^&^& npm start
echo ------------------------------------------------------------
echo.
echo Щоб зупинити: закрийте вікна "CAI Backend" та "CAI Frontend".
pause
exit /b 0
