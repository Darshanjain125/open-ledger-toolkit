"""Tests for tools/reconcile.py (standard library only).

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from reconcile import Entry, normalise_reference, reconcile  # noqa: E402

TOLERANCE = Decimal("0.01")


def entry(reference: str, amount: str) -> Entry:
    return Entry(
        row={"reference": reference, "amount": amount},
        reference=normalise_reference(reference),
        amount=Decimal(amount),
    )


class ReconcileTests(unittest.TestCase):
    def test_exact_match_on_reference_and_amount(self):
        left = [entry("CHQ-1042", "-45000"), entry("NEFT-881", "120000")]
        right = [entry("chq 1042", "-45000"), entry("NEFT-881", "120000")]
        exact, suggested = reconcile(left, right, TOLERANCE)
        # Reference comparison ignores case, spacing, and punctuation,
        # so "chq 1042" on the statement matches "CHQ-1042" in the books.
        self.assertEqual(len(exact), 2)
        self.assertEqual(suggested, [])

    def test_same_reference_different_amount_does_not_match(self):
        left = [entry("INV-1", "1000")]
        right = [entry("INV-1", "900")]
        exact, suggested = reconcile(left, right, TOLERANCE)
        self.assertEqual(exact, [])
        self.assertEqual(suggested, [])
        self.assertFalse(left[0].matched)

    def test_matching_is_one_to_one(self):
        left = [entry("PAY-1", "500"), entry("PAY-1", "500")]
        right = [entry("PAY-1", "500")]
        exact, _ = reconcile(left, right, TOLERANCE)
        self.assertEqual(len(exact), 1)
        self.assertEqual(sum(1 for e in left if e.matched), 1)

    def test_tolerance_allows_rounding_difference(self):
        left = [entry("FEE-1", "100.00")]
        right = [entry("FEE-1", "100.01")]
        exact, _ = reconcile(left, right, TOLERANCE)
        self.assertEqual(len(exact), 1)

    def test_blank_reference_is_only_suggested(self):
        left = [entry("", "250")]
        right = [entry("BANK-CHG", "250")]
        exact, suggested = reconcile(left, right, TOLERANCE)
        self.assertEqual(exact, [])
        self.assertEqual(len(suggested), 1)
        self.assertFalse(left[0].matched)


if __name__ == "__main__":
    unittest.main()
