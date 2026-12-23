# PROGRESS.md — Виконані завдання

## Сесія 1 — 2026-12-21

### Етап 00 — Аудит середовища (завершено)

Перевірено фактично (VERIFIED):
- Python 3.11.2 (+venv, ensurepip), Node v22.22.3, npm 10.9.8, 2 vCPU, 3.8 GB RAM, ~20 GB диск.
- PyPI та npm registry — HTTP 200.
- **api.binance.com, data.binance.vision — BLOCKED** (timeout, HTTP 000).
- GUI/X11 відсутній; nvidia-smi відсутній.

Створено файли:
`PROJECT_SPEC.md` (повна V3.0, 170 052 байти, розділи 00–69), `AGENTS.md`, `PROJECT_STATE.md`, `ROADMAP.md`, `REQUIREMENTS_MATRIX.md`, `requirements.csv`, `HARDWARE_PROFILE.md`, `PROGRESS.md`, `KNOWN_ISSUES.md`, `NEXT_TASK.md`, `CHANGELOG.md`, `README_UA.md`, `.gitignore`.

### Етап 01 — Робочий фундамент (реалізовано, тести пройдено)

**Backend (Python/FastAPI):**
- `backend/app/main.py` — factory `create_app`, lifespan, роутери; `backend/app/config.py` (loopback, токен, каталог даних); `backend/app/security.py` (session token + Origin); `backend/app/system_monitor.py` (CPU/RAM/disk, без вигаданих GPU-метрик); `backend/app/settings_store.json`-персистентність; структуроване логування (English) у `logs/backend.log`.
- API: `GET /api/health` (публічний), `GET /api/system/status`, `GET /api/market/symbols`, `GET /api/market/prices/{sym}`, `GET /api/market/candles/{sym}`, `GET|PUT /api/settings`.

**Frontend (React+TS+Vite):**
- Український UI, палітра розділу 48 (`src/styles.css`), постійний банер «ВІРТУАЛЬНА ТОРГІВЛЯ…».
- Таблиця 5 монет (ціна/Bid/Ask/Спред/%/bps/зміна 24h/обсяг/вік/статус), детальна панель, свічковий графік (Lightweight Charts, 8 таймфреймів), системний панель, статусбар (Backend/Binance/час Kyiv/версія).
- Zustand-store, полінг цін 3 с / система 5 с, збереження налаштувань через `PUT /api/settings`.

**Desktop (Electron):**
- `src/main.ts` — secure window (contextIsolation, sandbox, без nodeIntegration), спавн backend-дитини з токеном, readiness-очікування, single-instance lock, відмова навігації, коректне вбивство backend при виході.
- `src/preload.ts` — `window.caiApi.request()` з ін'єкцією токена (токен не потрапляє у page JS).

**Скрипти:** `SETUP.bat`, `START.bat`, `RUN_TESTS.bat`, `BUILD.bat`, `DIAGNOSTICS.bat` + `setup.sh`, `start.sh`, `run_tests.sh`, `stop_backend.sh`; root `package.json` (npm run setup/dev/test/build).

### Етап 02 — Binance Spot 5 монет (реалізовано; живий доступ BLOCKED)

- `binance_client.py` — ping/bookTicker/24hr/klines, Decimal-парсинг, мс→UTC; **без приватних ендпоінтів** (захисний тест).
- `registry.py` — BTCUSDT/ETHUSDT/SOLUSDT/BNBUSDT/XRPUSDT.
- `stream.py` — полінг-цикл, freshness (connected/stale/disconnected/no_data), backoff 1→60 с, gate bid>ask (відхилення котирування без підміни), `freshness_report()`.
- UI: перемикання монет, статуси даних, графік, «Немає даних» замість вигаданих чисел.

---

## ФАКТИЧНІ РЕЗУЛЬТАТИ ТЕСТІВ (сесія 1, 2026-12-21)

