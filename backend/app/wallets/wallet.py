"""Spot Wallet operations (spec section 16).

Every operation is a **ledger transaction** — the wallet never mutates
balances directly (stage-03 rule). Balances are always read back from
the journal, so «wallet state» and «journal» cannot drift apart.

Accounting semantics (спека §16):

* top-up   → ``DEPOSIT``    — **не вважається прибутком**;
* withdraw → ``WITHDRAWAL`` — **не вважається торговим збитком**;
* internal transfer → ``TRANSFER`` — **не створює додаткового капіталу**
  (Σ по активу не змінюється);
* virtual BNB buy/sell → ``TRADE`` legs at the given price — віртуальні
  операції резерву без комісій (документовано в `BNB_ACCOUNTING.md`);
  sell рахує собівартість і реалізований PnL так само, як торгова
  угода (`compose.compose_sell` — єдиний код з paper trading).
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from app.financial_ledger import LedgerStore, Posting, Side, TransactionDraft, TxType

from .compose import compose_buy, compose_sell, quant8
from .metrics import PortfolioSummary, compute_summary
from .registry import Experiment, ExperimentRegistry, WalletError, _QUANT8, _dec

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


class SpotWallet:
    """All operations of one experiment account (спека §16)."""

    def __init__(self, registry: ExperimentRegistry, experiment_id: str) -> None:
        self.registry = registry
        self.experiment: Experiment = registry.get(experiment_id)
        if self.experiment.archived:
            raise WalletError(f"experiment {experiment_id} is archived")
        self.ledger: LedgerStore = registry.open_ledger(experiment_id)
        self._equity_marks_path = (
            registry.experiments_dir / experiment_id / "equity_marks.json"
        )

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _key(self, op: str) -> str:
        return f"{self.experiment.id}:{op}:{uuid.uuid4().hex[:12]}"

    def _available(self, account: str, asset: str) -> Decimal:
        return self.ledger.balances().get((account, asset), Decimal("0"))

    def _require(self, account: str, asset: str, amount: Decimal) -> None:
        have = self._available(account, asset)
        if have < amount:
            raise WalletError(
                f"insufficient {asset} on {account}: need {amount}, have {have}"
            )

    def _post(
        self, op: str, tx_type: TxType, postings: list[Posting], description: str
    ) -> str:
        draft = TransactionDraft(
            idempotency_key=self._key(op),
            transaction_type=tx_type,
            experiment_id=self.experiment.id,
            description=description,
            postings=postings,
        )
        return self.ledger.post(draft).transaction_id

    # ------------------------------------------------------------------
    # operations (спека §16: поповнити, зменшити, переказ, купівля/продаж BNB)
    # ------------------------------------------------------------------
    def top_up(self, amount: str | Decimal) -> str:
        """Поповнення віртуального балансу — НЕ прибуток (DEPOSIT)."""
        amt = _dec(amount, "amount", positive=True)
        return self._post(
            "topup",
            TxType.DEPOSIT,
            [
                Posting(
                    account_id="available",
                    asset="USDT",
                    side=Side.DEBIT,
                    quantity=str(amt),
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
                Posting(
                    account_id="external_deposit",
                    asset="USDT",
                    side=Side.CREDIT,
                    quantity=str(amt),
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
            ],
            description=f"top-up {amt} USDT (not profit)",
        )

    def withdraw(self, amount: str | Decimal) -> str:
        """Зменшення балансу — НЕ торговий збиток (WITHDRAWAL)."""
        amt = _dec(amount, "amount", positive=True)
        self._require("available", "USDT", amt)
        return self._post(
            "withdraw",
            TxType.WITHDRAWAL,
            [
                Posting(
                    account_id="external_withdrawal",
                    asset="USDT",
                    side=Side.DEBIT,
                    quantity=str(amt),
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
                Posting(
                    account_id="available",
                    asset="USDT",
                    side=Side.CREDIT,
                    quantity=str(amt),
                    valuation_currency="USDT",
                    valuation_rate="1",
                ),
            ],
            description=f"withdrawal {amt} USDT (not a trading loss)",
        )

    def transfer_internal(
        self,
        from_account: str,
        to_account: str,
        amount: str | Decimal,
        asset: str = "USDT",
    ) -> str:
        """Внутрішній переказ — не створює додаткового капіталу."""
        if from_account == to_account:
            raise WalletError("from_account and to_account must differ")
        amt = _dec(amount, "amount", positive=True)
        self._require(from_account, asset, amt)
        # BNB внутрішніх переказів оцінюється за стартовою ціною резерву
        # (1 коли резерву немає — кількісні баланси від цього не залежать)
        rate = "1"
        if asset == "BNB":
            hint = Decimal(self.experiment.initial_bnb_price)
            rate = str(hint if hint > 0 else Decimal("1"))
        vc = "USDT" if asset == "BNB" else asset
        return self._post(
            "transfer",
            TxType.TRANSFER,
            [
                Posting(
                    account_id=to_account,
                    asset=asset,
                    side=Side.DEBIT,
                    quantity=str(amt),
                    valuation_currency=vc,
                    valuation_rate=rate,
                ),
                Posting(
                    account_id=from_account,
                    asset=asset,
                    side=Side.CREDIT,
                    quantity=str(amt),
                    valuation_currency=vc,
                    valuation_rate=rate,
                ),
            ],
            description=(
                f"internal transfer {amt} {asset}: {from_account} → {to_account}"
            ),
        )

    def buy_bnb(self, usdt_amount: str | Decimal, bnb_price: str | Decimal) -> dict:
        """Віртуальна купівля BNB: USDT → BNB за ціною (TRADE-ліги).

        Кількість округлюється до 8 знаків; з рахунку знімається саме
        `кількість × ціна` (фактична вартість) — L1 залишається точним.
        """
        amt = _dec(usdt_amount, "usdt_amount", positive=True)
        price = _dec(bnb_price, "bnb_price", positive=True)
        self._require("available", "USDT", amt)
        bnb_qty = quant8(amt / price)
        if bnb_qty <= 0:
            raise WalletError("usdt_amount too small to buy any BNB")
        cost = quant8(bnb_qty * price)
        if cost > amt:
            # HALF_UP на кількості міг зачепити копійку зайву — вниз
            from decimal import ROUND_DOWN

            bnb_qty = (amt / price).quantize(_QUANT8, rounding=ROUND_DOWN)
            cost = quant8(bnb_qty * price)
        if bnb_qty <= 0 or cost <= 0:
            raise WalletError("usdt_amount too small to buy any BNB")
        tx = self._post(
            "bnb-buy",
            TxType.TRADE,
            compose_buy("bnb", "BNB", bnb_qty, price),
            description=f"virtual BNB buy {bnb_qty} @ {price}",
        )
        return {"bnb_qty": bnb_qty, "cost": cost, "transaction_id": tx}

    def sell_bnb(self, bnb_amount: str | Decimal, bnb_price: str | Decimal) -> dict:
        """Віртуальний продаж BNB: собівартість + реалізований PnL (§16)."""
        amt = _dec(bnb_amount, "bnb_amount", positive=True)
        price = _dec(bnb_price, "bnb_price", positive=True)
        holdings = self._available("bnb", "BNB")
        if holdings < amt:
            raise WalletError(f"insufficient BNB reserve: need {amt}, have {holdings}")
        basis = self.cost_basis().get("BNB", Decimal(0))
        legs, realized, basis_removed = compose_sell(
            "bnb", "BNB", amt, price, basis, holdings
        )
        tx = self._post(
            "bnb-sell",
            TxType.TRADE,
            legs,
            description=f"virtual BNB sell {amt} @ {price} (realized {realized})",
        )
        proceeds = quant8(amt * price)
        return {
            "proceeds": proceeds,
            "realized": realized,
            "basis_removed": basis_removed,
            "transaction_id": tx,
        }

    # ------------------------------------------------------------------
    # reads
    # ------------------------------------------------------------------
    def balances(self) -> dict[tuple[str, str], Decimal]:
        return self.ledger.balances()

    def cost_basis(self) -> dict[str, Decimal]:
        """Вартість вкладених активів (повний прогін журналу).

        basis(asset) = Σ(value DEBIT − value CREDIT) по всіх лігах активу:
        купівля додає ринкову вартість, продаж знімає собівартість,
        внутрішні перекази анулюються самі (D і C по тому ж активу).
        """
        conn = self.ledger._connect()
        try:
            rows = conn.execute(
                "SELECT asset, side, value FROM ledger_postings"
            ).fetchall()
        finally:
            conn.close()
        basis: dict[str, Decimal] = {}
        for row in rows:
            asset = row["asset"]
            if asset == "USDT":
                continue
            delta = Decimal(row["value"])
            if row["side"] == "CREDIT":
                delta = -delta
            basis[asset] = basis.get(asset, Decimal(0)) + delta
        return basis

    # ------------------------------------------------------------------
    # equity history (просадка)
    # ------------------------------------------------------------------
    def mark_equity(self, summary: PortfolioSummary) -> None:
        """Record an equity point (for drawdown). Persistent per experiment."""
        marks: list[dict] = []
        if self._equity_marks_path.exists():
            try:
                marks = json.loads(self._equity_marks_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                marks = []
        marks.append({"ts": _now(), "equity": str(summary.equity_usdt)})
        tmp = self._equity_marks_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(marks, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self._equity_marks_path)

    def equity_marks(self) -> list[tuple[str, Decimal]]:
        if not self._equity_marks_path.exists():
            return []
        try:
            raw = json.loads(self._equity_marks_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return [(m["ts"], Decimal(m["equity"])) for m in raw]

    # ------------------------------------------------------------------
    def summary(self, prices: dict[str, str | Decimal]) -> PortfolioSummary:
        """Показати всі метрики §16 (журнал + поточний знімок цін)."""
        return compute_summary(
            experiment=self.experiment,
            ledger=self.ledger,
            prices=prices,
            equity_marks=self.equity_marks(),
        )
