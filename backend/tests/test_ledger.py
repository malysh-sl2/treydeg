"""Stage 03 — double-entry financial ledger (spec section 15).

Stage criterion (ROADMAP): «баланс можна повністю відновити із журналу;
дублікати не змінюють баланс» — run with
``python -m pytest -k "ledger or idempotency"``.

Money is ``Decimal`` end to end: every assertion compares against
``Decimal(...)`` built from strings — a binary float anywhere would fail.
"""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.financial_ledger import (
    LedgerLockedError,
    LedgerReconciliationError,
    LedgerStore,
    LedgerValidationError,
    Posting,
    Side,
    TransactionDraft,
    TxType,
)


# ----------------------------------------------------------------------
# helpers — small builders keeping the tests readable
# ----------------------------------------------------------------------
def _posting(
    account: str,
    side: Side,
    qty: str,
    asset: str = "USDT",
    rate: str = "1",
    vc: str | None = None,
) -> Posting:
    """``vc`` = valuation currency (default: the asset itself — USDT 1:1)."""
    return Posting(
        account_id=account,
        asset=asset,
        side=side,
        quantity=qty,
        valuation_currency=vc or asset,
        valuation_rate=rate,
    )


def deposit(key: str, amount: str, asset: str = "USDT") -> TransactionDraft:
    return TransactionDraft(
        idempotency_key=key,
        transaction_type=TxType.DEPOSIT,
        postings=[
            _posting("available", Side.DEBIT, amount, asset),
            _posting("external_deposit", Side.CREDIT, amount, asset),
        ],
    )


def transfer(key: str, amount: str, asset: str = "USDT") -> TransactionDraft:
    """available → blocked (internal transfer, both legs same asset)."""
    return TransactionDraft(
        idempotency_key=key,
        transaction_type=TxType.TRANSFER,
        postings=[
            _posting("blocked", Side.DEBIT, amount, asset),
            _posting("available", Side.CREDIT, amount, asset),
        ],
    )


@pytest.fixture
def store(tmp_path) -> LedgerStore:
    return LedgerStore(tmp_path / "ledger.db")


# ----------------------------------------------------------------------
# criterion 1 — balance fully recoverable from the journal
# ----------------------------------------------------------------------
def test_ledger_deposit_and_transfer_recoverable_from_journal(store: LedgerStore):
    store.post(deposit("dep-1", "1000"))
    store.post(transfer("trf-1", "100"))

    expected = {
        ("available", "USDT"): Decimal("900"),
        ("blocked", "USDT"): Decimal("100"),
        ("external_deposit", "USDT"): Decimal("-1000"),
    }
    assert store.balances() == expected
    # net across accounts: value only moved, none created
    assert store.asset_totals() == {"USDT": Decimal("0")}


def test_ledger_reopen_restores_state_from_journal(tmp_path):
    path = tmp_path / "ledger.db"
    first = LedgerStore(path)
    first.post(deposit("dep-a", "250.5"))
    first.post(transfer("trf-a", "50.5"))
    balances_before = first.balances()
    count_before = first.count_transactions()
    del first  # simulate process exit — only the file survives

    recovered = LedgerStore(path)  # fresh process: recovery = read the file
    assert recovered.count_transactions() == count_before
    assert recovered.balances() == balances_before == {
        ("available", "USDT"): Decimal("200"),
        ("blocked", "USDT"): Decimal("50.5"),
        ("external_deposit", "USDT"): Decimal("-250.5"),
    }


