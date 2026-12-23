# REQUIREMENTS_MATRIX.md — Матриця вимог (початкова, Етапи 00–02)

Статуси: `NOT_STARTED` · `IN_PROGRESS` · `IMPLEMENTED` · `TESTED` · `VERIFIED` · `BLOCKED` · `DEFERRED`.
Правила: `IMPLEMENTED` ≠ `VERIFIED`; `VERIFIED` тільки за фактичним доказом; вимоги не видаляти (розділи 59, 66 специфікації).

Машинозчитуваний еквівалент: `requirements.csv` (ті самі поля; цей файл — людське представлення, генерується з того ж джерела).

## Підсумок етапу 00–02 (генерується та валідується з `requirements.csv`)

| Етап | Всього | VERIFIED | TESTED | IN_PROGRESS | BLOCKED | DEFERRED | NOT_STARTED |
|---|---|---|---|---|---|---|---|
| 00 | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| 01–02 | 28 | 8 | 17 | 1 | 1 | 0 | 1 |
| 03–14 (P0) | 10 | 0 | 4 | 0 | 0 | 0 | 6 |
| P1–P3 | 11 | 0 | 0 | 0 | 0 | 11 | 0 |
| **Разом** | **55** | **14** | **21** | **1** | **1** | **11** | **7** |

> Числа згенеровано з `requirements.csv` (2026-12-21, виправлення AUD-MATRIX-001) і
> **валідуються** тестом `backend/tests/test_repo_consistency.py`: будь-яка розбіжність
> зведення з CSV провалює прогін тестів. `TESTED` = тести написано і виконано в sandbox;
> для частин з живою залежністю див. `limitations` у CSV.
> Анотації: `IN_PROGRESS` = SYS-013; `BLOCKED` = SYS-016.
> `DATA-004` (duplicate/gap) переведено в `NOT_STARTED`: реалізації та тестів немає,
> Spot bookTicker не надає event time/sequence (AUD-DATA-001).
> Детальний перелік — `requirements.csv`; звіт сесії — `PROGRESS.md`.

---

## ЕТАП 00 — Аудит середовища (P0)

| ID | Опис | Статус | Доказ / обмеження |
|---|---|---|---|
| SYS-001 | Перевірка файлової системи, команд, створення файлів | **VERIFIED** | bash-команди сесії 2026-12-21 |
| SYS-002 | Класифікація середовища (VERIFIED/USER PROVIDED/BLOCKED/…) | **VERIFIED** | HARDWARE_PROFILE.md |
| SYS-003 | PROJECT_SPEC.md — повна специфікація V3.0 | **VERIFIED** | 170 052 байти, розділи 00–69 |
| SYS-004 | AGENTS.md, PROJECT_STATE.md, ROADMAP.md | **VERIFIED** | файли створені |
| SYS-005 | HARDWARE_PROFILE.md з розділенням джерел | **VERIFIED** | файл створений |
| SYS-006 | Початкова REQUIREMENTS_MATRIX | **VERIFIED** | цей файл |

## ЕТАП 01 — Робочий фундамент (P0)

| ID | Опис | Статус | Пов'язані тести / обмеження |
|---|---|---|---|
| SYS-010 | Python backend (FastAPI) стартує та відповідає | див. PROGRESS | `GET /api/health`; pytest |
| SYS-011 | Слухає тільки 127.0.0.1 | див. PROGRESS | `backend/tests/test_config_loopback.py` (pytest) |
| SEC-001 | Session-token автентифікація локального API | див. PROGRESS | 401 без токена |
| SEC-002 | Перевірка Origin; без необмеженого CORS | див. PROGRESS | unit-тест middleware |
| SEC-003 | Electron: contextIsolation, sandbox, nodeIntegration:false, безпечний preload | див. PROGRESS | desktop/src; typecheck |
| UI-001 | Український інтерфейс, темна тема (палітра розд. 48) | див. PROGRESS | візуальний огляд; тести компонентів |
| UI-002 | Постійний банер «ВІРТУАЛЬНА ТОРГІВЛЯ…» | див. PROGRESS | тест компонента |
| UI-003 | Базовий системний монітор (CPU/RAM/DISK) | див. PROGRESS | `GET /api/system/status` |
| SYS-012 | Структуроване логування (англ.) | див. PROGRESS | вивід логів |
| SYS-013 | Автозапуск backend з Electron (дочірній процес, readiness) | див. PROGRESS (код) / **BLOCKED** (GUI-запуск у sandbox) | запуск на ПК |
| SYS-014 | Збереження налаштувань у окремому каталозі даних | див. PROGRESS | restart-тест |
| TEST-001 | Стартові автоматичні тести backend (pytest) | див. PROGRESS | `python -m pytest` |
| TEST-002 | Тести frontend (Vitest) + typecheck strict | див. PROGRESS | `npm test`, `npm run typecheck` |

## ЕТАП 02 — Binance Spot: 5 монет (P0)

