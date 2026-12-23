"""The append-only double-entry journal (spec section 15).

Design (stage 03, documented in ``docs/financial/FINANCIAL_LEDGER.md``):

* **Append-only** — ``ledger_transactions``/``ledger_postings`` carry
  SQLite triggers that ``RAISE(ABORT)`` on UPDATE/DELETE; corrections are
  posted as separate CORRECTION operations.
* **Atomicity** — one connection per operation, explicit
  ``BEGIN IMMEDIATE`` … ``COMMIT``; any failure rolls the whole
  transaction back (a half-written transaction is impossible).
* **Idempotency** — ``idempotency_key`` is UNIQUE; replaying a key
  returns the original transaction id with ``created=False`` and writes
  nothing, so a duplicate event can never change the balance.
* **Balances are derived** — never stored: ``balances()`` replays the
  journal. Full recovery = read the same file; verified by tests.
* **Automatic reconciliation** — after every posted operation (and at
  store open) the whole journal is re-checked (L0/L1/L2 + stored-value
  recomputation). On mismatch: lock new entries, write
  ``ledger_reconciliation_failure.json`` next to the database, log
  ``CRITICAL`` and raise — **never** fix the balance silently. Recovery
  is the documented stop/restore/restart procedure only.
* **stdlib sqlite3, WAL** — the spec lists SQLAlchemy for the backend
  stack, but the ledger needs no ORM and adding a package would break
  existing user venvs that are only provisioned when missing (round-3
  auto-bootstrap). Migration-capable modules (wallets, registries) can
  introduce SQLAlchemy/Alembic when they arrive; the ledger contract
  stays SQL-neutral.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Sequence

from .errors import (
    LedgerError,
    LedgerLockedError,
    LedgerReconciliationError,
    LedgerValidationError,
)
from .models import (
    VALUE_QUANT,
    Posting,
    TransactionDraft,
    TYPES_ALLOWING_ASSET_IMBALANCE,
    validate_draft_balance,
)

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger_transactions (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL UNIQUE,
    event_id TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    transaction_type TEXT NOT NULL,
    experiment_id TEXT,
    related_order_id TEXT,
    related_trade_id TEXT,
    related_prediction_id TEXT,
    corrects_transaction_id TEXT,
    timestamp_utc TEXT NOT NULL,
    description TEXT,
    fee_asset TEXT,
    fee_amount TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_postings (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL REFERENCES ledger_transactions(transaction_id),
    account_id TEXT NOT NULL,
    asset TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('DEBIT', 'CREDIT')),
    quantity TEXT NOT NULL,
    valuation_currency TEXT NOT NULL,
    valuation_rate TEXT NOT NULL,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_postings_tx
    ON ledger_postings (transaction_id);
CREATE INDEX IF NOT EXISTS idx_postings_account
    ON ledger_postings (account_id, asset);
CREATE INDEX IF NOT EXISTS idx_tx_timestamp
    ON ledger_transactions (timestamp_utc);

-- Append-only journal (spec section 15): corrections are new rows.
CREATE TRIGGER IF NOT EXISTS trg_tx_no_update
BEFORE UPDATE ON ledger_transactions
BEGIN
    SELECT RAISE(ABORT, 'ledger append-only: UPDATE of transactions forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_tx_no_delete
BEFORE DELETE ON ledger_transactions
BEGIN
    SELECT RAISE(ABORT, 'ledger append-only: DELETE of transactions forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_postings_no_update
BEFORE UPDATE ON ledger_postings
BEGIN
    SELECT RAISE(ABORT, 'ledger append-only: UPDATE of postings forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_postings_no_delete
BEFORE DELETE ON ledger_postings
BEGIN
    SELECT RAISE(ABORT, 'ledger append-only: DELETE of postings forbidden');
END;
"""


def _dec_str(value: Decimal) -> str:
    """Fixed-notation string (no 1E-8) — stable, human-readable storage."""
    return format(value, "f")


