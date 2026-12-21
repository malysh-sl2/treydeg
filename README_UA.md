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
python -m uvicorn app.main:app --host 127.0.0.1 --port 8420

# Frontend (окремий термінал)
cd frontend
npm install
npm run dev

# Тести
cd backend && python -m pytest -q
cd frontend && npm run typecheck && npm test -- --run
```

Або скористайтеся кореневими скриптами: `scripts/start.sh`, `scripts/run_tests.sh`.

---

## Локальні API (перевірка)

```bash
curl http://127.0.0.1:8420/api/health            # без токена: 401
# З токеном (токен backend видає на старті; у dev — у лозі/файлі стану):
curl -H "X-Session-Token: <token>" http://127.0.0.1:8420/api/health
curl -H "X-Session-Token: <token>" http://127.0.0.1:8420/api/system/status
curl -H "X-Session-Token: <token>" http://127.0.0.1:8420/api/market/symbols
curl -H "X-Session-Token: <token>" http://127.0.0.1:8420/api/market/prices/BTCUSDT
curl -H "X-Session-Token: <token>" "http://127.0.0.1:8420/api/market/candles/BTCUSDT?interval=1m&limit=100"
```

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
| 401 на API | відсутній/невірний session token | Використовуйте токен із логу backend/preload |
| Порт зайнятий | попередній backend не завершився | `scripts/stop_backend.sh` або завершіть процес python/uvicorn |
| Binance недоступний у регіоні | регіональні обмеження | Не обходьте обмеження; див. розділ 11 специфікації |

---

## Обмеження поточної версії

- **Статус живої Binance-інтеграції: `UNVERIFIED`**, доки не підтверджено на ПК користувача (sandbox блокує мережу до Binance — `KNOWN_ISSUES.md` KI-01).
- Ledger, Paper Trading, Risk, ML, Backtesting — етапи 03+; у меню позначаються «У розробці».
- Статистична перевага не досліджена; система не обіцяє прибутку.
