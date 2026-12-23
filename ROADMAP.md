# ROADMAP.md — Етапи розробки та критерії приймання

Джерело істини щодо послідовності: `PROJECT_SPEC.md` розділ 62. Цей файл додає **конкретні команди перевірки** та статуси етапів.

Статуси етапів: `NOT_STARTED` / `IN_PROGRESS` / `DONE_PENDING_LIVE_VERIFICATION` / `DONE_VERIFIED` / `BLOCKED`.

---

## ЕТАП 00 — Аудит середовища

**Статус: DONE_VERIFIED (обмежено sandbox; див. обмеження)**

Завдання: перевірити інструменти/обмеження; створити PROJECT_SPEC.md, AGENTS.md, PROJECT_STATE.md, ROADMAP.md, REQUIREMENTS_MATRIX.md (початкова), HARDWARE_PROFILE.md, PROGRESS.md, KNOWN_ISSUES.md, NEXT_TASK.md, CHANGELOG.md, README_UA.md.

Команди перевірки:
```bash
test -f PROJECT_SPEC.md && test -f AGENTS.md && test -f ROADMAP.md && echo OK
grep -c "^[0-9][0-9]\." PROJECT_SPEC.md   # наявність розділів
```
Критерій: документи створені; середовище класифіковано за VERIFIED/BLOCKED/UNVERIFIED.

---

## ЕТАП 01 — Робочий фундамент

**Статус: DONE_PENDING_LIVE_VERIFICATION**

Завдання: Electron + React + TS + Vite + Python FastAPI backend; безпечна локальна взаємодія (127.0.0.1, session token, Origin-check); український UI у темній темі; базова конфігурація та логування; стартові тести.

Критерій приймання: програма запускається, backend відповідає, інтерфейс не зависає.

Статус синхронізовано з PROJECT_STATE.md: код і тести етапу пройшли; вікно
Electron ще не запускалося (GUI-безпечне середовище) — DONE_VERIFIED лише
після запуску на реальній машині (KI-06).

Команди перевірки:
```bash
# Backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8420 &
curl -s http://127.0.0.1:8420/api/health
# Frontend
cd frontend
npm ci
npm run typecheck
npm test -- --run
npm run build
# Desktop
cd desktop && npm ci && npm run typecheck
```

---

## ЕТАП 02 — Реальний Binance Spot: 5 монет

**Статус: DONE_PENDING_LIVE_VERIFICATION (код і тести пройшли; живий доступ у sandbox — BLOCKED)**

Монети: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT.
Статус синхронізовано з PROJECT_STATE.md: live-доступ до Binance у
пісочниці заблоковано (KI-01) — DONE_VERIFIED лише після успішного
live-прогону.
Завдання: ціни, Bid/Ask/Spread (% та bps), обсяги; свічковий графік; статус з'єднання; контроль актуальності (staleness); автоматичне перепідключення з backoff; збереження налаштувань.

Критерій: підтверджено отримання реальних даних; при втраті мережі — статус застарілих даних; немає підміни даних.

Команди перевірки:
```bash
cd backend && python -m pytest -q -k "binance or market or freshness"
curl -s http://127.0.0.1:8420/api/market/symbols
curl -s http://127.0.0.1:8420/api/market/prices/BTCUSDT
curl -s http://127.0.0.1:8420/api/market/candles/BTCUSDT?interval=1m&limit=100
# Жива перевірка (ПК користувача, sandbox — BLOCKED):
scripts\DIAGNOSTICS.bat
```
**Блокування:** `api.binance.com` недоступний із sandbox → статус живої інтеграції `UNVERIFIED` до запуску на ПК.

---

## ЕТАП 03 — Фінансовий журнал (double-entry)

TESTED (2026-12-23). Критерій виконано: баланс повністю відновлюється із журналу (`balances()` = прогін журналу, reopen-тест), дублікати (idempotency) не змінюють баланс. Команди: `python -m pytest -k "ledger or idempotency"` → **20 passed**. Модуль: `backend/app/financial_ledger/` (stdlib sqlite3, WAL, append-only тригери), тести `backend/tests/test_ledger.py`, документація `docs/financial/FINANCIAL_LEDGER.md`. HTTP API — Етап 05.

## ЕТАП 04 — BNB та Fee Engine

