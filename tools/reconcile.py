#!/usr/bin/env python3
"""Reconcile two transaction lists (for example books vs. bank statement).

Matching rules, applied in order, one-to-one so a row can never match twice:

  1. Exact match  - same reference (case/space-insensitive) and amounts
                    equal within the tolerance (default 0.01).
  2. Suggested    - amounts equal within tolerance but references differ
                    or are blank. These are reported separately for a
                    human to confirm; they are never auto-matched.

Everything left over is reported as unmatched on each side, with totals,
so the reconciling difference is visible at a glance.

Usage:
    python tools/reconcile.py examples/books_ledger.csv examples/bank_statement.csv
    python tools/reconcile.py books.csv bank.csv --reference-col ref --amount-col value
    python tools/reconcile.py books.csv bank.csv --output reconciliation

With --output PREFIX, three CSVs are written: PREFIX_matched.csv,
PREFIX_unmatched_left.csv and PREFIX_unmatched_right.csv.

Exit status is 0 when there are no unmatched rows and 1 otherwise.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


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


def normalise_reference(raw: str) -> str:
    """Keep only letters and digits, upper-cased.

    Bank narrations mangle references (``CHQ-1042`` in the books becomes
    ``chq 1042`` or ``CHQ/1042`` on the statement), so punctuation and
    spacing are ignored when comparing.
    """
    return "".join(character for character in (raw or "").upper()
                   if character.isalnum())


@dataclass
class Entry:
    row: dict
    reference: str
    amount: Decimal
    matched: bool = False


def load_entries(path: Path, reference_col: str, amount_col: str) -> list[Entry]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = {name.strip() for name in (reader.fieldnames or [])}
        missing = {reference_col, amount_col} - columns
        if missing:
            raise ValueError(
                f"{path}: missing column(s): {', '.join(sorted(missing))}"
            )
        entries = []
        for line, row in enumerate(reader, start=2):
            try:
                amount = parse_amount(row.get(amount_col) or "")
            except InvalidOperation:
                raise ValueError(
                    f"{path} line {line}: amount '{row.get(amount_col)}' is not numeric"
                ) from None
            entries.append(
                Entry(
                    row=row,
                    reference=normalise_reference(row.get(reference_col) or ""),
                    amount=amount,
                )
            )
    return entries


def reconcile(
    left: list[Entry], right: list[Entry], tolerance: Decimal
) -> tuple[list[tuple[Entry, Entry]], list[tuple[Entry, Entry]]]:
    """Return (exact_matches, suggested_matches). Mutates matched flags
    only for exact matches, so suggested pairs stay in the unmatched lists.
    """
    exact: list[tuple[Entry, Entry]] = []
    for entry in left:
        if not entry.reference:
            continue
        for candidate in right:
            if candidate.matched:
                continue
            if (
                candidate.reference == entry.reference
                and abs(candidate.amount - entry.amount) <= tolerance
            ):
                entry.matched = True
                candidate.matched = True
                exact.append((entry, candidate))
                break

    suggested: list[tuple[Entry, Entry]] = []
    used_right: set[int] = set()
    for entry in left:
        if entry.matched:
            continue
        for index, candidate in enumerate(right):
            if candidate.matched or index in used_right:
                continue
            if abs(candidate.amount - entry.amount) <= tolerance:
                used_right.add(index)
                suggested.append((entry, candidate))
                break
    return exact, suggested


def describe(entry: Entry, reference_col: str, amount_col: str) -> str:
    reference = (entry.row.get(reference_col) or "").strip() or "(no reference)"
    return f"{reference}: {entry.amount:,.2f}"


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("left", type=Path, help="First CSV, e.g. books ledger")
    parser.add_argument("right", type=Path, help="Second CSV, e.g. bank statement")
    parser.add_argument("--reference-col", default="reference")
    parser.add_argument("--amount-col", default="amount")
    parser.add_argument("--tolerance", default="0.01")
    parser.add_argument("--output", help="Write PREFIX_matched/unmatched CSVs")
    args = parser.parse_args(argv)

    try:
        tolerance = Decimal(args.tolerance)
        left = load_entries(args.left, args.reference_col, args.amount_col)
        right = load_entries(args.right, args.reference_col, args.amount_col)
    except (OSError, ValueError, InvalidOperation) as error:
        print(f"ERROR: {error}")
        return 2

    exact, suggested = reconcile(left, right, tolerance)
    unmatched_left = [entry for entry in left if not entry.matched]
    unmatched_right = [entry for entry in right if not entry.matched]

    print(f"Exact matches: {len(exact)}")
    print(f"Suggested matches (same amount, check reference): {len(suggested)}")
    for entry, candidate in suggested:
        print(
            "  ? "
            + describe(entry, args.reference_col, args.amount_col)
            + "  <->  "
            + describe(candidate, args.reference_col, args.amount_col)
        )
    print(f"Unmatched in {args.left.name}: {len(unmatched_left)}")
    for entry in unmatched_left:
        print("  - " + describe(entry, args.reference_col, args.amount_col))
    print(f"Unmatched in {args.right.name}: {len(unmatched_right)}")
    for entry in unmatched_right:
        print("  - " + describe(entry, args.reference_col, args.amount_col))

    left_total = sum((e.amount for e in unmatched_left), Decimal("0"))
    right_total = sum((e.amount for e in unmatched_right), Decimal("0"))
    print(f"Unmatched totals: left {left_total:,.2f}, right {right_total:,.2f}, "
          f"difference {left_total - right_total:,.2f}")

    if args.output:
        write_csv(
            Path(f"{args.output}_matched.csv"),
            [
                {
                    "reference": entry.row.get(args.reference_col, ""),
                    "left_amount": str(entry.amount),
                    "right_amount": str(candidate.amount),
                }
                for entry, candidate in exact
            ],
        )
        write_csv(Path(f"{args.output}_unmatched_left.csv"),
                  [entry.row for entry in unmatched_left])
        write_csv(Path(f"{args.output}_unmatched_right.csv"),
                  [entry.row for entry in unmatched_right])
        print(f"Wrote {args.output}_matched.csv, "
              f"{args.output}_unmatched_left.csv, "
              f"{args.output}_unmatched_right.csv")

    return 1 if unmatched_left or unmatched_right else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
