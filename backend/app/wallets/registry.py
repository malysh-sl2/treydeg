"""Experiment accounts registry (spec section 16: ВІРТУАЛЬНІ ГАМАНЦІ).

An **experiment** = one virtual account with its own initial capital and
its own financial ledger (``data_dir/experiments/<id>/ledger.db``) —
the journal stays append-only, so «reset» never deletes history: it
archives the old experiment (flag in ``experiments.json``) and creates a
fresh one. Reset requires explicit confirmation (спека: «Скидання з
підтвердженням»).

Initial balances: presets 100 / 500 / 1000 USDT, any correct custom
balance, any start BNB (with its start price — «враховувати всю
стартову вартість капіталу, включаючи резерв BNB»).
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path

from app.financial_ledger import LedgerStore, Posting, Side, TransactionDraft, TxType

logger = logging.getLogger(__name__)

#: allowed starting balances (спека §16) — presets plus any custom value
INITIAL_BALANCE_PRESETS: tuple[str, ...] = ("100", "500", "1000")

_NAME_RE = re.compile(r"[^\"\\\n]{1,64}")
_ID_RE = re.compile(r"exp_[0-9a-f]{32}")
_QUANT8 = Decimal("0.00000001")


class WalletError(Exception):
    """Wallet/registry errors (invalid operation, missing experiment)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _dec(value, name: str, *, positive: bool = False) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise WalletError(f"{name}: binary float forbidden — pass str/Decimal")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise WalletError(f"{name}: {value!r} is not a valid decimal") from exc
    if not dec.is_finite() or dec < 0 or (positive and dec == 0):
        raise WalletError(
            f"{name}: must be finite and {'> 0' if positive else '>= 0'}, "
            f"got {value!r}"
        )
    if dec.as_tuple().exponent < -8:
        raise WalletError(f"{name}: at most 8 decimal places, got {value!r}")
    return dec


@dataclass
class Experiment:
    id: str
    name: str
    initial_usdt: str            # decimal strings — JSON-safe
    initial_bnb: str
    initial_bnb_price: str       # start price of the BNB reserve (USDT)
    created_at: str
    archived: bool = False

    @property
    def initial_capital_usdt(self) -> Decimal:
        """Start capital including the BNB reserve (спека §16)."""
        return Decimal(self.initial_usdt) + (
            Decimal(self.initial_bnb) * Decimal(self.initial_bnb_price)
        )