def test_ledger_incremental_running_balance_matches_final_replay(store: LedgerStore):
    """Independent bookkeeping in the test == store.balances() after each op."""
    running: dict[tuple[str, str], Decimal] = {}

    def apply(draft: TransactionDraft) -> None:
        store.post(draft)
        for p in draft.postings:
            key = (p.account_id, p.asset)
            delta = p.quantity if p.side is Side.DEBIT else -p.quantity
            running[key] = running.get(key, Decimal(0)) + delta

    apply(deposit("d1", "1000"))
    apply(transfer("t1", "400"))
    apply(deposit("d2", "250"))
    # withdrawal: available → external_withdrawal
    apply(
        TransactionDraft(
            idempotency_key="w1",
            transaction_type=TxType.WITHDRAWAL,
            postings=[
                _posting("external_withdrawal", Side.DEBIT, "150"),
                _posting("available", Side.CREDIT, "150"),
            ],
        )
    )
    # fee: available → fees
    apply(
        TransactionDraft(
            idempotency_key="f1",
            transaction_type=TxType.FEE,
            postings=[
                _posting("fees", Side.DEBIT, "1.25"),
                _posting("available", Side.CREDIT, "1.25"),
            ],
        )
    )
    assert store.balances() == running
    assert running[("available", "USDT")] == Decimal("698.75")


# ----------------------------------------------------------------------
# criterion 2 — duplicates never change the balance
# ----------------------------------------------------------------------
def test_idempotency_duplicate_key_does_not_change_balance(store: LedgerStore):
    first = store.post(deposit("dup-key", "1000"))
    snapshot = store.balances()
    assert first.created is True

    # The SAME event redelivered — even with different amount in the
    # draft, the journal must not change: original wins, nothing written.
    duplicate = store.post(deposit("dup-key", "9999"))
    assert duplicate.created is False
    assert duplicate.duplicate is True
    assert duplicate.transaction_id == first.transaction_id

    assert store.balances() == snapshot
    assert store.count_transactions() == 1
    assert store.count_postings() == 2
    assert store.find_by_key("dup-key") == first.transaction_id


def test_idempotency_distinct_keys_create_distinct_transactions(store: LedgerStore):
    a = store.post(deposit("key-a", "100"))
    b = store.post(deposit("key-b", "100"))
    assert a.transaction_id != b.transaction_id
    assert store.count_transactions() == 2
    assert store.balances()[("available", "USDT")] == Decimal("200")


# ----------------------------------------------------------------------
# double-entry, precision and chart validation (nothing persisted)
# ----------------------------------------------------------------------
def test_ledger_rejects_unbalanced_value_without_persisting(store: LedgerStore):
    bad = TransactionDraft(
        idempotency_key="bad-1",
        transaction_type=TxType.TRANSFER,
        postings=[
            _posting("blocked", Side.DEBIT, "100"),
            _posting("available", Side.CREDIT, "99"),
        ],
    )
    with pytest.raises(LedgerValidationError, match="double-entry value mismatch"):
        store.post(bad)
    assert store.count_transactions() == 0
    assert store.balances() == {}


def test_ledger_rejects_single_sided_postings(store: LedgerStore):
    bad = TransactionDraft(
        idempotency_key="bad-2",
        transaction_type=TxType.ADJUSTMENT,
        postings=[
            _posting("available", Side.DEBIT, "100"),
            _posting("fees", Side.DEBIT, "5"),
        ],
    )
    with pytest.raises(LedgerValidationError, match="one DEBIT and one CREDIT"):
        store.post(bad)
    assert store.count_transactions() == 0


def test_ledger_rejects_cross_asset_imbalance_for_transfer(store: LedgerStore):
    # Σ value matches (100 USDT-worth both sides) but per-asset Σ does
    # not: transfer legs must balance per asset (spec section 15).
    bad = TransactionDraft(
        idempotency_key="bad-3",
        transaction_type=TxType.TRANSFER,
        postings=[
            _posting("available", Side.DEBIT, "100", asset="USDT", rate="1"),
            _posting(
                "blocked", Side.CREDIT, "0.002",
                asset="BTC", rate="50000", vc="USDT",
            ),
        ],
    )
    with pytest.raises(LedgerValidationError, match="asset imbalance"):
        store.post(bad)
    assert store.count_transactions() == 0


