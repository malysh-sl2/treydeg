# CHANGELOG.md

Формат: [Keep a Changelog](https://keepachangelog.com/uk-UA/1.1.0/). Дати — у місцевому часовому поясі.

## [0.1.0-dev] — 2026-12-23 (Етап 05: Spot Wallet + базовий Paper Trading)

### Зроблено
1. **`backend/app/wallets/`** — спека §16: реєстр експериментів (пресети 100/500/1000, довільний баланс, стартовий BNB з ціною → `initial_capital` включає резерв; архівування; **скидання з підтвердженням** — новий рахунок, старий журнал недоторканий; **кожен експеримент = власний `ledger.db`**), операції суто транзакціями журналу (topup=DEPOSIT ≠ прибуток, withdraw=WITHDRAWAL ≠ збиток, внутрішній переказ не створює капіталу, віртуальна купівля/продаж BNB зі собівартістю), `cost_basis()` повним прогоном журналу, метрики §16 (`PortfolioSummary`: equity, realized зі знаком «прибуток +», unrealized, fees, funding, net, ROI, drawdown по явних позначках).
2. **`backend/app/paper_trading/`** — спека §20: формальний життєвий цикл (CREATED…EXPIRED, `ALLOWED_TRANSITIONS`, неможливі переходи → `OrderStateError`, конкурування fill/cancel: **філ у CANCEL_PENDING виграє**), Market (виконання проти наданої ліквідності, часткове → залишок відкритий), Limit (**не виконується від дотику ціни**), `process_fill` (правила ціни лімітки, достатність коштів **до** запису, **fill + fee одним атомарним пакетом** `post_many`), унікальні fill-id з `fill_tx_id`/`fee_tx_id`, cancel/expire/history.
3. **Спільна інтеграція:** `fee_engine.plan_payment()` (тепер єдине джерело правил §17 і для `FeeEngine.pay`, і для paper engine; BNB-резерв читається **з журналу**); `wallets.compose` — єдині ліги buy/sell для гаманця та торгівлі; **`FEE` приєднав до L2-винятків** журналу (комісія в іншому активі), `FINANCIAL_LEDGER.md` §5 оновлено.
4. **Тести `backend/tests/test_wallet_paper.py` (22):** `python -m pytest -k "wallet or paper or order"` → **23 passed** — критерій-тест повного циклу (баланс/журнал/ΣUSDT=0/reopen), пресети та валидація, топ-ап/зняття/переказ-гарантії, BNB round-trip (+50 realized), архів/скидання, метрики+просадка, лімітка без дотику, частковий філ+скасування, неможливі переходи, унікальні філи, fill-vs-cancel, BNB-оплата комісії, fallback-попередження, нестача коштів без запису, REJECTED/EXPIRED/історія.
5. **Документи:** `docs/trading/ORDER_LIFECYCLE.md` (життєвий цикл + **документована модель черги лімітних ордерів**: спрощена симуляція, не позиція в черзі Binance; обсяг Етапу 05 vs відкладене), `docs/financial/WALLET_MODEL.md`.
6. **Статуси за доказами:** `requirements.csv` WALLET-001 + PAPER-001 → TESTED; `REQUIREMENTS_MATRIX.md` (рядки + зведення: TESTED 19→21, NOT_STARTED 9→7); ROADMAP Етап 05 → TESTED; PROGRESS/NEXT_TASK.

## [0.1.0-dev] — 2026-12-23 (Етап 04: BNB Fee Engine + Golden Tests)

### Зроблено
1. **`backend/app/fee_engine/`** — обов'язковий модуль спеки §17: `schedule.py` (умовні редаговані тарифи SPOT/FUTURES з повними метаданими: джерело, дата перевірки, VIP, ринок, символ, maker/taker, знижка, період застосування, статус перевірки; пріоритет: конкретна пара > акційний тариф > VIP), `engine.py` (комісія на **кожен Fill** за формулами спеки: `fee_without = notional×rate`, `fee_with = eligible×(1−d)+non_disc`, `bnb = fee_with/price`; округлення 8 dp `ROUND_HALF_UP`; роль maker/taker — вхід виконання, Limit ≠ Maker автоматично; futures від номіналу виконання; резервна модель при нестачі BNB: без від'ємного балансу → списання з quote без знижки + перерахунок + попередження + опційний блок; `FeeStats` — усі пункти «окремо показувати»), `errors.py`.
2. **Хелпери:** `break_even_price` (golden 09), `funding_fee` (ніколи не знижується BNB, LONG платить / SHORT отримує), `fee_in_received_asset` (комісія в отриманому Spot-активі).
3. **Тести `backend/tests/test_golden_fee.py` (19) + 2 ledger = 21:** `python -m pytest -k "golden or fee or bnb"` → **21 passed** — Golden Tests 01–09 з незалежними Decimal-літералами (спека §18) + часткові філи, вичерпання BNB, нульова комісія, maker rebate, funding обох напрямків, округлення HALF_UP, метадані/пріоритети/періоди, внутрішній переказ і відновлення журналу.
4. **Документи:** `docs/financial/FEE_MODEL.md`, `BNB_ACCOUNTING.md`, `GOLDEN_TEST_CASES.md` (таблиця 01–09; чесна мапа відкладеного: Long/Short/часткове закриття → Етап 15, маржа/ліквідації → Етап 16).
5. **Статуси за доказами:** `requirements.csv` FEE-001 → TESTED; `REQUIREMENTS_MATRIX.md` (рядок FEE + зведення: TESTED 18→19, NOT_STARTED 10→9); ROADMAP Етап 04 → TESTED; PROGRESS/NEXT_TASK.

