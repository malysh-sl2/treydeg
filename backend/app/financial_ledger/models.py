"""Transaction models and money-precision rules (spec section 15).

Hard rules enforced here:

* **No binary floats, ever** — every amount is ``decimal.Decimal``
  parsed from ``str``/``int``; ``float`` input is rejected before
  pydantic can coerce it (spec: «заборона float у Python, SQLite і
  віджетах»).
* **Scales**: quantity ≤ 8 decimals, valuation rate ≤ 12 decimals,
  money value = quantity × rate rounded to 8 decimals,
  ``ROUND_HALF_UP`` («однакові правила округлення» — the documented
  rounding rules of the stage).
* **Value > 0** after rounding — the smallest representable posting
  value is 1e-8; a positive quantity/rate that rounds to zero would
  silently destroy value, so it is rejected instead.
* All postings of one transaction share a **single valuation currency**
  so debit/credit sums are comparable.
* Balance rules (≥1 DEBIT + ≥1 CREDIT, Σ debit value == Σ credit value,
  per-asset Σ == Σ unless the type allows asymmetry) live in
  :func:`validate_draft_balance` and are called by the store before any
  database write.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .errors import LedgerValidationError

#: documented rounding/precision scales (stage 03 «Правила округлення»)
QUANTITY_SCALE = 8   # quantity: up to 8 decimals
RATE_SCALE = 12      # valuation rate: up to 12 decimals
VALUE_SCALE = 8      # money value: rounded to 8 decimals
VALUE_QUANT = Decimal("0.00000001")  # 1e-8

_ASSET_RE = re.compile(r"[A-Z][A-Z0-9]{1,14}")
_KEY_RE = re.compile(r"[A-Za-z0-9._:\-]{1,128}")


class Side(str, Enum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class TxType(str, Enum):
    """Operation types implied by the spec chart of accounts."""

    DEPOSIT = "DEPOSIT"              # external top-up
    WITHDRAWAL = "WITHDRAWAL"        # external cash-out
    TRANSFER = "TRANSFER"            # internal transfer (available ↔ blocked, …)
    TRADE = "TRADE"                  # buy/sell legs
    FEE = "FEE"                      # commission
    FUNDING = "FUNDING"              # funding payment (stage 16)
    MARGIN = "MARGIN"                # margin move (stage 16)
    REALIZED_PNL = "REALIZED_PNL"    # realized result
    ADJUSTMENT = "ADJUSTMENT"        # deliberate balance adjustment
    CORRECTION = "CORRECTION"        # correction of an earlier operation


#: Types whose legs may legitimately be asymmetric per asset
#: (spec: «збіг балансів по активах необов'язковий лише для trades» —
#: CORRECTION mirrors whatever it corrects, so it inherits the rule;
#: FEE paid in a different asset — e.g. commission charged in BNB — is
#: inherently one-sided per asset and joins the exemption, stage 05).
TYPES_ALLOWING_ASSET_IMBALANCE: frozenset[TxType] = frozenset(
    {TxType.TRADE, TxType.CORRECTION, TxType.FEE}
)


def _parse_decimal(value: Any, *, scale: int, name: str) -> Decimal:
    """Strict Decimal parsing: str/int/Decimal only, finite, > 0, ≤ scale."""
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(
            f"{name}: binary float is forbidden for money — pass str or Decimal"
        )
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        try:
            dec = Decimal(value.strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{name}: {value!r} is not a valid decimal") from exc
    else:
        raise ValueError(f"{name}: expected str/int/Decimal, got {type(value).__name__}")
    if not dec.is_finite() or dec <= 0:
        raise ValueError(f"{name}: must be finite and > 0, got {value!r}")
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -scale:
        raise ValueError(
            f"{name}: at most {scale} decimal places allowed, got {value!r}"
        )
    return dec


class Posting(BaseModel):
    """One leg of a double-entry transaction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    account_id: str
    asset: str
    side: Side
    quantity: Decimal
    valuation_currency: str
    valuation_rate: Decimal

    @field_validator("quantity", mode="before")
    @classmethod
    def _quantity_rules(cls, v: Any) -> Decimal:
        return _parse_decimal(v, scale=QUANTITY_SCALE, name="quantity")

    @field_validator("valuation_rate", mode="before")
    @classmethod
    def _rate_rules(cls, v: Any) -> Decimal:
        return _parse_decimal(v, scale=RATE_SCALE, name="valuation_rate")

    @field_validator("asset", "valuation_currency")
    @classmethod
    def _asset_rules(cls, v: str) -> str:
        if not _ASSET_RE.fullmatch(v):
            raise ValueError(
                f"asset code {v!r} must match {_ASSET_RE.pattern} (upper-case)"
            )
        return v

    @field_validator("account_id")
    @classmethod
    def _account_rules(cls, v: str) -> str:
        from .accounts import require_account  # local import: avoid cycle

        require_account(v)
        return v

    @property
    def value(self) -> Decimal:
        """Money value = quantity × rate, rounded to 8 dp, HALF_UP."""
        return (self.quantity * self.valuation_rate).quantize(
            VALUE_QUANT, rounding=ROUND_HALF_UP
        )


