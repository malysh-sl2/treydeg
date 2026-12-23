"""Ledger-specific exceptions (spec section 15: DOUBLE-ENTRY FINANCIAL LEDGER).

Every failure mode has its own class so callers (stage-05 wallet/paper
trading, HTTP API later) can distinguish "your draft is wrong" from "the
journal is corrupt and new entries are blocked" without parsing messages.
"""

from __future__ import annotations


class LedgerError(Exception):
    """Base class for all ledger errors."""


class LedgerValidationError(LedgerError):
    """Draft violates chart/precision/balance rules — nothing is persisted."""


class LedgerLockedError(LedgerError):
    """Reconciliation failed earlier; new entries are blocked (spec 15)."""


class LedgerReconciliationError(LedgerError):
    """The stored journal no longer satisfies the double-entry invariants.

    Raised by :meth:`LedgerStore.reconcile`; the store locks itself first
    and writes a diagnostics file — the balance is NEVER fixed silently.
    """
