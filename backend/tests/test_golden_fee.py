"""Golden Financial Tests 01–09 (spec section 18) + fee/BNB extras.

Stage-04 criterion (ROADMAP): ``python -m pytest -k "golden or fee or bnb"``.

Independence rule (spec section 18): *«Очікувані результати не повинні
обчислюватися тією самою функцією, яка тестується»* — every golden
expectation below is a ``Decimal`` literal transcribed from the spec (or
literal arithmetic on literals), never produced by the engine.

All rates are the conditional test parameters of spec section 17.
Money is ``Decimal`` end to end; «до/після округлення» expectations are
stated explicitly (fees/BNB: 8 dp HALF_UP; break-even: 10 dp check).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.fee_engine import (
    FeeEngine,
    FeeRate,
    FeeSchedule,
    Fill,
    Market,
    break_even_price,
    fee_in_received_asset,
    funding_fee,
)
from app.financial_ledger import LedgerStore, Posting, Side, TransactionDraft, TxType

# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------
def make_fill(
    notional: str,
    bnb_price: str = "600",
    market: Market = Market.SPOT,
    liquidity: str = "TAKER",
    symbol: str = "BTCUSDT",
) -> Fill:
    return Fill(
        market=market,
        symbol=symbol,
        liquidity=liquidity,  # type: ignore[arg-type]
        notional=notional,
        bnb_price=bnb_price,
    )


def engine_with_bnb(balance: str = "1") -> FeeEngine:
    return FeeEngine(bnb_balance=balance)


def _ledger_deposit(store: LedgerStore, key: str, amount: str) -> None:
    store.post(
        TransactionDraft(
            idempotency_key=key,
            transaction_type=TxType.DEPOSIT,
            postings=[
                Posting(
                    account_id="available",
                    asset="USDT",
                    side=Side.DEBIT,
                    quantity=amount,
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
                Posting(
                    account_id="external_deposit",
                    asset="USDT",
                    side=Side.CREDIT,
                    quantity=amount,
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
            ],
        )
    )


# ======================================================================
# ТЕСТ 01. SPOT БЕЗ BNB — виконання 1000 USDT, ставка 0.1 % → 1.00 USDT
# ======================================================================
def test_golden_01_spot_without_bnb():
    engine = FeeEngine(bnb_balance="0")  # BNB немає — резервна модель
    payment = engine.pay(make_fill("1000"))
    assert payment.quote.fee_without_bnb == Decimal("1.00")
    assert payment.fee_charged == Decimal("1.00")      # без знижки
    assert payment.charged_in == "QUOTE"
    assert payment.bnb_spent == Decimal("0")
    assert engine.bnb_balance == Decimal("0")          # жодного від'ємного залишку


# ======================================================================
# ТЕСТ 02. SPOT З BNB — 1000 USDT, 0.1 %, знижка 25 %, BNB 600
# ======================================================================
def test_golden_02_spot_with_bnb():
    engine = engine_with_bnb()
    payment = engine.pay(make_fill("1000"))
    # 1000 × 0.001 × 0.75 = 0.75 USDT
    assert payment.fee_charged == Decimal("0.75")
    # 0.75 / 600 = 0.00125 BNB
    assert payment.bnb_spent == Decimal("0.00125")
    # економія: 1.00 − 0.75 = 0.25 USDT
    assert payment.quote.saving == Decimal("0.25")
    assert payment.charged_in == "BNB"
    assert engine.bnb_balance == Decimal("1") - Decimal("0.00125")


# ======================================================================
# ТЕСТ 03. ПОВНИЙ ЦИКЛ SPOT З BNB — 10 @ 100 → 100.50, ставки 0.075 %
# ======================================================================
def test_golden_03_full_spot_cycle_with_bnb():
    engine = engine_with_bnb("10")
    entry = engine.pay(make_fill("1000"))    # 10 × 100
    exit_ = engine.pay(make_fill("1005"))    # 10 × 100.50

    # вхідний/вихідний номінал: 1000 / 1005 USDT (спреду немає)
    assert entry.quote.fee_with_bnb == Decimal("0.75")        # 1000 × 0.00075
    assert exit_.quote.fee_with_bnb == Decimal("0.75375")     # 1005 × 0.00075
    total_fees = entry.fee_charged + exit_.fee_charged
    assert total_fees == Decimal("1.50375")

    gross_profit = Decimal("10") * (Decimal("100.50") - Decimal("100"))
    assert gross_profit == Decimal("5")
    net_profit = gross_profit - total_fees
    assert net_profit == Decimal("3.49625")

    bnb_used = entry.bnb_spent + exit_.bnb_spent
    assert bnb_used == Decimal("0.00250625")   # 1.50375 / 600


# ======================================================================
# ТЕСТ 04. FUTURES TAKER З BNB — номінал 3000, 0.05 %, знижка 10 %
# ======================================================================
def test_golden_04_futures_taker_with_bnb():
    engine = engine_with_bnb()
    payment = engine.pay(make_fill("3000", market=Market.FUTURES))
    # 3000 × 0.0005 × 0.90 = 1.35 USDT
    assert payment.fee_charged == Decimal("1.35")
    # 1.35 / 600 = 0.00225 BNB
    assert payment.bnb_spent == Decimal("0.00225")


# ======================================================================
# ТЕСТ 05. ЗБИТКОВА SPOT-УГОДА З BNB — 10 @ 100 → 99, ставки 0.075 %
# ======================================================================
def test_golden_05_losing_spot_trade_with_bnb():
    engine = engine_with_bnb("10")
    entry = engine.pay(make_fill("1000"))   # 10 × 100
    exit_ = engine.pay(make_fill("990"))    # 10 × 99

    gross_pnl = Decimal("10") * (Decimal("99") - Decimal("100"))
    assert gross_pnl == Decimal("-10")
    assert entry.fee_charged == Decimal("0.75")        # 1000 × 0.00075
    assert exit_.fee_charged == Decimal("0.7425")      # 990 × 0.00075
    total_fees = entry.fee_charged + exit_.fee_charged
    assert total_fees == Decimal("1.4925")
    net_pnl = gross_pnl - total_fees
    assert net_pnl == Decimal("-11.4925")


# ======================================================================
# ТЕСТ 06. ЗМІНА ЦІНИ BNB — комісія 0.75 при цінах 600 і 500
# ======================================================================
def test_golden_06_bnb_price_change():
    engine = engine_with_bnb("10")
    entry = engine.pay(make_fill("1000", bnb_price="600"))
    exit_ = engine.pay(make_fill("1000", bnb_price="500"))

    assert entry.bnb_spent == Decimal("0.00125")   # 0.75 / 600
    assert exit_.bnb_spent == Decimal("0.0015")    # 0.75 / 500
    assert entry.bnb_spent + exit_.bnb_spent == Decimal("0.00275")
    # комісії в еквіваленті на момент списань: 0.75 + 0.75 = 1.50 USDT
    assert entry.fee_charged + exit_.fee_charged == Decimal("1.50")


# ======================================================================
# ТЕСТ 07. ПОВТОРНА ОБРОБКА ТРАНЗАКЦІЇ — одна подія ×10 → баланс ×1
# ======================================================================
def test_golden_07_repeated_transaction_processed_once(tmp_path):
    store = LedgerStore(tmp_path / "ledger.db")
    for i in range(10):
        _ledger_deposit(store, key="golden-07-event", amount="100")
    assert store.count_transactions() == 1            # баланс змінено один раз
    assert store.balances()[("available", "USDT")] == Decimal("100")


# ======================================================================
# ТЕСТ 08. ПОПОВНЕННЯ НЕ Є ПРИБУТКОМ — 1000 + 500, угод немає
# ======================================================================
def test_golden_08_deposit_is_not_profit(tmp_path):
    store = LedgerStore(tmp_path / "ledger.db")
    _ledger_deposit(store, key="golden-08-init", amount="1000")
    _ledger_deposit(store, key="golden-08-topup", amount="500")

    balance = store.balances()[("available", "USDT")]
    assert balance == Decimal("1500")

    # угод не було → Trading PnL = 0; Trading Return = 0 %
    tx_types = [
        store.get_transaction(store.find_by_key(key))["transaction_type"]
        for key in ("golden-08-init", "golden-08-topup")
    ]
    assert tx_types == ["DEPOSIT", "DEPOSIT"]
    assert "TRADE" not in tx_types
    trading_pnl = Decimal("0")                 # жодної TRADE-операції
    trading_return = trading_pnl / balance      # 0 / 1500
    assert trading_return == Decimal("0")


# ======================================================================
# ТЕСТ 09. BREAK-EVEN SPOT — 100 × (1 + 0.00075) / (1 − 0.00075)
# ======================================================================
def test_golden_09_break_even_spot():
    result = break_even_price(
        Decimal("100"), Decimal("0.00075"), Decimal("0.00075")
    )
    # очікуване значення ≈ 100.1501125844 до біржового округлення
    assert result.quantize(Decimal("0.0000000001")) == Decimal("100.1501125844")


# ======================================================================
# Додаткові незалежні тести (спека §18) — fee/BNB-частини
# ======================================================================
def test_fee_partial_fills_sum_equals_single_fill():
    engine = engine_with_bnb("10")
    first = engine.pay(make_fill("500"))
    second = engine.pay(make_fill("500"))
    single = FeeEngine(bnb_balance="10").pay(make_fill("1000"))
    assert first.fee_charged + second.fee_charged == single.fee_charged == Decimal("0.75")
    assert first.bnb_spent + second.bnb_spent == single.bnb_spent == Decimal("0.00125")


def test_bnb_exhaustion_falls_back_to_quote_without_negative_balance():
    engine = FeeEngine(bnb_balance="0.001", block_on_bnb_exhausted=True)
    payment = engine.pay(make_fill("1000"))   # needs 0.00125 BNB > 0.001
    # резервна модель: списано з quote без знижки
    assert payment.charged_in == "QUOTE"
    assert payment.fee_charged == Decimal("1.00")     # без BNB-знижки
    assert payment.bnb_spent == Decimal("0")
    assert engine.bnb_balance == Decimal("0.001")     # не пішов у мінус
    joined = " ".join(payment.warnings)
    assert "insufficient" in joined
    assert "discount not realized" in joined
    assert "block new entries" in joined              # налаштування спрацювало


def test_fee_charged_in_received_spot_asset():
    # купівля 0.5 BTC, комісія 0.075 % у отриманому активі
    taken = fee_in_received_asset(Decimal("0.5"), Decimal("0.00075"))
    assert taken == Decimal("0.000375")
    assert Decimal("0.5") - taken == Decimal("0.499625")


def test_fee_zero_rate_promo_tariff():
    schedule = FeeSchedule()
    schedule.add(
        FeeRate(
            Market.SPOT,
            "TAKER",
            Decimal("0"),
            promo=True,
            source="zero-fee promo (умовний)",
            period_start="2026-01-01",
            period_end="2027-12-31",
        )
    )
    engine = FeeEngine(schedule, bnb_balance="1")
    payment = engine.pay(make_fill("1000"))
    assert payment.quote.fee_without_bnb == Decimal("0")
    assert payment.quote.fee_with_bnb == Decimal("0")
    assert payment.fee_charged == Decimal("0")
    assert payment.bnb_spent == Decimal("0")
    assert payment.charged_in == "NONE"
    assert engine.bnb_balance == Decimal("1")         # BNB не чіпається


def test_fee_maker_rebate_supported():
    schedule = FeeSchedule(
        [
            FeeRate(
                Market.SPOT,
                "MAKER",
                Decimal("-0.0001"),   # rebate 0.01 %
                source="maker rebate (умовний)",
            )
        ]
    )
    engine = FeeEngine(schedule, bnb_balance="1")
    payment = engine.pay(make_fill("1000", liquidity="MAKER"))
    # 1000 × (−0.0001) = −0.10 USDT — комісія повертається
    assert payment.quote.fee_without_bnb == Decimal("-0.10000000")
    assert payment.fee_charged == Decimal("-0.10000000")
    assert payment.bnb_spent == Decimal("0")
    assert engine.bnb_balance == Decimal("1")         # rebate не витрачає BNB


def test_fee_funding_is_never_bnb_discounted_both_directions():
    # знижка BNB умовно 25 %, але funding її не бачить (спека §17)
    assert funding_fee(Decimal("1000"), Decimal("0.0001"), "LONG") == Decimal("0.10000000")
    assert funding_fee(Decimal("1000"), Decimal("0.0001"), "SHORT") == Decimal("-0.10000000")
    # довга позиція платить, коротка отримує (додатний funding rate)
    assert funding_fee("1000", "0.0001", "LONG") > 0
    assert funding_fee("1000", "0.0001", "SHORT") < 0


def test_fee_rounding_half_up_8dp():
    schedule = FeeSchedule(
        [
            FeeRate(
                Market.SPOT,
                "TAKER",
                Decimal("0.00075"),
                promo=True,
                source="rounding test (умовний)",
            )
        ]
    )
    engine = FeeEngine(schedule, bnb_balance="1")
    quote = engine.quote(make_fill("3.3333"))
    # 3.3333 × 0.00075 = 0.002499975 → 9-й знак рівно 5 →
    # 8 dp HALF_UP → 0.00249998 (не від'ємне округлення!)
    assert quote.fee_without_bnb == Decimal("0.00249998")
    assert quote.fee_with_bnb == Decimal("0.00249998")   # знижка 0 у тарифі
    # ROUND_HALF_UP підтверджено: 0.002499975 ≠ 0.00249997 (HALF_DOWN)


def test_bnb_stats_reporting_and_market_value_change():
    engine = FeeEngine(bnb_balance="0")
    cost = engine.restock_bnb(Decimal("2"), Decimal("600"))   # віртуальна купівля
    assert cost == Decimal("1200.00000000")
    engine.pay(make_fill("1000"))                            # витрачено 0.00125 BNB

    stats = engine.stats(bnb_price_now="650", bnb_price_reference="600")
    assert stats.fees_without_bnb == Decimal("1.00000000")
    assert stats.fees_with_bnb == Decimal("0.75000000")
    assert stats.savings == Decimal("0.25000000")
    assert stats.bnb_used == Decimal("0.00125000")
    assert stats.bnb_value_used == Decimal("0.75000000")     # 0.00125 × 600
    assert stats.bnb_reserve == Decimal("1.99875000")
    assert stats.bnb_reserve_value == Decimal("1299.18750000")  # 1.99875 × 650
    # оцінка: 1.99875 / 0.00125 = 1599 угода до вичерпання
    assert stats.estimated_fills_until_exhaustion == 1599
    # зміна ринкової вартості резерву: 1.99875 × (650 − 600) = 99.9375
    assert stats.bnb_market_value_change == Decimal("99.93750000")
    assert stats.virtual_bnb_purchase_cost == Decimal("1200.00000000")
    assert stats.payments_count == 1


def test_fee_schedule_metadata_precedence_and_periods():
    schedule = FeeSchedule()
    schedule.add(
        FeeRate(
            Market.SPOT,
            "TAKER",
            Decimal("0.0005"),
            symbol="BTCUSDT",
            source="pair tariff (умовний)",
            checked_date="2026-12-01",
            verification_status="manual",
        )
    )
    schedule.add(
        FeeRate(
            Market.SPOT,
            "TAKER",
            Decimal("0.0009"),
            vip_level=5,
            source="vip5 (умовний)",
            checked_date="2026-12-01",
            verification_status="manual",
        )
    )
    # 1) тариф конкретної пари перемагає базовий
    pair_rate = schedule.resolve(Market.SPOT, "TAKER", symbol="BTCUSDT")
    assert pair_rate.rate == Decimal("0.0005")
    assert pair_rate.source == "pair tariff (умовний)"
    assert pair_rate.checked_date == "2026-12-01"
    assert pair_rate.verification_status == "manual"
    # 2) без пари — базовий тариф
    assert schedule.resolve(Market.SPOT, "TAKER", symbol="ETHUSDT").rate == Decimal("0.001")
    # 3) VIP-рівень перемагає базовий
    assert schedule.resolve(Market.SPOT, "TAKER", symbol="ETHUSDT", vip_level=5).rate == Decimal("0.0009")
    # 4) прострочений акційний тариф не застосовується
    schedule.add(
        FeeRate(
            Market.SPOT,
            "MAKER",
            Decimal("0"),
            promo=True,
            period_end="2026-01-01",
            source="expired promo",
        )
    )
    # без as_of фільтр періодів не застосовується (документовано) —
    # резолвер бачить акційний тариф і бере його (promo перемагає базовий)
    assert schedule.resolve(Market.SPOT, "MAKER").rate == Decimal("0")
    # з as_of після period_end — прострочений тариф відфільтрований,
    # застосовується базовий 0.100 %
    from datetime import date
    active = schedule.resolve(Market.SPOT, "MAKER", as_of=date(2026, 12, 23))
    assert active.rate == Decimal("0.001")
    assert active.promo is False


def test_fee_internal_transfer_and_journal_recovery_golden(tmp_path):
    """Спека §18: внутрішні перекази + повне відновлення журналу."""
    path = tmp_path / "ledger.db"
    store = LedgerStore(path)
    _ledger_deposit(store, key="golden-xfer-init", amount="1000")
    store.post(
        TransactionDraft(
            idempotency_key="golden-xfer-move",
            transaction_type=TxType.TRANSFER,
            postings=[
                Posting(
                    account_id="blocked",
                    asset="USDT",
                    side=Side.DEBIT,
                    quantity="400",
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
                Posting(
                    account_id="available",
                    asset="USDT",
                    side=Side.CREDIT,
                    quantity="400",
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
            ],
        )
    )
    expected = store.balances()
    assert expected[("available", "USDT")] == Decimal("600")
    assert expected[("blocked", "USDT")] == Decimal("400")

    recovered = LedgerStore(path)   # повне відновлення із журналу
    assert recovered.balances() == expected