| Команда | Результат |
|---|---|
| `backend: python -m pytest` | **37 passed** (0.5 с) |
| `frontend: tsc --noEmit` | **0 помилок** (strict) |
| `frontend: vitest run` | **12 passed** (2 файли) |
| `desktop: tsc --noEmit` | **0 помилок** |
| `desktop: tsc -p` (build) | `dist/main.js`, `dist/preload.js` створено |
| `frontend: vite build` | `dist/` — 323.95 KB JS (gzip 103.98 KB), CSS 5.12 KB |
| `scripts/run_tests.sh` | **ALL TESTS PASSED** |

**Групи тестів покрито (розділ 60):** 1 (Binance API — мок), 2 (ринкові події), 3 (часові формати мс/UTC), 4 (актуальність/staleness), 6 (перепідключення/backoff), 42 (безпека локального API), 44 (відсутність реальних торгових методів), форматування/UI-компоненти.

**Живі перевірки виконано (sandbox):**
- `GET /api/health` → 200 без токена; `/api/system/status` → 200 з токеном; без токена → **401**; чужий Origin → **403**.
- `GET /api/market/symbols` → 5 символів; `prices/BTCUSDT` → `status: no_data` (Binance blocked) — **даних не підміняється**.
- `system/status` → реальні CPU 2.3%, RAM 11%, disk; `market_stream.status: disconnected`, `last_error` з мережі.
- Vite dev (5173) → 200; проксі `/api` → backend; 401 без токена через проксі.

**Що НЕ вдалося перевірити в цій сесії:**
- Живі котирування Binance (KI-01) — UNVERIFIED до `DIAGNOSTICS.bat` на ПК.
- Запуск Electron-вікна (KI-02) — BLOCKED без GUI.
- Windows-скрипти .bat — написано, не виконано (Linux sandbox) — UNVERIFIED.
- Завантаження Electron-бінарника (KI-04/ADR-007) — пропущено в sandbox.

**Виправлені помилки сесії:**
1. Мок-транспорт не підхоплювався (імпорт символу в `main.py`) → патч обох модулів у conftest.
2. `fail_next` давав лише один цикл відмови → додано стійкий `failing_symbols`.
3. Некоректний очікуваний статус у тесті `no_data` (суперечити собі) → виправлено формулювання.
4. Валідація `default_interval` — перенесено на межу API (тест 400/200).
5. Неснуючий виклик `apiPut` у `App.tsx` → `api.putSettings`.
6. Хибний імпорт `../format` у тесті → `../utils/format`.
7. `pkill -f "vite"` вбивав власний shell (self-match) → шаблон з `[.]`.

### Статус матриці вимог (кінець сесії 1)

| Статус | Кількість (з requirements.csv) |
|---|---|
| VERIFIED | 6 (усі Етап 00) |
| IN_PROGRESS → **переведено в TESTED/IMPLEMENTED** | 28 (Етапи 01–02: код+тести пройдено; живі частини — BINANCE-007, SYS-016 — лишилися BLOCKED) |
| BLOCKED | 1 (SYS-016 GUI-запуск; BINANCE-007 пізніше підтверджено на ПК → VERIFIED) |
| NOT_STARTED | 12 (Етапи 03–14 ядра) |
| DEFERRED | 13 (P1–P3) |

Детально: `REQUIREMENTS_MATRIX.md` / `requirements.csv` (статуси оновлено після тестів — див. git-диф цієї сесії).

## Наступне

Див. `NEXT_TASK.md`: підтвердження живої Binance-інтеграції на ПК, потім Етап 03 (фінансовий журнал) за Quality Gate.

---

## Сесія 2 — 2026-12-21 (усунення знахідок незалежного аудиту)

Джерело завдання: незалежний аудит гілки HEAD `76866f4` (10 знахідок: AUD-SEC-001/002, AUD-START-001, AUD-STREAM-001/002/003, AUD-API-001, AUD-DATA-001, AUD-DESKTOP-001, AUD-MATRIX-001). Симптом користувача: `START.bat` не дочекався backend («Backend не відповідає за 15 с»).