| ID | Опис | Статус | Пов'язані тести / обмеження |
|---|---|---|---|
| BINANCE-001 | Публічний REST-клієнт (ping, ticker, bookTicker, klines) | див. PROGRESS (код+мок-тести) / **UNVERIFIED живий** | pytest з MockTransport; живий — ПК |
| BINANCE-002 | Реєстр 5 символів: BTC/ETH/SOL/BNB/XRP USDT | див. PROGRESS | `GET /api/market/symbols` |
| BINANCE-003 | Last price, Bid, Ask, Spread (абс, %, bps), volume | див. PROGRESS | pytest: spread-математика, bid≤ask |
| BINANCE-004 | Свічки OHLCV + графік у UI (таймфрейми) | див. PROGRESS | `GET /api/market/candles/...` |
| BINANCE-005 | Статус з'єднання (connected/stale/disconnected) | див. PROGRESS | pytest: staleness-логіка |
| DATA-001 | Контроль актуальності: пороги за типом даних, UTC | див. PROGRESS | pytest: freshness |
| DATA-002 | Автоматичне перепідключення, експоненційний backoff | див. PROGRESS | pytest: backoff-послідовність |
| DATA-003 | Немає підміни даних: застарілі дані ≠ оновлені; статус stale | див. PROGRESS | pytest: відсутність фейкових оновлень |
| BINANCE-006 | Перемикання монет в UI, обсяг інформації | див. PROGRESS | інтеграційний UI-сценарій |
| DATA-004 | Контроль дублікатів/пропусків потоку (перевірка event time) | **NOT_STARTED** | Не реалізовано: Spot bookTicker не надає event time/sequence (AUD-DATA-001); обмеження — `limitations` у `requirements.csv` |
| SYS-015 | Системний монітор у UI (CPU/RAM/DISK/BINANCE/LATENCY) | див. PROGRESS | `GET /api/system/status` + `api_latency_ms` + SystemPanel «Затримка API» (pytest/vitest) |
| UI-010 | Список можливостей: ціна/Bid/Ask/Spread/%/bps/обсяг/час | див. PROGRESS | тести форматування |
| TEST-003 | Тести груп розд. 60: Binance API (мок), час. формати, актуальність, перепідключення | див. PROGRESS | pytest -k binance/freshness/reconnect |
| BINANCE-007 | **Живе підтвердження реальних даних** | **VERIFIED** | backend-лог ПК користувача (2026-12-21): 5/5 символів `HTTP/1.1 200 OK` від api.binance.com |
| SYS-016 | Запуск Electron вікна + автозапуск backend | **BLOCKED** у sandbox (GUI) | на ПК користувача |

## Етапи 03–14 (P0) — NOT_STARTED (окрім LEDGER-001, FEE-001, WALLET-001, PAPER-001: TESTED)

| Префікс | Область | Статус |
|---|---|---|
| LEDGER-001… | Double-entry фінансовий журнал, Decimal, ідемпотентність | **TESTED** (Етап 03, 2026-12-23) |
| FEE-001…, BNB-001… | Fee Engine, BNB, Golden Tests 01–09 | **TESTED** (Етап 04, 2026-12-23) |
| WALLET-001… | Віртуальні гаманці, BNB reserve | **TESTED** (Етап 05, 2026-12-23) |
| PAPER-001… | Paper Trading, цикл ордера, часткові виконання | **TESTED** (Етап 05, 2026-12-23) |
| RISK-001… | Risk Management, ліміти, аварійні кнопки | NOT_STARTED (Етап 06) |
| DATA-100… | Історичні дані, Parquet, DuckDB, Point-in-Time | NOT_STARTED (Етап 07) |
| BACKTEST-001… | Backtesting Engine, керований годинник | NOT_STARTED (Етап 08) |
| ML-001… | Стратегії без ML; журнал прогнозів; перша модель; калібрування | NOT_STARTED (Етапи 09–12) |
| STAT-001… | Статистика монет; незалежна перевірка | NOT_STARTED (Етапи 12–13) |
| PAPER-100… | Повний автономний Spot цикл | NOT_STARTED (Етап 14) |

## P1–P2 (DEFERRED до відповідних етапів)

| Група | Опис | Статус |
|---|---|---|
| FUTURES-001… | USDT-M Futures, funding, ліквідація (Етап 16) | DEFERRED |
| BINANCE-100… | Всі USDT-парі, Scanner рівнів 1–3, AI Score (Етап 15) | DEFERRED |
| MICRO-001… | Order Book, Order Flow, Latency (Етап 17) | DEFERRED |
| DNA-001… | AI Coin DNA, режими, кореляції (Етап 18) | DEFERRED |
| ARENA-001… | AI Arena, Shadow Mode (Етап 19) | DEFERRED |
| MODEL-001… | Champion/Challenger, Quarantine, Evolution (Етап 20) | DEFERRED |
| ML-200… | XGBoost, quantile, meta-labeling, ensemble, GPU benchmark (Етап 21) | DEFERRED |
| LAB-001… | Replay, Stress, What-If, Monte Carlo, Research Lab (Етап 22) | DEFERRED |
| UI-200… | Workspace Manager, Інструкція, сповіщення, AI-асистент (Етап 23) | DEFERRED |
| RELEASE-001… | EXE, NSIS Installer, soak-тести (Етап 24) | DEFERRED |

## P3

| Група | Опис | Статус |
|---|---|---|
| P3-001… | Локальна LLM, Telegram, новини, календар, PDF, фіноблік, мобільний UI | DEFERRED |

---

### Правила заповнення

1. Оновлювати статус і `Доказ` після кожної команди/тесту.
2. `VERIFIED` — тільки з фактичним виходом команди в цьому середовищі або на ПК користувача (з позначкою де).
3. Пропущені функції — причина в `KNOWN_ISSUES.md`.
4. Нові вимоги — з унікальним ID, посиланням на розділ специфікації та етап.
