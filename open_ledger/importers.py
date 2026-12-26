"""Bank-statement importers for major Indian bank CSV layouts, with
normalisation and auto-matching against book entries.

Supported layouts (auto-detected from the header row, preamble lines
skipped): HDFC, ICICI, SBI, Axis, Kotak, and a generic
date/description/debit/credit/balance format. Layouts change; the
parser keys off header names, so renamed columns can be added to
HEADER_ALIASES without code changes elsewhere.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .core import ZERO, money

HEADER_ALIASES = {
    "date": {"date", "txn date", "transaction date", "value dt",
             "value date", "posting date", "tran date"},
    "description": {"narration", "description", "transaction remarks",
                    "particulars", "remarks", "transaction details",
                    "details"},
    "reference": {"chq./ref.no.", "chq/ref no", "ref no", "reference",
                  "cheque no", "chq no", "instrument id", "utr"},
    "debit": {"withdrawal amt.", "withdrawal amt", "debit", "debit amount",
              "withdrawal", "dr amount", "amount dr"},
    "credit": {"deposit amt.", "deposit amt", "credit", "credit amount",
               "deposit", "cr amount", "amount cr"},
    "balance": {"closing balance", "balance", "running balance",
                "available balance"},
    "amount": {"amount", "transaction amount"},
    "type": {"dr/cr", "type", "credit/debit", "transaction type"},
}

BANK_SIGNATURES = [
    ("HDFC", {"narration", "withdrawal amt.", "deposit amt."}),
    ("ICICI", {"transaction remarks", "debit amount", "credit amount"}),
    ("SBI", {"txn date", "description"}),
    ("Axis", {"tran date", "particulars"}),
    ("Kotak", {"transaction date", "description", "debit amount"}),
]

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y",
                "%d-%b-%Y", "%d %b %Y", "%m/%d/%Y", "%d.%m.%Y")


def parse_date(text: str) -> date:
    cleaned = text.strip().split(" ")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    # Try the full text for formats with spaces, e.g. 05 Apr 2026.
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date: {text!r}")


def _normalise_header(header: str) -> str:
    return " ".join(header.strip().lower().split())


def _find_header(lines: list[str]) -> tuple[int, dict[str, int], str]:
    """Locate the header row under any preamble; return its index, a
    field -> column-index map, and the detected bank layout name."""
    for index, line in enumerate(lines[:30]):
        cells = [_normalise_header(c) for c in next(csv.reader([line]))]
        fields: dict[str, int] = {}
        for column, cell in enumerate(cells):
            for field, aliases in HEADER_ALIASES.items():
                if cell in aliases and field not in fields:
                    fields[field] = column
        if "date" in fields and "description" in fields and (
                {"debit", "credit"} <= set(fields) or "amount" in fields):
            bank = "Generic"
            cell_set = set(cells)
            for name, signature in BANK_SIGNATURES:
                if signature <= cell_set:
                    bank = name
                    break
            return index, fields, bank
    raise ValueError(
        "Could not find a bank-statement header row. Expected columns "
        "like Date, Narration/Description, Debit/Withdrawal, "
        "Credit/Deposit, Balance."
    )


_REFERENCE_RE = re.compile(
    r"\b(?:NEFT|IMPS|RTGS|UPI|CHQ|CHEQUE|REF)[-/ ]?([A-Z0-9]*\d[A-Z0-9]{3,})\b",
    re.IGNORECASE,
)


def extract_reference(description: str) -> str:
    match = _REFERENCE_RE.search(description or "")
    return match.group(1).upper() if match else ""


def parse_bank_statement(text: str, bank: str = "auto") -> dict:
    """Parse statement CSV text into normalised transactions.

    Returns {bank, transactions: [{date, description, reference, debit,
    credit, amount (signed, credit positive), balance}], totals}.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    header_index, fields, detected = _find_header(lines)
    reader = csv.reader(io.StringIO("\n".join(lines[header_index + 1:])))
    transactions = []
    for row in reader:
        if not row or all(not cell.strip() for cell in row):
            continue

        def cell(field: str) -> str:
            column = fields.get(field)
            if column is None or column >= len(row):
                return ""
            return row[column].strip()

        raw_date = cell("date")
        if not raw_date:
            continue
        try:
            txn_date = parse_date(raw_date)
        except ValueError:
            continue  # footer/summary lines under the table
        description = cell("description")
        if "amount" in fields and "debit" not in fields:
            amount = money(cell("amount"))
            txn_type = cell("type").upper()
            if txn_type.startswith("DR") or txn_type.startswith("D"):
                debit, credit = abs(amount), ZERO
            elif txn_type.startswith("CR") or txn_type.startswith("C"):
                debit, credit = ZERO, abs(amount)
            else:
                debit = -amount if amount < 0 else ZERO
                credit = amount if amount > 0 else ZERO
        else:
            debit = abs(money(cell("debit"))) if cell("debit") else ZERO
            credit = abs(money(cell("credit"))) if cell("credit") else ZERO
        if debit == 0 and credit == 0:
            continue
        reference = cell("reference") or extract_reference(description)
        transactions.append({
            "date": txn_date,
            "description": description,
            "reference": reference.strip().upper(),
            "debit": debit,
            "credit": credit,
            "amount": credit - debit,
            "balance": money(cell("balance")) if cell("balance") else None,
        })
    return {
        "bank": detected if bank == "auto" else bank,
        "transactions": transactions,
        "count": len(transactions),
        "total_debits": sum((t["debit"] for t in transactions), ZERO),
        "total_credits": sum((t["credit"] for t in transactions), ZERO),
        "closing_balance": (
            transactions[-1]["balance"] if transactions else None
        ),
    }