### Що зроблено
1. **START.bat (AUD-START-001):** `cd /d backend &&` перед uvicorn (пакет `app` у `backend/app`); прапорець раннього вихіду дочірнього процесу + `& pause` (вікно з помилкою лишається); `MAX_TRIES=30` узгоджено з повідомленням; статичний pytest-огляд скрипта.
2. **Electron безпека:** `preload.ts` — з bridge прибрано `getBackendInfo` (токен більше не потрапляє у renderer); `navigation_guard.ts` — точний `URL.origin`-allowlist замість `startsWith` (userinfo/чужі хости/порти/схеми блокуються).
3. **Стійкість потоку даних:** `BinanceDataError` для malformed-відповідей; перехоплення винятків у `poll_once` і `_run` (фонова задача вмирає лише за cancel); відновлення на наступній валідній відповіді.
4. **Статуси:** агрегація по всіх символах → `degraded` при частковому покритті; якісний гейт окремо від транспорту (`quotes_fetched`/`quotes_accepted`; повний валідний набір = єдиний успішний цикл).
5. **Час:** `event_time_ms` (null для Spot bookTicker) проти `received_at_utc`; `freshness_basis: local_receive_time` у API; DATA-004 → `NOT_STARTED`.
6. **API:** `poll_interval_seconds` ≠ `stale_after_seconds` (різні поля).
7. **Нагляд backend (Electron):** `RestartPolicy` (backoff, макс. 5 спроб, діалог після вичерпання).
8. **Матриця:** зведення перераховано з CSV (01–02 = 28; TESTED 17; NOT_STARTED 11; разом 55), застарілу таблицю видалено, `DATA-004` → NOT_STARTED; охоронний тест `test_repo_consistency.py`.

### Фактичні результати тестів (сесія 2)
| Команда | Результат |
|---|---|
| `backend: python -m pytest -q` | **75 passed** (66 базових + 9 аудиту AUD3) |
| `frontend: tsc --noEmit` | **0 помилок** (strict) |
| `frontend: vitest run` | **21 passed** (12 базових + 9 аудиту AUD3) |
| `desktop: tsc --noEmit` | **0 помилок** |
| `desktop: npm test` (node --test) | **13 passed** |
| `frontend: vite build` | OK (відносні `./assets`, строгий CSP) |
| `desktop: tsc -p` (build) | OK |
| `scripts/run_tests.sh` | **ALL TESTS PASSED** |

**Аудит-фікси (раунд 3 — AUD3, 12/12 усунуто, 2026-12-21):** несформований
рядок `SYS-011` + відсутній config-тест → `test_config_loopback.py` + охоронна
валідація ширини CSV (виправлено 34 рядки); таймінги налаштувань застосовуються
до живого стріму (`set_timing`, PUT, старт із `settings.json`); виміряна
затримка API (`api_latency_ms`, рядок UI «Затримка API»); README: health
публічний `200`, чесне джерело токена + токен-пейринг у `START.bat`; `base: "./"`;
явний dev-CSP-плагін (`ws://127.0.0.1:5173`, prod — строгий); `.data/` у
`.gitignore`; `reconnects` = відновлення, не ретраї; статуси ROADMAP
синхронізовано; кнопка `2h`; чесний «—» у StatusBar при недоступному backend;
вузькі pkill-патерни в `stop_backend.sh`. Деталі — `CHANGELOG.md` (раунд 3).

**Живі перевірки (сесія 2):** запуск `cd backend && .venv/.../uvicorn app.main:app` → health 200; system/status 401 без токена, 200 з токеном; поля `poll_interval_seconds=5.0`, `stale_after_seconds=5.0`, `freshness_basis=local_receive_time`, `quotes_fetched/accepted`; `prices/BTCUSDT` чесно `no_data` (Binance BLOCKED).

**Живі перевірки (AUD3, 2026-12-21):** `PUT /api/settings {poll:10, stale:30}` →
`system/status` = `10/30` (і `settings` збігається) → restore `5/5`;
`api_latency_ms=5.091` (реальний perf_counter на мережевому виклику); health
`200` без токена, захищений `401`; dev-HTML від vite містить ослаблений CSP
(`script-src 'self' 'unsafe-inline'`, `ws://127.0.0.1:5173`) — плагін працює.

