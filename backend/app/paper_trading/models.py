"""Order/fill models and the formal lifecycle state machine
(spec section 20: PAPER TRADING ТА ЖИТТЄВИЙ ЦИКЛ ОРДЕРА).

Allowed transitions (спека §20). Impossible transitions raise
``OrderStateError`` — «Не дозволяти неможливі переходи станів»::

    CREATED        → VALIDATED | REJECTED
    VALIDATED      → RISK_APPROVED | REJECTED
    RISK_APPROVED  → SUBMITTED | REJECTED
    SUBMITTED      → OPEN | REJECTED
    OPEN           → PARTIALLY_FILLED | FILLED | CANCEL_PENDING
                     | EXPIRED | REJECTED
    PARTIALLY_FILLED → PARTIALLY_FILLED | FILLED | CANCEL_PENDING | EXPIRED
    CANCEL_PENDING → CANCELED | PARTIALLY_FILLED | FILLED
    FILLED / CANCELED / REJECTED / EXPIRED → (terminal)

``CANCEL_PENDING`` accepting a fill is the documented handling of the
competing execution/cancellation events: **the fill wins** if it arrives
while cancellation is pending; a later cancel of a FILLED order is
rejected. Stage-05 approval is a pass-through (risk checks arrive with
stage 06); the state exists so the formal lifecycle is complete.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Literal


class OrderState(str, Enum):
    CREATED = "CREATED"
    VALIDATED = "VALIDATED"
    RISK_APPROVED = "RISK_APPROVED"
    SUBMITTED = "SUBMITTED"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCEL_PENDING = "CANCEL_PENDING"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


ALLOWED_TRANSITIONS: dict[OrderState, frozenset[OrderState]] = {
    OrderState.CREATED: frozenset({OrderState.VALIDATED, OrderState.REJECTED}),
    OrderState.VALIDATED: frozenset(
        {OrderState.RISK_APPROVED, OrderState.REJECTED}
    ),
    OrderState.RISK_APPROVED: frozenset(
        {OrderState.SUBMITTED, OrderState.REJECTED}
    ),
    OrderState.SUBMITTED: frozenset({OrderState.OPEN, OrderState.REJECTED}),
    OrderState.OPEN: frozenset(
        {
            OrderState.PARTIALLY_FILLED,
            OrderState.FILLED,
            OrderState.CANCEL_PENDING,
            OrderState.EXPIRED,
            OrderState.REJECTED,
        }
    ),
    OrderState.PARTIALLY_FILLED: frozenset(
        {
            OrderState.PARTIALLY_FILLED,
            OrderState.FILLED,
            OrderState.CANCEL_PENDING,
            OrderState.EXPIRED,
        }
    ),
    # fill-vs-cancel race: a fill arriving during CANCEL_PENDING wins
    OrderState.CANCEL_PENDING: frozenset(
        {OrderState.CANCELED, OrderState.PARTIALLY_FILLED, OrderState.FILLED}
    ),
    OrderState.FILLED: frozenset(),
    OrderState.CANCELED: frozenset(),
    OrderState.REJECTED: frozenset(),
    OrderState.EXPIRED: frozenset(),
}

TERMINAL_STATES = frozenset(
    {s for s, targets in ALLOWED_TRANSITIONS.items() if not targets}
)

#: stage-05 subset; Stop/TP/SL/Trailing/PostOnly/ReduceOnly/Futures —
#: stages 06/15/16 (документовано в ORDER_LIFECYCLE.md)
OrderType = Literal["MARKET", "LIMIT"]
OrderSide = Literal["BUY", "SELL"]
Liquidity = Literal["MAKER", "TAKER"]


class OrderStateError(Exception):
    """Impossible lifecycle transition (спека §20)."""


class OrderValidationError(Exception):
    """The order cannot be created as specified."""


class FillError(Exception):
    """The fill cannot be applied (funds/holdings/price/state rules)."""


def transition(current: OrderState, target: OrderState) -> OrderState:
    """Apply the state machine; raise on any impossible move."""
    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise OrderStateError(
            f"transition {current.value} → {target.value} is not allowed"
            + (
                " (terminal state)"
                if current in TERMINAL_STATES
                else f"; allowed: {sorted(s.value for s in allowed)}"
            )
        )
    return target


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def _dec(value, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise OrderValidationError(
            f"{name}: binary float forbidden — pass str/Decimal"
        )
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise OrderValidationError(f"{name}: {value!r} is not a valid decimal") from exc
    if not dec.is_finite():
        raise OrderValidationError(f"{name}: must be finite")
    return dec


@dataclass
class Order:
    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    qty: Decimal
    limit_price: Decimal | None          # required for LIMIT
    state: OrderState = OrderState.CREATED
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    filled_qty: Decimal = Decimal("0")
    fill_ids: list[str] = field(default_factory=list)
    reject_reason: str | None = None
    expires_at: str | None = None

    @property
    def remaining(self) -> Decimal:
        return self.qty - self.filled_qty

    @property
    def is_active(self) -> bool:
        return self.state in (
            OrderState.OPEN,
            OrderState.PARTIALLY_FILLED,
            OrderState.CANCEL_PENDING,
        )

    def touch(self) -> None:
        self.updated_at = _now()


@dataclass(frozen=True)
class Fill:
    """One execution — unique id, fee outcome and journal references."""

    fill_id: str
    order_id: str
    symbol: str
    side: OrderSide
    qty: Decimal
    price: Decimal
    liquidity: Liquidity
    notional: Decimal
    fee_usdt_equivalent: Decimal       # what the fee cost (post-payment value)
    fee_charged_in: Literal["BNB", "QUOTE", "NONE"]
    bnb_spent: Decimal
    realized_pnl: Decimal | None       # SELL fills only
    warnings: tuple[str, ...] = ()
    fill_tx_id: str | None = None
    fee_tx_id: str | None = None
    created_at: str = field(default_factory=_now)


def new_order_id() -> str:
    return f"ord_{uuid.uuid4().hex}"


def new_fill_id() -> str:
    return f"fill_{uuid.uuid4().hex}"