## [0.1.0-dev] — 2026-12-23 (Етап 03: фінансовий журнал подвійного запису)

### Зроблено
1. **`backend/app/financial_ledger/`** — пакет журналу (спека §15): `accounts.py` (план рахунків: available, blocked, crypto, bnb, fees, funding, margin, realized_pnl, external_deposit, external_withdrawal, internal_transfer), `models.py` (`TransactionDraft`/`Posting`, `Decimal`-правила: `float` заборонено, quantity ≤ 8 dp, rate ≤ 12 dp, value = quantity × rate → 8 dp `ROUND_HALF_UP`, відхилення «value → 0», пара fee-полів), `store.py` (stdlib `sqlite3` + WAL, append-only тригери `RAISE(ABORT)`, `BEGIN IMMEDIATE` → атомарність, `idempotency_key` UNIQUE → дублікат повертає оригінал **без запису**, баланс = прогін журналу, авто-звірка після кожної операції та на старті), `errors.py`.
2. **Процедура розбіжності (спека §15):** лок нових записів (`LedgerLockedError`) → діагностика `ledger_reconciliation_failure.json` → `logger.critical` → `LedgerReconciliationError`; баланс **ніколи** не виправляється мовчки; відновлення — документована процедура стоп → бекап/відкат журналу → рестарт → стартова звірка.
3. **Тести `backend/tests/test_ledger.py` (20):** `python -m pytest -k "ledger or idempotency"` → **20 passed** — обидва критерії етапу: баланс відновлюється із журналу (у т.ч. reopen), дублікати не змінюють баланс; плюс L0/L1/L2, округлення, append-only, атомарний rollback, коригувальна операція, лок при тампінгу.
4. **`docs/financial/FINANCIAL_LEDGER.md`** — документація етапу: план рахунків, схема, правила округлення, балансові правила, ідемпотентність, звірка та відновлення, чесний список відкладеного (HTTP API — Етап 05; funding/margin — Етап 16; checkpoint-баланси — при зростанні журналу).
5. **Статуси за доказами:** `requirements.csv` LEDGER-001 → TESTED (файли/тести/критерій); `REQUIREMENTS_MATRIX.md` — рядок LEDGER + зведення перераховано (TESTED 17→18, NOT_STARTED 11→10); ROADMAP Етап 03 → TESTED; PROGRESS/NEXT_TASK.

### Технічне рішення
- **`sqlite3` (stdlib), не SQLAlchemy:** журналу міграції не потрібні (append-only), а новий пакет у `requirements.txt` зламав би наявні `venv` користувачів, які оновлюються лише при першому встановленні. SQLAlchemy/Alembic — з першим модулем, що потребує міграцій (Етап 05+). **Жодних нових залежностей.**