**Не перевірено (чесно):** реальний запуск `.bat`/Electron на Windows 11 — UNVERIFIED до підтвердження користувачем; браузерний рендер/HMR у GUI-середовищі — UNVERIFIED (конфігурація CSP верифікована curl + тестами); живі котирування Binance — BLOCKED у sandbox; Етапи 03+ (фінансове ядро, risk, ML) — NOT_STARTED, аудит-фікси їх не стосуються.

## Сесія 3 — 2026-12-22 (усунення знахідок аудиту раунду 4)

Джерело завдання: незалежний аудит (`AUDIT_REPORT.md`, 2026-12-22, sandbox `/tmp/cai-audit`), HEAD `3a63dad`. Вердикт: **PASS WITH WARNINGS** для етапів 00–02; 21 знахідка AUD-01…AUD-21 + 8 потенційних P-01…P-08; повний V3.0 не прийнято (етапи 03–24 чесно NOT_STARTED).

### Що зроблено (гейт §9: HIGH → решта)
1. **AUD-01 (HIGH):** парсери `book_ticker`/`ticker_24hr` звіряють `symbol` із запитаним — чужий символ → `BinanceDataError` → відмова гейта + `rejected_quotes`.
2. **AUD-02 (HIGH):** `dev-live-token` видалено з `START.bat`/`start.sh`; токен = `secrets.token_urlsafe(32)` **на кожен запуск**, лише через env, без логування; статичний охоронний тест.
3. **AUD-03 (HIGH):** `validate_setting()` — єдине джерело правил для `_load`/`update`/lifespan: явний відмов від `bool`, `isfinite`, діапазон `[1,3600]`, типи; пошкоджений `settings.json` не вбиває старт.
4. **AUD-04/05:** `klines` повністю під контролем `BinanceDataError` (→502, не 500); NaN/Inf/від'ємні — відмова; `compute_spread` перевіряє `is_finite()` перед порівняннями; `rejected_quotes` росте і на malformed.
5. **AUD-06:** event-time за величиною (s/ms/µs → мс); 0/дробові/bool/ns → відмова.
6. **AUD-08/09:** `python -m app` біндить `Settings.host/port` (тест); лог старту без хибного `port=`; `setup_logging` ідемпотентний; лінивий `app` (PEP-562) — імпорт модуля не чіпає data dir.
7. **AUD-10:** `pricesFresh` у store → таблиця/деталі «Зв'язку немає» при замерзлих цінах; графік — нотатка «дані застарілі» після 3 невдалих оновлень.
8. **AUD-11:** свічки віддають `fetched_at_ms`, `last_is_closed`, `close_time_ms`.
9. **AUD-12/13:** `docs/evidence/BINANCE-007-2026-12-21-userpc.md`; `limitations` заповнено для SEC-001/002/BINANCE-007/DATA-001 (+охоронний тест); README_UA без суперечності UNVERIFIED; KI-14 (гранулярність матриці).
10. **AUD-14:** `Retry-After` на 429/418 → `BinanceAPIError.retry_after` → стрім чекає `max(backoff, retry_after)`; PUT `<1 с` → 400; `bool` → 4xx; вага `X-MBX-USED-WEIGHT` логується.
11. **AUD-15/16:** «Затримка API» з ендпойнтом; символ/інтервал персистуються у store, помилка PUT — у статусбарі.
12. **AUD-17:** DevTools лише `CAI_DEVTOOLS=1`; вікна/зовнішні лінки — deny-all (без `openExternal`).
13. **AUD-18/19:** `httpx`/`uvicorn.access` → WARNING; конвертер логів `gmtime(record.created)`; диск на томі `data_dir`; CPU з інтервалом 0.1 с.
14. **P-02/P-07:** тести відмови `file:`/`data:`; `start.sh` trap вбиває обидві дитини.
15. **ADR-008/009/010** у `DECISIONS.md` (mid-спред, receive-time свіжість, Decimal/Number).

### Фактичні результати тестів (сесія 3)
| Команда | Результат |
|---|---|
| `backend: python -m pytest -q` | **143 passed** (було 80) |
| `frontend: tsc --noEmit` | **0 помилок** (strict) |
| `frontend: vitest run` | **31 passed** (було 24) |
| `desktop: tsc --noEmit` | **0 помилок** |
| `desktop: npm test` (node --test) | **14 passed** (було 13) |
| `scripts/run_tests.sh` | ALL TESTS PASSED |

