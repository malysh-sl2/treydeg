"""Per-fill fee computation, BNB conversion and shortage handling
(spec section 17: BNB FEE ENGINE).

Core formulas (verbatim from the spec)::

    fee_without_discount = executed_notional × applicable_rate
    fee_with_discount    = eligible_fee × (1 - discount_rate)
                           + non_discountable_fee
    bnb_amount           = fee_with_discount_usdt / bnb_conversion_price

Rules honoured here:

* one computation **per actual fill** — notional, maker/taker role,
  partial fills each get their own line;
* the liquidity role is an **input** of the fill — a Limit order is never
  assumed to be Maker (if it takes liquidity, the caller passes TAKER);
* BNB discount applies **only** to trading fees — never to funding;
* insufficient BNB never drives the balance negative: the documented
  fallback model charges the quote asset instead (discount not
  realized), recalculates the cost, emits a warning and — when the
  ``block_on_bnb_exhausted`` setting is on — flags that new entries must
  be blocked by the caller;
* rounding: USDT fees and BNB amounts to **8 decimals, ROUND_HALF_UP**
  (same money scale as the ledger); notional inputs are exact Decimals.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

from .errors import FeeEngineError
from .schedule import FeeRate, FeeSchedule, Liquidity, Market

#: money/BNB quantum — 8 dp, HALF_UP (документовані правила округлення)
FEE_QUANT = Decimal("0.00000001")
BNB_QUANT = FEE_QUANT


def _dec(value, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise FeeEngineError(f"{name}: binary float forbidden — pass str/Decimal")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise FeeEngineError(f"{name}: {value!r} is not a valid decimal") from exc
    if not dec.is_finite():
        raise FeeEngineError(f"{name}: must be finite, got {value!r}")
    return dec


def _quant(value: Decimal) -> Decimal:
    return value.quantize(FEE_QUANT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Fill:
    """One executed fill — the atomic unit of fee computation."""

    market: Market
    symbol: str
    liquidity: Liquidity          # from execution, NEVER inferred from order type
    notional: Decimal            # executed notional (futures: not initial margin)
    bnb_price: Decimal           # BNB/USDT price at execution time


@dataclass(frozen=True)
class FeeQuote:
    """Pure computation result — no wallet state touched."""

    rate: FeeRate
    fee_without_bnb: Decimal     # Σ notional × rate (кількість без BNB)
    fee_with_bnb: Decimal        # after the BNB discount rule
    saving: Decimal              # fee_without − fee_with (≥ 0 for positive rates)
    bnb_needed: Decimal          # fee_with / bnb_price, 8 dp HALF_UP
    bnb_price: Decimal

    @property
    def discount_realized(self) -> bool:
        return self.saving > 0


@dataclass(frozen=True)
class FeePayment:
    """What actually happened when the fill was paid."""

    quote: FeeQuote
    fee_charged: Decimal         # USDT-equivalent actually paid
    charged_in: Literal["BNB", "QUOTE", "NONE"]
    bnb_spent: Decimal
    bnb_value_at_payment: Decimal  # bnb_spent × price, USDT (для статистики)
    warnings: tuple[str, ...] = ()


def plan_payment(
    quote: FeeQuote,
    bnb_available: Decimal,
    *,
    block_on_exhausted: bool = False,
) -> tuple[Decimal, Decimal, Literal["BNB", "QUOTE", "NONE"], tuple[str, ...]]:
    """Pure payment decision — shared by ``FeeEngine.pay`` and the
    paper-trading engine (one implementation of the §17 fallback model).

    Returns ``(fee_charged_usdt, bnb_spent, charged_in, warnings)``:

    * fee ≤ 0 (zero/rebate) → nothing to pay (``NONE``);
    * enough BNB → pay in BNB; the USDT-equivalent charged is
      ``bnb_spent × bnb_price`` (8 dp — may differ from the pre-conversion
      fee by rounding dust ≤ 1e-8; documented);
    * insufficient BNB → quote asset **without** the discount, BNB
      untouched (never negative), warnings, optional block notice.
    """
    if quote.fee_with_bnb <= 0:
        return quote.fee_with_bnb, Decimal("0"), "NONE", ()
    if quote.bnb_needed <= bnb_available:
        charged = _quant(quote.bnb_needed * quote.bnb_price)
        return charged, quote.bnb_needed, "BNB", ()
    warnings = [
        "BNB reserve insufficient: charged in quote asset without the "
        "BNB discount (fallback model); BNB balance left untouched"
    ]
    if quote.saving > 0:
        warnings.append(
            f"discount not realized: paid {quote.fee_without_bnb} instead "
            f"of {quote.fee_with_bnb} (saving lost {quote.saving})"
        )
    if block_on_exhausted:
        warnings.append(
            "setting active: block new entries until the BNB reserve "
            "is restocked (caller must apply the block)"
        )
    return quote.fee_without_bnb, Decimal("0"), "QUOTE", tuple(warnings)


@dataclass
class _PaymentRecord:
    fee_without: Decimal
    charged: Decimal
    bnb_spent: Decimal
    bnb_value: Decimal
    price: Decimal


class FeeEngine:
    """Stateful fee runner: schedule + BNB reserve + payment history.

    In-memory by design (stage 04): persistence of the BNB reserve and
    wallet balances belongs to stage 05 (``wallets``), which will post
    the very same numbers into the financial ledger.
    """

    def __init__(
        self,
        schedule: FeeSchedule | None = None,
        *,
        vip_level: int = 0,
        bnb_balance: Decimal | str = "0",
        block_on_bnb_exhausted: bool = False,
    ) -> None:
        self.schedule = schedule if schedule is not None else FeeSchedule()
        self.vip_level = vip_level
        self.block_on_bnb_exhausted = block_on_bnb_exhausted
        self._bnb_balance = _dec(bnb_balance, "bnb_balance")
        if self._bnb_balance < 0:
            raise FeeEngineError("bnb_balance must be >= 0 (no negative balances)")
        self._payments: list[_PaymentRecord] = []
        self._restock_cost = Decimal(0)
        self._bnb_used_total = Decimal(0)
        # last BNB spends for the «fills until exhaustion» estimate
        self._recent_bnb_spent: deque[Decimal] = deque(maxlen=20)

    # ------------------------------------------------------------------
    # pure computation
    # ------------------------------------------------------------------
    def quote(self, fill: Fill) -> FeeQuote:
        """Compute the fee for one fill — no state, no side effects."""
        notional = _dec(fill.notional, "notional")
        if notional < 0:
            raise FeeEngineError("notional must be >= 0")
        bnb_price = _dec(fill.bnb_price, "bnb_price")
        if bnb_price <= 0:
            raise FeeEngineError("bnb_price must be > 0")

        rate = self.schedule.resolve(
            fill.market, fill.liquidity, symbol=fill.symbol, vip_level=self.vip_level
        )
        fee_without = _quant(notional * rate.rate)

        eligible_rate = rate.rate - rate.non_discountable_rate
        eligible_fee = notional * eligible_rate
        non_disc_fee = notional * rate.non_discountable_rate
        fee_with = _quant(
            eligible_fee * (Decimal("1") - rate.discount_rate) + non_disc_fee
        )
        saving = fee_without - fee_with
        bnb_needed = (
            _quant(fee_with / bnb_price) if fee_with > 0 else Decimal("0")
        )
        return FeeQuote(
            rate=rate,
            fee_without_bnb=fee_without,
            fee_with_bnb=fee_with,
            saving=saving,
            bnb_needed=bnb_needed,
            bnb_price=bnb_price,
        )

    # ------------------------------------------------------------------
    # payment (stateful): BNB first, documented fallback otherwise
    # ------------------------------------------------------------------
    def pay(self, fill: Fill) -> FeePayment:
        """Charge one fill: spend BNB when possible, else fallback model."""
        quote = self.quote(fill)
        charged, bnb_spent, charged_in, warnings = plan_payment(
            quote,
            self._bnb_balance,
            block_on_exhausted=self.block_on_bnb_exhausted,
        )
        if bnb_spent > 0:
            self._bnb_balance -= bnb_spent
        payment = FeePayment(
            quote=quote,
            fee_charged=charged,
            charged_in=charged_in,
            bnb_spent=bnb_spent,
            bnb_value_at_payment=(
                _quant(bnb_spent * quote.bnb_price)
                if bnb_spent > 0
                else Decimal("0")
            ),
            warnings=warnings,
        )
        self._record(payment)
        return payment

    def _record(self, payment: FeePayment) -> None:
        self._payments.append(
            _PaymentRecord(
                fee_without=payment.quote.fee_without_bnb,
                charged=payment.fee_charged,
                bnb_spent=payment.bnb_spent,
                bnb_value=payment.bnb_value_at_payment,
                price=payment.quote.bnb_price,
            )
        )
        if payment.bnb_spent > 0:
            self._bnb_used_total += payment.bnb_spent
            self._recent_bnb_spent.append(payment.bnb_spent)

    # ------------------------------------------------------------------
    # BNB reserve management (віртуальна купівля — stage 05 wires the wallet)
    # ------------------------------------------------------------------
    @property
    def bnb_balance(self) -> Decimal:
        return self._bnb_balance

    def restock_bnb(self, amount: Decimal | str, price: Decimal | str) -> Decimal:
        """Virtual BNB purchase: adds reserve, returns the quote cost."""
        qty = _dec(amount, "amount")
        bnb_price = _dec(price, "price")
        if qty <= 0 or bnb_price <= 0:
            raise FeeEngineError("restock amount and price must be > 0")
        cost = _quant(qty * bnb_price)
        self._bnb_balance += qty
        self._restock_cost += cost
        return cost

    # ------------------------------------------------------------------
    # reporting (spec: «окремо показувати …»)
    # ------------------------------------------------------------------
    def stats(
        self,
        bnb_price_now: Decimal | str,
        bnb_price_reference: Decimal | str | None = None,
    ) -> "FeeStats":
        price_now = _dec(bnb_price_now, "bnb_price_now")
        if price_now <= 0:
            raise FeeEngineError("bnb_price_now must be > 0")
        fees_without = sum((p.fee_without for p in self._payments), Decimal(0))
        fees_actual = sum((p.charged for p in self._payments), Decimal(0))
        savings = fees_without - fees_actual
        bnb_value_used = sum((p.bnb_value for p in self._payments), Decimal(0))

        estimate: int | None = None
        if self._recent_bnb_spent:
            avg = sum(self._recent_bnb_spent, Decimal(0)) / len(self._recent_bnb_spent)
            if avg > 0:
                estimate = int(self._bnb_balance // avg)

        value_change: Decimal | None = None
        if bnb_price_reference is not None:
            ref = _dec(bnb_price_reference, "bnb_price_reference")
            value_change = _quant(self._bnb_balance * (price_now - ref))

        return FeeStats(
            fees_without_bnb=_quant(fees_without),
            fees_with_bnb=_quant(fees_actual),
            savings=_quant(savings),
            bnb_used=self._bnb_used_total,
            bnb_value_used=bnb_value_used,
            bnb_reserve=self._bnb_balance,
            bnb_reserve_value=_quant(self._bnb_balance * price_now),
            estimated_fills_until_exhaustion=estimate,
            bnb_market_value_change=value_change,
            virtual_bnb_purchase_cost=self._restock_cost,
            payments_count=len(self._payments),
        )


@dataclass(frozen=True)
class FeeStats:
    """«Окремо показувати» list from spec section 17."""

    fees_without_bnb: Decimal       # комісії без BNB (що коштувало б)
    fees_with_bnb: Decimal          # комісії фактично (з BNB де можливо)
    savings: Decimal                # економія
    bnb_used: Decimal               # кількість використаного BNB
    bnb_value_used: Decimal         # вартість використаного BNB (на момент списань)
    bnb_reserve: Decimal            # поточний резерв BNB
    bnb_reserve_value: Decimal      # резерв у поточній ціні
    estimated_fills_until_exhaustion: int | None
    bnb_market_value_change: Decimal | None   # зміна ринкової вартості резерву
    virtual_bnb_purchase_cost: Decimal        # витрати на віртуальну купівлю BNB
    payments_count: int


# ----------------------------------------------------------------------
# standalone helpers (pure functions — golden tests target these)
# ----------------------------------------------------------------------
def break_even_price(
    entry_price: Decimal | str,
    entry_fee_rate: Decimal | str,
    exit_fee_rate: Decimal | str,
) -> Decimal:
    """Sell price where net PnL == 0 (спред/прослизання відсутні).

    ``P × (1 − r_exit) = C × (1 + r_entry)``  →  full precision; the
    caller applies exchange rounding (golden test 09 checks 10 dp).
    """
    c = _dec(entry_price, "entry_price")
    r_in = _dec(entry_fee_rate, "entry_fee_rate")
    r_out = _dec(exit_fee_rate, "exit_fee_rate")
    if c <= 0:
        raise FeeEngineError("entry_price must be > 0")
    if r_out >= 1:
        raise FeeEngineError("exit_fee_rate must be < 1")
    return c * (Decimal("1") + r_in) / (Decimal("1") - r_out)


def funding_fee(
    notional: Decimal | str,
    funding_rate: Decimal | str,
    direction: Literal["LONG", "SHORT"],
) -> Decimal:
    """Funding is NEVER discounted by BNB (spec section 17).

    Positive funding rate: LONG pays, SHORT receives (and vice versa
    for a negative rate). Returns the signed cost for the position.
    """
    n = _dec(notional, "notional")
    r = _dec(funding_rate, "funding_rate")
    fee = _quant(abs(n) * r)
    if direction == "LONG":
        return fee
    if direction == "SHORT":
        return -fee
    raise FeeEngineError(f"direction must be LONG or SHORT, got {direction!r}")


def fee_in_received_asset(
    received_qty: Decimal | str, fee_rate: Decimal | str
) -> Decimal:
    """Fee charged in the received spot asset (e.g. buy BTC → pay in BTC).

    Returns the amount taken from ``received_qty`` (8 dp HALF_UP).
    """
    qty = _dec(received_qty, "received_qty")
    r = _dec(fee_rate, "fee_rate")
    if qty < 0:
        raise FeeEngineError("received_qty must be >= 0")
    return _quant(qty * r)
