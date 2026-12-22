# CRYPTO AI SCALPER PRO — Інструкція запуску

**ВІРТУАЛЬНА ТОРГІВЛЯ — РЕАЛЬНІ КОШТИ НЕ ВИКОРИСТОВУЮТЬСЯ.**

Особиста платформа аналізу криптовалютного ринку та віртуальної (paper) торгівлі. Реальні фінансові операції, API-ключи та торгівля на Binance **не реалізовані і заборонені** поточною специфікацією.

Повна специфікація: [`PROJECT_SPEC.md`](PROJECT_SPEC.md). Стан проєкту: [`PROJECT_STATE.md`](PROJECT_STATE.md).

---

## Вимоги

| Компонент | Мінімум |
|---|---|
| ОС | Windows 11 x64 (цільова); розробка можлива на Linux/macOS |
| Python | 3.11+ |
| Node.js | 22.x |
| Мережа | доступ до `api.binance.com` (публічні дані) для живих котирувань |
| Диск | ~2 GB на код + залежності; бюджет даних налаштовується |

---

## Швидкий старт (Windows)

```bat
scripts\SETUP.bat        :: встановлення залежностей (локально, без глобальних змін)
scripts\START.bat        :: запуск backend + frontend (+ Electron якщо зібрано)
scripts\RUN_TESTS.bat    :: повний прогін тестів
scripts\DIAGNOSTICS.bat  :: діагностика середовища (Python/Node/мережа Binance/GPU)
scripts\BUILD.bat        :: збірка frontend + desktop
```

Після `START.bat` відкриється вікно програми (або браузер на dev-порті). У статусному рядку має бути видно: статус Binance, поточний час, системні ресурси.

## Швидкий старт (Linux/macOS, розробка)

```bash
# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CAI_SESSION_TOKEN=dev-local-token   # свій локальний токен (див. «Локальні API»)
python -m uvicorn app.main:app --host 127.0.0.1 --port 8420

# Frontend (окремий термінал) — VITE_SESSION_TOKEN має збігатися з CAI_SESSION_TOKEN
cd frontend
npm install
VITE_SESSION_TOKEN=dev-local-token npm run dev

# Тести
cd backend && python -m pytest -q
cd frontend && npm run typecheck && npm test -- --run
```

Або скористайтеся кореневими скриптами: `scripts/start.sh`, `scripts/run_tests.sh`.

---

## Локальні API (перевірка)

```bash
# Публічний ендпойнт — токен НЕ потрібен:
curl -s http://127.0.0.1:8420/api/health                 # -> 200 {"status":"ok",...}

# Захищені ендпойнти вимагають X-Session-Token:
curl -H "X-Session-Token: dev-local-token" http://127.0.0.1:8420/api/system/status
curl -H "X-Session-Token: dev-local-token" http://127.0.0.1:8420/api/market/symbols
curl -H "X-Session-Token: dev-local-token" http://127.0.0.1:8420/api/market/prices/BTCUSDT
curl -H "X-Session-Token: dev-local-token" "http://127.0.0.1:8420/api/market/candles/BTCUSDT?interval=1m&limit=100"
```

**Де взяти токен:** він свідомо НЕ логується і не зберігається у файлі —
«відновити» його з логів неможливо (це захист, а не випадковість):

- **ручний запуск:** задайте токен самі перед стартом backend
  (`export CAI_SESSION_TOKEN=...` / `set CAI_SESSION_TOKEN=...`) і
  використовуйте його в `X-Session-Token`; для vite — те саме значення у
  `VITE_SESSION_TOKEN`;
- **scripts/START.bat і scripts/start.sh:** генерують **випадковий токен на
  КОЖЕН запуск** (`secrets.token_urlsafe(32)`) і передають його backend'у та
  vite через середовище — у репозиторії немає буквального секрету
  (audit round-4 AUD-02); токен ніколи не логується і не виводиться;
- **Electron:** main-процес генерує випадковий токен на кожен сеанс;
  renderer додає його до запитів локального API лише через обмежений
  preload-модуль (токен не читається з process.env у renderer).

**Примітка щодо безпеки:** backend слухає лише `127.0.0.1`, вимагає `X-Session-Token` та перевіряє `Origin`. Секрети не передаються у renderer напряму — Electron main отримує токен і віддає його через обмежений preload.

---

## Структура проєкту

```
CryptoAIScalperPro/
├── desktop/          # Electron main + preload (безпечне вікно, запуск backend)
├── frontend/         # React + TypeScript + Vite
├── backend/          # Python FastAPI: ринкові дані, майбутнє — ledger/paper/risk
├── docs/             # архітектура, фінанси, дані, ML, тести, користувач
├── scripts/          # SETUP/START/RUN_TESTS/BUILD/DIAGNOSTICS (.bat + .sh)
├── PROJECT_SPEC.md   # повна специфікація V3.0
├── PROJECT_STATE.md  # поточний стан
├── ROADMAP.md        # етапи та критерії
├── REQUIREMENTS_MATRIX.md + requirements.csv
└── ...               # AGENTS, PROGRESS, NEXT_TASK, KNOWN_ISSUES, CHANGELOG
```

---

## Налаштування

- **Каталог даних користувача** (окремо від встановлення): Windows — `%APPDATA%\CryptoAIScalperPro`; інше — `~/.crypto_ai_scalper_pro`. Перевизначення: змінна `CAI_DATA_DIR`.
- **Порт backend:** `CAI_BACKEND_PORT` (за замовчуванням `8420`).
- **Налаштування UI** (символ за замовчуванням, інтервал оновлення) зберігаються в каталозі даних і відновлюються після перезапуску.

## Символи за замовчуванням (Етап 02)

`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `BNBUSDT`, `XRPUSDT` (Binance Spot, публічні дані).

## Типові проблеми

| Симптом | Причина | Дія |
|---|---|---|
| «Дані застаріли» | втрата мережі до Binance | Перевірити інтернет; статус автоматично повернеться після перепідключення |
| 401 на API | відсутній/невірний session token | Токен **не логується навмисно** — для ручного запуску задайте `CAI_SESSION_TOKEN` самі (і `VITE_SESSION_TOKEN` для vite); START.bat/start.sh підставляють спільний dev-токен автоматично |
| Порт зайнятий | попередній backend не завершився | `scripts/stop_backend.sh` або завершіть процес python/uvicorn |
| Binance недоступний у регіоні | регіональні обмеження | Не обходьте обмеження; див. розділ 11 специфікації |

---

## Обмеження поточної версії

- **Статус живої Binance-інтеграції: `VERIFIED`** за скріншотом ПК користувача (2026-12-21, `BINANCE-007`; доказ — `docs/evidence/BINANCE-007-2026-12-21-userpc.md`). Незалежний аудитор підтвердити не міг (його sandbox без доступу до Binance), а цей sandbox теж блокує мережу — `KNOWN_ISSUES.md` KI-01.
- Ledger, Paper Trading, Risk, ML, Backtesting — етапи 03+; у меню позначаються «У розробці».
- Статистична перевага не досліджена; система не обіцяє прибутку.
