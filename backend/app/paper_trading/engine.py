"""Paper-trading engine — manual virtual trades (spec section 20).

Stage-05 scope (ROADMAP criterion: «повний цикл купівлі/продажу
(Market, Limit, Partial Fill) коректно змінює баланс і журнал»):

* **Market** — executes immediately at the caller-provided price against
  the caller-provided available liquidity (partial fill when liquidity
  < requested qty; the remainder stays open for manual continuation —
  documented model, no hidden IOC);
* **Limit** — never fills «on touch» (спека: «Не вважати Limit Order
  виконаним тільки через дотик ціни»): it sits OPEN until an explicit
  fill event arrives via ``process_fill``;
* every fill gets a **unique id**, posts fill + fee in ONE ledger batch
  (``post_many`` — all-or-nothing), and keeps position/balance/fees/
  journal consistent;
* the lifecycle state machine lives in ``models.py`` (impossible
  transitions raise; fill-vs-cancel race: fill wins).

Deferred to later stages (see ``docs/trading/ORDER_LIFECYCLE.md``):
Stop/TP/SL/Trailing/PostOnly/ReduceOnly, futures, spread/slippage/
market-impact models, trading filters, real queue positions.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from app.fee_engine import FeeEngine, Fill as FeeFill, Market, plan_payment
from app.financial_ledger import Posting, Side, TransactionDraft, TxType
from app.wallets import SpotWallet
from app.wallets.compose import compose_buy, compose_sell, quant8

from .models import (
    Fill,
    Liquidity,
    Order,
    OrderSide,
    OrderState,
    OrderStateError,
    OrderType,
    OrderValidationError,
    FillError,
    new_fill_id,
    new_order_id,
    transition,
)

logger = logging.getLogger(__name__)

#: stage-05 pairs are USDT-quoted spot symbols (other quotes: stage 15+)
_QUOTE_SUFFIX = "USDT"


class PaperEngine:
    """In-memory order book of one experiment; balances live in the ledger."""

    def __init__(
        self,
        wallet: SpotWallet,
        fee_engine: FeeEngine | None = None,
        *,
        bnb_price: str | Decimal = "600",
    ) -> None:
        self.wallet = wallet
        self.fee_engine = fee_engine if fee_engine is not None else FeeEngine()
        self.bnb_price = Decimal(str(bnb_price))
        if self.bnb_price <= 0:
            raise OrderValidationError("bnb_price must be > 0")
        self._orders: dict[str, Order] = {}
        self._fills: dict[str, Fill] = {}

    # ------------------------------------------------------------------
    # submission
    # ------------------------------------------------------------------
    def submit_market(
        self,
        symbol: str,
        side: OrderSide,
        qty: str | Decimal,
        price: str | Decimal,
        *,
        available_qty: str | Decimal | None = None,
    ) -> Order:
        """Immediate execution at ``price`` against ``available_qty`` liquidity."""
        order = self._create(symbol, side, "MARKET", qty, limit_price=None)
        if order.state is OrderState.REJECTED:
            return order
        self._advance_to_open(order)
        fill_qty = order.qty if available_qty is None else Decimal(str(available_qty))
        if fill_qty > 0:
            self.process_fill(order.order_id, fill_qty, price, "TAKER")
        return order

    def submit_limit(
        self,
        symbol: str,
        side: OrderSide,
        qty: str | Decimal,
        limit_price: str | Decimal,
    ) -> Order:
        """Limit order: validated and OPEN — no fill until process_fill."""
        order = self._create(symbol, side, "LIMIT", qty, limit_price=limit_price)
        if order.state is OrderState.REJECTED:
            return order
        self._advance_to_open(order)
        return order

    def _create(
        self,
        symbol: str,
        side: OrderSide,
        order_type: OrderType,
        qty,
        limit_price,
    ) -> Order:
        order = Order(
            order_id=new_order_id(),
            symbol=symbol or "",
            side=side,
            order_type=order_type,
            qty=Decimal("0"),
            limit_price=None,
        )
        self._orders[order.order_id] = order  # registered even if rejected
        try:
            if side not in ("BUY", "SELL"):
                raise OrderValidationError(f"unknown side {side!r}")
            if not isinstance(symbol, str) or not symbol.endswith(_QUOTE_SUFFIX) or len(symbol) <= len(_QUOTE_SUFFIX):
                raise OrderValidationError(
                    f"stage-05 supports USDT-quoted spot symbols only, got {symbol!r}"
                )
            q = _to_dec(qty, "qty")
            if q <= 0:
                raise OrderValidationError("qty must be > 0")
            if q.as_tuple().exponent < -8:
                raise OrderValidationError("qty: at most 8 decimal places")
            order.qty = q
            if order_type == "LIMIT":
                lp = _to_dec(limit_price, "limit_price")
                if lp <= 0:
                    raise OrderValidationError("limit_price must be > 0")
                order.limit_price = lp
        except OrderValidationError as exc:
            order.reject_reason = str(exc)
            transition(order.state, OrderState.REJECTED)  # CREATED → REJECTED
            order.state = OrderState.REJECTED
            order.touch()
            return order
        return order

    def _advance_to_open(self, order: Order) -> None:
        """CREATED → VALIDATED → RISK_APPROVED → SUBMITTED → OPEN.

        Risk approval is a pass-through until stage 06 — the state exists
        so the formal lifecycle (спека §20) is complete.
        """
        for target in (
            OrderState.VALIDATED,
            OrderState.RISK_APPROVED,
            OrderState.SUBMITTED,
            OrderState.OPEN,
        ):
            order.state = transition(order.state, target)
        order.touch()

    # ------------------------------------------------------------------
    # execution
    # ------------------------------------------------------------------
    def process_fill(
        self,
        order_id: str,
        qty,
        price,
        liquidity: Liquidity = "TAKER",
    ) -> Fill:
        """Apply one execution: validate → compose → post fill+fee atomically."""
        order = self.get_order(order_id)
        if not order.is_active:
            raise OrderStateError(
                f"order {order_id} is {order.state.value} — not fillable"
            )
        fill_qty = _to_dec(qty, "qty")
        fill_price = _to_dec(price, "price")
        if fill_qty <= 0 or fill_price <= 0:
            raise FillError("fill qty and price must be > 0")
        if fill_qty > order.remaining:
            raise FillError(
                f"fill qty {fill_qty} exceeds remaining {order.remaining}"
            )
        if order.order_type == "LIMIT":
            assert order.limit_price is not None
            if order.side == "BUY" and fill_price > order.limit_price:
                raise FillError(
                    f"BUY fill price {fill_price} above limit {order.limit_price}"
                )
            if order.side == "SELL" and fill_price < order.limit_price:
                raise FillError(
                    f"SELL fill price {fill_price} below limit {order.limit_price}"
                )

        base = _base_asset(order.symbol)
        account = "bnb" if base == "BNB" else "crypto"
        balances = self.wallet.ledger.balances()
        notional = quant8(fill_qty * fill_price)

        # --- fee decision (pure, §17 rules) ---------------------------
        fee_quote = self.fee_engine.quote(
            FeeFill(
                market=Market.SPOT,
                symbol=order.symbol,
                liquidity=liquidity,
                notional=notional,
                bnb_price=self.bnb_price,
            )
        )
        ledger_bnb = balances.get(("bnb", "BNB"), Decimal("0"))
        charged, bnb_spent, charged_in, warnings = plan_payment(
            fee_quote,
            ledger_bnb,
            block_on_exhausted=self.fee_engine.block_on_bnb_exhausted,
        )
        quote_fee = charged if charged_in == "QUOTE" else Decimal("0")

        # --- solvency checks BEFORE any write -------------------------
        if order.side == "BUY":
            need_usdt = notional + quote_fee
            have_usdt = balances.get(("available", "USDT"), Decimal("0"))
            if have_usdt < need_usdt:
                raise FillError(
                    f"insufficient USDT: need {need_usdt} "
                    f"(notional {notional} + fee {quote_fee}), have {have_usdt}"
                )
        else:
            holdings = sum(
                balances.get((acct, base), Decimal(0))
                for acct in ("available", "blocked", "crypto", "bnb")
            )
            if holdings < fill_qty:
                raise FillError(
                    f"insufficient {base} holdings: need {fill_qty}, have {holdings}"
                )

        # --- compose the fill + fee drafts ---------------------------
        fill_id = new_fill_id()  # one id for keys and the record
        drafts: list[TransactionDraft] = []
        realized: Decimal | None = None
        if order.side == "BUY":
            fill_legs = compose_buy(account, base, fill_qty, fill_price)
        else:
            basis = self.wallet.cost_basis().get(base, Decimal(0))
            fill_legs, realized, _basis = compose_sell(
                account, base, fill_qty, fill_price, basis, holdings
            )
        drafts.append(
            TransactionDraft(
                idempotency_key=f"{order.order_id}:fill:{fill_id}",
                transaction_type=TxType.TRADE,
                experiment_id=self.wallet.experiment.id,
                related_order_id=order.order_id,
                description=f"{order.side} {fill_qty} {order.symbol} @ {fill_price}",
                postings=fill_legs,
            )
        )

        fee_tx_id: str | None = None
        if charged_in != "NONE" and charged != 0:
            fee_postings = [
                Posting(
                    account_id="fees",
                    asset="USDT",
                    side=Side.DEBIT,
                    quantity=str(charged),
                    valuation_currency="USDT",
                    valuation_rate="1",
                )
            ]
            if charged_in == "BNB":
                fee_postings.append(
                    Posting(
                        account_id="bnb",
                        asset="BNB",
                        side=Side.CREDIT,
                        quantity=str(bnb_spent),
                        valuation_currency="USDT",
                        valuation_rate=str(self.bnb_price),
                    )
                )
            else:
                fee_postings.append(
                    Posting(
                        account_id="available",
                        asset="USDT",
                        side=Side.CREDIT,
                        quantity=str(charged),
                        valuation_currency="USDT",
                        valuation_rate="1",
                    )
                )
            fee_draft = TransactionDraft(
                idempotency_key=f"{order.order_id}:fee:{fill_id}",
                transaction_type=TxType.FEE,
                experiment_id=self.wallet.experiment.id,
                related_order_id=order.order_id,
                description=f"trading fee {charged} USDT ({charged_in})",
                postings=fee_postings,
            )
            drafts.append(fee_draft)

        # --- one atomic ledger batch (fill + fee) ---------------------
        results = self.wallet.ledger.post_many(drafts)
        fill_tx_id = results[0].transaction_id
        if len(results) > 1:
            fee_tx_id = results[1].transaction_id

        # --- record the fill + advance the lifecycle ------------------
        fill = Fill(
            fill_id=fill_id,
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            qty=fill_qty,
            price=fill_price,
            liquidity=liquidity,
            notional=notional,
            fee_usdt_equivalent=charged if charged_in != "NONE" else Decimal("0"),
            fee_charged_in=charged_in,
            bnb_spent=bnb_spent,
            realized_pnl=realized,
            warnings=warnings,
            fill_tx_id=fill_tx_id,
            fee_tx_id=fee_tx_id,
        )
        self._fills[fill.fill_id] = fill
        order.filled_qty += fill_qty
        order.fill_ids.append(fill.fill_id)
        if order.remaining == 0:
            order.state = transition(order.state, OrderState.FILLED)
        else:
            order.state = transition(order.state, OrderState.PARTIALLY_FILLED)
        order.touch()
        logger.info(
            "fill %s: %s %s %s @ %s (%s, fee %s %s)",
            fill.fill_id,
            order.side,
            fill_qty,
            order.symbol,
            fill_price,
            liquidity,
            charged,
            charged_in,
        )
        return fill

    # ------------------------------------------------------------------
    # cancellation / expiry
    # ------------------------------------------------------------------
    def begin_cancel(self, order_id: str) -> Order:
        order = self.get_order(order_id)
        order.state = transition(order.state, OrderState.CANCEL_PENDING)
        order.touch()
        return order

    def finalize_cancel(self, order_id: str) -> Order:
        """CANCELED — raises if a fill won the race (state is FILLED)."""
        order = self.get_order(order_id)
        order.state = transition(order.state, OrderState.CANCELED)
        order.touch()
        return order

    def cancel(self, order_id: str) -> Order:
        """Synchronous cancel: OPEN/PARTIALLY_FILLED → CANCEL_PENDING → CANCELED."""
        self.begin_cancel(order_id)
        return self.finalize_cancel(order_id)

    def expire(self, order_id: str) -> Order:
        order = self.get_order(order_id)
        order.state = transition(order.state, OrderState.EXPIRED)
        order.touch()
        return order

    # ------------------------------------------------------------------
    # reads / history
    # ------------------------------------------------------------------
    def get_order(self, order_id: str) -> Order:
        order = self._orders.get(order_id)
        if order is None:
            raise OrderValidationError(f"unknown order {order_id!r}")
        return order

    def orders(self) -> list[Order]:
        return sorted(self._orders.values(), key=lambda o: o.created_at)

    def fills(self) -> list[Fill]:
        return sorted(self._fills.values(), key=lambda f: f.created_at)

    def history(self) -> list[dict]:
        """Chronological merge of orders and fills (спека §16 «Історія»)."""
        events: list[dict] = [
            {"kind": "order", "ts": o.created_at, "item": o} for o in self.orders()
        ] + [{"kind": "fill", "ts": f.created_at, "item": f} for f in self.fills()]
        events.sort(key=lambda e: e["ts"])
        return events

    def set_bnb_price(self, price: str | Decimal) -> None:
        value = Decimal(str(price))
        if value <= 0:
            raise OrderValidationError("bnb_price must be > 0")
        self.bnb_price = value


# ----------------------------------------------------------------------
def _to_dec(value, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise OrderValidationError(
            f"{name}: binary float forbidden — pass str/Decimal"
        )
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except Exception as exc:
        raise OrderValidationError(f"{name}: {value!r} is not a valid decimal") from exc
    if not dec.is_finite():
        raise OrderValidationError(f"{name}: must be finite")
    return dec


def _base_asset(symbol: str) -> str:
    if not symbol.endswith(_QUOTE_SUFFIX):
        raise OrderValidationError(f"unsupported quote in {symbol!r}")
    return symbol[: -len(_QUOTE_SUFFIX)]
