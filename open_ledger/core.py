"""Core double-entry accounting: money, chart of accounts, journals,
general ledger, trial balance, and financial statements.

All amounts are Decimal. Debit is positive in ledger balances; statement
presentation converts credit-normal groups to positive presentation values.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

CENT = Decimal("0.01")
ZERO = Decimal("0")

ACCOUNT_TYPES = {"asset", "liability", "equity", "revenue", "expense"}
DEBIT_NORMAL = {"asset", "expense"}


def money(value) -> Decimal:
    """Parse an amount from int/float/str/Decimal, accepting commas,
    spaces, currency symbols, Dr/Cr suffixes and (parentheses) negatives."""
    if isinstance(value, Decimal):
        return value.quantize(CENT, rounding=ROUND_HALF_UP)
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    text = str(value or "").strip()
    if text in ("", "-"):
        return ZERO
    upper = text.upper()
    is_credit = upper.endswith("CR")
    is_debit = upper.endswith("DR")
    if is_credit or is_debit:
        text = text[:-2].strip()
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    # Drop symbols and separators, then a currency word on either side
    # ("Rs. 500", "500 INR"). Letters inside the number are an error.
    cleaned = re.sub(r"[^\w.\-]", "", text)
    cleaned = re.sub(r"^(-?)[A-Za-z]+\.?(-?)", r"\1\2", cleaned)
    cleaned = re.sub(r"[A-Za-z]+$", "", cleaned)
    if not re.fullmatch(r"-?(\d+\.?\d*|\.\d+)", cleaned):
        raise ValueError(f"Not a valid amount: {value!r}")
    amount = Decimal(cleaned)
    if negative or is_credit:
        amount = -abs(amount)
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def format_money(amount: Decimal, currency: str = "") -> str:
    """Indian-style grouping is left to the caller; this is plain grouping
    with accounting parentheses for negatives."""
    value = money(amount)
    text = f"{abs(value):,.2f}"
    if value < 0:
        text = f"({text})"
    return f"{currency} {text}".strip()


@dataclass(frozen=True)
class Account:
    code: str
    name: str
    account_type: str  # asset | liability | equity | revenue | expense
    reporting_group: str
    parent_code: str = ""
    currency: str = "INR"
    is_active: bool = True

    def __post_init__(self):
        if self.account_type not in ACCOUNT_TYPES:
            raise ValueError(
                f"Account {self.code}: type must be one of {sorted(ACCOUNT_TYPES)}"
            )
        if not self.code.strip() or not self.name.strip():
            raise ValueError("Account code and name are required.")

    @property
    def debit_normal(self) -> bool:
        return self.account_type in DEBIT_NORMAL


class ChartOfAccounts:
    def __init__(self, accounts: list[Account] | None = None):
        self._accounts: dict[str, Account] = {}
        for account in accounts or []:
            self.add(account)

    def add(self, account: Account) -> None:
        if account.code in self._accounts:
            raise ValueError(f"Duplicate account code: {account.code}")
        self._accounts[account.code] = account

    def get(self, code: str) -> Account:
        try:
            return self._accounts[code]
        except KeyError:
            raise ValueError(f"Unknown account code: {code}") from None

    def __contains__(self, code: str) -> bool:
        return code in self._accounts

    def __iter__(self):
        return iter(self._accounts.values())

    def __len__(self) -> int:
        return len(self._accounts)

    @classmethod
    def from_csv(cls, path: Path) -> "ChartOfAccounts":
        chart = cls()
        with Path(path).open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                chart.add(Account(
                    code=(row.get("account_code") or "").strip(),
                    name=(row.get("account_name") or "").strip(),
                    account_type=(row.get("account_type") or "").strip().lower(),
                    reporting_group=(row.get("reporting_group") or "").strip(),
                    parent_code=(row.get("parent_code") or "").strip(),
                    currency=(row.get("currency") or "INR").strip() or "INR",
                ))
        return chart


@dataclass
class JournalLine:
    account_code: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO
    narration: str = ""
    cost_centre: str = ""
    party: str = ""
    reference: str = ""

    def __post_init__(self):
        self.debit = money(self.debit)
        self.credit = money(self.credit)
        if self.debit < 0 or self.credit < 0:
            raise ValueError("Journal debit/credit cannot be negative.")
        if self.debit and self.credit:
            raise ValueError("A journal line cannot have both debit and credit.")
        if not self.debit and not self.credit:
            raise ValueError("A journal line needs a debit or a credit.")


@dataclass
class JournalEntry:
    entry_id: str
    entry_date: date
    lines: list[JournalLine]
    narration: str = ""
    voucher_type: str = "JV"
    posted: bool = False

    @property
    def total_debit(self) -> Decimal:
        return sum((line.debit for line in self.lines), ZERO)

    @property
    def total_credit(self) -> Decimal:
        return sum((line.credit for line in self.lines), ZERO)

    def validate(self, chart: ChartOfAccounts | None = None) -> list[str]:
        problems = []
        if len(self.lines) < 2:
            problems.append(f"{self.entry_id}: needs at least two lines.")
        if self.total_debit != self.total_credit:
            problems.append(
                f"{self.entry_id}: debits {self.total_debit} != "
                f"credits {self.total_credit}."
            )
        if self.total_debit == 0:
            problems.append(f"{self.entry_id}: entry amount is zero.")
        if chart is not None:
            for line in self.lines:
                if line.account_code not in chart:
                    problems.append(
                        f"{self.entry_id}: unknown account {line.account_code}."
                    )
                elif not chart.get(line.account_code).is_active:
                    problems.append(
                        f"{self.entry_id}: account {line.account_code} is inactive."
                    )
        return problems


class GeneralLedger:
    """Posts validated journal entries and produces balances/statements."""

    def __init__(self, chart: ChartOfAccounts):
        self.chart = chart
        self.entries: list[JournalEntry] = []
        self._entry_ids: set[str] = set()
        self._balances: dict[str, Decimal] = defaultdict(lambda: ZERO)

    def post(self, entry: JournalEntry) -> None:
        problems = entry.validate(self.chart)
        if problems:
            raise ValueError("; ".join(problems))
        if entry.entry_id in self._entry_ids:
            raise ValueError(f"Duplicate entry id: {entry.entry_id}")
        for line in entry.lines:
            self._balances[line.account_code] += line.debit - line.credit
        entry.posted = True
        self._entry_ids.add(entry.entry_id)
        self.entries.append(entry)

    def post_many(self, entries: list[JournalEntry]) -> None:
        for entry in entries:
            self.post(entry)

    def balance(self, account_code: str) -> Decimal:
        """Signed balance: positive = debit balance, negative = credit."""
        return self._balances.get(account_code, ZERO)

    def account_ledger(self, account_code: str) -> list[dict]:
        rows, running = [], ZERO
        for entry in sorted(self.entries, key=lambda e: (e.entry_date, e.entry_id)):
            for line in entry.lines:
                if line.account_code != account_code:
                    continue
                running += line.debit - line.credit
                rows.append({
                    "date": entry.entry_date.isoformat(),
                    "entry_id": entry.entry_id,
                    "narration": line.narration or entry.narration,
                    "debit": line.debit,
                    "credit": line.credit,
                    "balance": running,
                })
        return rows

    def trial_balance(self) -> list[dict]:
        rows = []
        for account in sorted(self.chart, key=lambda a: a.code):
            balance = self.balance(account.code)
            if balance == 0:
                continue
            rows.append({
                "account_code": account.code,
                "account_name": account.name,
                "account_type": account.account_type,
                "reporting_group": account.reporting_group,
                "debit": balance if balance > 0 else ZERO,
                "credit": -balance if balance < 0 else ZERO,
            })
        return rows

    def trial_balance_totals(self) -> tuple[Decimal, Decimal]:
        rows = self.trial_balance()
        return (
            sum((r["debit"] for r in rows), ZERO),
            sum((r["credit"] for r in rows), ZERO),
        )

    def _group_totals(self, account_types: set[str]) -> dict[str, Decimal]:
        """Presentation totals by reporting group (positive = normal side)."""
        totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for account in self.chart:
            if account.account_type not in account_types:
                continue
            balance = self.balance(account.code)
            presented = balance if account.debit_normal else -balance
            totals[account.reporting_group] += presented
        return dict(totals)

    def profit_and_loss(self) -> dict:
        revenue = self._group_totals({"revenue"})
        expenses = self._group_totals({"expense"})
        total_revenue = sum(revenue.values(), ZERO)
        total_expenses = sum(expenses.values(), ZERO)
        return {
            "revenue": revenue,
            "expenses": expenses,
            "total_revenue": total_revenue,
            "total_expenses": total_expenses,
            "profit": total_revenue - total_expenses,
        }

    def balance_sheet(self) -> dict:
        assets = self._group_totals({"asset"})
        liabilities = self._group_totals({"liability"})
        equity = self._group_totals({"equity"})
        profit = self.profit_and_loss()["profit"]
        total_assets = sum(assets.values(), ZERO)
        total_liabilities = sum(liabilities.values(), ZERO)
        total_equity = sum(equity.values(), ZERO) + profit
        return {
            "assets": assets,
            "liabilities": liabilities,
            "equity": equity,
            "current_year_profit": profit,
            "total_assets": total_assets,
            "total_liabilities": total_liabilities,
            "total_equity_including_profit": total_equity,
            "balanced": total_assets == total_liabilities + total_equity,
            "difference": total_assets - (total_liabilities + total_equity),
        }


def load_journal_csv(path: Path) -> list[JournalEntry]:
    """CSV columns: entry_id, date, voucher_type, account_code, debit,
    credit, narration, cost_centre, party, reference."""
    grouped: dict[str, JournalEntry] = {}
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            entry_id = (row.get("entry_id") or "").strip()
            if entry_id not in grouped:
                grouped[entry_id] = JournalEntry(
                    entry_id=entry_id,
                    entry_date=date.fromisoformat((row.get("date") or "").strip()),
                    lines=[],
                    narration=(row.get("entry_narration") or "").strip(),
                    voucher_type=(row.get("voucher_type") or "JV").strip() or "JV",
                )
            grouped[entry_id].lines.append(JournalLine(
                account_code=(row.get("account_code") or "").strip(),
                debit=money(row.get("debit") or ""),
                credit=money(row.get("credit") or ""),
                narration=(row.get("narration") or "").strip(),
                cost_centre=(row.get("cost_centre") or "").strip(),
                party=(row.get("party") or "").strip(),
                reference=(row.get("reference") or "").strip(),
            ))
    return list(grouped.values())