def _utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _fmt_ts(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


@dataclass(frozen=True)
class PostResult:
    transaction_id: str
    created: bool

    @property
    def duplicate(self) -> bool:
        return not self.created


@dataclass(frozen=True)
class ReconciliationReport:
    transactions: int
    postings: int
    checked_at: str
    ok: bool = True


class LedgerStore:
    """File-backed double-entry journal; safe for concurrent readers,
    single-writer operations via ``BEGIN IMMEDIATE``."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._locked_reason: str | None = None
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.executescript(_SCHEMA)
        # Startup reconciliation (spec: automatic reconciliation): a
        # journal tampered with between runs locks the store immediately —
        # read-only inspection still works, new entries are blocked.
        try:
            self.reconcile()
        except LedgerReconciliationError as exc:
            logger.warning("ledger store opened locked: %s", exc)

    # ------------------------------------------------------------------
    # connection helpers
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @property
    def is_locked(self) -> bool:
        return self._locked_reason is not None

    @property
    def lock_reason(self) -> str | None:
        return self._locked_reason

    # ------------------------------------------------------------------
    # posting
    # ------------------------------------------------------------------
    def post(self, draft: TransactionDraft) -> PostResult:
        """Atomically append a transaction; idempotent on the key."""
        if self._locked_reason is not None:
            raise LedgerLockedError(
                "ledger is locked after a reconciliation failure — "
                f"new entries blocked: {self._locked_reason}"
            )
        validate_draft_balance(draft)

        now = _utc_now()
        tx_id = f"tx_{uuid.uuid4().hex}"
        ts = _fmt_ts(draft.timestamp_utc) if draft.timestamp_utc else now

        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO ledger_transactions (
                        transaction_id, event_id, idempotency_key,
                        transaction_type, experiment_id, related_order_id,
                        related_trade_id, related_prediction_id,
                        corrects_transaction_id, timestamp_utc, description,
                        fee_asset, fee_amount, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx_id,
                        draft.event_id,
                        draft.idempotency_key,
                        draft.transaction_type.value,
                        draft.experiment_id,
                        draft.related_order_id,
                        draft.related_trade_id,
                        draft.related_prediction_id,
                        draft.corrects_transaction_id,
                        ts,
                        draft.description,
                        draft.fee_asset,
                        _dec_str(draft.fee_amount) if draft.fee_amount is not None else None,
                        now,
                    ),
                )
                self._insert_postings(conn, tx_id, draft.postings)
                conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                conn.execute("ROLLBACK")
                if "idempotency_key" in str(exc):
                    row = conn.execute(
                        "SELECT transaction_id FROM ledger_transactions "
                        "WHERE idempotency_key = ?",
                        (draft.idempotency_key,),
                    ).fetchone()
                    if row is not None:
                        # Duplicate event: return the original transaction,
                        # write nothing — the balance cannot change.
                        return PostResult(transaction_id=row["transaction_id"], created=False)
                raise LedgerError(
                    f"database constraint rejected the transaction: {exc}"
                ) from exc
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

        # Automatic reconciliation after the operation (spec section 15).
        self.reconcile()
        return PostResult(transaction_id=tx_id, created=True)

    def post_many(self, drafts: Sequence[TransactionDraft]) -> list[PostResult]:
        """Insert several transactions in ONE database transaction.

        All-or-nothing: any invalid draft or constraint failure rolls the
        whole batch back — used by the paper-trading engine so a fill and
        its fee can never be half-persisted (stage 05 consistency rule).
        Keys must be unique (no idempotent shortcut here: engine keys are
        derived from unique fill ids); duplicates raise ``LedgerError``.
        """
        if not drafts:
            return []
        if self._locked_reason is not None:
            raise LedgerLockedError(
                "ledger is locked after a reconciliation failure — "
                f"new entries blocked: {self._locked_reason}"
            )
        for draft in drafts:
            validate_draft_balance(draft)

        now = _utc_now()
        results: list[PostResult] = []
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for draft in drafts:
                    tx_id = f"tx_{uuid.uuid4().hex}"
                    ts = _fmt_ts(draft.timestamp_utc) if draft.timestamp_utc else now
                    self._insert_transaction(conn, draft, tx_id, ts, now)
                    self._insert_postings(conn, tx_id, draft.postings)
                    results.append(PostResult(transaction_id=tx_id, created=True))
                conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                conn.execute("ROLLBACK")
                raise LedgerError(
                    f"database constraint rejected the batch: {exc}"
                ) from exc
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

        self.reconcile()
        return results

    def _insert_transaction(
        self,
        conn: sqlite3.Connection,
        draft: TransactionDraft,
        tx_id: str,
        ts: str,
        created_at: str,
    ) -> None:
        conn.execute(
            """
            INSERT INTO ledger_transactions (
                transaction_id, event_id, idempotency_key,
                transaction_type, experiment_id, related_order_id,
                related_trade_id, related_prediction_id,
                corrects_transaction_id, timestamp_utc, description,
                fee_asset, fee_amount, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tx_id,
                draft.event_id,
                draft.idempotency_key,
                draft.transaction_type.value,
                draft.experiment_id,
                draft.related_order_id,
                draft.related_trade_id,
                draft.related_prediction_id,
                draft.corrects_transaction_id,
                ts,
                draft.description,
                draft.fee_asset,
                _dec_str(draft.fee_amount) if draft.fee_amount is not None else None,
                created_at,
            ),
        )

    def _insert_postings(
        self, conn: sqlite3.Connection, tx_id: str, postings: Sequence[Posting]
    ) -> None:
        conn.executemany(
            """
            INSERT INTO ledger_postings (
                transaction_id, account_id, asset, side, quantity,
                valuation_currency, valuation_rate, value
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    tx_id,
                    p.account_id,
                    p.asset,
                    p.side.value,
                    _dec_str(p.quantity),
                    p.valuation_currency,
                    _dec_str(p.valuation_rate),
                    _dec_str(p.value),
                )
                for p in postings
            ],
        )

    # ------------------------------------------------------------------
    # reconciliation
    # ------------------------------------------------------------------
    def reconcile(self) -> ReconciliationReport:
        """Re-check the whole journal; on mismatch lock + diagnose + raise.

        Checks per transaction: ≥2 postings, both sides present, stored
        value == quantity × rate rounded (8 dp, HALF_UP), Σ debit value ==
        Σ credit value, per-asset Σ == Σ for non-exempt types, all stored
        decimals parse and are positive.
        """
        conn = self._connect()
        try:
            txs = conn.execute(
                "SELECT * FROM ledger_transactions ORDER BY seq"
            ).fetchall()
            postings_by_tx: dict[str, list[sqlite3.Row]] = {}
            for row in conn.execute(
                "SELECT * FROM ledger_postings ORDER BY seq"
            ).fetchall():
                postings_by_tx.setdefault(row["transaction_id"], []).append(row)

            total_postings = 0
            for tx in txs:
                legs = postings_by_tx.get(tx["transaction_id"], [])
                total_postings += len(legs)
                self._check_transaction(tx, legs)
        except LedgerReconciliationError:
            raise
        except Exception as exc:  # unreadable journal counts as mismatch
            self._fail_reconciliation(f"journal unreadable: {exc}")
            raise  # pragma: no cover - defensive
        finally:
            conn.close()
        return ReconciliationReport(
            transactions=len(txs),
            postings=total_postings,
            checked_at=_utc_now(),
        )

    def _check_transaction(
        self, tx: sqlite3.Row, legs: Sequence[sqlite3.Row]
    ) -> None:
        tx_id = tx["transaction_id"]
        if len(legs) < 2:
            self._fail_reconciliation(
                f"transaction {tx_id} has {len(legs)} postings (need ≥2)"
            )
        sides = {leg["side"] for leg in legs}
        if sides != {"DEBIT", "CREDIT"}:
            self._fail_reconciliation(
                f"transaction {tx_id} sides are {sorted(sides)} (need DEBIT+CREDIT)"
            )

        try:
            values = {side: Decimal(0) for side in ("DEBIT", "CREDIT")}
            per_asset: dict[str, list[Decimal]] = {}
            for leg in legs:
                qty = Decimal(leg["quantity"])
                rate = Decimal(leg["valuation_rate"])
                stored = Decimal(leg["value"])
                for name, dec in (("quantity", qty), ("rate", rate), ("value", stored)):
                    if not dec.is_finite() or dec <= 0:
                        raise ValueError(f"{name}={dec} not finite/positive")
                expected = (qty * rate).quantize(VALUE_QUANT, rounding=ROUND_HALF_UP)
                if expected != stored:
                    raise ValueError(
                        f"stored value {stored} != quantity×rate {expected}"
                    )
                values[leg["side"]] += stored
                bucket = per_asset.setdefault(leg["asset"], [Decimal(0), Decimal(0)])
                bucket[0 if leg["side"] == "DEBIT" else 1] += qty
        except (InvalidOperation, ValueError) as exc:
            self._fail_reconciliation(f"transaction {tx_id}: {exc}")
            return  # pragma: no cover - _fail_reconciliation raises

        if values["DEBIT"] != values["CREDIT"]:
            self._fail_reconciliation(
                f"transaction {tx_id}: Σ debit {values['DEBIT']} != "
                f"Σ credit {values['CREDIT']}"
            )
        tx_type = tx["transaction_type"]
        if tx_type not in {t.value for t in TYPES_ALLOWING_ASSET_IMBALANCE}:
            for asset, (d_qty, c_qty) in sorted(per_asset.items()):
                if d_qty != c_qty:
                    self._fail_reconciliation(
                        f"transaction {tx_id}: {tx_type} asset {asset} "
                        f"Σ debit {d_qty} != Σ credit {c_qty}"
                    )

    def _fail_reconciliation(self, reason: str) -> None:
        """Lock, persist diagnostics, log CRITICAL, raise — never fix."""
        self._locked_reason = reason
        diagnostics = {
            "detected_at": _utc_now(),
            "database": str(self.db_path),
            "reason": reason,
            "action": (
                "New ledger entries are BLOCKED. Do not edit balances "
                "manually: stop the app, restore the journal from a known "
                "good backup (or fix the source of the corrupt row), then "
                "restart so startup reconciliation passes."
            ),
        }
        path = self.db_path.parent / "ledger_reconciliation_failure.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(diagnostics, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(path)
        logger.critical(
            "LEDGER RECONCILIATION FAILED: %s — new entries blocked, "
            "diagnostics at %s",
            reason,
            path,
        )
        raise LedgerReconciliationError(reason)

    # ------------------------------------------------------------------
    # derived reads (balances always come from the journal)
    # ------------------------------------------------------------------
    def balances(self) -> dict[tuple[str, str], Decimal]:
        """Replay the journal: (account_id, asset) → Σ DEBIT − Σ CREDIT.

        Recovery = the same query on a freshly opened database; this is
        the stage-03 criterion «баланс повністю відновлюється із журналу».
        """
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT account_id, asset, side, quantity FROM ledger_postings"
            ).fetchall()
        finally:
            conn.close()
        out: dict[tuple[str, str], Decimal] = {}
        for row in rows:
            key = (row["account_id"], row["asset"])
            delta = Decimal(row["quantity"])
            if row["side"] == "CREDIT":
                delta = -delta
            out[key] = out.get(key, Decimal(0)) + delta
        return out

    def asset_totals(self) -> dict[str, Decimal]:
        """Net position per asset across all accounts (Σ debits − Σ credits)."""
        totals: dict[str, Decimal] = {}
        for (_account, asset), net in self.balances().items():
            totals[asset] = totals.get(asset, Decimal(0)) + net
        return totals

    def get_transaction(self, transaction_id: str) -> dict | None:
        conn = self._connect()
        try:
            tx = conn.execute(
                "SELECT * FROM ledger_transactions WHERE transaction_id = ?",
                (transaction_id,),
            ).fetchone()
            if tx is None:
                return None
            legs = conn.execute(
                "SELECT * FROM ledger_postings WHERE transaction_id = ? ORDER BY seq",
                (transaction_id,),
            ).fetchall()
        finally:
            conn.close()
        result = dict(tx)
        result["postings"] = [dict(leg) for leg in legs]
        return result

    def find_by_key(self, idempotency_key: str) -> str | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT transaction_id FROM ledger_transactions "
                "WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        finally:
            conn.close()
        return row["transaction_id"] if row else None

    def count_transactions(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM ledger_transactions").fetchone()[0]
        finally:
            conn.close()

    def count_postings(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM ledger_postings").fetchone()[0]
        finally:
            conn.close()


# ----------------------------------------------------------------------
# per-path singleton (stage-05 wallet/API wiring will share one store)
# ----------------------------------------------------------------------
_stores: dict[Path, LedgerStore] = {}


def get_ledger(data_dir: str | Path) -> LedgerStore:
    """Return the shared store for ``data_dir`` (creates ``ledger.db``)."""
    key = Path(data_dir).resolve()
    if key not in _stores:
        _stores[key] = LedgerStore(key / "ledger.db")
    return _stores[key]
