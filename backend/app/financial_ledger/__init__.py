"""Фінансовий журнал подвійного запису (spec section 15, Етап 03).

Public contract of the stage:

>>> from app.financial_ledger import LedgerStore, TransactionDraft
>>> store = LedgerStore(data_dir / "ledger.db")   # WAL, append-only
>>> result = store.post(draft)                    # atomic + idempotent
>>> store.balances()                              # replay of the journal

No HTTP endpoints in stage 03 — the wallet API arrives with stage 05
(``wallets`` module). Nothing outside this package may mutate balances:
it can only append transactions through :meth:`LedgerStore.post`.
"""

from __future__ import annotations

from .accounts import ACCOUNTS, Account, AccountKind, require_account
from .errors import (
    LedgerError,
    LedgerLockedError,
    LedgerReconciliationError,
    LedgerValidationError,
)
from .models import (
    QUANTITY_SCALE,
    RATE_SCALE,
    TYPES_ALLOWING_ASSET_IMBALANCE,
    VALUE_QUANT,
    VALUE_SCALE,
    Posting,
    Side,
    TransactionDraft,
    TxType,
    validate_draft_balance,
)
from .store import LedgerStore, PostResult, ReconciliationReport, get_ledger

__all__ = [
    "ACCOUNTS",
    "Account",
    "AccountKind",
    "LedgerError",
    "LedgerLockedError",
    "LedgerReconciliationError",
    "LedgerStore",
    "LedgerValidationError",
    "PostResult",
    "QUANTITY_SCALE",
    "RATE_SCALE",
    "ReconciliationReport",
    "TYPES_ALLOWING_ASSET_IMBALANCE",
    "VALUE_QUANT",
    "VALUE_SCALE",
    "Posting",
    "Side",
    "TransactionDraft",
    "TxType",
    "get_ledger",
    "require_account",
    "validate_draft_balance",
]