TESTED (2026-12-23). Критерій виконано: Golden Financial Tests 01–09 (розділ 18) проходять з незалежними очікуваними значеннями (Decimal-літерали зі спеки). Команда: `python -m pytest -k "golden or fee or bnb"` → **21 passed** (19 golden/fee/BNB-тестів + 2 ledger-тести). Модуль: `backend/app/fee_engine/` (тарифи з метаданими, per-fill розрахунок, BNB-резерв із резервною моделлю при нестачі, статистика); документи: `docs/financial/FEE_MODEL.md`, `BNB_ACCOUNTING.md`, `GOLDEN_TEST_CASES.md`. Long/Short/маржа/ліквідації — Етапи 15/16 (чесно задокументовано).

## ЕТАП 05 — Spot Wallet і базовий Paper Trading

TESTED (2026-12-23). Критерій виконано: повний цикл купівлі/продажу (Market, Limit, Partial Fill) коректно змінює баланс і журнал — тест `test_paper_market_full_cycle_balance_and_journal` (Market BUY → Limit SELL → філ; баланс, собівартість, realized PnL, комісії, Σ USDT = 0, reopen відтворює стан). Команда: `python -m pytest -k "wallet or paper or order"` → **23 passed**. Модулі: `backend/app/wallets/` (експерименти, операції = транзакції журналу, метрики §16) і `backend/app/paper_trading/` (цикл ордера §20, унікальні філи, атомарний fill+fee пакет, fill-vs-cancel). Документи: `docs/trading/ORDER_LIFECYCLE.md`, `docs/financial/WALLET_MODEL.md`. Стоп/TP/SL/futures — Етапи 06/15/16.

## ЕТАП 06 — Risk Management

NOT_STARTED. Критерій: неможливо відкрити позицію при перевищенні лімітів; захисний вихід доступний; аварійні кнопки працюють.

## ЕТАП 07 — Data Quality та історичні дані

NOT_STARTED. Критерій: завантажений історичний набір без непозначених дублікатів/пошкоджень/пропусків; Parquet; контроль диска; Point-in-Time.

## ЕТАП 08 — Backtesting Engine

NOT_STARTED. Критерій: повторний запуск того самого сценарію відтворює результат у межах документованої точності; керований годинник.

## ЕТАП 09 — Базові стратегії без ML

NOT_STARTED. Критерій: базові результати (Buy&Hold, тренд, mean reversion, без торгівлі) для порівняння з ML.

## ЕТАП 10 — Незмінний журнал прогнозів + Labeling

NOT_STARTED. Критерій: прогнози append-only; TP_FIRST/SL_FIRST/TIMEOUT/AMBIGUOUS обробляються коректно.

## ЕТАП 11 — Перша ML-модель (Logistic Regression → LightGBM/CatBoost)

NOT_STARTED. Критерій: модель навчена; незалежний out-of-sample результат; без майбутньої інформації в ознаках.

## ЕТАП 12 — Калібрування та статистична перевірка

NOT_STARTED. Критерій: Walk-Forward, Brier/Log Loss, реєстр експериментів; можна відрізнити неперевірену модель від перевіреної.

## ЕТАП 13 — Статистика кожної монети

NOT_STARTED. Критерій: показники збігаються з незалежними еталонними розрахунками.

## ЕТАП 14 — Перший повний автономний Spot Paper Trading цикл

NOT_STARTED. Критерій: прогноз → рішення → risk gate → ордер → виконання → BNB комісія → журнал → закриття → оцінка прогнозу → статистика; все відтворюється без реальних коштів.

## ЕТАПи 15–24 (P1+)

NOT_STARTED / DEFERRED у матриці вимог. Див. `PROJECT_SPEC.md` розділ 62 для опису та критеріїв.

---

## Політика Quality Gates

- Не переходити до залежного етапу, якщо критичні перевірки попереднього не пройдені (розділ 61).
- Незалежні компоненти дозволено розвивати паралельно.
- Першу тестову збірку Windows Installer — після Етапа 02/03, якщо середовище дозволяє (у sandbox — BLOCKED, планувати на ПК).
- Не пропускати позначення статусів: `UNVERIFIED` для живої Binance-інтеграції, доки не виконано перевірку на ПК користувача.