**Живі перевірки (2026-12-22, ПК користувача):** три послідовні зломи
`START.bat` на Windows 11 відтворено за звітами користувача і виправлено:
(1) `for /f` з вкладеними лапками → `'python.exe" -c "import' is not
recognized`; (2) temp-file + `set /p` → `The syntax of the command is
incorrect` → генерація винесена в `scripts/gen_token.py`, читання через
`for /f` по самому файлу (жодного розбору лапок cmd); (3) конвертер логів
AUD-18 отримував float замість record → `AttributeError: 'float' object
has no attribute 'created'` на кожен запис → `fmt.converter = time.gmtime`
(живий emit: `…Z | INFO | …`, без Logging error). **ПІДТВЕРДЖЕНО
користувачем (2026-12-22):** `START.bat` → токен без помилок →
`[OK] Backend` → vite → **браузер відкривається сам** («відкрилось у
браузері»).

**Підтверджено додатково (2026-12-22):** консоль браузера F12 порожня
(єдина помилка була favicon → `73f5cfe`); лог backend після фіксу
конвертера — чисті UTC-рядки без `AttributeError`.

**Електронне вікно (2026-12-22, 19:55):** `RUN_ELECTRON.bat` → вікно
рендерить повний UI (ринкові дані 5 символів, системні метрики, тікер
«ПІДКЛЮЧЕНО») — скриншот користувача; fallback `did-fail-load` →
`frontend/dist` підтверджено в живому запуску, лог backend чистий.
Той запуск ішов на коді до `9dcefaa`: попередження
`ERR_CONNECTION_REFUSED` (vite вимкнено) і `data_dir=Roaming\Electron` —
обидва виправлені в `9dcefaa` (`.catch` зі зрозумілим рядком + спільний
каталог даних зі START.bat). Рядок Chromium
`blink.mojom.WidgetHost … Message 0 rejected` — нешкідливий шум
внутрішнього процесу, не наша помилка.

**Захист від застарілої збірки (`d670820`) — підтверджено живцем
(2026-12-22, 20:19):** запуск після pull без BUILD одразу показав
`[!] УВАГА: джерело новіше за зібрані файли - запустіть scripts\BUILD.bat`.
Той самий запуск підтвердив живий ринковий потік: тікер «4 с тому»,
«Binance: Підключено», «Binance-потік: Підключено» (попереднє «Дані
затрималися» — лише прогрівання старту).

**Запуск 22.12 18:30Z (код після `9dcefaa`, збірка свіжа):**
`data_dir=CryptoAIScalperPro` ✅, fallback відпрацював, **вікно показувало
UI — підтверджено користувачем («показувало»)**. Залишалися два
артефакти: внутрішнє попередження Electron `Failed to load URL` (не
прибирається `.catch` — друкується самим Electron) і `ERR_ABORTED (-3)`
від retry-навігації; обидва безпечні (UI рендерився), виправлені в
`05ccd06` (проба dev-сервера перед loadURL).

**Фінальне підтвердження (2026-12-22, 19:24Z, код `05ccd06` + збірка):**
лог RUN_ELECTRON ідеальний — `[main] dev UI 127.0.0.1:5173 недоступний —
fallback на frontend/dist (vite не запущено)` + `data_dir=CryptoAIScalperPro`,
без `Failed to load URL`, без `ERR_ABORTED`, без `[!] УВАГА`. **KI-02 /
SYS-016 ЗАКРИТО** (вікно: скриншот 19:55 + «показувало»).

**Графік самооновлення — ПІДТВЕРДЖЕНО (2026-12-22): «дихає»** (крок 4
NEXT_TASK закрито — усі підтвердження ПК отримано).