## [0.1.0-dev] — 2026-12-22 (пакування: тестовий Windows Installer)

### Зроблено
1. **Electron Builder + NSIS** (`desktop/package.json`, секція `build`): `appId=com.cryptoaiscalperpro.desktop`, per-user інсталятор з вибором папки, `runAfterFinish=false` (спочатку `SETUP_TARGET.bat` — backend-venv ще не існує), артефакт `dist-electron\CryptoAIScalperPro-Setup-${version}.exe`. `extraResources`: `frontend/dist`, `backend` (без `.venv`/`tests`/`logs`/`__pycache__`), `scripts`.
2. **Іконка** `desktop/build/icon.ico` — 256/48/32/16, BMP-формат, палітра бренду (темне тло, сітка, три свічки), QA-перегляд 256px.
3. **`BUILD.bat` крок 3/3** — реальний `npx electron-builder --win nsis` замість заглушки «[У РОЗРОБЦІ]»; при першому запуску доустановлює `electron-builder` з `package.json`.
4. **`scripts/SETUP_TARGET.bat`** — одноразова підготовка цільового ПК: `python -m venv backend\.venv` + `pip install -r backend\requirements.txt`, Node.js не потрібен (вимога: Python 3.11+).
5. **`main.ts`**: `builtIndexHtml` тепер шукає і dev-розкладку (`../../frontend/dist` від `dist/`), і packaged (`resources/frontend/dist`) — UI знаходиться в обох випадках.
6. **`installer/README.md`** — структура каталогу за спеці §60; чесний перелік того, що лишилося на етап 24 (автозапуск backend, версіоновані оновлення, мова NSIS, іконка вікна).
7. Охоронний тест `test_packaging_electron_builder_config` (repo 14/14); `dist-electron/` додано до `.gitignore`.

