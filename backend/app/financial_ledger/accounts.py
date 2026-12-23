"""Chart of accounts for the double-entry ledger (spec section 15).

The spec requires separate accounting for: available funds, blocked
funds, crypto assets, BNB, fees, funding, margin, realized result,
external deposits, external withdrawals and internal transfers. Each is a
named account here; a balance row is the composite ``(account_id, asset)``
— e.g. ``("crypto", "BTC")`` and ``("available", "USDT")``.

Sign convention used everywhere: ``balance = Σ DEBIT − Σ CREDIT``.
Asset-holding accounts (available/blocked/crypto/bnb) are normally
non-negative; counter accounts (external_deposit/…) run negative by
design — they mirror where value came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AccountKind(str, Enum):
    """Role of the account in the equation Assets = Liabilities + Equity."""

    USER_ASSET = "user_asset"  # what the (paper) user holds
    COUNTER = "counter"        # control account for external flows
    CLEARING = "clearing"      # internal transfers / pair legs
    FEE = "fee"                # commission accounting
    FUNDING = "funding"        # funding payments (futures, stage 16)
    MARGIN = "margin"          # margin collateral (stage 16)
    PNL = "pnl"                # realized result


@dataclass(frozen=True)
class Account:
    id: str
    name_uk: str
    kind: AccountKind


#: Plan of accounts — exactly the categories listed in spec section 15.
ACCOUNTS: dict[str, Account] = {
    a.id: a
    for a in (
        Account("available", "Доступні кошти", AccountKind.USER_ASSET),
        Account("blocked", "Заблоковані кошти", AccountKind.USER_ASSET),
        Account("crypto", "Криптовалютні активи", AccountKind.USER_ASSET),
        Account("bnb", "BNB", AccountKind.USER_ASSET),
        Account("fees", "Комісії", AccountKind.FEE),
        Account("funding", "Funding", AccountKind.FUNDING),
        Account("margin", "Маржа", AccountKind.MARGIN),
        Account("realized_pnl", "Реалізований результат", AccountKind.PNL),
        Account("external_deposit", "Зовнішні поповнення", AccountKind.COUNTER),
        Account("external_withdrawal", "Зовнішні зняття", AccountKind.COUNTER),
        Account("internal_transfer", "Внутрішні перекази", AccountKind.CLEARING),
    )
}


def require_account(account_id: str) -> Account:
    """Return the account or raise ``KeyError``-style ``ValueError``."""
    account = ACCOUNTS.get(account_id)
    if account is None:
        known = ", ".join(sorted(ACCOUNTS))
        raise ValueError(f"unknown account_id {account_id!r}; chart of accounts: {known}")
    return account
