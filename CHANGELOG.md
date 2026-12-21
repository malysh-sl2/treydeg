# CHANGELOG.md

Формат: [Keep a Changelog](https://keepachangelog.com/uk-UA/1.1.0/). Дати — у місцевому часовому поясі.

## [0.1.0-dev] — 2026-12-21

### Додано
- `PROJECT_SPEC.md`: повна Master Specification V3.0 (розділи 00–69, 170 052 байти).
- `AGENTS.md`: постійні правила роботи AI-агента.
- `PROJECT_STATE.md`, `ROADMAP.md`, `REQUIREMENTS_MATRIX.md` + `requirements.csv` (55 вимог).
- `HARDWARE_PROFILE.md`: VERIFIED / USER PROVIDED / BLOCKED.
- `PROGRESS.md`, `KNOWN_ISSUES.md`, `NEXT_TASK.md`, `CHANGELOG.md`, `README_UA.md`, `.gitignore`.
- **Backend** (FastAPI): security middleware (session token, Origin), `/api/health`, `/api/system/status`, `/api/market/{symbols,prices,candles}`, `/api/settings`; Binance public client (Decimal, мс→UTC); `MarketDataStream` (staleness, backoff, quality gate); settings store; structured logging.
- **Frontend** (React+TS+Vite, strict): український dark UI за палітрою розд. 48; банер віртуальної торгівлі; таблиця 5 монет з Bid/Ask/Спред/%/bps; Lightweight Charts (8 таймфреймів); детальна панель; системний монітор; Zustand; збереження налаштувань.
- **Desktop** (Electron): secure window (contextIsolation/sandbox), спавн backend, single-instance lock, preload-міст `caiApi` (токен поза page JS), graceful shutdown.
- **Скрипти:** SETUP/START/RUN_TESTS/BUILD/DIAGNOSTICS (.bat) + setup/start/run_tests/stop_backend (.sh); root `package.json`.
- **Тести:** backend 37 (security, spread-golden, market API, freshness, backoff, settings, no-trading-guard); frontend 12 (format, компоненти); typecheck-и.
- **Документи:** `docs/architecture/DECISIONS.md` (ADR-001…007).

### Змінено
- —

### Виправлено
1. Мок-транспорт Binance не підхоплювався у tests (імпорт у `main.py`) — патч обох модулів.
2. `fail_next` давав лише один цикл відмови — додано стійкий `failing_symbols`.
3. Суперечливий очікуваний статус у тесті `no_data`.
4. Валідація `default_interval`/`default_symbol` перенесена на межу API (400/200).
5. Неснуючий виклик `apiPut` у `App.tsx`.
6. Хибний імпорт `../format` у тесті форматування.
7. Self-match `pkill -f "vite"` під час зупинки процесів.

## [0.1.0-dev] — 2026-12-21 (виправлення Windows-скриптів)

### Виправлено
1. **Усі `.bat`-файли мали LF-переноси рядків** → cmd.exe на Windows може завершувати скрипт миттєво («запускається і зразу закривається»). Конвертовано в **CRLF**.
2. **`SETUP.bat`: ланцюг `if errorlevel 1 cmd & pause & exit`** — частини після `&` виконувалися **безумовно** (скрипт завжди зупинявся після кроку 2). Замінено на коректні блоки `if (...) else (...)` з `goto :failed`.
3. **`DIAGNOSTICS.bat`:** прибрано `wmic` (видалено в нових Windows 11) → PowerShell `Get-PSDrive`; спрощено `curl -w` (прибрано `%n` і дужки в форматі); тіло обгорнуто в `call :main` + гарантований `pause`.
4. ASCII-шапка (`@echo off`, `chcp 65001`) до будь-яких не-ASCII символів; українські повідомлення збережено (розділ 01).

### Перевірки (виконано в sandbox)
- CRLF у всіх 5 файлах; відсутність `if ... & ...`; баланс дужок; не-ASCII лише після `chcp`.

### Відомі обмеження цієї версії
- Живий доступ до Binance API у sandbox — BLOCKED (KI-01).
- Запуск Electron GUI у sandbox — BLOCKED (KI-02).

## [0.1.0-dev] — 2026-12-21 (усунення знахідок незалежного аудиту)

Джерело: незалежний аудит гілки `arena/629bb475-treydeg` HEAD `76866f4` (AUD-SEC-001/002, AUD-START-001, AUD-STREAM-001/002/003, AUD-API-001, AUD-DATA-001, AUD-DESKTOP-001, AUD-MATRIX-001).

### Виправлено
1. **AUD-START-001 `START.bat`:** uvicorn запускався з кореня репозиторію (пакет `app` лежить у `backend/app`) → `ModuleNotFoundError` і readiness-таймаут у повідомленні користувача. Тепер дочірній процес виконує `cd /d backend && ...`; ранній вихід фіксується прапорцем `backend_exited.flag`, вікно не закривається (`& pause`) і launcher показує причину; таймаут узгоджено: `MAX_TRIES=30` ↔ «за 30 с».
2. **AUD-SEC-001 `preload.ts`:** `getBackendInfo()` (повертав session token) прибрано з публічного bridge — renderer бачить лише `request()`; токен додається тільки до заголовка локального API-виклику, усередині ізольованого preload.
3. **AUD-SEC-002 `main.ts`:** навігаційний allowlist став точним (парсинг `URL`, звірка `origin`), новий модуль `navigation_guard.ts`; userinfo-обхід (`http://127.0.0.1:8420@attacker.example/`), чужі хости/порти/схеми — відхиляються.
4. **AUD-STREAM-001:** malformed-відповіді Binance (відсутні ключі, нечислові поля) → контрольований `BinanceDataError`; неочікувані винятки перехоплюються в `poll_once` і в `_run` — фонова задача не завершується, застосовується backoff, наступна валідна відповідь відновлює потік.
5. **AUD-STREAM-002:** агрегований `connection_status()` враховує всі зареєстровані символи; часткове покриття (є свіжі дані, інші символи без жодного) → `degraded` (UI «Частково»), ніколи не повне `connected`; правило задокументовано в docstring.
6. **AUD-STREAM-003:** якісний гейт відділено від транспорту: `quotes_fetched`/`quotes_accepted` окремо; цикл без повного валідного набору не збільшує `successful_cycles` і не оновлює `last_success_at`; last-known-good цитата не підміняється.
7. **AUD-API-001:** `poll_interval_seconds` тепер містить реальний інтервал опитування (власність stream); поріг застарівання — окреме поле `stale_after_seconds`.
8. **AUD-DATA-001:** розділено event time (`event_time_ms`; `null` для Spot bookTicker, який не має timestamp) і локальний час отримання (`received_at_utc`); `freshness_basis: local_receive_time` у відповідях API; `extract_event_time_ms` нормалізує мс/с і відкидає сміття; DATA-004 → `NOT_STARTED` з обґрунтуванням у `limitations` (duplicate/gap-контролю немає).
9. **AUD-DESKTOP-001:** нагляд за backend-процесом: `RestartPolicy` (backoff 1→16 с, макс. 5 спроб, скидання бюджету після ≥30 с стабільної роботи), після вичерпання — явний діалог «Перезапустити backend»; readiness UI оновлюється через наявний polling (`backendReachable`).
10. **AUD-MATRIX-001:** зведення `REQUIREMENTS_MATRIX.md` перераховано з `requirements.csv` (01–02 = 28 рядків; `TESTED` 17, `NOT_STARTED` 11; разом 55 = 13/17/1/2/11/11), застарілу другу таблицю видалено; `DATA-004` → `NOT_STARTED`; `DATA-004` не може повернутися в `TESTED` без наявного duplicate/gap-тесту — охоронний тест `backend/tests/test_repo_consistency.py` валідує зведення проти CSV і падає при розбіжності.

### Тести (фактично виконано)
- backend: **66 passed** (додано `test_stream_resilience.py`, `test_stream_quality_and_status.py`, `test_api_contract.py`, `test_repo_consistency.py`).
- desktop: typecheck 0 помилок; **13 passed** (`node --test`: navigation guard, restart policy, preload bridge без токена); `npm test` додано до `run_tests.sh` і `RUN_TESTS.bat`.
- frontend: typecheck strict 0 помилок; **12 passed** (мітка `degraded`); `vite build` OK; desktop `tsc -p` OK.
- `scripts/run_tests.sh` → **ALL TESTS PASSED**.
- Живий запуск із `cwd=backend`: `/api/health` 200, `/api/system/status` 401 без токена / 200 з токеном, поля `poll_interval_seconds`, `stale_after_seconds`, `freshness_basis` присутні.

### Обмеження (чесно)
- Реальний запуск `.bat`/Electron на Windows 11 — **UNVERIFIED** до підтвердження користувачем (KI-06).
- Живі дані Binance — **BLOCKED** у sandbox (KI-01).
- Аудит-фікси не стосуються Етапів 03+ (фінансове ядро, risk, ML) — вони лишаються `NOT_STARTED`; повний PASS за Master Specification не заявляється.