8. **Виправлення після першого запуску на ПК (звіт користувача 2026-12-22):** крок 3 переписано через `goto` — `)` у тексті `echo` **всередині** `if (...)` закривав блок достроково (`... was unexpected at this time.`); у `FIX_ELECTRON.bat` екрановано дужки в `require('electron')` (той самий патерн, error-шлях). Правило: у `.bat` жодна `echo` усередині блоку не містить `(` / `)` без `^`.
9. **Після спроби збірки на ПК:** `author` у `desktop/package.json` (прибрано попередження electron-builder); `installer/README.md` → розділ Troubleshooting для `Cannot create symbolic link` (Режим розробника / адміністратор / ручний кеш `winCodeSign-2.6.0`).
10. **Побажання користувача після першої збірки `dist-electron`:** `nsis.installerLanguages: ["uk_UA"]` + `language: "1058"` — інсталятор українською (uk_UA є в бандлі electron-builder); брендована `desktop/build/installerSidebar.bmp` 164×314 (темне тло, сітка, три свічки — QA-перегляд) замість потворного за замовчуванням `nsis3-metro.bmp` на сторінках вітання/завершення; флешка-версія = папка `dist-electron\win-unpacked` (задокументовано для користувача).
11. **Авто-підготовка першого запуску (побажання 2026-12-23):** `main.ts` → `bootstrapBackend()`: якщо в packaged-розкладці немає `backend/.venv` (копія `win-unpacked` на флешці / чистий ПК) — діалог «Перший запуск» → сам створює venv і ставить `requirements.txt` (аналог `SETUP_TARGET.bat`; шукає `python`/`py -3` з перевіркою ≥3.11, WindowsApps-аліас відкидається; Python відсутній → чесний діалог і вихід; скасування → UI живе з «Зв'язку немає»). `desktop/build/installer.nsh` → `ManifestDPIAware true` — гострий текст і банер на HiDPI («якість піксельна при установці»). Тести: маркери в main.ts + installer.nsh.

Доказ графіка: **«дихає»** (2026-12-22) — самооновлення свічок підтверджено користувачем; усі підтвердження ПК за етапами 01–02 отримано.

## [0.1.0-dev] — 2026-12-22 (Electron: чистий запуск — KI-02 / SYS-016 закрито)

### Зроблено
1. **Проба dev-сервера перед `loadURL`** (`05ccd06`): коли vite вимкнено, вікно завантажує `frontend/dist` одразу — без внутрішнього попередження Electron `Failed to load URL … ERR_CONNECTION_REFUSED` (його **не** прибирає `.catch` — друкується самим Electron) і без `ERR_ABORTED (-3)` від retry-навігації. У консолі один зрозумілий рядок: `[main] dev UI 127.0.0.1:5173 недоступний — fallback на frontend/dist (vite не запущено)`.
2. **Спільний каталог даних** (`9dcefaa`): Electron-запуск більше не форсить `CAI_DATA_DIR` на `app.getPath('userData')` (у dev це `Roaming\Electron`) — шлях належить python `default_data_dir()`, отже `RUN_ELECTRON.bat` і `START.bat` ділять `Roaming\CryptoAIScalperPro` (`settings.json` + логи).
3. **Захист від застарілої збірки** (`d670820`): `RUN_ELECTRON.bat` порівнює mtime джерела і `dist` і друкує `[!] УВАГА: джерело новіше за зібрані файли — запустіть scripts\BUILD.bat` (перевірено живцем 20:19).
4. **Докази користувача (Windows 11, 2026-12-22):** скриншот 19:55 — вікно рендерить UI («показувало»); фінальний лог 19:24Z — обидва маркери чисті, жодного червоного/англійського рядка → **KI-02 / SYS-016 закрито**.

## [0.1.0-dev] — 2026-12-22 (favicon: 404 у консолі браузера)

### Виправлено
1. **Звіт користувача (F12):** `/favicon.ico` → `404 Not Found` — у `index.html` не було жодного `<link rel="icon">`, а каталогу `frontend/public/` не існувало (браузер сам робить запит `/favicon.ico` без оголошення іконки). Додано `public/favicon.svg` (основна іконка: темне тло + три свічки бренду, палітра `--bg-card`/`--buy`/`--sell`) і згенерований `favicon.ico` (32×32 + 16×16, 32 bpp, з прозорими кутами); обидва оголошені в `index.html` **відносними** шляхами (`base: './'` — працює і в dev, і в Electron `file://`). CSP (`img-src 'self' data:`) пропускає обидва.
2. Тести: `csp.test.ts` (оголошення в HTML) + `test_repo_consistency.py` (файли існують і не порожні). Живий доказ на dev-сервері: `GET /favicon.ico` → **200 `image/x-icon`** (5430 Б), `GET /favicon.svg` → 200.

## [0.1.0-dev] — 2026-12-22 (audit round-4: виправлення знахідок)

Незалежний аудит (`AUDIT_REPORT.md`, 2026-12-22): **PASS WITH WARNINGS** для
етапів 00–02; повний V3.0 не прийнято (етапи 03–24 чесно NOT_STARTED).
Виправлено всі кодові знахідки AUD-01…AUD-21 + потенційні P-02/P-07.

### Виправлено (HIGH — блокери перед етапом 03)
1. **AUD-01:** `book_ticker`/`ticker_24hr` тепер звіряють `symbol` у відповіді із запитаним — чужий символ відхиляється (`BinanceDataError`), ніколи не публікується під запитаним ключем; лічильник `rejected_quotes` росте.
2. **AUD-02:** літеральний `dev-live-token` видалено з `START.bat`/`start.sh` — токен генерується **на кожен запуск** (`secrets.token_urlsafe(32)`) і передається backend'у та vite лише через середовище (ніколи не логується). Статичний тест фіксує відсутність літерала.
3. **AUD-03:** єдина функція `validate_setting()` для `_load` + `update` + lifespan: bool явно відхиляється (`True → 1.0` більше не проходить), `math.isfinite`, діапазон `[1, 3600]`, типи рядків; пошкоджений `settings.json` більше не може вбити старт (`float("abc")`/NaN).

### Виправлено (MEDIUM/LOW)
4. **AUD-04:** `klines` — кожен рядок перевіряється (форма, числа, `is_finite`); `IndexError`/`InvalidOperation` більше не виливаються в 500/NaN — усе як `BinanceDataError` → **502**.
5. **AUD-05:** NaN/Inf/від'ємні ціни та кількості відхиляються в парсерах; `compute_spread` перевіряє `is_finite()` **перед** порівняннями (NaN-порівняння Decimal кидають `InvalidOperation`); відхилення рахуються в `rejected_quotes`.
6. **AUD-06:** час подій за величиною: с (<10¹¹) → мс, мс (<10¹⁴) → як є, мкс (<10¹⁷) → ÷1000; `0`, від'ємні, дробові, `bool`, наносекунди/сміття → відмова (раніше µs/ns проходили як «мс»).
7. **AUD-07/20/21:** обмеження зафіксовано у `requirements.csv` (BINANCE-007, SEC-001/002, DATA-001) + `DECISIONS.md` ADR-008 (mid-знаменник спреду), ADR-009 (receive-time свіжість), ADR-010 (Decimal/Number конвенції).
8. **AUD-08:** додано `backend/app/__main__.py` — `python -m app` біндить `Settings.host/port` (127.0.0.1) явним аргументом; неправдивий `port=%d` прибрано з логу старту (uvicorn друкує реальний порт).
9. **AUD-09:** `setup_logging` ідемпотентний (один RotatingFileHandler замість накопичення); модуль `app.main` більше не створює app при імпорті (лінивий PEP-562 `__getattr__`).
10. **AUD-10:** store має `pricesFresh` — коли останній полінг цін не отримав жодної відповіді, таблиця/деталі показують «Зв'язку немає» замість замороженого «Підключено», вік — «—»; графік після **3** невдалих фонових оновлень додає нотатку «дані застарілі» (одна невдача — мовчки, як і раніше).
11. **AUD-11:** відповідь свічок містить `fetched_at_ms`, `last_is_closed` (bool|None) і `close_time_ms` кожного рядка — UI відрізняє формувальну свічку від фінальної.
12. **AUD-12:** артефакт доказу `docs/evidence/BINANCE-007-2026-12-21-userpc.md` (USER PROVIDED, межі чесно описані); `README_UA` більше не суперечить матриці щодо UNVERIFIED; лічильники тестів оновлено; статичний тест вимагає заповнених `limitations` для SEC-001/002/BINANCE-007/DATA-001.
13. **AUD-13:** KI-14 — «генерується з CSV» правда лише для зведення 00–02 (гранулярність матриці).
14. **AUD-14:** PUT `poll/stale < 1 с` → **400** (раніше 200+мовчазний default); `bool` → 4xx; `Retry-After` на 429/418 читається в `BinanceAPIError.retry_after`, стрім чекає `max(backoff, retry_after)`; логування `X-MBX-USED-WEIGHT`.
15. **AUD-15:** «Затримка API» підписана ендпойнтом (`12.5 мс (/api/v3/ticker/24hr)`), поле `api_latency_endpoint` у `/api/system/status`.
16. **AUD-16:** вибір символу та інтервалу тепер **персистуються через store** (`PUT default_symbol/default_interval`), помилка PUT показується у статусбарі (`⚠ Не вдалося зберегти…`), а не ковтається.
17. **AUD-17:** Electron DevTools лише за `CAI_DEVTOOLS=1` у dev; `setWindowOpenHandler` — deny-all без зовнішніх відкриттів (прибрано `shell.openExternal`).
18. **AUD-18:** `httpx`/`httpxcore`/`uvicorn.access` → WARNING (стіна логів при старті); конвертер логів — `gmtime(record.created)`.
19. **AUD-19:** диск рахується на томі `data_dir` (не завжди `/`); CPU — інтервальне вимірювання (0.1 с), не артефакт «0.0% після старту».
20. **P-02:** тести відмови `file:`/`data:` навігації + коментар щодо програмних `loadFile`/`loadURL`.
21. **P-07:** `start.sh` trap тепер вбиває і backend, і vite (сирота-`vite` більше не тримає 5173).

### Тести (фактичні після раунду-4)
- backend: **143** (було 80) — новий `test_round4_audit.py` (AUD-01/03/04/05/06/08/09/11/14/15/19) + розширений `test_repo_consistency.py` (AUD-02/12).
- frontend: **31** (було 24) — `store.test.ts` (AUD-10/16), свіжий статус таблиці (AUD-10), нотатка графіка (AUD-10), підпис затримки (AUD-15).
- desktop: **14** (було 13) — deny `file:`/`data:` (P-02) + статичні AUD-17.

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

## [0.1.0-dev] — 2026-12-21 (аудит-фікси, раунд 3 — AUD3)

### Виправлено
- **AUD3-001:** `SYS-011` мав несформований рядок CSV (12 із 13 полів) і посилання на неіснуючий «unit test config» → створено `backend/tests/test_config_loopback.py` (default host `127.0.0.1`, відсутність env-перевизначення, `--host 127.0.0.1` у `main.ts`/`START.bat`/`start.sh`), рядок CSV переписано; охоронний тест `test_repo_consistency.py` тепер вимагає 13 полів у **кожному** рядку (виправлено 34 криві рядки).
- **AUD3-002:** таймінги застосовуються до ЖИВОГО стріму: `MarketDataStream.set_timing()`, виклик із `PUT /api/settings`, застосунок персистованого `settings.json` при старті (пріоритет: env > файл > defaults). Живий доказ: `PUT 10/30` → `system/status` = `10/30` (раніше — розбіжність 10/30 vs 5/5).
- **AUD3-003:** виміряна затримка API: `BinancePublicClient.last_latency_ms` (`perf_counter`), поле `api_latency_ms` у `/api/system/status`, рядок «Затримка API» у `SystemPanel` (SYS-015 LATENCY). Живий показник: `5.091 мс`.
- **AUD3-004:** `README_UA.md`: health — публічний `200` (було помилкове «401»); джерела токена описано чесно (він свідомо не логується; ручний запуск — `CAI_SESSION_TOKEN`/`VITE_SESSION_TOKEN`; `START.bat`/`start.sh` — спільний `dev-live-token`). Сам `START.bat` тепер підставляє обидва токени — раніше UI після ручного/скрипт-запуску отримував невідновлюваний 401.
- **AUD3-005:** `vite.config.ts` → `base: "./"`; build містить відносні `./assets/...` (завантаження через `loadFile` без веб-сервера).
- **AUD3-006:** dev-CSP тепер **явний**: плагін `cai-dev-csp` замінює мету CSP лише в dev (`script-src 'self' 'unsafe-inline'` + `ws://127.0.0.1:5173` у `connect-src`), prod залишається строгим (`script-src 'self'`, рівно 1 зовнішній module-скрипт — modulepreload polyfill вимкнено). Верифіковано: curl dev-HTML + статичний тест `csp.test.ts` + огляд `dist/index.html`.
- **AUD3-007:** `.data/` додано до `.gitignore`.
- **AUD3-008:** `reconnects` рахує відновлення (failure→success), а не ретраї (ретраї — `failed_cycles`).
- **AUD3-009:** статуси `ROADMAP.md` (ЕТАП 01/02) синхронізовано з `PROJECT_STATE.md`: `DONE_PENDING_LIVE_VERIFICATION` замість суперечливого `IN_PROGRESS`.
- **AUD3-010:** кнопка `2h` у `PriceChart.tsx` (бекенд уже підтримує `2h`).
- **AUD3-011:** `StatusBar` не показує «заморожений» «Підключено», коли backend недоступний — чесне «—».
- **AUD3-012:** `scripts/stop_backend.sh` — вузькі pkill-патерни з антисамозбігом (`[u]vicorn app.main:app`, `[b]in/vite`) замість загальних `uvicorn ...`/`vite`.

### Тести (фактично виконано, 2026-12-21)
- backend: **75 passed** (+9 регресійних: config×4, timing×3, reconnects×1, CSV well-formed×1).
- frontend: `tsc --noEmit` 0 помилок; vitest **21 passed** (+9: csp×5, SystemPanel×2, StatusBar×2); build OK (відносні `./assets`, строгий CSP).
- desktop: `tsc --noEmit` 0 помилок; `npm test` **13 passed**; build OK.
- `scripts/run_tests.sh` → **ALL TESTS PASSED**.
- живі перевірки: health `200` без токена; захищений `401` без токена; `PUT 10/30` → `system/status 10/30` → restore `5/5`; `api_latency_ms=5.091`; dev-HTML CSP із `unsafe-inline` + `ws://127.0.0.1:5173`.

### Обмеження (чесно)
- Браузерний рендер/HMR у реальному браузері в sandbox не перевірено (немає GUI): конфігурація CSP верифікована curl + тестами, сам рендер підтверджується на ПК (KI-13).
- `START.bat` із токен-пейрингом перевірено статично + pytest; живий запуск на Windows 11 очікується (KI-06).
- Живі котирування Binance — BLOCKED у sandbox (KI-01); статуси `VERIFIED` для живої Binance не виставлялися.

## [0.1.0-dev] — 2026-12-21 (живі підтвердження + фікс Electron-вікна)

### Змінено
- **BINANCE-007: BLOCKED → VERIFIED** (USER PROVIDED evidence): живий прогін
  на ПК користувача — backend-лог 20:52 Kyiv показує `HTTP/1.1 200 OK` для
  **5/5 символів** (BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT) від
  `api.binance.com`. KI-01 («доступність Binance з мережі UA») — **вирішено**
  для ПК користувача; sandbox-обмеження лишається для самої пісочниці.
  Зведення матриці: VERIFIED 13→14, BLOCKED 2→1 (оновлено, тест валідує).
- **KI-02 оновлено:** вікно Electron на ПК **відкрилось** (бінарник працює),
  але вміст не завантажився (`Failed to load URL`, порожнє вікно).

### Виправлено
- **Порожнє вікно Electron:** `main.ts` у dev-бранжі завантажував лише
  `http://127.0.0.1:5173`; якщо vite-сервер недоступний — вікно лишалось
  чорним. Тепер: **fallback** `did-fail-load` → збірка `frontend/dist` →
  за її відсутності інформативна сторінка українською («Запустіть
  scripts\BUILD.bat або scripts\START.bat») замість порожнього вікна.

### Тести (фактично виконано)
- desktop: `tsc --noEmit` 0; `npm test` **13 passed**; build OK (новий
  `dist/main.js` з fallback).
- backend: `pytest` — включно з новим статичним тестом
  `test_electron_window_has_load_fallback` (наявність `did-fail-load`,
  UA-сторінки помилки, вказівки на BUILD.bat).
- `scripts/run_tests.sh` → ALL TESTS PASSED.

### Обмеження (чесно)
- SYS-016 лишається `BLOCKED`: вікно відкрилось, але рендер вмісту на ПК
  треба підтвердити після повторного запуску (KI-02).
- UI-таблиця з живими цінами окремо не скриншотилась; доказ BINANCE-007 —
  на рівні API (backend-лог200 OK ×5), що й є прийманням вимоги.

## [0.1.0-dev] — 2026-12-21 (живе оновлення графіка)

### Виправлено
- **Графік свічок не оновлювався сам** (звіт користувача: «міняється ціни,
  а графік — тільки коли я міняю 1m→3m»): свічки завантажувались один раз на
  зміну `[symbol, interval]`. Тепер `PriceChart` **тихо перезапитує кожні 3 с**
  (та сама кадентність, що й таблиця цін): фонові оновлення йдуть через
  `series.update()` — **без скидання зуму/прокрутки** (`fitContent` лише при
  першому завантаженні), помилки фонового оновлення не бланкують графік,
  оверлей «Завантаження…» блимає тільки при стартовій зміні символу/TF.

### Тести (фактично виконано)
- frontend: `tsc --noEmit` 0; vitest **24 passed** (+3:
  `pricechart.test` — рефреш кожні 3 с, тихий update без setData,
  стійкість до збою фонового оновлення, рестарт опитування при зміні TF);
  build OK.
- `scripts/run_tests.sh` → ALL TESTS PASSED.

### Підтвердження користувача (2026-12-21)
- Таблиця «РИНКОВІ ДАНІ · BINANCE SPOT» показує **оновлювані ціни** —
  end-to-end (Binance → backend → UI) підтверджено спостереженням.