def test_ledger_trade_type_allows_asset_imbalance(store: LedgerStore):
    # Buy 0.5 BTC @ 60000 USDT, fee 10 USDT — spec: per-asset match is
    # not required for trades.
    buy = TransactionDraft(
        idempotency_key="trade-1",
        transaction_type=TxType.TRADE,
        postings=[
            _posting(
                "crypto", Side.DEBIT, "0.5",
                asset="BTC", rate="60000", vc="USDT",
            ),
            _posting("fees", Side.DEBIT, "10", asset="USDT", rate="1"),
            _posting("available", Side.CREDIT, "30010", asset="USDT", rate="1"),
        ],
    )
    result = store.post(buy)
    assert result.created is True
    assert store.balances() == {
        ("crypto", "BTC"): Decimal("0.5"),
        ("fees", "USDT"): Decimal("10"),
        ("available", "USDT"): Decimal("-30010"),
    }
    assert store.asset_totals() == {
        "BTC": Decimal("0.5"),
        "USDT": Decimal("-30000"),
    }


def test_ledger_rejects_float_and_bad_precision(store: LedgerStore):
    def draft_with(qty, rate="1"):
        return TransactionDraft(
            idempotency_key="prec-1",
            transaction_type=TxType.DEPOSIT,
            postings=[
                _posting("available", Side.DEBIT, qty, rate=rate),
                _posting("external_deposit", Side.CREDIT, qty, rate=rate),
            ],
        )

    # binary float is forbidden everywhere (spec: no float in Python/DB)
    with pytest.raises(ValidationError, match="binary float"):
        draft_with(0.1)
    # > 8 decimal places in quantity
    with pytest.raises(ValidationError, match="8 decimal places"):
        draft_with("0.000000001")
    # non-positive / non-finite
    with pytest.raises(ValidationError, match="finite and > 0"):
        draft_with("0")
    with pytest.raises(ValidationError, match="finite and > 0"):
        draft_with("-5")
    with pytest.raises(ValidationError, match="finite and > 0"):
        draft_with("NaN")
    # float in the valuation rate too
    with pytest.raises(ValidationError, match="binary float"):
        draft_with("1", rate=1.5)
    # > 12 decimal places in rate
    with pytest.raises(ValidationError, match="12 decimal places"):
        draft_with("1", rate="0.0000000000001")
    assert store.count_transactions() == 0


def test_ledger_rejects_value_that_rounds_to_zero(store: LedgerStore):
    # 1e-8 × 1e-16 … product below 5e-9 would round to 0.00000000 —
    # the documented rule is to reject, never to destroy value silently.
    bad = TransactionDraft(
        idempotency_key="prec-zero",
        transaction_type=TxType.DEPOSIT,
        postings=[
            _posting(
                "available", Side.DEBIT, "0.00000001",
                asset="USDT", rate="0.000000000001",
            ),
            _posting(
                "external_deposit", Side.CREDIT, "0.00000001",
                asset="USDT", rate="0.000000000001",
            ),
        ],
    )
    with pytest.raises(LedgerValidationError, match="rounds to zero"):
        store.post(bad)
    assert store.count_transactions() == 0


def test_ledger_value_rounding_half_up_8dp(store: LedgerStore):
    """0.5 × 1e-8 = 5e-9 → rounds UP to 1e-8 (documented HALF_UP rule)."""
    draft = TransactionDraft(
        idempotency_key="round-1",
        transaction_type=TxType.DEPOSIT,
        postings=[
            _posting(
                "available", Side.DEBIT, "0.5",
                asset="USDT", rate="0.00000001",
            ),
            _posting(
                "external_deposit", Side.CREDIT, "0.5",
                asset="USDT", rate="0.00000001",
            ),
        ],
    )
    store.post(draft)
    tx = store.get_transaction(store.find_by_key("round-1"))
    assert tx is not None
    assert {leg["value"] for leg in tx["postings"]} == {"0.00000001"}
    # quantity balance is unaffected by value rounding
    assert store.balances()[("available", "USDT")] == Decimal("0.5")


