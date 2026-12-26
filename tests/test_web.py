"""Tests for the Schedule III pack, the store's posting rules and the
web API (standard library only).

Run with:  python -m unittest discover -s tests
"""

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal as D
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from open_ledger.core import (  # noqa: E402
    Account, JournalEntry, JournalLine, money)
from open_ledger.schedule3 import build_pack, previous_period  # noqa: E402
from open_ledger.store import Store  # noqa: E402
from open_ledger.web import Handler  # noqa: E402

FY25 = (date(2025, 4, 1), date(2026, 3, 31))
FY26 = (date(2026, 4, 1), date(2027, 3, 31))


class TempStore(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "books.json"
        self.store = Store(self.path)

    def voucher(self, kind, day, *lines, **extra):
        return self.store.post_voucher(kind, day, [
            JournalLine(code, debit=D(max(amount, 0)),
                        credit=D(max(-amount, 0)))
            for code, amount in lines], **extra)


class MoneyTests(unittest.TestCase):
    def test_currency_words(self):
        for text, expected in (("Rs. 500", "500.00"), ("Rs.1,250.50", "1250.50"),
                               ("INR 75", "75.00"), ("75 INR", "75.00"),
                               ("-Rs. 20", "-20.00"), ("Rs. -20", "-20.00"),
                               ("₹ 2,000 Cr", "-2000.00")):
            self.assertEqual(money(text), D(expected), text)
        for text in ("1e5", "12abc3", "NaN", "Infinity", "abc"):
            with self.assertRaises(ValueError, msg=text):
                money(text)


class DocumentTypeTests(TempStore):
    def test_series_and_rules(self):
        self.store.save_document_type("XP", "Export", "payment", "EXP/", 7)
        day = date(2026, 5, 1)
        self.voucher("OB", day, ("1001", 1000), ("2001", -1000))
        first = self.voucher("XP", day, ("3101", 100), ("1001", -100))
        self.assertEqual(first.entry_id, "EXP/00007")
        with self.assertRaisesRegex(ValueError, "must credit"):
            self.voucher("XP", day, ("1001", 5), ("3051", -5))
        with self.assertRaisesRegex(ValueError, "do|debits"):
            self.voucher("JV", day, ("3101", 5), ("2201", -4))
        # a rejected voucher does not use up a number
        self.assertEqual(self.store.document_type("JV")["next_number"], 1)
        self.assertEqual(Store(self.path).document_type("XP")["next_number"], 8)
        with self.assertRaisesRegex(ValueError, "needs a reference"):
            self.voucher("CN", day, ("3001", 5), ("1101", -5))
        with self.assertRaisesRegex(ValueError, "cash and bank accounts only"):
            self.voucher("CV", day, ("1001", 5), ("3051", -5))
        with self.assertRaisesRegex(ValueError, "posted by the system"):
            self.voucher("SI", day, ("1101", 5), ("3001", -5))
        with self.assertRaisesRegex(ValueError, "deactivate"):
            self.store.delete_document_type("XP")
        with self.assertRaisesRegex(ValueError, "used by another"):
            self.store.save_document_type("YY", "Y", "journal", "jv-")
        self.store.save_document_type(
            "XP", "Export", "payment", "EXP/", 8, is_active=False)
        with self.assertRaisesRegex(ValueError, "inactive"):
            self.voucher("XP", day, ("3101", 1), ("1001", -1))

    def test_reversal_of_deactivated_account(self):
        entry = self.voucher("JV", date(2026, 5, 1),
                             ("3101", 10), ("2201", -10))
        self.store.save_account("3101", "Old", "expense", "Other expenses",
                                is_active=False)
        with self.assertRaisesRegex(ValueError, "inactive"):
            self.voucher("JV", date(2026, 5, 1), ("3101", 1), ("2201", -1))
        with self.assertRaisesRegex(ValueError, "before"):
            self.store.reverse_voucher(entry.entry_id, date(2026, 4, 1))
        self.store.reverse_voucher(entry.entry_id, date(2026, 5, 2))
        with self.assertRaisesRegex(ValueError, "already reversed"):
            self.store.reverse_voucher(entry.entry_id, date(2026, 5, 2))
        self.assertTrue(self.pack()["balanced"])

    def pack(self):
        return build_pack(self.store.chart(), self.store.journal_entries(),
                          *FY26)


class ScheduleThreeTests(TempStore):
    def setUp(self):
        super().setUp()
        # Year 1: capital 1000, sale on credit 500, expense paid 200.
        self.voucher("BR", date(2025, 4, 1), ("1001", 1000), ("2001", -1000))
        self.voucher("JV", date(2025, 6, 1), ("1101", 500), ("3001", -500))
        self.voucher("BP", date(2025, 7, 1), ("3101", 200), ("1001", -200))
        # Year 2
        self.voucher("BR", date(2026, 4, 5), ("1001", 300), ("1101", -300))
        self.voucher("JV", date(2026, 5, 1), ("1101", 900), ("3001", -900))
        self.voucher("BP", date(2026, 5, 2), ("1201", 400), ("1001", -400))
        # equipment on credit: no cash moves
        self.voucher("JV", date(2026, 5, 3), ("1201", 150), ("2201", -150))
        self.voucher("BR", date(2026, 6, 1), ("1001", 600), ("2101", -600))
        # one payment, two activities: principal 100 and interest 20
        self.voucher("BP", date(2026, 9, 1),
                     ("2101", 100), ("3251", 20), ("1001", -120))
        self.voucher("JV", date(2027, 3, 31), ("3301", 50), ("1211", -50))
        self.voucher("JV", date(2027, 3, 31), ("3401", 80), ("2271", -80))
        self.pack = build_pack(
            self.store.chart(), self.store.journal_entries(), *FY26,
            shares=D(100))

    def rows(self, statement):
        return {row["label"]: row for row in self.pack[statement]
                if "current" in row}

    def test_profit_is_for_the_year_and_prior_profit_is_in_equity(self):
        rows = self.rows("profit_and_loss")
        self.assertEqual(rows["Revenue from operations"]["current"], D(900))
        self.assertEqual(rows["Revenue from operations"]["previous"], D(500))
        # 900 - 20 interest - 50 depreciation - 80 tax
        profit = rows["Profit / (loss) for the period"]
        self.assertEqual((profit["current"], profit["previous"]),
                         (D(750), D(300)))
        sheet = self.rows("balance_sheet")
        self.assertTrue(self.pack["balanced"])
        self.assertEqual(sheet["Other equity"]["current"], D(1050))
        self.assertEqual(sheet["Other equity"]["previous"], D(300))
        self.assertEqual(sheet["TOTAL ASSETS"]["previous"], D(1300))
        self.assertEqual(self.pack["eps"]["basic"], D("7.50"))

    def test_cash_flow_by_activity(self):
        cash = self.pack["cash_flow"]
        self.assertEqual(cash["operating"], D(300))
        self.assertEqual(cash["investing"], D(-400))
        self.assertEqual(cash["financing"], D(480))  # 600 - 100 - 20
        self.assertEqual(cash["opening_cash"], D(800))
        self.assertEqual(cash["closing_cash"], D(1180))
        self.assertTrue(cash["reconciled"])
        self.assertEqual(cash["tax_paid"], D(0))
        # the steps shown add up to the total shown
        steps = (cash["profit_before_tax"]
                 + sum(r["amount"] for r in cash["adjustments"])
                 + sum(r["amount"] for r in cash["working_capital"])
                 + cash["tax_paid"])
        self.assertEqual(steps, cash["operating"])
        self.assertEqual(cash["adjustments"][-1]["amount"], D(-150))

    def test_every_figure_has_a_note_that_agrees(self):
        notes = {note["no"]: note for note in self.pack["notes"]}
        checked = 0
        for name in ("balance_sheet", "profit_and_loss"):
            for row in self.pack[name]:
                if row["kind"] != "line" or not row["current"]:
                    continue
                note = notes[row["note"]]
                self.assertEqual(sum(r["current"] for r in note["rows"]),
                                 row["current"], row["label"])
                self.assertEqual(sum(r["previous"] for r in note["rows"]),
                                 row["previous"], row["label"])
                checked += 1
        self.assertGreater(checked, 8)

    def test_equity_statement_closes_to_balance_sheet(self):
        equity = self.pack["changes_in_equity"]["current"]
        closing = sum(row["closing"] for part in equity.values()
                      for row in part)
        self.assertEqual(closing, D(2050))
        for part in equity.values():
            for row in part:
                self.assertEqual(row["opening"] + row["profit"] + row["oci"]
                                 + row["other"], row["closing"])

    def test_division_one_layout_agrees(self):
        pack = build_pack(self.store.chart(), self.store.journal_entries(),
                          *FY26, division=1)
        self.assertTrue(pack["balanced"])
        self.assertEqual(pack["balance_sheet"][0]["label"],
                         "EQUITY AND LIABILITIES")
        total = [r["current"] for r in pack["balance_sheet"]
                 if r["kind"] == "total"]
        self.assertEqual(total[0], self.rows(
            "balance_sheet")["TOTAL ASSETS"]["current"])

    def test_exceptional_items_and_oci(self):
        self.store.save_account("3900", "Fire loss", "expense",
                                "Exceptional items")
        self.store.save_account("3910", "Remeasurement", "revenue",
                                "Other comprehensive income")
        self.voucher("JV", date(2026, 8, 1), ("3900", 30), ("2201", -30))
        self.voucher("JV", date(2026, 8, 1), ("2201", 10), ("3910", -10))
        self.pack = build_pack(
            self.store.chart(), self.store.journal_entries(), *FY26)
        rows = self.rows("profit_and_loss")
        self.assertEqual(rows["Profit / (loss) for the period"]["current"],
                         D(720))
        self.assertEqual(rows["Total comprehensive income for the period"]
                         ["current"], D(730))
        self.assertTrue(self.pack["balanced"])
        self.assertTrue(self.pack["cash_flow"]["reconciled"])

    def test_previous_period_handles_leap_year(self):
        self.assertEqual(previous_period(date(2024, 2, 1), date(2024, 2, 29)),
                         (date(2023, 2, 1), date(2023, 2, 28)))
        self.assertEqual(previous_period(*FY26), FY25)


class CashClassificationTests(unittest.TestCase):
    def test_bank_charges_and_loans_are_not_cash(self):
        from open_ledger.core import ChartOfAccounts
        from open_ledger.reporting import cash_flow_summary
        chart = ChartOfAccounts([
            Account("1", "Cash at bank", "asset", "Cash and cash equivalents"),
            Account("2", "Machinery", "asset", "Property plant and equipment"),
            Account("3", "Bank charges", "expense", "Other expenses"),
            Account("4", "Bank loan", "liability", "Long-term borrowings")])

        def entry(number, debit, credit, amount):
            return JournalEntry(number, date(2026, 5, 1), [
                JournalLine(debit, debit=D(amount)),
                JournalLine(credit, credit=D(amount))])
        cash = cash_flow_summary(chart, [
            entry("a", "1", "4", 1000), entry("b", "2", "1", 400),
            entry("c", "3", "1", 10)])
        self.assertEqual((cash["operating"], cash["investing"],
                          cash["financing"], cash["closing_cash"]),
                         (D(-10), D(-400), D(1000), D(590)))


class WebTests(TempStore):
    def setUp(self):
        super().setUp()
        handler = type("TestHandler", (Handler,), {
            "store": self.store, "token": ""})
        self.handler = handler
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(self, path, body=None, headers=None):
        request = urllib.request.Request(
            self.base + path, headers=headers or {},
            data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request) as response:
                raw, status = response.read(), response.status
        except urllib.error.HTTPError as error:
            with error:
                raw, status = error.read(), error.code
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw.decode()

    def ok(self, path, body=None):
        status, data = self.call(path, body)
        self.assertLess(status, 300, data)
        return data

    PERIOD = "from=2026-04-01&to=2027-03-31"

    def test_post_voucher_and_drill_down(self):
        entry = self.ok("/api/vouchers", {
            "document_type": "JV", "date": "2026-05-01",
            "narration": "Rent", "lines": [
                {"account_code": "3101", "debit": "1,000.50"},
                {"account_code": "2201", "credit": "1000.50",
                 "party": "Landlord", "cost_centre": "HO"}, {}]})
        voucher = self.ok(f"/api/voucher?id={entry['entry_id']}")
        self.assertEqual(voucher["lines"][1]["cost_centre"], "HO")
        ledger = self.ok(f"/api/ledger?code=2201&{self.PERIOD}")
        self.assertEqual(ledger["closing"], "-1000.50")
        self.assertEqual(ledger["rows"][0]["entry_id"], entry["entry_id"])
        status, data = self.call("/api/vouchers", {
            "document_type": "JV", "date": "2026-05-01", "lines": [
                {"account_code": "3101", "debit": "10"},
                {"account_code": "2201", "credit": "9"}]})
        self.assertEqual(status, 400)
        self.assertIn("debits", data["error"])
        self.assertEqual(len(self.ok(f"/api/vouchers?{self.PERIOD}")), 1)

    def test_invoice_payment_reversal_and_ageing(self):
        customer = self.ok("/api/parties", {
            "name": "Asha Traders", "party_type": "customer",
            "state_code": "29", "credit_days": 0})
        invoice = self.ok("/api/invoices", {
            "type": "sales", "party_id": customer["party_id"],
            "date": "2026-05-01", "account_code": "3001", "lines": [
                {"description": "Work", "quantity": "2", "rate": "500",
                 "gst_rate_percent": "18"}]})
        self.assertEqual(invoice["total"], "1180.00")
        status, data = self.call("/api/invoices/payment", {
            "invoice_id": invoice["invoice_id"], "amount": "2000",
            "date": "2026-06-01", "cash_account": "1001"})
        self.assertEqual(status, 400)
        paid = self.ok("/api/invoices/payment", {
            "invoice_id": invoice["invoice_id"], "amount": "180",
            "date": "2026-06-01", "cash_account": "1001"})
        self.assertEqual(self.ok("/api/invoices")[0]["outstanding"], "1000.00")
        # before the receipt, the whole invoice was open
        self.assertEqual(self.ok("/api/ageing?to=2026-05-15")["sales"]["total"],
                         "1180.00")
        self.assertEqual(self.ok("/api/ageing?to=2027-03-31")["sales"]["total"],
                         "1000.00")
        pack = self.ok(f"/api/financials?{self.PERIOD}")
        note = next(n for n in pack["notes"] if n.get("ageing"))
        self.assertEqual(D(note["ageing"]["difference"]), 0)
        status, _ = self.call("/api/vouchers/reverse", {
            "id": invoice["entry_id"], "date": "2026-07-01"})
        self.assertEqual(status, 400)  # has a receipt against it
        for entry_id in (paid["entry_id"], invoice["entry_id"]):
            self.ok("/api/vouchers/reverse",
                    {"id": entry_id, "date": "2026-07-01"})
        self.assertEqual(self.ok("/api/invoices")[0]["status"], "cancelled")
        self.assertEqual(D(self.ok("/api/ageing?to=2027-03-31")
                           ["sales"]["total"]), 0)
        self.assertEqual(self.ok("/api/ageing?to=2026-06-15")["sales"]["total"],
                         "1000.00")
        ledger = self.ok(f"/api/ledger?code=1101&{self.PERIOD}")
        self.assertEqual(D(ledger["closing"]), 0)

    def test_purchase_from_msme_vendor(self):
        vendor = self.ok("/api/parties", {
            "name": "Small Works", "party_type": "vendor",
            "state_code": "29", "msme": True})
        bill = {"type": "purchase", "party_id": vendor["party_id"],
                "date": "2026-05-01", "invoice_number": "B-1",
                "account_code": "1201", "lines": [
                    {"description": "Lathe", "rate": "1000",
                     "gst_rate_percent": "18"}]}
        invoice = self.ok("/api/invoices", bill)
        self.assertEqual(self.call("/api/invoices", bill)[0], 400)
        self.assertEqual(
            D(self.ok("/api/gst?month=2026-05")["gstr3b"]["itc_available"]
              ["igst"]), 180)
        self.ok("/api/invoices/payment", {
            "invoice_id": invoice["invoice_id"], "amount": "1180",
            "date": "2026-05-09", "cash_account": "1001"})
        self.assertEqual(D(self.ok(f"/api/ledger?code=2202&{self.PERIOD}")
                           ["closing"]), 0)

    def test_payroll_posts_once_until_reversed(self):
        self.ok("/api/employees", {"name": "Ravi", "monthly_gross": "18000"})
        first = self.ok("/api/payroll", {"month": "2026-12"})
        self.assertEqual(self.call("/api/payroll", {"month": "2026-12"})[0],
                         400)
        self.ok("/api/vouchers/reverse",
                {"id": first["entry_id"], "date": "2026-12-31"})
        self.ok("/api/payroll", {"month": "2026-12"})
        self.assertIn("Ravi", self.ok(
            "/api/payslip-html?id=EMP-0001&month=2026-12"))

    def test_every_page_loads_on_an_empty_store(self):
        for path in ("/", "/app.js", "/app.css", "/api/dashboard",
                     "/api/financials", "/api/accounts", "/api/trial-balance",
                     "/api/document-types", "/api/vouchers", "/api/ageing",
                     "/api/gst", "/api/tds", "/api/payroll", "/api/parties",
                     "/api/invoices", "/api/compliance-calendar?year=2026"):
            self.ok(path)

    def test_other_sites_and_missing_token_are_refused(self):
        body = {"company_name": "X"}
        self.assertEqual(self.call("/api/settings", body, {
            "Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.call("/api/settings", None, {
            "Host": "evil.example"})[0], 403)
        self.assertEqual(self.call("/api/settings", body, {
            "Origin": self.base})[0], 201)
        self.handler.token = "secret"
        self.assertEqual(self.call("/api/settings")[0], 401)
        self.assertEqual(self.call("/api/settings?token=secret")[0], 200)


class OcrTaxTests(TempStore):
    def test_igst_and_exact_total(self):
        from open_ledger.ocr import capture_and_post
        result = capture_and_post(self.store, (
            "Far Supplies\nGSTIN: 29ABCDE1234F1Z5\nInvoice No: F-100\n"
            "Invoice Date: 05/12/2026\nTaxable Value: 9,87,654.00\n"
            "IGST: 1,77,777.00\nGrand Total: 11,65,431.00"))
        self.assertEqual(result["invoice"].total, D("1165431.00"))
        self.assertEqual(result["invoice"].tax_split()["igst"],
                         D("177777.00"))


if __name__ == "__main__":
    unittest.main()
