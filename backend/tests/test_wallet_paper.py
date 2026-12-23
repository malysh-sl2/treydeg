"""Stage 05 — Spot Wallet + базовий Paper Trading (спеки §16, §20).

ROADMAP criterion: «повний цикл купівлі/продажу (Market, Limit, Partial
Fill) коректно змінює баланс і журнал» — run with
``python -m pytest -k "wallet or paper or order"``.

Balances come only from the financial ledger; expected values below are
``Decimal`` literals computed by hand from the spec rules (fees: spot
0.1 % without BNB unless the wallet holds a reserve).
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.fee_engine import FeeEngine
from app.paper_trading import (
    FillError,
    OrderState,
    OrderStateError,
    OrderValidationError,
    PaperEngine,
    transition,
)
from app.wallets import (
    INITIAL_BALANCE_PRESETS,
    ExperimentRegistry,
    SpotWallet,
    WalletError,
)


@pytest.fixture
def env(tmp_path: Path):
    registry = ExperimentRegistry(tmp_path)
    exp = registry.create("baseline", initial_usdt="1000")
    wallet = SpotWallet(registry, exp.id)
    # BNB reserve = 0 → fees fall back to USDT at the full 0.1 % rate
    engine = PaperEngine(wallet, FeeEngine(bnb_balance="0"), bnb_price="600")
    return registry, exp, wallet, engine


def _user_equity(wallet: SpotWallet, prices: dict) -> Decimal:
    return wallet.summary(prices).equity_usdt


# ======================================================================
# WALLET (спека §16)
# ======================================================================
def test_wallet_presets_and_custom_balances(tmp_path: Path):
    registry = ExperimentRegistry(tmp_path)
    for preset in INITIAL_BALANCE_PRESETS:
        exp = registry.create(f"p{preset}", initial_usdt=preset)
        balances = SpotWallet(registry, exp.id).balances()
        assert balances[("available", "USDT")] == Decimal(preset)

    custom = registry.create("custom", initial_usdt="250.5")
    wallet = SpotWallet(registry, custom.id)
    assert wallet.balances()[("available", "USDT")] == Decimal("250.5")

    # стартовий BNB вимагає ціни (весь стартовий капітал — з резервом)
    with pytest.raises(WalletError, match="initial_bnb_price"):
        registry.create("bnb-noprice", initial_usdt="1000", initial_bnb="1")
    # некоректні значення відхиляються
    with pytest.raises(WalletError):
        registry.create("neg", initial_usdt="-5")
    with pytest.raises(WalletError, match="float"):
        registry.create("fl", initial_usdt=100.0)  # type: ignore[arg-type]

    rich = registry.create("with-bnb", initial_usdt="1000",
                           initial_bnb="0.5", initial_bnb_price="600")
    assert rich.initial_capital_usdt == Decimal("1300")  # 1000 + 0.5×600
    bnb_wallet = SpotWallet(registry, rich.id)
    assert bnb_wallet.balances()[("bnb", "BNB")] == Decimal("0.5")


def test_wallet_topup_is_not_profit(env):
    _reg, _exp, wallet, _engine = env
    wallet.top_up("500")
    summary = wallet.summary(prices={"BTC": "60000", "BNB": "600"})
    assert summary.available["USDT"] == Decimal("1500")
    assert summary.equity_usdt == Decimal("1500")
    # поповнення — не прибуток (спека §16)
    assert summary.realized_pnl_usdt == Decimal("0")
    assert summary.net_result_usdt == Decimal("0")
    assert summary.roi == Decimal("0")


def test_wallet_withdraw_is_not_trading_loss(env):
    _reg, _exp, wallet, _engine = env
    wallet.withdraw("200")
    summary = wallet.summary(prices={"BTC": "60000", "BNB": "600"})
    assert summary.available["USDT"] == Decimal("800")
    # зняття — не торговий збиток (спека §16)
    assert summary.realized_pnl_usdt == Decimal("0")
    assert summary.trading_fees_usdt == Decimal("0")
    assert summary.net_result_usdt == Decimal("0")


def test_wallet_internal_transfer_creates_no_capital(env):
    _reg, _exp, wallet, _engine = env
    prices = {"BTC": "60000", "BNB": "600"}
    before = _user_equity(wallet, prices)
    wallet.transfer_internal("available", "blocked", "400")
    after = _user_equity(wallet, prices)
    # внутрішні перекази не створюють додаткового капіталу (спека §16)
    assert before == after == Decimal("1000")
    balances = wallet.balances()
    assert balances[("available", "USDT")] == Decimal("600")
    assert balances[("blocked", "USDT")] == Decimal("400")
    # і жодної зміни у зовнішніх дзеркалах
    assert balances[("external_deposit", "USDT")] == Decimal("-1000")


def test_wallet_bnb_buy_and_sell_roundtrip(env):
    _reg, _exp, wallet, _engine = env
    bought = wallet.buy_bnb("600", "600")
    assert bought["bnb_qty"] == Decimal("1")
    assert bought["cost"] == Decimal("600.00000000")
    assert wallet.balances()[("bnb", "BNB")] == Decimal("1")
    assert wallet.balances()[("available", "USDT")] == Decimal("400")

    sold = wallet.sell_bnb("0.5", "700")
    # собівартість 0.5 BNB = 300, надходження 350 → прибуток +50
    assert sold["proceeds"] == Decimal("350.00000000")
    assert sold["realized"] == Decimal("50.00000000")
    balances = wallet.balances()
    assert balances[("bnb", "BNB")] == Decimal("0.5")
    assert balances[("available", "USDT")] == Decimal("750")
    summary = wallet.summary(prices={"BTC": "60000", "BNB": "700"})
    assert summary.realized_pnl_usdt == Decimal("50.00000000")
    # equity: 750 USDT + 0.5 BNB × 700 = 1100 (1000 старт + 100 прибуток)
    assert summary.equity_usdt == Decimal("1100.00000000")

    # продаж більше, ніж є — заборонено (без від'ємного резерву)
    with pytest.raises(WalletError, match="insufficient BNB"):
        wallet.sell_bnb("1", "700")


def test_wallet_archive_blocks_operations(tmp_path: Path):
    registry = ExperimentRegistry(tmp_path)
    exp = registry.create("to-archive", initial_usdt="1000")
    registry.archive(exp.id)
    with pytest.raises(WalletError, match="archived"):
        SpotWallet(registry, exp.id)
    assert registry.list() == []
    assert [e.id for e in registry.list(include_archived=True)] == [exp.id]


def test_wallet_reset_requires_confirmation_and_preserves_journal(tmp_path: Path):
    registry = ExperimentRegistry(tmp_path)
    exp = registry.create("resettable", initial_usdt="1000")
    old_ledger_path = registry.ledger_path(exp.id)
    wallet = SpotWallet(registry, exp.id)
    wallet.top_up("500")  # старий журнал має пережити скидання

    with pytest.raises(WalletError, match="confirmation"):
        registry.reset(exp.id, confirmed=False)

    fresh = registry.reset(exp.id, confirmed=True)
    assert fresh.id != exp.id
    assert registry.get(exp.id).archived is True
    # новий рахунок — чистий старт
    new_wallet = SpotWallet(registry, fresh.id)
    assert new_wallet.balances()[("available", "USDT")] == Decimal("1000")
    # старий журнал незмінний (append-only): 1000 + 500 топ-ап
    from app.financial_ledger import LedgerStore

    old = LedgerStore(old_ledger_path)
    assert old.balances()[("available", "USDT")] == Decimal("1500")


def test_wallet_summary_metrics_and_drawdown(env):
    _reg, _exp, wallet, engine = env
    prices_high = {"BTC": "60000", "BNB": "600"}
    prices_low = {"BTC": "50000", "BNB": "600"}

    engine.submit_market("BTCUSDT", "BUY", "0.01", "60000")  # fee 0.6 USDT
    summary_high = wallet.summary(prices_high)
    # equity = 399.4 USDT + 0.01 BTC × 60000 = 999.4
    assert summary_high.equity_usdt == Decimal("999.40000000")
    assert summary_high.trading_fees_usdt == Decimal("0.60000000")
    wallet.mark_equity(summary_high)

    summary_low = wallet.summary(prices_low)
    # equity = 399.4 + 0.01 × 50000 = 899.4
    assert summary_low.equity_usdt == Decimal("899.40000000")
    # нереалізований PnL: 500 − 600 = −100
    assert summary_low.unrealized_pnl_usdt == Decimal("-100.00000000")
    # чистий результат = realized 0 − fees 0.6 = −0.6; ROI = −0.6/1000
    assert summary_low.net_result_usdt == Decimal("-0.60000000")
    assert summary_low.roi == Decimal("-0.0006")
    wallet.mark_equity(summary_low)

    marked = wallet.summary(prices_low)
    # просадка від піку: 999.4 − 899.4 = 100
    assert marked.max_drawdown_usdt == Decimal("100.00000000")
    assert marked.max_drawdown_ratio == Decimal("100") / Decimal("999.4")
    assert marked.equity_marks == 2


def test_wallet_cost_basis_survives_internal_transfer(env):
    _reg, _exp, wallet, engine = env
    engine.submit_market("BTCUSDT", "BUY", "0.01", "60000")
    assert wallet.cost_basis()["BTC"] == Decimal("600.00000000")
    # внутрішній переказ BTC available → blocked не чіпає собівартість
    wallet.transfer_internal("crypto", "blocked", "0.01", asset="BTC")
    assert wallet.cost_basis()["BTC"] == Decimal("600.00000000")
    assert wallet.balances()[("blocked", "BTC")] == Decimal("0.01")
    assert "USDT" not in wallet.cost_basis()


# ======================================================================
# PAPER TRADING (спека §20) — критерій етапу
# ======================================================================
def test_paper_market_full_cycle_balance_and_journal(env):
    """Критерій Етапу 05: Market + Limit + Partial Fill → баланс і журнал."""
    registry, exp, wallet, engine = env
    prices = {"BTC": "61000", "BNB": "600"}

    # 1) Market BUY 0.01 @ 60000: notional 600, fee 0.1 % = 0.6 USDT
    buy = engine.submit_market("BTCUSDT", "BUY", "0.01", "60000")
    assert buy.state is OrderState.FILLED
    assert wallet.balances()[("available", "USDT")] == Decimal("399.40000000")
    assert wallet.balances()[("crypto", "BTC")] == Decimal("0.01")

    # 2) Limit SELL 0.01 @ 61000 — відкривається, не виконується сама
    sell = engine.submit_limit("BTCUSDT", "SELL", "0.01", "61000")
    assert sell.state is OrderState.OPEN
    assert engine.fills()[-1].qty == Decimal("0.01")  # лише buy-філ

    # 3) виконання лімітки: notional 610, fee 0.61, прибуток 10
    fill = engine.process_fill(sell.order_id, "0.01", "61000", "MAKER")
    assert sell.state is OrderState.FILLED
    assert fill.realized_pnl == Decimal("10.00000000")

    balances = wallet.balances()
    # 1000 − 600 − 0.6 + 610 − 0.61 = 1008.79
    assert balances[("available", "USDT")] == Decimal("1008.79000000")
    assert balances[("crypto", "BTC")] == Decimal("0")
    assert balances[("fees", "USDT")] == Decimal("1.21000000")
    assert balances[("realized_pnl", "USDT")] == Decimal("-10.00000000")

    # журнал — єдине джерело: нове відкриття відтворює той самий стан
    reopened = SpotWallet(registry, exp.id)
    assert reopened.balances() == balances
    # жодного створення/знищення капіталу: Σ по USDT = 0 (з дзеркалами)
    totals = reopened.ledger.asset_totals()
    assert totals["USDT"] == Decimal("0")
    assert totals["BTC"] == Decimal("0")

    summary = wallet.summary(prices)
    assert summary.realized_pnl_usdt == Decimal("10.00000000")
    assert summary.trading_fees_usdt == Decimal("1.21000000")
    assert summary.net_result_usdt == Decimal("8.79000000")    # 10 − 1.21
    assert summary.equity_usdt == Decimal("1008.79000000")     # 1000 + 8.79
    # повна історія: 1 deposit + 2 fill-и + 2 fee = 5 операцій
    assert reopened.ledger.count_transactions() == 5
    assert len(engine.history()) == 4  # 2 orders + 2 fills


def test_paper_limit_is_not_filled_on_price_touch_alone(env):
    _reg, _exp, wallet, engine = env
    before = wallet.ledger.count_transactions()
    # ціна ринку (60000) уже «дотикається» до лімітки 59000 — але це
    # не виконання: спека §20 забороняє вважати дотик виконанням
    order = engine.submit_limit("BTCUSDT", "BUY", "0.01", "59000")
    assert order.state is OrderState.OPEN
    assert order.filled_qty == Decimal("0")
    assert engine.fills() == []
    assert wallet.ledger.count_transactions() == before

    # виконання лише явною подією — і за ціною не вище лімітки
    fill = engine.process_fill(order.order_id, "0.01", "59000", "MAKER")
    assert order.state is OrderState.FILLED
    assert fill.price == Decimal("59000")
    with pytest.raises(FillError, match="above limit"):
        # backfill вище лімітки неможливий (але замовлення вже FILLED —
        # перевіряємо правило на свіжій лімітці)
        fresh = engine.submit_limit("BTCUSDT", "BUY", "0.01", "58000")
        engine.process_fill(fresh.order_id, "0.01", "58001", "MAKER")


def test_paper_partial_fill_and_cancel(env):
    _reg, _exp, wallet, engine = env
    # ліквідності лише на 0.004 з 0.01 → часткове виконання
    order = engine.submit_market(
        "BTCUSDT", "BUY", "0.01", "61000", available_qty="0.004"
    )
    assert order.state is OrderState.PARTIALLY_FILLED
    assert order.filled_qty == Decimal("0.004")
    assert order.remaining == Decimal("0.006")
    # notional 0.004 × 61000 = 244, fee 0.244 → 1000 − 244 − 0.244
    balances = wallet.balances()
    assert balances[("crypto", "BTC")] == Decimal("0.004")
    assert balances[("available", "USDT")] == Decimal("755.75600000")

    engine.cancel(order.order_id)
    assert order.state is OrderState.CANCELED
    # залишок не виконався — баланс не змінився після скасування
    assert wallet.balances()[("crypto", "BTC")] == Decimal("0.004")


def test_paper_state_machine_rejects_impossible_transitions(env):
    _reg, _exp, _wallet, engine = env
    # заборонені переходи
    with pytest.raises(OrderStateError, match="not allowed"):
        transition(OrderState.FILLED, OrderState.CANCELED)
    with pytest.raises(OrderStateError, match="not allowed"):
        transition(OrderState.OPEN, OrderState.VALIDATED)
    with pytest.raises(OrderStateError, match="terminal"):
        transition(OrderState.REJECTED, OrderState.OPEN)

    order = engine.submit_limit("BTCUSDT", "BUY", "0.01", "59000")
    engine.process_fill(order.order_id, "0.01", "59000", "MAKER")
    assert order.state is OrderState.FILLED
    # скасування виконаного ордера неможливе
    with pytest.raises(OrderStateError, match="not allowed"):
        engine.cancel(order.order_id)


def test_paper_fill_ids_unique_and_traceable(env):
    _reg, _exp, wallet, engine = env
    order = engine.submit_limit("BTCUSDT", "BUY", "0.006", "60000")
    f1 = engine.process_fill(order.order_id, "0.002", "60000", "MAKER")
    f2 = engine.process_fill(order.order_id, "0.002", "60000", "MAKER")
    f3 = engine.process_fill(order.order_id, "0.002", "60000", "TAKER")
    ids = [f1.fill_id, f2.fill_id, f3.fill_id]
    assert len(set(ids)) == 3                      # унікальні ID (спека §20)
    assert order.fill_ids == ids
    assert order.state is OrderState.FILLED
    # кожен філ має посилання на свої транзакції журналу
    for f in (f1, f2, f3):
        assert f.fill_tx_id is not None
        assert f.fee_tx_id is not None
        assert wallet.ledger.get_transaction(f.fill_tx_id) is not None


def test_paper_fill_wins_cancel_race(env):
    """Конкуруючі події виконання і скасування (спека §20)."""
    _reg, _exp, _wallet, engine = env
    order = engine.submit_limit("BTCUSDT", "BUY", "0.01", "59000")
    engine.begin_cancel(order.order_id)
    assert order.state is OrderState.CANCEL_PENDING
    # філ, що прийшов під час скасування, ВИИГРИВАЄ
    engine.process_fill(order.order_id, "0.01", "59000", "MAKER")
    assert order.state is OrderState.FILLED
    # фіналізація скасування тепер неможлива
    with pytest.raises(OrderStateError, match="not allowed"):
        engine.finalize_cancel(order.order_id)


def test_paper_fee_paid_from_bnb_reserve(tmp_path: Path):
    registry = ExperimentRegistry(tmp_path)
    exp = registry.create(
        "bnb-holder", initial_usdt="1000",
        initial_bnb="1", initial_bnb_price="600",
    )
    wallet = SpotWallet(registry, exp.id)
    engine = PaperEngine(wallet, FeeEngine(bnb_balance="0"), bnb_price="600")
    fill = engine.submit_market("BTCUSDT", "BUY", "0.01", "60000")
    assert fill.state is OrderState.FILLED
    record = engine.fills()[0]
    # знижка 25 %: fee 600 × 0.00075 = 0.45 USDT у BNB: 0.45/600 = 0.00075
    assert record.fee_charged_in == "BNB"
    assert record.bnb_spent == Decimal("0.00075000")
    assert record.fee_usdt_equivalent == Decimal("0.45000000")
    balances = wallet.balances()
    # USDT не чіпається комісією: 1000 − 600 = 400
    assert balances[("available", "USDT")] == Decimal("400.00000000")
    assert balances[("bnb", "BNB")] == Decimal("0.99925000")  # 1 − 0.00075
    assert balances[("fees", "USDT")] == Decimal("0.45000000")
    assert record.warnings == ()


def test_paper_fee_fallback_warns_when_bnb_insufficient(tmp_path: Path):
    registry = ExperimentRegistry(tmp_path)
    exp = registry.create(
        "bnb-poor", initial_usdt="1000",
        initial_bnb="0.0001", initial_bnb_price="600",
    )
    wallet = SpotWallet(registry, exp.id)
    engine = PaperEngine(wallet, FeeEngine(bnb_balance="0"), bnb_price="600")
    engine.submit_market("BTCUSDT", "BUY", "0.01", "60000")
    record = engine.fills()[0]
    # потрібно 0.00075 BNB, є лише 0.0001 → резервна модель (§17)
    assert record.fee_charged_in == "QUOTE"
    assert record.bnb_spent == Decimal("0")
    assert record.fee_usdt_equivalent == Decimal("0.60000000")  # без знижки
    joined = " ".join(record.warnings)
    assert "insufficient" in joined and "discount not realized" in joined
    # резерв не пішов у мінус і не змінився
    assert wallet.balances()[("bnb", "BNB")] == Decimal("0.00010000")
    # USDT заплатив повну комісію: 1000 − 600 − 0.6 = 399.4
    assert wallet.balances()[("available", "USDT")] == Decimal("399.40000000")


def test_paper_fill_insufficient_funds_leaves_journal_untouched(env):
    _reg, _exp, wallet, engine = env
    before = wallet.ledger.count_transactions()
    with pytest.raises(FillError, match="insufficient USDT"):
        engine.submit_market("BTCUSDT", "BUY", "0.1", "60000")  # 6000 > 1000
    assert wallet.ledger.count_transactions() == before
    # ордер відкрився, але філу не було — стан можна довести до кінця
    orders = engine.orders()
    assert orders[0].state is OrderState.OPEN
    assert orders[0].filled_qty == Decimal("0")


def test_paper_sell_without_holdings_rejected(env):
    _reg, _exp, wallet, engine = env
    before = wallet.ledger.count_transactions()
    order = engine.submit_limit("BTCUSDT", "SELL", "0.01", "70000")
    with pytest.raises(FillError, match="insufficient BTC"):
        engine.process_fill(order.order_id, "0.01", "70000", "MAKER")
    assert wallet.ledger.count_transactions() == before
    assert order.state is OrderState.OPEN


def test_paper_invalid_submit_lands_in_rejected(env):
    _reg, _exp, _wallet, engine = env
    zero = engine.submit_market("BTCUSDT", "BUY", "0", "60000")
    assert zero.state is OrderState.REJECTED
    assert "qty" in (zero.reject_reason or "")

    bad_symbol = engine.submit_market("BTCUSD", "BUY", "1", "60000")
    assert bad_symbol.state is OrderState.REJECTED

    as_float = engine.submit_market("BTCUSDT", "BUY", 0.01, 60000)  # type: ignore[arg-type]
    assert as_float.state is OrderState.REJECTED
    assert "float" in (as_float.reject_reason or "")
    # відхилений ордер — у реєстрі, але без філів
    assert engine.fills() == []
    assert engine.get_order(as_float.order_id).state is OrderState.REJECTED


def test_paper_expire_order(env):
    _reg, _exp, _wallet, engine = env
    order = engine.submit_limit("BTCUSDT", "BUY", "0.01", "59000")
    engine.expire(order.order_id)
    assert order.state is OrderState.EXPIRED
    with pytest.raises(OrderStateError, match="not fillable"):
        engine.process_fill(order.order_id, "0.01", "59000", "MAKER")


def test_paper_history_merges_orders_and_fills(env):
    _reg, _exp, _wallet, engine = env
    engine.submit_market("BTCUSDT", "BUY", "0.01", "60000")
    limit = engine.submit_limit("BTCUSDT", "SELL", "0.01", "61000")
    engine.process_fill(limit.order_id, "0.01", "61000", "MAKER")
    history = engine.history()
    kinds = [e["kind"] for e in history]
    assert kinds.count("order") == 2
    assert kinds.count("fill") == 2
    # хронологічний порядок
    timestamps = [e["ts"] for e in history]
    assert timestamps == sorted(timestamps)
