#!/usr/bin/env python3
"""Validate a trial-balance CSV before financial reporting.

Checks performed:
  * required columns are present
  * account codes are unique and non-blank
  * every account has a reporting group (so nothing is left unmapped)
  * debit and credit amounts are numeric and not negative
  * total debits equal total credits (within a 0.01 rounding tolerance)

Usage:
    python tools/validate_trial_balance.py path/to/trial_balance.csv

Exit status is 0 when the file is clean and 1 when problems are found.
Only the Python standard library is used, so the script runs anywhere.
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = {"account_code", "account_name", "debit", "credit", "reporting_group"}
TOLERANCE = Decimal("0.01")


def parse_amount(raw: str) -> Decimal:
    """Parse an amount that may contain commas, spaces, or parentheses."""
    text = (raw or "").strip().replace(",", "").replace(" ", "")
    if text in ("", "-"):
        return Decimal("0")
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    value = Decimal(text)
    return -value if negative else value


def validate(path: Path) -> list[str]:
    problems: list[str] = []

    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = {name.strip() for name in (reader.fieldnames or [])}
        missing = REQUIRED_COLUMNS - columns
        if missing:
            return [f"Missing required column(s): {', '.join(sorted(missing))}"]
        rows = list(reader)

    if not rows:
        return ["File contains no account rows."]

    codes = [(row.get("account_code") or "").strip() for row in rows]
    for code, count in Counter(codes).items():
        if code and count > 1:
            problems.append(f"Duplicate account_code '{code}' appears {count} times.")

    total_debit = Decimal("0")
    total_credit = Decimal("0")

    for line, row in enumerate(rows, start=2):  # line 1 is the header
        code = (row.get("account_code") or "").strip()
        label = code or f"line {line}"

        if not code:
            problems.append(f"Line {line}: account_code is blank.")
        if not (row.get("reporting_group") or "").strip():
            problems.append(f"{label}: reporting_group is blank (account is unmapped).")

        for field in ("debit", "credit"):
            try:
                amount = parse_amount(row.get(field) or "")
            except InvalidOperation:
                problems.append(f"{label}: {field} value '{row.get(field)}' is not numeric.")
                continue
            if amount < 0:
                problems.append(
                    f"{label}: {field} is negative ({amount}); "
                    "use the opposite column instead."
                )
            if field == "debit":
                total_debit += amount
            else:
                total_credit += amount

    difference = total_debit - total_credit
    if abs(difference) > TOLERANCE:
        problems.append(
            f"Trial balance does not balance: debits {total_debit:,.2f}, "
            f"credits {total_credit:,.2f}, difference {difference:,.2f}."
        )

    if not problems:
        print(
            f"OK: {len(rows)} accounts, total debits = total credits "
            f"= {total_debit:,.2f}"
        )
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-4])
        return 2
    path = Path(argv[1])
    if not path.is_file():
        print(f"File not found: {path}")
        return 2
    problems = validate(path)
    for problem in problems:
        print(f"PROBLEM: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
