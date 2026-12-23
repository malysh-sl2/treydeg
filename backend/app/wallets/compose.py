"""Ledger posting composition shared by the wallet and the paper engine.

Both modules sell/buy the same way, so the cost-basis replay and the
realized-PnL signs stay identical no matter who executed the trade.

Sign conventions (документовано):

* realized profit → **CREDIT** on ``realized_pnl`` (D−C balance goes
  negative) — metrics display it negated, so profit reads positive;
* values are exact: every leg's value is quantized once (8 dp HALF_UP)
  and both sides of L1 reuse the *same* number — no rounding drift.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.financial_ledger import Posting, Side

Q8 = Decimal("0.00000001")       # money/qty quantum (8 dp)
RATE12 = Decimal("0.000000000001")  # valuation-rate quantum (12 dp)


def quant8(value: Decimal) -> Decimal:
    return value.quantize(Q8, rounding=ROUND_HALF_UP)


def compose_buy(
    account: str,
    asset: str,
    qty: Decimal,
    price: Decimal,
    *,
    quote_asset: str = "USDT",
    quote_account: str = "available",
) -> list[Posting]:
    """Buy legs: Dr asset (qty @ price) / Cr quote (same value)."""
    value = quant8(qty * price)
    if value <= 0:
        raise ValueError("buy notional rounds to zero")
    return [
        Posting(
            account_id=account,
            asset=asset,
            side=Side.DEBIT,
            quantity=str(qty),
            valuation_currency=quote_asset,
            valuation_rate=str(price),
        ),
        Posting(
            account_id=quote_account,
            asset=quote_asset,
            side=Side.CREDIT,
            quantity=str(value),
            valuation_currency=quote_asset,
            valuation_rate="1",
        ),
    ]


def compose_sell(
    account: str,
    asset: str,
    qty: Decimal,
    price: Decimal,
    basis_total: Decimal,
    holdings: Decimal,
) -> tuple[list[Posting], Decimal, Decimal]:
    """Sell legs at cost basis + realized-PnL difference.

    Returns ``(postings, realized, basis_removed)``:

    * rate = average cost (12 dp), basis_removed = qty × rate (8 dp);
    * proceeds N = qty × price (8 dp);
    * profit (N > basis) → CREDIT realized_pnl; loss → DEBIT.

    Requires ``holdings >= qty > 0`` and a positive basis.
    """
    if qty <= 0:
        raise ValueError("qty must be > 0")
    if holdings < qty:
        raise ValueError(f"selling {qty} but only {holdings} held")
    if basis_total <= 0:
        raise ValueError("no cost basis for the position (basis <= 0)")

    avg = (basis_total / holdings).quantize(RATE12, rounding=ROUND_HALF_UP)
    if avg <= 0:
        raise ValueError("average cost rounds to zero")
    basis_removed = quant8(qty * avg)
    proceeds = quant8(qty * price)
    realized = proceeds - basis_removed  # both already 8 dp → ≤ 8 dp

    legs = [
        Posting(
            account_id="available",
            asset="USDT",
            side=Side.DEBIT,
            quantity=str(proceeds),
            valuation_currency="USDT",
            valuation_rate="1",
        ),
        Posting(
            account_id=account,
            asset=asset,
            side=Side.CREDIT,
            quantity=str(qty),
            valuation_currency="USDT",
            valuation_rate=str(avg),
        ),
    ]
    if realized != 0:
        magnitude = abs(realized)
        legs.append(
            Posting(
                account_id="realized_pnl",
                asset="USDT",
                side=Side.CREDIT if realized > 0 else Side.DEBIT,
                quantity=str(magnitude),
                valuation_currency="USDT",
                valuation_rate="1",
            )
        )
    return legs, realized, basis_removed