class ExperimentRegistry:
    """Persistent experiment list + per-experiment ledger access."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.experiments_dir = self.data_dir / "experiments"
        self.experiments_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.experiments_dir / "experiments.json"
        self._experiments: dict[str, Experiment] = {}
        self._ledgers: dict[str, LedgerStore] = {}
        self._load()

    # ------------------------------------------------------------------
    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WalletError(f"experiments.json unreadable: {exc}") from exc
        for item in raw.get("experiments", []):
            exp = Experiment(**item)
            if _ID_RE.fullmatch(exp.id):
                self._experiments[exp.id] = exp

    def _save(self) -> None:
        payload = {"experiments": [asdict(e) for e in self._experiments.values()]}
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(self.path)

    # ------------------------------------------------------------------
    def create(
        self,
        name: str,
        initial_usdt: str | Decimal = "1000",
        initial_bnb: str | Decimal = "0",
        initial_bnb_price: str | Decimal = "0",
    ) -> Experiment:
        """New experiment: validates capital, writes initial deposits."""
        if not _NAME_RE.fullmatch(name or ""):
            raise WalletError("name must be 1..64 chars, no quotes/backslashes")
        usdt = _dec(initial_usdt, "initial_usdt")
        bnb = _dec(initial_bnb, "initial_bnb")
        bnb_price = _dec(initial_bnb_price, "initial_bnb_price")
        if bnb > 0 and bnb_price <= 0:
            raise WalletError(
                "initial_bnb > 0 requires initial_bnb_price > 0 "
                "(start capital must include the BNB reserve)"
            )

        exp = Experiment(
            id=f"exp_{uuid.uuid4().hex}",
            name=name,
            initial_usdt=str(usdt),
            initial_bnb=str(bnb),
            initial_bnb_price=str(bnb_price),
            created_at=_now(),
        )
        self._experiments[exp.id] = exp
        self._save()

        # opening deposits — the journal is the only source of balances
        ledger = self.open_ledger(exp.id)
        drafts: list[TransactionDraft] = []
        if usdt > 0:
            drafts.append(
                self._deposit_draft(exp, usdt, "USDT", "opening-deposit-usdt", "1")
            )
        if bnb > 0:
            drafts.append(
                self._deposit_draft(
                    exp, bnb, "BNB", "opening-deposit-bnb", str(bnb_price)
                )
            )
        if drafts:
            ledger.post_many(drafts)
        logger.info("experiment %s created (%s USDT, %s BNB)", exp.id, usdt, bnb)
        return exp

    @staticmethod
    def _deposit_draft(
        exp: Experiment,
        amount: Decimal,
        asset: str,
        key_suffix: str,
        rate: str,
    ) -> TransactionDraft:
        """Opening deposit: USDT at 1:1, BNB at its start price (вартість
        резерву входить у стартовий капітал — спека §16)."""
        qty = amount.quantize(_QUANT8, rounding=ROUND_HALF_UP)
        # BNB стартує на рахунку резерву `bnb` (Spot BNB Reserve, §16)
        account = "bnb" if asset == "BNB" else "available"
        return TransactionDraft(
            idempotency_key=f"{exp.id}:{key_suffix}",
            transaction_type=TxType.DEPOSIT,
            experiment_id=exp.id,
            description=f"initial capital: {qty} {asset}",
            postings=[
                Posting(
                    account_id=account,
                    asset=asset,
                    side=Side.DEBIT,
                    quantity=str(qty),
                    valuation_currency="USDT",
                    valuation_rate=rate,
                ),
                Posting(
                    account_id="external_deposit",
                    asset=asset,
                    side=Side.CREDIT,
                    quantity=str(qty),
                    valuation_currency="USDT",
                    valuation_rate=rate,
                ),
            ],
        )

    # ------------------------------------------------------------------
    def get(self, experiment_id: str) -> Experiment:
        exp = self._experiments.get(experiment_id)
        if exp is None:
            raise WalletError(f"unknown experiment {experiment_id!r}")
        return exp

    def list(self, include_archived: bool = False) -> list[Experiment]:
        return [
            e
            for e in self._experiments.values()
            if include_archived or not e.archived
        ]

    def archive(self, experiment_id: str) -> Experiment:
        exp = self.get(experiment_id)
        exp.archived = True
        self._save()
        logger.info("experiment %s archived", experiment_id)
        return exp

    def reset(
        self, experiment_id: str, *, confirmed: bool
    ) -> Experiment:
        """Reset with confirmation: archive old, open a fresh experiment.

        The old journal is preserved (append-only); «reset» = new
        experiment with the same starting capital.
        """
        if not confirmed:
            raise WalletError(
                "reset requires explicit confirmation (confirmed=True)"
            )
        old = self.get(experiment_id)
        old.archived = True
        self._save()
        return self.create(
            name=f"{old.name} (reset)",
            initial_usdt=old.initial_usdt,
            initial_bnb=old.initial_bnb,
            initial_bnb_price=old.initial_bnb_price,
        )

    # ------------------------------------------------------------------
    def ledger_path(self, experiment_id: str) -> Path:
        self.get(experiment_id)
        return self.experiments_dir / experiment_id / "ledger.db"

    def open_ledger(self, experiment_id: str) -> LedgerStore:
        self.get(experiment_id)
        if experiment_id not in self._ledgers:
            self._ledgers[experiment_id] = LedgerStore(self.ledger_path(experiment_id))
        return self._ledgers[experiment_id]
