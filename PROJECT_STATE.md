# PROJECT_STATE.md — Фактичний стан системи

Оновлено: **2026-12-22** (сесія 3 — усунення знахідок незалежного аудиту, раунд 4: AUD-01…AUD-21 + P-02/P-07). Версія програми: **0.1.0-dev** (Етапи 00–02 реалізовано; живі частини — UNVERIFIED/BLOCKED у sandbox).

## Поточний етап

- **Етап 00 (Аудит середовища):** **завершено** (усі 6 вимог VERIFIED).
- **Етап 01 (Фундамент):** **реалізовано та протестовано** (143 pytest + 31 vitest + 14 node-test + 2 typecheck — пройдено). SYS-013 (запуск Electron-вікна) — код готовий, виконання BLOCKED без GUI.
- **Етап 02 (Binance Spot 5 монет):** **реалізовано та протестовано** (код + мок-тести); **живі дані ПІДТВЕРДЖЕНО на ПК** (2026-12-21: backend-лог 5/5 символів `HTTP/1.1 200 OK` від api.binance.com) → **BINANCE-007 `VERIFIED`** (USER PROVIDED evidence; sandbox-обмеження KI-01 лишається для самої пісочниці).
- **Аудит-фікси (сесія 2):** усі 10 знахідок раунду 2 + усі 12 знахідок раунду 3 (AUD3) усунуто в коді + додано регресійні тести. **Сесія 3 (2026-12-22):** раунд-4 — усі 21 знахідка AUD-01…AUD-21 + P-02/P-07 усунуто (3 HIGH: чужий символ, літеральний токен, валідація settings); гейт аудиту §9 виконано — етап 03 можна починати. Деталі — `CHANGELOG.md`. Реальний запуск `START.bat`/Electron на Windows і браузерний рендер — очікує підтвердження (KI-06, KI-13).

## Що фактично працює (перевірено командами в цій сесії)

- `PROJECT_SPEC.md` — повна специфікація V3.0 (розділи 00–69), 170 052 байти.
- Усі документи Етапу 00 + `docs/architecture/DECISIONS.md`.
- **Тести:** backend `143 passed`; frontend `31 passed` + `tsc` strict без помилок; desktop `tsc` без помилок + `14 passed` (node --test); `scripts/run_tests.sh` → ALL TESTS PASSED.
- **Аудит-фікси:** preload без токена у renderer; точний навігаційний allowlist; стійкість polling-задачі до malformed-даних; `degraded`-статус; якісний гейт окремо від транспорту; `poll_interval`≠`stale_after`; event/receive time розділено; restart-нагляд backend; матриця валідується тестом проти CSV; таймінги застосовуються до живого стріму; виміряна затримка API; явний dev-CSP + `base: "./"`; токен-пейринг у `START.bat`; `reconnects` = відновлення; чесний статус StatusBar.
- **Живі API-перевірки:** health 200; без токена 401; чужий Origin 403; symbols/prices/candles/settings/system — відповідають; ціни чесно `no_data` при заблокованому Binance.
- **Збірки:** `frontend/dist` (vite build OK), `desktop/dist` (main.js, preload.js).
- **Прев'ю:** backend (8420) + vite dev (5173) запущено; проксі `/api` працює.

## Що НЕ перевірено / заблоковано

| Що | Статус | Причина |
|---|---|---|
| Живі дані Binance API | **BLOCKED (sandbox) / UNVERIFIED** | Мережа sandbox лише github/npm/pypi |
| Запуск Electron GUI | **BLOCKED (sandbox)** | Немає дисплея/X11 |
| Windows-збірка, NSIS Installer | **BLOCKED (sandbox)** | Linux; планується на ПК |
| GPU/CUDA/PyTorch SM 12.0 | **UNVERIFIED** | Немає GPU у sandbox; ПК недоступний |
| Тривалі soak-тести 1–72 год | **NOT STARTED** | Потребують реального часу роботи |

## Ключові архітектурні рішення (сесія 1)

- Backend: Python 3.11 + FastAPI + uvicorn; слухає лише `127.0.0.1`; session-token автентифікація; перевірка Origin.
- Frontend: React 18 + TypeScript (strict) + Vite; Zustand; Lightweight Charts; Lucide; тема за палітрою розділу 48; UI українською.
- Desktop: Electron (contextIsolation, sandbox, без nodeIntegration), запускає backend як дочірній процес.
- Дані користувача: окремий каталог даних (`%APPDATA%/CryptoAIScalperPro` на Windows; `CAI_DATA_DIR` як override), не каталог встановлення.
- Гроші (майбутні етапи): Decimal, double-entry ledger — поки не реалізовано (Етап 03).

## Стан матриці вимог

Див. `REQUIREMENTS_MATRIX.md`. Підсумок на кінець сесії 1 — у `PROGRESS.md` (розділ «Статус матриці»).

## Гілка

`arena/629bb475-treydeg` (від `d00e1a67a08697333c3512dc8b8c3390ca8f5f04`).