**Пакування (2026-12-22, рішення користувача «переходимо до пакування»):**
тестовий Windows Installer за вимогою спеці (§62: перша тестова збірка
після етапу 02/03 — виконано). Зроблено: `desktop/package.json`
build-секція (electron-builder + NSIS, per-user, вибір папки,
`runAfterFinish=false` — спочатку `SETUP_TARGET.bat`), extraResources
(`frontend/dist`, `backend` без `.venv`/`tests`/`logs`, `scripts`),
іконка `desktop/build/icon.ico` (256/48/32/16 BMP, QA-перегляд),
`BUILD.bat` крок 3 замінено з заглушки на реальний
`npx electron-builder --win nsis`, `scripts/SETUP_TARGET.bat`
(venv + requirements без Node), `installer/README.md` (структура §60),
`main.ts`: `builtIndexHtml` шукає і dev-, і packaged-розкладку
(`resources/frontend/dist`), охоронний тест
`test_packaging_electron_builder_config`, `dist-electron/` у `.gitignore`.

**Спроба 1 збірки на ПК (2026-12-22, ~21:00):** кроки 1–2 ✓; electron-builder
25.1.8 запустився, завантажив Electron 33.4.11 (13 с), редагував exe — і
впав на розпакуванні `winCodeSign-2.6.0.7z`: `Cannot create symbolic link
(A required privilege is not held by the client)` — macOS-символи в
архіві, Windows без «Режиму розробника» права не має. Відома особливість
electron-builder + Windows (підтверджено пошуком), НЕ наш код. Фікс для
користувача: увімкнути Developer Mode → очистити кеш → BUILD; варіанти
задокументовано в `installer/README.md`.

**Збірка НА ПК ПРОЙШЛА (2026-12-22, ~21:00):** `dist-electron` створено
(користувач увімкнув «Режим розробника» — симптом symlink зник).
Побажання: флешка → відповідь `win-unpacked` (portable-папка, документація
у NEXT_TASK); українська → `installerLanguages: ["uk_UA"]` + `language:
1058` (uk_UA у бандлі electron-builder, LCID підтверджено в langs.js);
«жахлива картинка» → `desktop/build/installerSidebar.bmp` 164×314
(брендований банер вітання/завершення замість `nsis3-metro.bmp`,
QA-перегляд 256→164×314). Тест розширено (uk + розміри BMP).

**Зворотний зв'язок 3 (2026-12-23):** (а) авто-підготовка першого запуску —
`bootstrapBackend()` у `main.ts` (діалог «Перший запуск» → python-проба
≥3.11 з відкиданням WindowsApps-аліасу → `venv` → `pip install -r`);
відсутній Python / помилка / скасування — чесні діалоги, `SETUP_TARGET.bat`
як ручний фолбек; (б) `desktop/build/installer.nsh` → `ManifestDPIAware
true` (HiDPI: «якість піксельна»); (в) мова `uk_UA` — конфіг у `194517b`,
**очікуємо перезбірку**: якщо візард англійський і після свіжого архіву —
просимо дату exe + лог (ймовірно, запущено старий інсталятор).

**Не перевірено (чесно):** збірка та встановлення інсталятора на Windows —
UNVERIFIED до звіту користувача (у sandbox немає NSIS/wine — збірку
виконує користувач); етапи 04+ — NOT_STARTED (гейт на «починай» знято
користувачем «ідем далі подовжуй роботу» → Етап 03 виконано, див. нижче).

---

## Етап 03 — Фінансовий журнал: TESTED (2026-12-23)

**Критерій ROADMAP виконано:** `python -m pytest -k "ledger or idempotency"`
→ **20 passed** — (1) баланс повністю відновлюється із журналу
(`balances()` = прогін `ledger_postings`; reopen-тест і незалежний
інкрементальний облік у тесті збігаються); (2) дублікати (idempotency)
не змінюють баланс (повтор ключа → оригінальний `transaction_id`,
`created=False`, нуль нових рядків).

**Що зроблено:**
- `backend/app/financial_ledger/`: `accounts.py` (план рахунків 11/11 зі
  спеки §15), `models.py` (Decimal-правила: float заборонено, 8/12 dp,
  HALF_UP, value>0, одна valuation currency), `store.py` (stdlib sqlite3 +
  WAL, append-only тригери, `BEGIN IMMEDIATE`, авто-звірка після кожної
  операції + на старті, лок із `ledger_reconciliation_failure.json` +
  `logger.critical` — без прихованого виправлення), `errors.py`.
