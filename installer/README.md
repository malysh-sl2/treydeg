# installer/ — пакування Windows (тестовий інсталятор)

Цей каталог відповідає структурі `installer/` з `PROJECT_SPEC.md` (розділ 60).
Конфігурація пакування живе в `desktop/package.json` (секція `build`,
Electron Builder + NSIS); вихід — `dist-electron/` (у `.gitignore`).

## Чому зараз

Специфікація (етап 24, примітка): *«Першу тестову збірку Windows Installer
виконати вже після етапу 02 або 03, якщо середовище дозволяє. Не чекати
останнього етапу для виявлення проблем пакування.»* Підтвердження збірки
на Windows 11 отримано (2026-12-22) — тестова збірка інсталятора зроблена.

## Як зібрати

```bat
scripts\BUILD.bat
```

Крок 3/3 тепер запускає `npx electron-builder --win nsis` (перший запуск
додає пакет `electron-builder` і завантажує NSIS-інструменти — кілька хвилин).
Результат: `dist-electron\CryptoAIScalperPro-Setup-0.1.0-dev.exe`.

## Що всередині інсталятора

| Компонент | Куди потрапляє | Навіщо |
|---|---|---|
| Electron + `desktop/dist` | `app.asar` | вікно застосунку |
| `frontend/dist` | `resources/frontend/dist` | UI (рядок `builtIndexHtml` шукає і dev-, і packaged-розкладку) |
| `backend/` (джерело, без `.venv`/`tests`/`logs`) | `resources/backend` | код backend'а |
| `scripts/` (включно з `SETUP_TARGET.bat`) | `resources/scripts` | підготовка цільового ПК |

Користувацькі дані (`settings.json`, логи) — у `%APPDATA%\CryptoAIScalperPro`,
поза папкою встановлення: **оновлення не втрачає налаштувань** (вимога §64).

## Після встановлення (цільовий ПК)

1. Windows 10/11 x64 + **Python 3.11+** (python.org) — backend запускається
   системним Python'ом із створеним venv.
2. Запустіть один раз `scripts\SETUP_TARGET.bat` із папки встановлення
   (створює `backend\.venv` + `pip install -r backend\requirements.txt`;
   Node.js не потрібен).
3. Запустіть застосунок з ярлика «Crypto AI Scalper Pro».

## Що ЩЕ не входить у тестовий інсталятор (етап 24, чесно)

- автозапуск backend і «контроль готовності» при логіні;
- версіоновані оновлення (electron-updater) — поки що перевстановлення;
- власна іконка вікна (встановлюється іконка інсталятора/ярлика — `desktop/build/icon.ico`, 256px);
- NSIS-переклад (мова інсталятора — англійська за замовчуванням);
- фінальний код підпису/автентифікації.
