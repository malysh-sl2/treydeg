"""Fee schedules and tariff metadata (spec section 17: BNB FEE ENGINE).

The rates below are **editable conditional simulation parameters**
(умовні початкові параметри) — never presented as guaranteed-current
Binance tariffs. Every :class:`FeeRate` carries its provenance:
``source``, ``checked_date``, ``vip_level``, market, symbol, maker/taker
side, discount and validity period, plus a ``verification_status`` —
exactly the metadata list required by the spec.

Precedence when resolving a rate (documented, deterministic):

1. symbol-specific beats generic;
2. active promo beats non-promo at equal specificity;
3. higher ``vip_level`` (≤ the user's level) wins;
4. period filters apply only when ``as_of`` is given.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Iterable, Literal

from .errors import FeeScheduleError, UnknownFeeRateError

Liquidity = Literal["MAKER", "TAKER"]


class Market(str, Enum):
    SPOT = "SPOT"
    FUTURES = "FUTURES"


def _dec(value, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise FeeScheduleError(f"{name}: binary float forbidden — pass str/Decimal")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise FeeScheduleError(f"{name}: {value!r} is not a valid decimal") from exc
    if not dec.is_finite():
        raise FeeScheduleError(f"{name}: must be finite, got {value!r}")
    return dec


@dataclass(frozen=True)
class FeeRate:
    """One tariff with full provenance (spec section 17 metadata list)."""

    market: Market
    liquidity: Liquidity
    rate: Decimal                      # fraction: 0.001 == 0.100 %
    discount_rate: Decimal = Decimal("0")        # BNB discount fraction
    non_discountable_rate: Decimal = Decimal("0")  # part never discounted
    vip_level: int = 0
    symbol: str | None = None          # pair-specific override (e.g. "BTCUSDT")
    promo: bool = False                # акційний тариф
    source: str = "manual (умовний параметр)"
    checked_date: str = ""             # ISO date of the last check
    period_start: str | None = None    # validity period (ISO)
    period_end: str | None = None
    verification_status: str = "unverified"  # verified | manual | unverified

    def __post_init__(self) -> None:
        object.__setattr__(self, "rate", _dec(self.rate, "rate"))
        object.__setattr__(self, "discount_rate", _dec(self.discount_rate, "discount_rate"))
        object.__setattr__(
            self, "non_discountable_rate", _dec(self.non_discountable_rate, "non_discountable_rate")
        )
        if not (Decimal("0") <= self.discount_rate <= Decimal("1")):
            raise FeeScheduleError(
                f"discount_rate must be within [0, 1], got {self.discount_rate}"
            )
        if self.non_discountable_rate < 0:
            raise FeeScheduleError("non_discountable_rate must be >= 0")
        if self.rate >= 0 and self.non_discountable_rate > self.rate:
            raise FeeScheduleError(
                "non_discountable_rate cannot exceed the rate itself"
            )
        if self.rate < 0 and self.non_discountable_rate != 0:
            raise FeeScheduleError(
                "negative rates (maker rebates) cannot carry a non-discountable part"
            )
        if self.vip_level < 0:
            raise FeeScheduleError("vip_level must be >= 0")


def default_rates() -> list[FeeRate]:
    """Spec section 17 «умовні початкові параметри симуляції».

    SPOT: maker/taker 0.100 %, BNB discount 25 % → 0.075 %.
    USDT-M FUTURES: maker 0.020 %, taker 0.050 %, discount 10 % →
    0.018 % / 0.045 %.
    """
    spot_disc = Decimal("0.25")
    fut_disc = Decimal("0.10")
    return [
        FeeRate(Market.SPOT, "MAKER", Decimal("0.001"), spot_disc,
                source="spec §17 умовний параметр", checked_date="2026-12-23"),
        FeeRate(Market.SPOT, "TAKER", Decimal("0.001"), spot_disc,
                source="spec §17 умовний параметр", checked_date="2026-12-23"),
        FeeRate(Market.FUTURES, "MAKER", Decimal("0.0002"), fut_disc,
                source="spec §17 умовний параметр", checked_date="2026-12-23"),
        FeeRate(Market.FUTURES, "TAKER", Decimal("0.0005"), fut_disc,
                source="spec §17 умовний параметр", checked_date="2026-12-23"),
    ]


class FeeSchedule:
    """Editable collection of tariffs with deterministic resolution."""

    def __init__(self, rates: Iterable[FeeRate] | None = None) -> None:
        self._rates: list[FeeRate] = list(rates) if rates is not None else default_rates()
        if not self._rates:
            raise FeeScheduleError("schedule cannot be empty")

    @property
    def rates(self) -> tuple[FeeRate, ...]:
        return tuple(self._rates)

    def add(self, rate: FeeRate) -> None:
        """Append/override a tariff (редаговані параметри)."""
        self._rates.append(rate)

    def resolve(
        self,
        market: Market,
        liquidity: Liquidity,
        symbol: str | None = None,
        vip_level: int = 0,
        as_of: date | None = None,
    ) -> FeeRate:
        """Pick the applicable tariff per the documented precedence."""
        candidates = [
            r
            for r in self._rates
            if r.market is market
            and r.liquidity == liquidity
            and r.vip_level <= vip_level
            and (symbol is None or r.symbol in (None, symbol))
            and self._in_period(r, as_of)
        ]
        if not candidates:
            raise UnknownFeeRateError(
                f"no tariff for {market.value}/{liquidity} symbol={symbol!r} "
                f"vip={vip_level}"
            )
        candidates.sort(
            key=lambda r: (
                r.symbol is not None,   # symbol-specific first
                r.promo,                # then active promos
                r.vip_level,            # then the highest VIP ≤ user's
            ),
            reverse=True,
        )
        return candidates[0]

    @staticmethod
    def _in_period(rate: FeeRate, as_of: date | None) -> bool:
        if as_of is None:
            return True
        if rate.period_start and as_of < date.fromisoformat(rate.period_start):
            return False
        if rate.period_end and as_of > date.fromisoformat(rate.period_end):
            return False
        return True