- Тести `backend/tests/test_ledger.py` — 20 (обидва критерії + L0/L1/L2,
  округлення, append-only, атомарний rollback, CORRECTION, лок при
  тампінгу).
- Документація: `docs/financial/FINANCIAL_LEDGER.md` (рахунки, схема,
  правила округлення, звірка/відновлення, чесний «відкладено»).
- Статуси: `requirements.csv` LEDGER-001 → TESTED; `REQUIREMENTS_MATRIX.md`
  рядок + зведення (TESTED 17→18, NOT_STARTED 11→10 — охоронний тест
  `test_matrix_summary_matches_requirements_csv` зелений); ROADMAP Етап 03
  → TESTED.

**Технічне рішення:** `sqlite3` (stdlib) замість SQLAlchemy — журналу
міграції не потрібні, а новий пакет зламав би наявні venv користувачів
(оновлення лише при першому встановленні); жодних нових залежностей.
HTTP API журналу — Етап 05 (`wallets`).

**Не перевірено (чесно):** жоден баланс ще не звірено з реальною біржею
(реконсиляція з Binance — етап 05); funding/margin/realized_pnl
рухи — етап 16 (рахунки вже в плані); поведінка при виростанні журналу
(checkpoint-баланси не потрібні поки O(n) прогін швидкий).

---

## Етап 04 — BNB Fee Engine + Golden Tests: TESTED (2026-12-23)

**Критерій ROADMAP виконано:** `python -m pytest -k "golden or fee or bnb"`
→ **21 passed** — Golden Financial Tests 01–09 (спека §18) з
**незалежними** очікуваними значеннями (кожне — Decimal-літерал зі спеки,
нічого не обчислюється тією функцією, що тестується).

**Що зроблено:**
- `backend/app/fee_engine/`: `schedule.py` — умовні тарифи SPOT/FUTURES
  (0.1/0.1 зі знижкою 25 %; 0.02/0.05 зі знижкою 10 %) + повний набір
  метаданих спеки §17 (джерело, дата перевірки, VIP, ринок, символ,
  maker/taker, знижка, період, статус перевірки); пріоритет резолву:
  пара > промо > VIP; `engine.py` — розрахунок на кожен Fill за формулами
  спеки (`fee_without`, `fee_with = eligible×(1−d)+non_disc`,
  `bnb = fee/price`), округлення 8 dp HALF_UP, резервна модель оплати
  при нестачі BNB (без від'ємного балансу, попередження, опційний
  блок), `FeeStats` з усіма пунктами «окремо показувати», хелпери
  `break_even_price` / `funding_fee` (без BNB-знижки) /
  `fee_in_received_asset`.
- Тести `backend/tests/test_golden_fee.py` — 19 + 2 ledger-тести = 21:
  golden 01–09; часткові філи, вичерпання BNB, комісія в отриманому
  активі, нульова комісія, maker rebate, funding L/S, округлення
  (HALF_UP підтверджено на 0.002499975 → 0.00249998), метадані/
  пріоритети/періоди тарифів, внутрішній переказ + відновлення журналу.
- Документи: `docs/financial/FEE_MODEL.md`, `BNB_ACCOUNTING.md`,
  `GOLDEN_TEST_CASES.md` (таблиця 01–09 + чесна мапа «додаткових
  тестів»: довго/коротко/часткове закриття → Етап 15; маржа/ліквідації →
  Етап 16).
- Статуси: `requirements.csv` FEE-001 → TESTED; матриця перерахована
  (TESTED 18→19, NOT_STARTED 10→9 — охоронний тест зелений); ROADMAP
  Етап 04 → TESTED.

**Технічні рішення:** `float` заборонений і тут (str/Decimal); роль
maker/taker — вхід виконання (Limit ≠ Maker); futures-комісія від
номіналу виконання; funding ніколи не знижується BNB; персистентність
тарифів і гаманця BNB — Етап 05+ (зараз стан у пам'яті, контракт
відокремлений).

**Не перевірено (чесно):** ставки не звірені з офіційними тарифами
Binance (`verification_status: manual` — спека дозволяє ручне введення);
автоблок нових входів при вичерпанні BNB — лише попередження в
`warnings`, застосування блоку за Етапами 06; Long/Short/маржа/
ліквідації — тести відкладені на Етапи 15/16.