def test_ledger_rejects_unknown_account_and_type(store: LedgerStore):
    with pytest.raises(ValidationError, match="unknown account_id"):
        Posting(
            account_id="vault",
            asset="USDT",
            side=Side.DEBIT,
            quantity="1",
            valuation_currency="USDT",
            valuation_rate="1",
        )
    with pytest.raises(ValidationError):
        TransactionDraft(
            idempotency_key="type-1",
            transaction_type="BOGUS",  # type: ignore[arg-type]
            postings=[
                _posting("available", Side.DEBIT, "1"),
                _posting("blocked", Side.CREDIT, "1"),
            ],
        )
    # lower-case asset codes are rejected (strict, no silent up-casing)
    with pytest.raises(ValidationError, match="upper-case"):
        _posting("available", Side.DEBIT, "1", asset="usdt")


def test_ledger_fee_fields_must_be_paired(store: LedgerStore):
    with pytest.raises(ValidationError, match="fee_asset and fee_amount"):
        TransactionDraft(
            idempotency_key="fee-pair",
            transaction_type=TxType.TRADE,
            postings=[
                _posting(
                    "crypto", Side.DEBIT, "1", asset="BTC", rate="100", vc="USDT"
                ),
                _posting("available", Side.CREDIT, "100"),
            ],
            fee_asset="USDT",  # fee_amount missing
        )
    assert store.count_transactions() == 0


def test_ledger_trade_fee_stored_on_transaction(store: LedgerStore):
    draft = TransactionDraft(
        idempotency_key="fee-ok",
        transaction_type=TxType.TRADE,
        postings=[
            _posting("crypto", Side.DEBIT, "1", asset="BTC", rate="100", vc="USDT"),
            _posting("available", Side.CREDIT, "100"),
        ],
        fee_asset="USDT",
        fee_amount="0.25",
        event_id="evt-1",
        experiment_id="exp-1",
        related_order_id="order-9",
    )
    store.post(draft)
    tx = store.get_transaction(store.find_by_key("fee-ok"))
    assert tx is not None
    assert tx["fee_asset"] == "USDT"
    assert tx["fee_amount"] == "0.25"
    assert tx["event_id"] == "evt-1"
    assert tx["experiment_id"] == "exp-1"
    assert tx["related_order_id"] == "order-9"
    assert tx["transaction_type"] == "TRADE"


# ----------------------------------------------------------------------
# append-only + atomicity
# ----------------------------------------------------------------------
def test_ledger_append_only_triggers_block_update_and_delete(store: LedgerStore):
    store.post(deposit("immutable-1", "100"))
    conn = sqlite3.connect(store.db_path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE ledger_transactions SET transaction_type = 'TRADE'"
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM ledger_transactions")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE ledger_postings SET quantity = '999999'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM ledger_postings")
    finally:
        conn.close()
    # still there after the failed attempts
    assert store.count_transactions() == 1


def test_ledger_atomic_rollback_when_insert_fails_midway(
    store: LedgerStore, monkeypatch
):
    store.post(deposit("atomic-base", "100"))
    tx_before = store.count_transactions()
    postings_before = store.count_postings()

    def boom(*_args, **_kwargs):
        raise RuntimeError("simulated disk failure mid-write")

    monkeypatch.setattr(store, "_insert_postings", boom)
    with pytest.raises(RuntimeError, match="simulated disk failure"):
        store.post(deposit("atomic-next", "555"))
    monkeypatch.undo()

    # the half-written transaction rolled back completely
    assert store.count_transactions() == tx_before
    assert store.count_postings() == postings_before
    assert store.find_by_key("atomic-next") is None
    assert store.is_locked is False  # a write failure is NOT a reconcile failure
    # and the store keeps working afterwards
    store.post(deposit("atomic-after", "10"))
    assert store.balances()[("available", "USDT")] == Decimal("110")