def parse_bank_statement_file(path: Path, bank: str = "auto") -> dict:
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    return parse_bank_statement(text, bank)


def write_normalised_csv(transactions: list[dict], path: Path) -> Path:
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "reference", "description",
                         "debit", "credit", "amount", "balance"])
        for txn in transactions:
            writer.writerow([
                txn["date"].isoformat(), txn["reference"],
                txn["description"], txn["debit"], txn["credit"],
                txn["amount"],
                txn["balance"] if txn["balance"] is not None else "",
            ])
    return Path(path)


def _normalise_reference(reference: str) -> str:
    return "".join(ch for ch in (reference or "").upper() if ch.isalnum())


def match_bank_to_books(
    transactions: list[dict], book_rows: list[dict]
) -> dict:
    """Auto-match bank transactions to book rows.

    book_rows: [{date, reference, description, amount}] with amount
    signed the same way (receipt positive, payment negative).
    Exact reference + amount matches first; remaining amount-only
    matches are suggested, never auto-matched.
    """
    books = list(book_rows)
    matched, suggested, unmatched_bank = [], [], []
    used: set[int] = set()
    for txn in transactions:
        found = None
        for index, book in enumerate(books):
            if index in used:
                continue
            if (money(book["amount"]) == txn["amount"]
                    and txn["reference"]
                    and _normalise_reference(book.get("reference", ""))
                    == _normalise_reference(txn["reference"])):
                found = index
                break
        if found is not None:
            used.add(found)
            matched.append({"bank": txn, "book": books[found]})
            continue
        amount_matches = [
            index for index, book in enumerate(books)
            if index not in used and money(book["amount"]) == txn["amount"]
        ]
        if len(amount_matches) == 1:
            suggested.append({"bank": txn, "book": books[amount_matches[0]]})
        else:
            unmatched_bank.append(txn)
    unmatched_books = [book for i, book in enumerate(books) if i not in used]
    return {
        "matched": matched,
        "suggested": suggested,
        "unmatched_bank": unmatched_bank,
        "unmatched_books": unmatched_books,
    }
