"""Tests for tools/validate_trial_balance.py (standard library only).

Run with:  python -m unittest discover -s tests
"""

import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from validate_trial_balance import parse_amount, validate  # noqa: E402

HEADER = "account_code,account_name,debit,credit,reporting_group\n"


def write_csv(body: str) -> Path:
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8"
    )
    handle.write(HEADER + body)
    handle.close()
    return Path(handle.name)


class ParseAmountTests(unittest.TestCase):
    def test_plain_and_grouped_numbers(self):
        self.assertEqual(parse_amount("1234.50"), Decimal("1234.50"))
        self.assertEqual(parse_amount("1,234.50"), Decimal("1234.50"))

    def test_blank_and_dash_are_zero(self):
        self.assertEqual(parse_amount(""), Decimal("0"))
        self.assertEqual(parse_amount("-"), Decimal("0"))

    def test_parentheses_mean_negative(self):
        self.assertEqual(parse_amount("(2,000)"), Decimal("-2000"))


class ValidateTests(unittest.TestCase):
    def test_balanced_file_passes(self):
        path = write_csv(
            "1001,Cash,500,,Current assets\n"
            "2001,Share capital,,500,Equity\n"
        )
        self.assertEqual(validate(path), [])

    def test_imbalance_is_reported(self):
        path = write_csv(
            "1001,Cash,500,,Current assets\n"
            "2001,Share capital,,450,Equity\n"
        )
        problems = validate(path)
        self.assertTrue(any("does not balance" in p for p in problems))

    def test_duplicate_and_unmapped_are_reported(self):
        path = write_csv(
            "1001,Cash,500,,Current assets\n"
            "1001,Bank,100,,\n"
            "2001,Share capital,,600,Equity\n"
        )
        problems = validate(path)
        self.assertTrue(any("Duplicate" in p for p in problems))
        self.assertTrue(any("unmapped" in p for p in problems))

    def test_negative_amount_is_reported(self):
        path = write_csv(
            "1001,Cash,(500),,Current assets\n"
            "2001,Share capital,,-500,Equity\n"
        )
        problems = validate(path)
        self.assertTrue(any("negative" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