# ----------------------------------------------------------------------
# corrections — separate operations, journal stays append-only
# ----------------------------------------------------------------------
def test_ledger_correction_reverses_original_operation(store: LedgerStore):
    original = store.post(deposit("dep-corr", "1000"))
    correction = TransactionDraft(
        idempotency_key="dep-corr-fix",
        transaction_type=TxType.CORRECTION,
        corrects_transaction_id=original.transaction_id,
        postings=[
            # legs of the original, swapped
            _posting("external_deposit", Side.DEBIT, "1000"),
            _posting("available", Side.CREDIT, "1000"),
        ],
    )
    store.post(correction)
    tx = store.get_transaction(store.find_by_key("dep-corr-fix"))
    assert tx is not None
    assert tx["corrects_transaction_id"] == original.transaction_id
    # net effect of original + correction is zero — balances recovered
    assert store.balances()[("available", "USDT")] == Decimal("0")
    assert store.balances()[("external_deposit", "USDT")] == Decimal("0")
    assert store.count_transactions() == 2  # both rows kept (append-only)


# ----------------------------------------------------------------------
# automatic reconciliation + mismatch procedure (lock, never silent fix)
# ----------------------------------------------------------------------
def test_ledger_reconcile_passes_on_clean_journal(store: LedgerStore):
    store.post(deposit("rec-1", "100"))
    store.post(transfer("rec-2", "40"))
    report = store.reconcile()
    assert report.ok is True
    assert report.transactions == 2
    assert report.postings == 4
    assert store.is_locked is False


def test_ledger_reconciliation_detects_tampering_locks_and_diagnoses(
    tmp_path,
):
    path = tmp_path / "ledger.db"
    store = LedgerStore(path)
    store.post(deposit("rec-clean", "100"))

    # Tamper with the journal directly, bypassing the API (simulates
    # external corruption): value legs no longer balance.
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO ledger_transactions (
                transaction_id, idempotency_key, transaction_type,
                timestamp_utc, created_at
            ) VALUES ('tx_tampered', 'tampered-key', 'TRANSFER', '2026-01-01T00:00:00Z',
                      '2026-01-01T00:00:00Z')
            """
        )
        conn.execute(
            """
            INSERT INTO ledger_postings (
                transaction_id, account_id, asset, side, quantity,
                valuation_currency, valuation_rate, value
            ) VALUES
            ('tx_tampered', 'blocked', 'USDT', 'DEBIT', '100', 'USDT', '1', '100'),
            ('tx_tampered', 'available', 'USDT', 'CREDIT', '90', 'USDT', '1', '90')
            """
        )
        conn.execute("COMMIT")
    finally:
        conn.close()

    # 1+2+3: detect → block new inputs → save diagnostics + critical log
    with pytest.raises(LedgerReconciliationError, match="tx_tampered"):
        store.reconcile()
    assert store.is_locked is True

    diagnostics = tmp_path / "ledger_reconciliation_failure.json"
    assert diagnostics.exists()
    payload = json.loads(diagnostics.read_text(encoding="utf-8"))
    assert "tx_tampered" in payload["reason"]
    assert "BLOCKED" in payload["action"]

    # 4: never silently fix — posting is refused, reads still work
    with pytest.raises(LedgerLockedError, match="locked"):
        store.post(deposit("after-lock", "1"))
    assert store.count_transactions() == 2  # tampered row untouched
    # reads still work; balances reflect the tampered row as-is (never auto-fixed)
    assert store.balances() == {
        ("available", "USDT"): Decimal("10"),
        ("blocked", "USDT"): Decimal("100"),
        ("external_deposit", "USDT"): Decimal("-100"),
    }

    # a NEW store on the same file opens already locked (startup check)
    reopened = LedgerStore(path)
    assert reopened.is_locked is True
