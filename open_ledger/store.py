"""Local JSON data store for the web UI and subledger.

One file (default: open_ledger_data.json in the working folder) holds
parties, invoices, journal entries, and settings including the
framework toggle. Back it up like any accounting data file; never
commit it to a public repository.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from .core import JournalEntry, JournalLine, money
from .subledger import Subledger

DEFAULT_CHART = [
    ("1001", "Cash and bank", "asset", "Cash and cash equivalents"),
    ("1101", "Trade receivables", "asset", "Trade receivables"),
    ("1151", "GST input tax credit", "asset", "Other current assets"),
    ("1201", "Equipment", "asset", "Property plant and equipment"),
    ("2001", "Share capital", "equity", "Share capital"),
    ("2201", "Trade payables", "liability", "Trade payables"),
    ("2251", "GST output tax payable", "liability",
     "Other current liabilities"),
    ("2261", "PF payable", "liability", "Other current liabilities"),
    ("2262", "ESI payable", "liability", "Other current liabilities"),
    ("2263", "Professional tax payable", "liability",
     "Other current liabilities"),
    ("2264", "TDS payable", "liability", "Other current liabilities"),
    ("2265", "Salary payable", "liability", "Other current liabilities"),
    ("3001", "Revenue", "revenue", "Revenue"),
    ("3101", "Operating expenses", "expense", "Other expenses"),
    ("3201", "Salaries and wages", "expense", "Employee benefits expense"),
]


class Store:
    def __init__(self, path: Path | str = "open_ledger_data.json"):
        self.path = Path(path)
        default_chart = [
            {"account_code": code, "account_name": name,
             "account_type": kind, "reporting_group": group}
            for code, name, kind, group in DEFAULT_CHART
        ]
        self.data = {
            "settings": {
                "company_name": "My Company",
                "company_gstin": "",
                "company_state": "27",
                "framework": "ind-as",
            },
            "chart": default_chart,
            "subledger": Subledger().to_dict(),
            "journal": [],
            "employees": [],
            "tds_deductions": [],
        }
        if self.path.exists():
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            self.data.update(loaded)
            # Data files from older versions lack newer default accounts.
            known = {row["account_code"] for row in self.data["chart"]}
            self.data["chart"] += [row for row in default_chart
                                   if row["account_code"] not in known]

    # ------------------------------------------------------------ helpers
    @property
    def settings(self) -> dict:
        return self.data["settings"]

    def subledger(self) -> Subledger:
        return Subledger.from_dict(self.data["subledger"])

    def save_subledger(self, subledger: Subledger) -> None:
        self.data["subledger"] = subledger.to_dict()
        self.save()

    def chart(self):
        from .core import Account, ChartOfAccounts
        return ChartOfAccounts([
            Account(row["account_code"], row["account_name"],
                    row["account_type"], row["reporting_group"])
            for row in self.data["chart"]
        ])

    def journal_entries(self) -> list[JournalEntry]:
        entries = []
        for row in self.data["journal"]:
            entries.append(JournalEntry(
                entry_id=row["entry_id"],
                entry_date=date.fromisoformat(row["date"]),
                voucher_type=row.get("voucher_type", "JV"),
                narration=row.get("narration", ""),
                lines=[JournalLine(
                    account_code=line["account_code"],
                    debit=money(line.get("debit") or 0),
                    credit=money(line.get("credit") or 0),
                    narration=line.get("narration", ""),
                    party=line.get("party", ""),
                    reference=line.get("reference", ""),
                ) for line in row["lines"]],
            ))
        return entries

    def post_journal(self, entry: JournalEntry) -> None:
        problems = entry.validate(self.chart())
        if problems:
            raise ValueError("; ".join(problems))
        if any(row["entry_id"] == entry.entry_id
               for row in self.data["journal"]):
            raise ValueError(f"Duplicate entry id: {entry.entry_id}")
        self.data["journal"].append({
            "entry_id": entry.entry_id,
            "date": entry.entry_date.isoformat(),
            "voucher_type": entry.voucher_type,
            "narration": entry.narration,
            "lines": [{
                "account_code": line.account_code,
                "debit": str(line.debit), "credit": str(line.credit),
                "narration": line.narration, "party": line.party,
                "reference": line.reference,
            } for line in entry.lines],
        })
        self.save()

    def save(self) -> None:
        self.path.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False),
            encoding="utf-8")
