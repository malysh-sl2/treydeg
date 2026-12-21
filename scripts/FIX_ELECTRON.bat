@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Crypto AI Scalper Pro - FIX ELECTRON
cd /d "%~dp0.."

echo ============================================================
echo   ВІДНОВЛЕННЯ ELECTRON (бінарника)
echo ============================================================
echo.
echo   Причина помилки "Electron failed to install correctly":
echo   пакет npm встановився, але бінарник не завантажився
echo   (зазвичай через ELECTRON_SKIP_BINARY_DOWNLOAD=1 або збій мережі).
echo.

echo [1/4] Перевірка налаштувань...
echo   CAI_SKIP_ELECTRON_BINARY=%CAI_SKIP_ELECTRON_BINARY%
echo   ELECTRON_SKIP_BINARY_DOWNLOAD=%ELECTRON_SKIP_BINARY_DOWNLOAD%
set "CAI_SKIP_ELECTRON_BINARY="
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
echo   (значення знімаються на цю сесію, щоб бінарник точно завантажився)

echo.
echo [2/4] Видалення пошкодженого пакета desktop
ode_modules\electron ...
if exist "desktop\node_modules\electron" rd /s /q "desktop\node_modules\electron"
if exist "desktop\node_modules\electron" (
  echo [ПОМИЛКА] Не вдалося видалити папку - закрийте всі вікна node/electron
  echo          і спробуйте ще раз.
  pause
  exit /b 1
)

echo.
echo [3/4] Повторне встановлення Electron
echo       (бінарник ~100-200 МБ, потрібен інтернет; це нормально)...
pushd desktop
call npm install electron --ignore-scripts=false --no-audit --no-fund
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo.
  echo [ПОМИЛКА] npm install завершився з кодом %RC%.
  echo.
  echo Якщо завантаження з GitHub недоступне у вашій мережі - додайте дзеркало:
  echo   set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
  echo і запустіть цей скрипт ще раз.
  pause
  exit /b %RC%
)

echo.
echo [4/4] Перевірка результату...
if not exist "desktop\node_modules\electron\dist" (
  echo [ПОМИЛКА] Бінарник досі відсутній. Надішліть текст помилки вище.
  pause
  exit /b 1
)

echo [OK] Electron встановлено.
echo      Тепер запустіть scripts\RUN_ELECTRON.bat
pause
exit /b 0
