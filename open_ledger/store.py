"""Local JSON data store for the web UI and subledger.

One file (default: open_ledger_data.json in the working folder) holds
parties, invoices, journal entries, document types, and settings
including the framework toggle. Back it up like any accounting data
file; never commit it to a public repository.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from .core import (Account, ChartOfAccounts, JournalEntry, JournalLine,
                   format_money, money)
from .reporting import _is_cash_account
from .subledger import Subledger

DEFAULT_CHART = [
    ("1001", "Cash and bank", "asset", "Cash and cash equivalents"),
    ("1051", "Inventories", "asset", "Inventories"),
    ("1101", "Trade receivables", "asset", "Trade receivables"),
    ("1151", "GST input tax credit", "asset", "Other current assets"),
    ("1161", "TDS receivable", "asset", "Current tax assets (net)"),
    ("1201", "Equipment", "asset", "Property plant and equipment"),
    ("1211", "Accumulated depreciation", "asset",
     "Property plant and equipment"),
    ("2001", "Share capital", "equity", "Share capital"),
    ("2051", "Retained earnings", "equity", "Other equity"),
    ("2101", "Long-term borrowings", "liability", "Long-term borrowings"),
    ("2151", "Short-term borrowings", "liability", "Short-term borrowings"),
    ("2201", "Trade payables", "liability", "Trade payables"),
    ("2202", "Trade payables - micro and small enterprises", "liability",
     "Trade payables — micro and small enterprises"),
    ("2251", "GST output tax payable", "liability",
     "Other current liabilities"),
    ("2261", "PF payable", "liability", "Other current liabilities"),
    ("2262", "ESI payable", "liability", "Other current liabilities"),
    ("2263", "Professional tax payable", "liability",
     "Other current liabilities"),
    ("2264", "TDS payable", "liability", "Other current liabilities"),
    ("2265", "Salary payable", "liability", "Other current liabilities"),
    ("2271", "Provision for income tax", "liability",
     "Current tax liabilities (net)"),
    ("3001", "Revenue", "revenue", "Revenue"),
    ("3051", "Other income", "revenue", "Other income"),
    ("3101", "Operating expenses", "expense", "Other expenses"),
    ("3151", "Cost of materials consumed", "expense",
     "Cost of materials consumed"),
    ("3201", "Salaries and wages", "expense", "Employee benefits expense"),
    ("3251", "Finance costs", "expense", "Finance costs"),
    ("3301", "Depreciation", "expense",
     "Depreciation and amortisation expense"),
    ("3401", "Income tax expense", "expense", "Tax expense"),
]

# Category decides the posting rule. "system" types are numbered by the
# invoice and payroll screens and cannot be used for manual vouchers.
DOCUMENT_CATEGORIES = {
    "journal": "Any accounts",
    "payment": "Must credit a cash or bank account",
    "receipt": "Must debit a cash or bank account",
    "contra": "Cash and bank accounts only",
    "system": "Posted by the system",
}
DEFAULT_DOCUMENT_TYPES = [
    # code, name, category, prefix, reference required
    ("JV", "Journal voucher", "journal", "JV-", False),
    ("BP", "Payment voucher", "payment", "BP-", False),
    ("BR", "Receipt voucher", "receipt", "BR-", False),
    ("CV", "Contra voucher", "contra", "CV-", False),
    ("CN", "Credit note", "journal", "CN-", True),
    ("DN", "Debit note", "journal", "DN-", True),
    ("OB", "Opening balances", "journal", "OB-", False),
    ("SI", "Sales invoice", "system", "JE-SI-", False),
    ("PI", "Purchase invoice", "system", "JE-PI-", False),
    ("PAY", "Payroll", "system", "JE-PAYROLL-", False),
    ("RV", "Reversal", "system", "REV-", False),
]


class Store:
    def __init__(self, path: Path | str = "open_ledger_data.json"):
        self.path = Path(path)
        default_chart = [
            {"account_code": code, "account_name": name,
             "account_type": kind, "reporting_group": group}
            for code, name, kind, group in DEFAULT_CHART
        ]
        default_types = [
            {"code": code, "name": name, "category": category,
             "prefix": prefix, "next_number": 1,
             "reference_required": reference, "is_active": True}
            for code, name, category, prefix, reference
            in DEFAULT_DOCUMENT_TYPES
        ]
        self.data = {
            "settings": {
                "company_name": "My Company",
                "company_gstin": "",
                "company_state": "27",
                "framework": "ind-as",
            },
            "chart": default_chart,
            "document_types": default_types,
            "subledger": Subledger().to_dict(),
            "journal": [],
            "employees": [],
            "tds_deductions": [],
            "notes": {},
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

    # -------------------------------------------------- chart of accounts
    def chart(self) -> ChartOfAccounts:
        return ChartOfAccounts([
            Account(row["account_code"], row["account_name"],
                    row["account_type"], row["reporting_group"],
                    is_active=row.get("is_active", True))
            for row in self.data["chart"]
        ])

    def reporting_chart(self) -> ChartOfAccounts:
        """All accounts usable, so history on accounts that were later
        deactivated still reaches the reports."""
        return ChartOfAccounts(
            [replace(account, is_active=True) for account in self.chart()])

    def _is_used(self, account_code: str) -> bool:
        return any(line["account_code"] == account_code
                   for row in self.data["journal"] for line in row["lines"])

    def save_account(self, code: str, name: str, account_type: str,
                     reporting_group: str, is_active: bool = True) -> dict:
        """Create an account, or change the one with this code."""
        code = code.strip()
        if not re.fullmatch(r"[A-Za-z0-9._\-]{1,20}", code):
            raise ValueError("Account code: 1-20 letters, digits, . _ or -.")
        if not reporting_group.strip():
            raise ValueError("Choose a Schedule III line for the account.")
        account = Account(code, name.strip(), account_type,
                          reporting_group.strip())
        row = {"account_code": code, "account_name": account.name,
               "account_type": account_type,
               "reporting_group": account.reporting_group,
               "is_active": bool(is_active)}
        for index, existing in enumerate(self.data["chart"]):
            if existing["account_code"] == code:
                if (existing["account_type"] != account_type
                        and self._is_used(code)):
                    raise ValueError(
                        f"Account {code} has postings; its type cannot "
                        "change.")
                self.data["chart"][index] = row
                break
        else:
            self.data["chart"].append(row)
        self.save()
        return row

    # ----------------------------------------------------- document types
    def document_type(self, code: str) -> dict:
        for row in self.data["document_types"]:
            if row["code"] == code:
                return row
        raise ValueError(f"Unknown document type: {code}")

    def save_document_type(self, code: str, name: str, category: str,
                           prefix: str, next_number: int = 1,
                           reference_required: bool = False,
                           is_active: bool = True) -> dict:
        """Create a document type, or change the one with this code."""
        code, name, prefix = code.strip().upper(), name.strip(), prefix.strip()
        if not re.fullmatch(r"[A-Z0-9]{1,4}", code):
            raise ValueError("Document type code: 1-4 letters or digits.")
        if not name:
            raise ValueError("Document type name is required.")
        if category not in DOCUMENT_CATEGORIES:
            raise ValueError(f"Unknown category: {category}")
        if not re.fullmatch(r"[A-Za-z0-9/_\-]{1,15}", prefix):
            raise ValueError(
                "Number prefix: 1-15 letters, digits, / _ or -.")
        next_number = int(next_number)
        if next_number < 1:
            raise ValueError("Next number must be 1 or more.")
        existing = next((row for row in self.data["document_types"]
                         if row["code"] == code), None)
        if "system" in (category, (existing or {}).get("category")):
            if not existing or existing["category"] != category:
                raise ValueError("System document types cannot be created "
                                 "or converted.")
            if prefix != existing["prefix"] or not is_active:
                raise ValueError(f"{code} is numbered by the system; only "
                                 "its name can change.")
        if any(row["prefix"].upper() == prefix.upper()
               and row["code"] != code
               for row in self.data["document_types"]):
            raise ValueError(f"Prefix {prefix} is used by another type.")
        row = {"code": code, "name": name, "category": category,
               "prefix": prefix, "next_number": next_number,
               "reference_required": bool(reference_required),
               "is_active": bool(is_active)}
        if existing:
            existing.update(row)
        else:
            self.data["document_types"].append(row)
        self.save()
        return row

    def delete_document_type(self, code: str) -> None:
        row = self.document_type(code)
        if row["category"] == "system":
            raise ValueError(f"{code} is a system type.")
        if any(entry["voucher_type"] == code
               for entry in self.data["journal"]):
            raise ValueError(f"{code} has vouchers; deactivate it instead.")
        self.data["document_types"].remove(row)
        self.save()

    # ------------------------------------------------------------ journal
    @staticmethod
    def _entry_from_row(row: dict) -> JournalEntry:
        return JournalEntry(
            entry_id=row["entry_id"],
            entry_date=date.fromisoformat(row["date"]),
            voucher_type=row.get("voucher_type", "JV"),
            narration=row.get("narration", ""),
            lines=[JournalLine(
                account_code=line["account_code"],
                debit=money(line.get("debit") or 0),
                credit=money(line.get("credit") or 0),
                narration=line.get("narration", ""),
                cost_centre=line.get("cost_centre", ""),
                party=line.get("party", ""),
                reference=line.get("reference", ""),
            ) for line in row["lines"]],
        )

    def journal_entries(self) -> list[JournalEntry]:
        return [self._entry_from_row(row) for row in self.data["journal"]]

    def journal_row(self, entry_id: str) -> dict:
        for row in self.data["journal"]:
            if row["entry_id"] == entry_id:
                return row
        raise ValueError(f"Voucher not found: {entry_id}")

    def post_journal(self, entry: JournalEntry,
                     subledger: Subledger | None = None,
                     allow_inactive: bool = False, **links) -> None:
        """Validate and save an entry. Pass the changed subledger to save
        both in one write; links (invoice_id, reversal_of...) are kept on
        the stored row."""
        problems = entry.validate(
            self.reporting_chart() if allow_inactive else self.chart())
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
            **links,
            "lines": [{
                "account_code": line.account_code,
                "debit": str(line.debit), "credit": str(line.credit),
                "narration": line.narration, "party": line.party,
                "cost_centre": line.cost_centre,
                "reference": line.reference,
            } for line in entry.lines],
        })
        if subledger is not None:
            self.data["subledger"] = subledger.to_dict()
        self.save()

    def post_voucher(self, document_type: str, entry_date: date,
                     lines: list[JournalLine], narration: str = "",
                     reference: str = "", subledger: Subledger | None = None,
                     **links) -> JournalEntry:
        """Post a manual voucher under a document type's rules, taking
        the next number from its series."""
        kind = self.document_type(document_type)
        if kind["category"] == "system":
            raise ValueError(f"{document_type} is posted by the system.")
        if not kind["is_active"]:
            raise ValueError(f"Document type {document_type} is inactive.")
        reference = reference.strip()
        if kind["reference_required"] and not reference:
            raise ValueError(f"{kind['name']} needs a reference.")
        chart = self.chart()
        for line in lines:
            chart.get(line.account_code)  # clear message if unknown
            line.reference = line.reference or reference
        cash = [line for line in lines
                if _is_cash_account(chart, line.account_code)]
        net_cash = sum((line.debit - line.credit for line in cash),
                       Decimal("0"))
        if kind["category"] == "payment" and net_cash >= 0:
            raise ValueError("A payment must credit a cash or bank account.")
        if kind["category"] == "receipt" and net_cash <= 0:
            raise ValueError("A receipt must debit a cash or bank account.")
        if kind["category"] == "contra" and len(cash) != len(lines):
            raise ValueError(
                "A contra voucher uses cash and bank accounts only.")
        used = {row["entry_id"] for row in self.data["journal"]}
        number = kind["next_number"]
        while f"{kind['prefix']}{number:05d}" in used:
            number += 1
        entry = JournalEntry(
            entry_id=f"{kind['prefix']}{number:05d}", entry_date=entry_date,
            lines=lines, narration=narration.strip(),
            voucher_type=document_type)
        previous, kind["next_number"] = kind["next_number"], number + 1
        try:
            self.post_journal(entry, subledger=subledger, **links)
        except ValueError:
            kind["next_number"] = previous
            raise
        return entry

    def record_invoice_payment(
        self, invoice_id: str, amount: Decimal, entry_date: date,
        cash_account: str, document_type: str = "", reference: str = "",
    ) -> JournalEntry:
        """Receipt from a customer or payment to a vendor: posts the
        voucher and reduces the invoice in one step."""
        subledger = self.subledger()
        if invoice_id not in subledger.invoices:
            raise ValueError(f"Unknown invoice: {invoice_id}")
        invoice = subledger.invoices[invoice_id]
        amount = money(amount)
        if amount <= 0:
            raise ValueError("Enter an amount above zero.")
        if amount > invoice.outstanding:
            raise ValueError(
                f"Amount {format_money(amount)} is more than the "
                f"{format_money(invoice.outstanding)} outstanding.")
        sales = invoice.invoice_type == "sales"
        party = subledger.parties[invoice.party_id].name
        control = self._invoice_control_account(subledger, invoice)
        debit, credit = ((cash_account, control) if sales
                         else (control, cash_account))
        subledger.record_payment(invoice_id, amount)
        return self.post_voucher(
            document_type or ("BR" if sales else "BP"), entry_date,
            [JournalLine(debit, debit=amount, party=party),
             JournalLine(credit, credit=amount, party=party)],
            narration=f"{'Receipt' if sales else 'Payment'} against "
                      f"{invoice.invoice_number} - {party}",
            reference=reference or invoice.invoice_number,
            subledger=subledger, invoice_id=invoice_id,
            payment_amount=str(amount))

    def _invoice_control_account(self, subledger, invoice) -> str:
        """The account the invoice was booked to, even if the vendor's
        MSME status has changed since."""
        for row in self.data["journal"]:
            if row["entry_id"] == f"JE-{invoice.invoice_id}":
                line = row["lines"][
                    0 if invoice.invoice_type == "sales" else -1]
                return line["account_code"]
        return subledger.control_account(invoice)

    def reverse_voucher(self, entry_id: str, entry_date: date) -> JournalEntry:
        """Cancel a posted voucher with an equal and opposite one. The
        original stays for the audit trail. Reversing a payment re-opens
        its invoice; reversing an invoice cancels it."""
        row = self.journal_row(entry_id)
        if row.get("reversal_of"):
            raise ValueError("A reversal cannot itself be reversed.")
        if any(other.get("reversal_of") == entry_id
               for other in self.data["journal"]):
            raise ValueError(f"{entry_id} is already reversed.")
        original = self._entry_from_row(row)
        if entry_date < original.entry_date:
            raise ValueError("The reversal cannot be dated before the "
                             "original voucher.")
        subledger = self.subledger()
        invoice = subledger.invoices.get(row.get("invoice_id") or "")
        if invoice is None and entry_id.startswith("JE-"):
            invoice = subledger.invoices.get(entry_id[3:])  # before 1.8.0
        if invoice is not None:
            if row.get("payment_amount"):
                invoice.amount_paid -= money(row["payment_amount"])
                invoice.refresh_status()
            elif invoice.amount_paid:
                raise ValueError(
                    f"Invoice {invoice.invoice_number} has payments; "
                    "reverse those first.")
            else:
                invoice.status = "cancelled"
        entry = JournalEntry(
            entry_id=f"REV-{entry_id}", entry_date=entry_date,
            voucher_type="RV", narration=f"Reversal of {entry_id}",
            lines=[JournalLine(
                line.account_code, debit=line.credit, credit=line.debit,
                narration=line.narration, party=line.party,
                cost_centre=line.cost_centre, reference=line.reference,
            ) for line in original.lines])
        # A posting stays reversible after its account is deactivated.
        self.post_journal(entry, subledger=subledger, allow_inactive=True,
                          reversal_of=entry_id)
        return entry

    def save(self) -> None:
        """Write to a side file first: a crash mid-write must not leave
        half a set of books."""
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False),
            encoding="utf-8")
        os.replace(temporary, self.path)