class TransactionDraft(BaseModel):
    """A transaction as the caller proposes it — validated on construction
    (field-level rules); balance rules run in the store before persisting."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    idempotency_key: str
    transaction_type: TxType
    postings: list[Posting] = Field(min_length=2, max_length=64)
    event_id: str | None = None
    experiment_id: str | None = None
    related_order_id: str | None = None
    related_trade_id: str | None = None
    related_prediction_id: str | None = None
    corrects_transaction_id: str | None = None
    timestamp_utc: datetime | None = None
    description: str | None = Field(default=None, max_length=512)
    fee_asset: str | None = None
    fee_amount: Decimal | None = None

    @field_validator("idempotency_key")
    @classmethod
    def _key_rules(cls, v: str) -> str:
        v = v.strip()
        if not _KEY_RE.fullmatch(v):
            raise ValueError(
                f"idempotency_key {v!r} must match {_KEY_RE.pattern} "
                "(letters, digits, . _ : - ; 1..128 chars)"
            )
        return v

    @field_validator("fee_amount", mode="before")
    @classmethod
    def _fee_rules(cls, v: Any) -> Any:
        if v is None:
            return None
        dec = _parse_decimal(v, scale=QUANTITY_SCALE, name="fee_amount")
        return dec

    @field_validator("fee_asset")
    @classmethod
    def _fee_asset_rules(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not _ASSET_RE.fullmatch(v):
            raise ValueError(f"fee_asset {v!r} must match {_ASSET_RE.pattern}")
        return v

    @field_validator("timestamp_utc", mode="before")
    @classmethod
    def _ts_rules(cls, v: Any) -> Any:
        if v is None or isinstance(v, datetime):
            return v
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))

    @field_validator("timestamp_utc")
    @classmethod
    def _ts_utc(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return None
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)  # naive == UTC (documented)
        return v.astimezone(timezone.utc)

    @model_validator(mode="after")
    def _fee_pairing(self) -> "TransactionDraft":
        if (self.fee_asset is None) != (self.fee_amount is None):
            raise ValueError(
                "fee_asset and fee_amount must be provided together (both or neither)"
            )
        return self


def validate_draft_balance(draft: TransactionDraft) -> None:
    """Double-entry rules — called by the store before any write.

    L0 sides:  at least one DEBIT and one CREDIT posting.
    L1 value:  Σ (quantity × rate) on DEBIT == Σ on CREDIT, same
               valuation currency for the whole transaction.
    L2 asset:  per asset Σ DEBIT qty == Σ CREDIT qty — required for every
               type except :data:`TYPES_ALLOWING_ASSET_IMBALANCE`
               («збіг балансів по активах для trades»).
    """
    sides = {p.side for p in draft.postings}
    if sides != {Side.DEBIT, Side.CREDIT}:
        raise LedgerValidationError(
            "a transaction needs at least one DEBIT and one CREDIT posting "
            f"(got sides: {sorted(s.value for s in sides)})"
        )

    currencies = {p.valuation_currency for p in draft.postings}
    if len(currencies) != 1:
        raise LedgerValidationError(
            "all postings must share a single valuation currency so debit/"
            f"credit sums are comparable, got {sorted(currencies)}"
        )
    currency = currencies.pop()

    for p in draft.postings:
        if p.value <= 0:
            raise LedgerValidationError(
                f"posting {p.account_id}/{p.asset}: value {p.value} rounds to "
                "zero — minimum representable value is 1e-8 (documented "
                "rounding rule: reject instead of destroying value)"
            )

    debit_value = sum(
        (p.value for p in draft.postings if p.side is Side.DEBIT), Decimal(0)
    )
    credit_value = sum(
        (p.value for p in draft.postings if p.side is Side.CREDIT), Decimal(0)
    )
    if debit_value != credit_value:
        raise LedgerValidationError(
            f"double-entry value mismatch: Σ debit {debit_value} != "
            f"Σ credit {credit_value} {currency}"
        )

    if draft.transaction_type in TYPES_ALLOWING_ASSET_IMBALANCE:
        return
    per_asset: dict[str, list[Decimal]] = {}
    for p in draft.postings:
        bucket = per_asset.setdefault(p.asset, [Decimal(0), Decimal(0)])
        bucket[0 if p.side is Side.DEBIT else 1] += p.quantity
    for asset, (d_qty, c_qty) in sorted(per_asset.items()):
        if d_qty != c_qty:
            raise LedgerValidationError(
                f"asset imbalance for {draft.transaction_type.value}: "
                f"{asset} Σ debit {d_qty} != Σ credit {c_qty}"
            )
