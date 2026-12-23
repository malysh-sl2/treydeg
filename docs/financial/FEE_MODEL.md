# Модель комісій (Fee Model)

**Етап 04** · Секція спеки **17** (BNB FEE ENGINE) · Статус: **TESTED** (2026-12-23)
**Модуль:** `backend/app/fee_engine/` (`schedule.py`, `engine.py`, `errors.py`)
**Тести:** `backend/tests/test_golden_fee.py` → `python -m pytest -k "golden or fee or bnb"` → **21 passed**

> Усі ставки нижче — **умовні початкові параметри симуляції**. Вони
> редаговані й **не видаються за гарантовано актуальні тарифи Binance**.
> Персональні ставки недоступні без доступу до акаунта — користувач
> вводить їх вручну (API `FeeSchedule.add()`).

---

## 1. Параметри тарифів

| Параметр | SPOT | USDT-M FUTURES |
|---|---|---|
| Maker | 0.100 % | 0.020 % |
| Taker | 0.100 % | 0.050 % |
| BNB Discount | 25 % | 10 % |
| Maker після знижки | 0.075 % | 0.018 % |
| Taker після знижки | 0.075 % | 0.045 % |

Підтримувані параметри (спека §17): Spot/Futures Maker і Taker, окремі
знижки BNB для ринків, VIP-рівень, акційні тарифи, тарифи конкретної
пари, нульові комісії, складові без знижки, funding окремо від торгових
комісій.

### Метадані кожного тарифу (`FeeRate`)

`source`, `checked_date`, `vip_level`, `market`, `symbol`,
maker/taker (`liquidity`), `discount_rate`, `period_start`/`period_end`
(період застосування), `verification_status`
(`verified | manual | unverified`). Додатково: `promo` (акційний),
`non_discountable_rate` (складова, на яку знижка не поширюється).

### Пріоритет резолву (документований, детермінований)

1. тариф **символа** (пари) перемагає базовий;
2. **активний промо** перемагає базовий тієї ж специфічності;
3. найвищий `vip_level` ≤ рівня користувача;
4. фільтр періодів — лише коли передано `as_of` (без нього періоди
   ігноруються — відповідальність виклику; документовано в тестах).

---

## 2. Формули (буквально зі спеки)

```
fee_without_discount = executed_notional × applicable_rate
fee_with_discount    = eligible_fee × (1 − discount_rate)
                       + non_discountable_fee
bnb_amount           = fee_with_discount_usdt / applicable_bnb_conversion_price
```

`eligible_fee = notional × (rate − non_discountable_rate)`.

**Округлення (документовані правила):** комісії у USDT і кількість BNB —
**8 знаків, `ROUND_HALF_UP`** (той самий грошовий квантум, що й у
фінансовому журналі); номінал виконання — точний `Decimal` без
округлення. Правило HALF_UP підтверджено тестом: `3.3333 × 0.00075 =
0.002499975 → 0.00249998`.

---

## 3. Правила обчислення

* **Комісія для кожного фактичного Fill окремо** (`Fill`: market,
  symbol, liquidity, notional, bnb_price). Часткові виконання —
  окремі філи; сума філів збігається з одним (тест
  `test_fee_partial_fills_sum_equals_single_fill`).
* **Liquidity role — вхід виконання.** Limit Order **не** вважається
  Maker автоматично: якщо замовлення забирає ліквідність — викликаючий
  передає `TAKER`.
* Futures-комісія рахується **від номіналу виконання**, а не від
  початкової маржі.
* **Funding ніколи не отримує знижку BNB** — окрема функція
  `funding_fee(notional, rate, direction)`: додний ставка → LONG
  платить, SHORT отримує (і навпаки для від'ємної).
* Кількісні правила вхідних даних: `float` заборонений (pass
  `str`/`Decimal`), номінал ≥ 0, ціна BNB > 0, знижка ∈ [0, 1].

---

## 4. Що підтверджено тестами

| Правило | Тест |
|---|---|
| базова комісія SPOT 0.1 % | `test_golden_01_spot_without_bnb` |
| знижка 25 % + конвертація в BNB | `test_golden_02_spot_with_bnb` |
| повний цикл (вхід/вихід, net PnL) | `test_golden_03_full_spot_cycle_with_bnb` |
| futures taker від номіналу | `test_golden_04_futures_taker_with_bnb` |
| збиткова угода | `test_golden_05_losing_spot_trade_with_bnb` |
| часткові філи | `test_fee_partial_fills_sum_equals_single_fill` |
| комісія в отриманому Spot-активі | `test_fee_charged_in_received_spot_asset` |
| нульова комісія (промо) | `test_fee_zero_rate_promo_tariff` |
| Maker Rebate (від'ємна ставка) | `test_fee_maker_rebate_supported` |
| funding без знижки, обидві сторони | `test_fee_funding_is_never_bnb_discounted_both_directions` |
| округлення HALF_UP 8 dp | `test_fee_rounding_half_up_8dp` |
| метадані + пріоритети + періоди | `test_fee_schedule_metadata_precedence_and_periods` |

---

## 5. Відкладено чесно

* **Постійне зберігання тарифів** (settings-UI) — коли з'явиться
  сторінка налаштувань; зараз параметри редагуються через
  `FeeSchedule.add()` в пам'яті.
* **Long/Short, часткове закриття** — Етап 15 (модель позицій).
* **Маржа, ліквідації** — Етап 16.
* **Звірка ставок з офіційними даними Binance** — вручну користувачем
  (`verification_status: manual`); автоматичний fetch персональних
  тарифів неможливий без API-ключа акаунта.

Пов'язані документи: `BNB_ACCOUNTING.md` (резерв і дефіцит),
`GOLDEN_TEST_CASES.md` (еталонні тести).
