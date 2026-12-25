"""Group consolidation helpers: aggregating entity trial balances,
intercompany difference reporting, and elimination entries.

This is a working-paper aid for consolidation, not a substitute for
Ind AS 110 / IFRS 10 judgement (control assessment, NCI measurement,
goodwill impairment, fair-value adjustments remain with the preparer).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from .core import ZERO, JournalEntry, JournalLine, money


def aggregate_trial_balances(
    entities: dict[str, list[dict]],
) -> list[dict]:
    """entities: {entity_name: trial-balance rows with account_code,
    account_name, reporting_group, debit, credit}. Returns combined rows
    with a per-entity breakdown kept for audit trail."""
    combined: dict[str, dict] = {}
    for entity, rows in entities.items():
        for row in rows:
            code = row["account_code"]
            if code not in combined:
                combined[code] = {
                    "account_code": code,
                    "account_name": row.get("account_name", ""),
                    "reporting_group": row.get("reporting_group", ""),
                    "debit": ZERO,
                    "credit": ZERO,
                    "by_entity": {},
                }
            debit, credit = money(row.get("debit") or 0), money(row.get("credit") or 0)
            combined[code]["debit"] += debit
            combined[code]["credit"] += credit
            combined[code]["by_entity"][entity] = {
                "debit": debit, "credit": credit,
            }
    # Net each account to one side for presentation.
    result = []
    for row in combined.values():
        net = row["debit"] - row["credit"]
        row = dict(row)
        row["debit"] = net if net > 0 else ZERO
        row["credit"] = -net if net < 0 else ZERO
        result.append(row)
    return sorted(result, key=lambda r: r["account_code"])


def intercompany_differences(balances: list[dict]) -> dict:
    """balances: [{entity, counterparty, account, amount}] where amount is
    signed from the reporting entity's perspective (receivable positive,
    payable negative). A pair agrees when the two sides sum to zero."""
    pairs: dict[tuple[str, str, str], Decimal] = defaultdict(lambda: ZERO)
    detail: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for row in balances:
        key = tuple(sorted([row["entity"], row["counterparty"]])) + (row["account"],)
        pairs[key] += money(row["amount"])
        detail[key].append(row)
    agreed, differences = [], []
    for key, total in pairs.items():
        record = {
            "entities": [key[0], key[1]],
            "account": key[2],
            "net_difference": total,
            "detail": detail[key],
        }
        (agreed if total == 0 else differences).append(record)
    return {"agreed": agreed, "differences": differences}


def elimination_entry(
    entry_id: str,
    entry_date: date,
    debit_account: str,
    credit_account: str,
    amount: Decimal,
    narration: str = "Intercompany elimination",
) -> JournalEntry:
    """A balanced two-line elimination journal ready to post into a
    consolidation ledger."""
    amount = money(amount)
    if amount <= 0:
        raise ValueError("Elimination amount must be positive.")
    return JournalEntry(
        entry_id=entry_id,
        entry_date=entry_date,
        voucher_type="ELIM",
        narration=narration,
        lines=[
            JournalLine(account_code=debit_account, debit=amount,
                        narration=narration),
            JournalLine(account_code=credit_account, credit=amount,
                        narration=narration),
        ],
    )


def non_controlling_interest(
    subsidiary_net_assets: Decimal,
    subsidiary_profit: Decimal,
    parent_ownership_percent: Decimal,
) -> dict:
    """Simple proportionate NCI on net assets and current profit."""
    ownership = Decimal(str(parent_ownership_percent))
    if not (0 < ownership <= 100):
        raise ValueError("Ownership percent must be between 0 and 100.")
    nci_percent = Decimal("100") - ownership
    return {
        "nci_percent": nci_percent,
        "nci_share_of_net_assets": money(
            money(subsidiary_net_assets) * nci_percent / 100
        ),
        "nci_share_of_profit": money(
            money(subsidiary_profit) * nci_percent / 100
        ),
    }


def goodwill(
    consideration_transferred: Decimal,
    nci_fair_value: Decimal,
    previously_held_interest_fair_value: Decimal,
    identifiable_net_assets_fair_value: Decimal,
) -> dict:
    """Acquisition-date goodwill (negative result = bargain purchase gain,
    to be reassessed before recognition under Ind AS 103 / IFRS 3)."""
    total = (
        money(consideration_transferred) + money(nci_fair_value)
        + money(previously_held_interest_fair_value)
    )
    difference = total - money(identifiable_net_assets_fair_value)
    return {
        "goodwill": max(difference, ZERO),
        "bargain_purchase_gain": max(-difference, ZERO),
    }
