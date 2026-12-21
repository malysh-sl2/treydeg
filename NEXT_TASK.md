# NEXT_TASK.md — Наступна конкретна задача

**Пріоритет: завершити Етап 01 + код Етапу 02 (сесія 2026-12-21).**

## Безпосередня задача

1. Реалізувати Python backend:
   - `backend/app/main.py` — FastAPI, `127.0.0.1`, session token, Origin-check, `/api/health`, `/api/system/status`.
   - `backend/app/market_data/` — Binance REST-клієнт (httpx), реєстр 5 символів, стрім-сервіс зі staleness та backoff, `/api/market/symbols|prices|candles`.
   - `backend/app/settings.py` — збереження налаштувань у каталозі даних.
   - Тести: pytest (health, auth 401, spread-математика, staleness, backoff, мок-відповіді Binance, candles).
2. Реалізувати frontend (React+TS+Vite): український UI, палітра розд. 48, банер віртуальної торгівлі, таблиця 5 монет (ціна/Bid/Ask/Spread/%/bps/обсяг/час), графік свічок (Lightweight Charts), статус з'єднання, перемикання монет, системний монітор, збереження налаштувань; typecheck strict + Vitest.
3. Реалізувати `desktop/` (Electron main/preload): безпечні параметри вікна, запуск backend як дочірнього процесу, readiness, передача session token через preload.
4. Скрипти `scripts/` (START.bat, SETUP.bat, RUN_TESTS.bat, BUILD.bat, DIAGNOSTICS.bat) + shell-аналоги для sandbox.
5. Запустити всі тести, виправити помилки, оновити PROGRESS/REQUIREMENTS_MATRIX/CHANGELOG/PROJECT_STATE, підготувати звіт (розділ 67).

## Після завершення сесії

- На ПК користувача: `SETUP.bat` → `DIAGNOSTICS.bat` → `START.bat`; підтвердити живі дані Binance → зняти `BLOCKED` з BINANCE-007/SYS-016 (статус `VERIFIED` лише тоді).
- Наступний функціональний блок: **Етап 03 — фінансовий журнал** (якщо Quality Gate Етапу 01–02 пройдено).