---

## Етап 05 — Spot Wallet + базовий Paper Trading: TESTED (2026-12-23)

**Критерій ROADMAP виконано:** `python -m pytest -k "wallet or paper or
order"` → **23 passed** — повний цикл Market/Limit/Partial Fill
коректно змінює баланс і журнал
(`test_paper_market_full_cycle_balance_and_journal`: BUY 0.01@60000 →
SELL лімітка 61000 → філ; доступні 1008.79, fees 1.21, realized +10,
Σ USDT по журналу = 0, нове відкриття відтворює той самий стан).

**Що зроблено:**
- `backend/app/wallets/`: `registry.py` — експерименти (пресети
  100/500/1000, довільний баланс, стартовий BNB вимагає ціну →
  `initial_capital` з резервом; архівування; **скидання з
  підтвердженням** = новий експеримент, старий журнал недоторканий);
  `wallet.py` — операції суто через транзакції (topup/withdraw/
  переказ/BNB-кукупівля-продаж з собівартістю), `cost_basis()` —
  повний прогін журналу; `metrics.py` — усі метрики §16 (equity, ROI,
  realized зі знаковим інверсією, unrealized, fees/funding, drawdown
  по явних позначках equity); `compose.py` — спільні ліги buy/sell для
  гаманця й trading engine (єдиний код собівартості).
- `backend/app/paper_trading/`: `models.py` — формальний цикл §20
  (11 станів, `ALLOWED_TRANSITIONS`, неможливі переходи → error,
  fill-vs-cancel: філ у CANCEL_PENDING виграє), `engine.py` — Market
  (миттєвий філ проти наданої ліквідності, частковий → залишок
  відкритий), Limit (**без виконання від дотику**), `process_fill`
  (правила ціни, достатність до запису, **fill+fee одним
  `post_many`-пакетом**), cancel/expire/history, унікальні fill-id з
  посиланнями на транзакції.
- Комісії: `fee_engine.plan_payment` (чищення: `FeeEngine.pay` тепер
  делегує туди — одне джерело правил §17); BNB-шлях читає **резерв із
  журналу**, не з внутрішнього стану FeeEngine. `FEE` додано до
  L2-винятків фінансового журналу (комісія в іншому активі).
- Тести `test_wallet_paper.py` — 22: пресети/валидація, топ-ап ≠
  прибуток, зняття ≠ збиток, переказ без створення капіталу, BNB
  round-trip (+50 realized), архів/скидання, метрики+просадка,
  собівартість при переказі, повний цикл (критерій), лімітка без
  дотику, частковий філ+скасування, неможливі переходи, унікальні
  філи, fill-vs-cancel, BNB-оплата комісії, fallback-попередження,
  нестача коштів без запису, продаж без утримання, REJECTED-стан,
  EXPIRED, історія.
- Документи: `docs/trading/ORDER_LIFECYCLE.md` (цикл + **документована
  модель черги**: спрощена симуляція, не позиція Binance), `docs/
  financial/WALLET_MODEL.md`; `FINANCIAL_LEDGER.md` §5 доповнено
  FEE-винятком.
- Статуси: WALLET-001 + PAPER-001 → TESTED; матриця (TESTED 19→21,
  NOT_STARTED 9→7 — охоронний тест зелений); ROADMAP Етап 05 → TESTED.

**Технічні рішення:** експеримент = окремий `ledger.db` (append-only
поважається: скидання не видаляє історію); ринковий ордер без прихованого
IOC (залишок — для ручного продовження); Maker/Taker — вхід філу;
стоп-ордери/TP/SL/futures — Етапи 06/15/16.

**Не перевірено (чесно):** сценарії з реальним книжковим потоком
(Bid/Ask/спред/прослизання/затримка/глибина) — підхід «ціна від
викликача», моделі відкладені; UI/API експериментів — після IPC-шару;
автоматичні позначки equity — зараз явні; поведінка при конкурентному
доступі з кількох процесів — SQLite-лок не тестувався поза
однопотоковими тестами.
