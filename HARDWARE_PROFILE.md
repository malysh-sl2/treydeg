# HARDWARE_PROFILE.md — Обладнання та середовище

Дата оновлення: **2026-12-21**. Розділення: VERIFIED (перевірено фактично в цій сесії) / USER PROVIDED (надано користувачем) / ASSUMED / UNVERIFIED / BLOCKED / PLANNED.

## A. Фізичний ПК користувача — USER PROVIDED (не доступний агенту для перевірки)

| Компонент | Значення | Статус |
|---|---|---|
| ОС | Windows 11 x64 | USER PROVIDED |
| CPU | Intel Core i5-12600KF, 10C/16T, 3.70 GHz | USER PROVIDED |
| RAM | 32 GB | USER PROVIDED |
| GPU | NVIDIA GeForce RTX 5060 Ti, 16 GB VRAM, Blackwell, CC 12.0 | USER PROVIDED |
| Диск | ~2.52 TB загалом, ~2.12 TB використано, ~400 GB вільно | USER PROVIDED |
| Вже встановлено | Electron, Node.js v22, Python 3, Vite, Three.js, puppeteer-core, @sparticuz/chromium | USER PROVIDED |

**Не перевірено агентом:** точні версії, nvidia-smi, драйвер, реальна продуктивність, можливість запуску Windows-збірки. Результати вимірювань ПК не вигадувати — проводити через `DIAGNOSTICS.bat` на ПК користувача (PLANNED).

### A1. Інструментарій ПК користувача — USER PROVIDED (вивід `DIAGNOSTICS.bat`, 2026-12-21)

| Компонент | Версія / факт | Джерело |
|---|---|---|
| ОС (збірка) | Microsoft Windows [Version 10.0.26300.10253] | вивід `DIAGNOSTICS.bat` |
| Python | 3.12.10 (найдено скриптом) | вивід `DIAGNOSTICS.bat` |
| Node.js | v26.13.0 (найдено скриптом) | вивід `DIAGNOSTICS.bat` |
| npm | 11.20.0 | вивід `DIAGNOSTICS.bat` |

`DIAGNOSTICS.bat` на ПК запускається успішно (підтверджено користувачем: секції OS/Python/Node пройдено з [OK]). Інші секції (Binance, GPU, диск) — див. повний вивід; статуси не вигадувати.

Three.js / puppeteer-core / @sparticuz/chromium — **не є** залежностями проєкту; не використовувати без потреби.

## B. Sandbox середовища розробки — VERIFIED (2026-12-21)

| Параметр | Факт | Команда перевірки |
|---|---|---|
| ОС | Linux (sandbox) | `uname -a` |
| Python | 3.11.2, pip 23.0.1, venv працює | `python3 --version` |
| Node.js | v22.22.3 | `node --version` |
| npm | 10.9.8 | `npm --version` |
| CPU | 2 ядра | `nproc` |
| RAM | 3.8 GB (вільно ~3.6 GB) | `free -h` |
| Диск | ~20 GB вільно на /home/user | `df -h` |
| GUI/X11 | відсутній (`DISPLAY` порожній) | `echo $DISPLAY` |
| NVIDIA GPU | відсутній, `nvidia-smi` не знайдено | `nvidia-smi` |
| PyPI / npm registry | доступні (HTTP 200) | `curl -I https://pypi.org/simple/` |
| **api.binance.com** | **BLOCKED** (000 / timeout) | `curl https://api.binance.com/api/v3/ping` |
| **data.binance.vision** | **BLOCKED** (000 / timeout) | `curl https://data.binance.vision/` |

Обмеження вихідної мережі sandbox: лише `github.com`, `codeload.github.com`, `api.github.com`, `registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org`.

## C. Наслідки для розробки

1. **Інтеграція з Binance (Етап 02) — BLOCKED у sandbox.** Реальний код клієнта реалізовується; юніт-тести — з мокнутими відповідями; живі перевірки — через `DIAGNOSTICS.bat`/`START.bat` на ПК користувача (статус UNVERIFIED до того).
2. **Запуск Electron GUI — BLOCKED у sandbox** (немає дисплея). Код desktop/ реалізується, typecheck/збірка — можливі; запуск вікна — на ПК користувача.
3. **GPU/CUDA — UNVERIFIED.** Жодних тверджень про SM 12.0/PyTorch до фактичного запуску на ПК.
4. **Пакування Windows Installer — BLOCKED у sandbox** (Linux). NSIS-збірка можлива лише частково; фінальна — PLANNED на Windows.
5. Тести, що не залежать від мережі GUI/GPU, виконуються повністю в sandbox.

## D. Цільові бюджети ресурсів (зі специфікації, розділ 04)

- Режим спостереження: 4–6 потоків, RAM ≤ 4 GB, без обов'язкового GPU.
- Важкі обчислення: 10–12 потоків, RAM 18–22 GB, VRAM 12–13 GB.
- Дисковий бюджет даних: 120 GB; резерв вільного місця системного диска: 100 GB (за можливості).
