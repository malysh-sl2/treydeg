"""Portfolio metrics for the wallet screen (spec section 16 «Показувати»).

All numbers are derived from the financial ledger plus a caller-supplied
price snapshot — never from wallet-side shadow state.

Sign conventions:

* ``realized_pnl_usdt`` — the ledger account is double-entry: profit is
  a CREDIT (negative D−C balance), so the metric is **negated** →
  profit reads as a positive number;
* ``trading_fees_usdt`` / ``funding_usdt`` — positive = paid;
* ``net_result = realized − fees − funding``;
* ``roi = net / initial_capital`` (``None`` when the start capital is 0);
* drawdown — peak-to-trough over explicitly recorded equity marks
  (``SpotWallet.mark_equity``), absolute and as a ratio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app.financial_ledger import LedgerStore

from .registry import Experiment, WalletError, _dec

#: accounts that hold user value (equity components)
_USER_ACCOUNTS = frozenset({"available", "blocked", "crypto", "bnb"})


@dataclass(frozen=True)
class PortfolioSummary:
    experiment_id: str
    experiment_name: str
    initial_capital_usdt: Decimal
    available: dict[str, Decimal]          # per asset (available account)
    blocked: dict[str, Decimal]            # per asset (blocked account)
    crypto_value_usdt: Decimal             # вартість криптоактивів
    bnb_value_usdt: Decimal                # вартість BNB
    equity_usdt: Decimal                   # загальна Equity
    realized_pnl_usdt: Decimal             # реалізований PnL (+ = прибуток)
    unrealized_pnl_usdt: Decimal           # нереалізований PnL
    trading_fees_usdt: Decimal             # торгові комісії (сплачені)
    funding_usdt: Decimal                  # funding (сплачений)
    net_result_usdt: Decimal               # чистий результат
    roi: Decimal | None                    # net / start capital
    max_drawdown_usdt: Decimal | None      # просадка (abs, за позначками)
    max_drawdown_ratio: Decimal | None     # просадка (від піку, частка)
    equity_marks: int = 0


def _price(prices: dict, asset: str) -> Decimal | None:
    if asset == "USDT":
        return Decimal("1")
    raw = prices.get(asset)
    if raw is None:
        return None
    return _dec(raw, f"price[{asset}]", positive=True) if Decimal(str(raw)) > 0 else None


def compute_summary(
    experiment: Experiment,
    ledger: LedgerStore,
    prices: dict[str, str | Decimal],
    equity_marks: list[tuple[str, Decimal]] | None = None,
) -> PortfolioSummary:
    balances = ledger.balances()

    def per_account(account: str) -> dict[str, Decimal]:
        return {
            asset: qty
            for (acct, asset), qty in balances.items()
            if acct == account and qty != 0
        }

    available = per_account("available")
    blocked = per_account("blocked")

    # --- value of holdings ------------------------------------------
    crypto_value = Decimal(0)
    bnb_value = Decimal(0)
    total_user_value = Decimal(0)
    for (account, asset), qty in balances.items():
        if account not in _USER_ACCOUNTS or qty == 0:
            continue
        price = _price(prices, asset)
        if price is None:
            raise WalletError(
                f"no price provided for held asset {asset!r} — equity "
                "cannot be computed (pass a complete price snapshot)"
            )
        value = qty * price
        total_user_value += value
        if asset == "BNB":
            bnb_value += value
        elif asset != "USDT":
            crypto_value += value
        # USDT holdings fold into total_user_value via price=1

    # --- PnL / fees / funding (ledger-derived) ----------------------
    realized = -balances.get(("realized_pnl", "USDT"), Decimal(0))  # profit + 
    fees = balances.get(("fees", "USDT"), Decimal(0))
    funding = balances.get(("funding", "USDT"), Decimal(0))
    net = realized - fees - funding

    # --- unrealized PnL ---------------------------------------------
    unrealized = Decimal(0)
    for asset, qty in {**per_account("crypto"), **per_account("bnb")}.items():
        if asset == "USDT" or qty == 0:
            continue
        price = _price(prices, asset)
        if price is None:
            raise WalletError(f"no price provided for held asset {asset!r}")
        basis = _basis_for(ledger, asset)
        unrealized += qty * price - basis

    # --- ROI ---------------------------------------------------------
    initial = experiment.initial_capital_usdt
    roi = (net / initial) if initial > 0 else None

    # --- drawdown over recorded equity marks -------------------------
    dd_usdd: Decimal | None = None
    dd_ratio: Decimal | None = None
    marks = equity_marks or []
    if marks:
        peak = marks[0][1]
        worst: Decimal | None = None
        worst_ratio: Decimal | None = None
        for _ts, equity in marks:
            if equity > peak:
                peak = equity
            if peak > 0:
                drop = peak - equity
                ratio = drop / peak
                if worst is None or drop > worst:
                    worst, worst_ratio = drop, ratio
        dd_usdd, dd_ratio = worst, worst_ratio

    return PortfolioSummary(
        experiment_id=experiment.id,
        experiment_name=experiment.name,
        initial_capital_usdt=initial,
        available=available,
        blocked=blocked,
        crypto_value_usdt=crypto_value,
        bnb_value_usdt=bnb_value,
        equity_usdt=total_user_value,
        realized_pnl_usdt=realized,
        unrealized_pnl_usdt=unrealized,
        trading_fees_usdt=fees,
        funding_usdt=funding,
        net_result_usdt=net,
        roi=roi,
        max_drawdown_usdt=dd_usdd,
        max_drawdown_ratio=dd_ratio,
        equity_marks=len(marks),
    )


def _basis_for(ledger: LedgerStore, asset: str) -> Decimal:
    """Net value flow of one asset across the whole journal (basis)."""
    conn = ledger._connect()
    try:
        rows = conn.execute(
            "SELECT side, value FROM ledger_postings WHERE asset = ?",
            (asset,),
        ).fetchall()
    finally:
        conn.close()
    basis = Decimal(0)
    for row in rows:
        delta = Decimal(row["value"])
        if row["side"] == "CREDIT":
            delta = -delta
        basis += delta
    return basis
