@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - TESTS
cd /d "%~dp0.."

echo ============================================================
echo   CRYPTO AI SCALPER PRO - ПОВНИЙ ПРОГІН ТЕСТІВ
echo ============================================================
set "FAILED=0"

echo.
echo [1/3] Backend pytest...
if not exist "backend\.venv\Scripts\python.exe" (
  echo [ПОМИЛКА] backend\.venv не знайдено. Запустіть SETUP.bat
  set "FAILED=1"
) else (
  pushd backend
  .venv\Scripts\python.exe -m pytest -q
  if errorlevel 1 (
    set "FAILED=1"
  ) else (
    echo [OK] Backend тести пройдено.
  )
  popd
)

echo.
echo [2/3] Frontend typecheck + vitest...
if not exist "frontend\node_modules" (
  echo [ПОМИЛКА] frontend\node_modules не знайдено. Запустіть SETUP.bat
  set "FAILED=1"
) else (
  pushd frontend
  call npm run typecheck
  if errorlevel 1 (
    set "FAILED=1"
  ) else (
    call npm test -- --run
    if errorlevel 1 (
      set "FAILED=1"
    ) else (
      echo [OK] Frontend тести пройдено.
    )
  )
  popd
)

echo.
echo [3/3] Desktop typecheck + tests...
if not exist "desktop\node_modules\typescript" (
  echo [ПРОПУЩЕНО] desktop\node_modules відсутні - запустіть SETUP.bat
  set "FAILED=1"
) else (
  pushd desktop
  call npm run typecheck
  if errorlevel 1 (
    set "FAILED=1"
  ) else (
    call npm test
    if errorlevel 1 (
      set "FAILED=1"
    ) else (
      echo [OK] Desktop тести пройдено.
    )
  )
  popd
)

echo.
if "%FAILED%"=="1" (
  echo ============================================================
  echo   РЕЗУЛЬТАТ: Є НЕВДАЛІ ТЕСТИ - див. вивід вище
  echo ============================================================
  pause
  exit /b 1
)
echo ============================================================
echo   РЕЗУЛЬТАТ: УСІ ТЕСТИ ПРОЙДЕНО
echo ============================================================
pause
exit /b 0
