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

### Відомі обмеження цієї версії
- Живий доступ до Binance API у sandbox — BLOCKED (KI-01).
- Запуск Electron GUI у sandbox — BLOCKED (KI-02).
