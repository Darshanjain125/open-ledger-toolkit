"""Tests for the open_ledger suite (standard library only).

Run with:  python -m unittest discover -s tests
"""

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from open_ledger.consolidation import (  # noqa: E402
    aggregate_trial_balances,
    elimination_entry,
    goodwill,
    intercompany_differences,
    non_controlling_interest,
)
from open_ledger.core import (  # noqa: E402
    Account,
    ChartOfAccounts,
    GeneralLedger,
    JournalEntry,
    JournalLine,
    money,
)
from open_ledger.finance import (  # noqa: E402
    break_even,
    budget_variance,
    cagr,
    fx_revaluation,
    indirect_cash_flow,
    irr,
    loan_amortisation,
    npv,
    payback_period,
    ratio_analysis,
    working_capital_cycle,
)
from open_ledger.operations import (  # noqa: E402
    FixedAsset,
    GstInvoice,
    InventoryMovement,
    OpenItem,
    ageing_summary,
    depreciation_schedule,
    expected_credit_loss,
    gst_itc_reconciliation,
    gst_summary,
    inventory_valuation,
    payroll_estimate,
    prepaid_schedule,
    tds_summary,
)

D = Decimal


def demo_ledger() -> GeneralLedger:
    chart = ChartOfAccounts([
        Account("1001", "Cash", "asset", "Current assets"),
        Account("1101", "Receivables", "asset", "Current assets"),
        Account("2001", "Share capital", "equity", "Equity"),
        Account("2201", "Payables", "liability", "Current liabilities"),
        Account("3001", "Revenue", "revenue", "Revenue"),
        Account("3101", "Expenses", "expense", "Expenses"),
    ])
    ledger = GeneralLedger(chart)
    ledger.post_many([
        JournalEntry("1", date(2026, 4, 1), [
            JournalLine("1001", debit=D("700000")),
            JournalLine("2001", credit=D("700000")),
        ]),
        JournalEntry("2", date(2026, 4, 20), [
            JournalLine("1101", debit=D("500000")),
            JournalLine("3001", credit=D("500000")),
        ]),
        JournalEntry("3", date(2026, 4, 25), [
            JournalLine("3101", debit=D("400000")),
            JournalLine("2201", credit=D("400000")),
        ]),
    ])
    return ledger


class CoreTests(unittest.TestCase):
    def test_money_parsing(self):
        self.assertEqual(money("(1,234.50)"), D("-1234.50"))
        self.assertEqual(money("₹ 2,000 Cr"), D("-2000.00"))
        self.assertEqual(money("500 Dr"), D("500.00"))

    def test_unbalanced_entry_rejected(self):
        ledger = demo_ledger()
        with self.assertRaises(ValueError):
            ledger.post(JournalEntry("X", date(2026, 5, 1), [
                JournalLine("1001", debit=D("100")),
                JournalLine("3001", credit=D("90")),
            ]))

    def test_statements_balance(self):
        ledger = demo_ledger()
        debit, credit = ledger.trial_balance_totals()
        self.assertEqual(debit, credit)
        pnl = ledger.profit_and_loss()
        self.assertEqual(pnl["profit"], D("100000.00"))
        sheet = ledger.balance_sheet()
        self.assertTrue(sheet["balanced"])
        self.assertEqual(sheet["total_assets"], D("1200000.00"))


class OperationsTests(unittest.TestCase):
    def test_ageing_and_ecl(self):
        items = [
            OpenItem("A", "INV-1", date(2026, 12, 20), D("100000")),
            OpenItem("B", "INV-2", date(2025, 1, 1), D("50000")),
        ]
        summary = ageing_summary(items, date(2026, 12, 25))
        self.assertEqual(summary["by_bucket"]["0-30"], D("100000.00"))
        self.assertEqual(summary["by_bucket"]["365+"], D("50000.00"))
        ecl = expected_credit_loss(items, date(2026, 12, 25))
        # 1% of 100,000 + 75% of 50,000
        self.assertEqual(ecl["total_provision"], D("38500.00"))

    def test_depreciation_slm_and_wdv(self):
        asset = FixedAsset("FA-1", "Machine", D("110000"), date(2026, 4, 1),
                           D("10"), residual_value=D("10000"))
        schedule = depreciation_schedule(asset, 10)
        self.assertEqual(schedule[0]["depreciation"], D("10000.00"))
        self.assertEqual(schedule[-1]["closing_book_value"], D("10000.00"))
        wdv = FixedAsset("FA-2", "Vehicle", D("100000"), date(2026, 4, 1),
                         D("5"), method="WDV", wdv_rate_percent=D("20"))
        self.assertEqual(
            depreciation_schedule(wdv, 1)[0]["depreciation"], D("20000.00")
        )

    def test_inventory_fifo_vs_wavg(self):
        movements = [
            InventoryMovement("Widget", date(2026, 1, 1), D("100"), D("10")),
            InventoryMovement("Widget", date(2026, 1, 10), D("100"), D("20")),
            InventoryMovement("Widget", date(2026, 1, 20), D("-150")),
        ]
        fifo = inventory_valuation(movements, "FIFO")["Widget"]
        self.assertEqual(fifo["closing_value"], D("1000.00"))  # 50 @ 20
        self.assertEqual(fifo["cost_of_goods_issued"], D("2000.00"))
        wavg = inventory_valuation(movements, "WAVG")["Widget"]
        self.assertEqual(wavg["closing_value"], D("750.00"))  # 50 @ 15

    def test_gst_itc_reconciliation(self):
        books = [
            GstInvoice("27ABCDE1234F1Z5", "INV-1", date(2026, 11, 5),
                       D("100000"), D("18000")),
            GstInvoice("27ABCDE1234F1Z5", "INV-2", date(2026, 11, 9),
                       D("50000"), D("9000")),
        ]
        portal = [
            GstInvoice("27ABCDE1234F1Z5", "inv 1", date(2026, 11, 5),
                       D("100000"), D("18000")),
            GstInvoice("29XYZAB9876Q1Z2", "B-77", date(2026, 11, 12),
                       D("20000"), D("3600")),
        ]
        result = gst_itc_reconciliation(books, portal)
        self.assertEqual(result["matched_itc"], D("18000.00"))
        self.assertEqual(result["itc_at_risk"], D("9000.00"))
        self.assertEqual(result["itc_unclaimed"], D("3600.00"))
        summary = gst_summary(D("25000"), D("18000"))
        self.assertEqual(summary["tax_payable_in_cash"], D("7000.00"))

    def test_tds_payroll_prepaid(self):
        tds = tds_summary([
            {"section": "194C", "party": "A", "amount": "100000",
             "rate_percent": "1"},
            {"section": "194J", "party": "B", "amount": "50000",
             "rate_percent": "10"},
        ])
        self.assertEqual(tds["total_tds"], D("6000.00"))
        payroll = payroll_estimate(D("30000"))
        self.assertEqual(payroll["employee_pf"], D("1800.00"))  # 12% of 15,000
        self.assertEqual(payroll["employee_esi"], D("0"))  # above ESI limit
        schedule = prepaid_schedule(D("120000"), date(2026, 4, 1), 12)
        self.assertEqual(schedule[0]["expense_recognised"], D("10000.00"))
        self.assertEqual(schedule[-1]["prepaid_balance"], D("0.00"))


class FinanceTests(unittest.TestCase):
    def test_loan_emi(self):
        result = loan_amortisation(D("100000"), D("12"), 12)
        self.assertEqual(result["emi"], D("8884.88"))
        self.assertEqual(result["schedule"][-1]["closing_balance"], D("0.00"))

    def test_npv_irr_cagr_payback(self):
        flows = [D("-100000"), D("40000"), D("40000"), D("40000")]
        self.assertGreater(npv(flows, D("10")), D("-1000"))
        self.assertLess(npv(flows, D("10")), D("0"))
        self.assertAlmostEqual(float(irr(flows)), 9.70, places=1)
        self.assertEqual(cagr(D("100"), D("121"), D("2")), D("10.0000"))
        self.assertEqual(payback_period(flows), D("2.5"))

    def test_ratios_and_cycle(self):
        ratios = ratio_analysis(
            revenue=D("1000000"), cost_of_goods_sold=D("600000"),
            gross_profit=D("400000"), operating_profit=D("200000"),
            net_profit=D("150000"), current_assets=D("500000"),
            inventory=D("200000"), current_liabilities=D("250000"),
            total_assets=D("1500000"), total_equity=D("900000"),
            total_debt=D("600000"), receivables=D("250000"),
            payables=D("150000"),
        )
        self.assertEqual(ratios["current_ratio"], D("2.0000"))
        self.assertEqual(ratios["net_margin_percent"], D("15.0000"))
        cycle = working_capital_cycle(
            inventory=D("200000"), receivables=D("250000"),
            payables=D("150000"), cost_of_goods_sold=D("600000"),
            revenue=D("1000000"),
        )
        self.assertIsNotNone(cycle["cash_conversion_cycle_days"])

    def test_breakeven_variance_fx_cashflow(self):
        be = break_even(D("500000"), D("1000"), D("600"))
        self.assertEqual(be["break_even_units"], D("1250.00"))
        variance = budget_variance([
            {"item": "Revenue", "budget": "100", "actual": "120",
             "favourable_when": "higher"},
            {"item": "Rent", "budget": "50", "actual": "60",
             "favourable_when": "lower"},
        ])
        self.assertTrue(variance["rows"][0]["favourable"])
        self.assertFalse(variance["rows"][1]["favourable"])
        fx = fx_revaluation(
            [{"currency": "USD", "foreign_amount": "1000", "book_rate": "83"}],
            {"USD": D("84.50")},
        )
        self.assertEqual(fx["total_gain_loss_inr"], D("1500.00"))
        cash = indirect_cash_flow(
            profit_before_tax=D("100000"), depreciation=D("20000"),
            working_capital_changes=D("-10000"), tax_paid=D("25000"),
            investing=D("-50000"), financing=D("30000"),
            opening_cash=D("10000"),
        )
        self.assertEqual(cash["closing_cash"], D("75000.00"))


class ConsolidationTests(unittest.TestCase):
    def test_aggregation_and_intercompany(self):
        combined = aggregate_trial_balances({
            "Parent": [{"account_code": "1101", "account_name": "Receivables",
                        "reporting_group": "Current assets",
                        "debit": "500000", "credit": "0"}],
            "Sub": [{"account_code": "1101", "account_name": "Receivables",
                     "reporting_group": "Current assets",
                     "debit": "200000", "credit": "0"}],
        })
        self.assertEqual(combined[0]["debit"], D("700000.00"))
        result = intercompany_differences([
            {"entity": "Parent", "counterparty": "Sub",
             "account": "Loan", "amount": "500000"},
            {"entity": "Sub", "counterparty": "Parent",
             "account": "Loan", "amount": "-480000"},
        ])
        self.assertEqual(len(result["differences"]), 1)
        self.assertEqual(result["differences"][0]["net_difference"],
                         D("20000.00"))

    def test_elimination_nci_goodwill(self):
        entry = elimination_entry("ELIM-1", date(2026, 12, 31),
                                  "2201", "1101", D("500000"))
        self.assertEqual(entry.total_debit, entry.total_credit)
        nci = non_controlling_interest(D("1000000"), D("200000"), D("80"))
        self.assertEqual(nci["nci_share_of_net_assets"], D("200000.00"))
        gw = goodwill(D("900000"), D("200000"), D("0"), D("1000000"))
        self.assertEqual(gw["goodwill"], D("100000.00"))


if __name__ == "__main__":
    unittest.main()


class ReportingTests(unittest.TestCase):
    def _pack(self):
        from open_ledger.reporting import mis_pack
        chart = ChartOfAccounts([
            Account("1001", "Cash and bank", "asset", "Current assets"),
            Account("1101", "Trade receivables", "asset", "Current assets"),
            Account("1201", "Equipment", "asset", "Non-current assets"),
            Account("2001", "Share capital", "equity", "Equity"),
            Account("2201", "Trade payables", "liability",
                    "Current liabilities"),
            Account("3001", "Revenue", "revenue", "Revenue"),
            Account("3101", "Expenses", "expense", "Expenses"),
        ])
        entries = [
            JournalEntry("1", date(2026, 4, 1), [
                JournalLine("1001", debit=D("700000")),
                JournalLine("2001", credit=D("700000")),
            ], narration="Capital"),
            JournalEntry("2", date(2026, 4, 5), [
                JournalLine("1201", debit=D("600000")),
                JournalLine("1001", credit=D("600000")),
            ], narration="Equipment"),
            JournalEntry("3", date(2026, 4, 20), [
                JournalLine("1101", debit=D("500000")),
                JournalLine("3001", credit=D("500000")),
            ]),
            JournalEntry("4", date(2026, 5, 10), [
                JournalLine("1001", debit=D("250000")),
                JournalLine("1101", credit=D("250000")),
            ], narration="Receipt"),
            JournalEntry("5", date(2026, 5, 15), [
                JournalLine("3101", debit=D("400000")),
                JournalLine("2201", credit=D("400000")),
            ]),
        ]
        return mis_pack(chart, entries)

    def test_monthly_mis_and_kpis(self):
        pack = self._pack()
        self.assertEqual(len(pack["monthly_mis"]), 2)
        self.assertEqual(pack["monthly_mis"][0]["profit"], D("500000.00"))
        self.assertEqual(pack["monthly_mis"][1]["profit"], D("-400000.00"))
        self.assertEqual(pack["kpis"]["profit"], D("100000.00"))
        self.assertEqual(pack["kpis"]["cash_and_bank"], D("350000.00"))
        self.assertTrue(pack["balance_sheet"]["balanced"])

    def test_cash_flow_classification(self):
        cash = self._pack()["cash_flow"]
        self.assertEqual(cash["financing"], D("700000.00"))
        self.assertEqual(cash["investing"], D("-600000.00"))
        self.assertEqual(cash["operating"], D("250000.00"))
        self.assertEqual(cash["closing_cash"], D("350000.00"))

    def test_html_dashboard(self):
        from open_ledger.reporting import render_html_dashboard
        page = render_html_dashboard(self._pack(), "Example <Pvt> Ltd")
        self.assertIn("Example &lt;Pvt&gt; Ltd", page)
        self.assertIn("Monthly performance", page)
        self.assertIn("Cash flow summary", page)
        self.assertNotIn("<script", page)


class StatementsTests(unittest.TestCase):
    def _ledger(self, revenue):
        chart = ChartOfAccounts([
            Account("1001", "Cash and bank", "asset",
                    "Cash and cash equivalents"),
            Account("1101", "Trade receivables", "asset",
                    "Trade receivables"),
            Account("2001", "Share capital", "equity", "Share capital"),
            Account("2201", "Trade payables", "liability",
                    "Trade payables"),
            Account("3001", "Revenue", "revenue", "Revenue"),
            Account("3101", "Expenses", "expense", "Other expenses"),
        ])
        ledger = GeneralLedger(chart)
        ledger.post_many([
            JournalEntry("1", date(2026, 4, 1), [
                JournalLine("1001", debit=D("700000")),
                JournalLine("2001", credit=D("700000")),
            ]),
            JournalEntry("2", date(2026, 4, 20), [
                JournalLine("1101", debit=D(revenue)),
                JournalLine("3001", credit=D(revenue)),
            ]),
            JournalEntry("3", date(2026, 4, 25), [
                JournalLine("3101", debit=D("400000")),
                JournalLine("2201", credit=D("400000")),
            ]),
        ])
        return ledger

    def test_schedule_iii_and_comparatives(self):
        from open_ledger.statements import (
            financial_statements, render_statements_text)
        statements = financial_statements(
            self._ledger("500000"), self._ledger("400000"),
            shares_outstanding=D("10000"))
        bs = statements["balance_sheet"]
        self.assertTrue(bs["balanced"])
        self.assertEqual(bs["total_assets"], D("1200000.00"))
        rows = {r["line"]: r for r in bs["comparative_rows"]}
        receivables = rows["Financial assets — trade receivables"]
        self.assertEqual(receivables["previous"], D("400000.00"))
        self.assertEqual(receivables["variance_percent"], D("25.00"))
        self.assertEqual(
            statements["profit_and_loss"]["profit_for_period"],
            D("100000.00"))
        self.assertEqual(statements["profit_and_loss"]["basic_eps"],
                         D("10.00"))
        text = render_statements_text(statements, "Example Pvt Ltd")
        self.assertIn("BALANCE SHEET", text)
        self.assertIn("Equity share capital", text)


class TaxGroupMappingTests(unittest.TestCase):
    def _sheet(self, group):
        from open_ledger.statements import schedule_iii_balance_sheet
        ledger = GeneralLedger(ChartOfAccounts([
            Account("1", "Tax asset", "asset", group),
            Account("2", "Capital", "equity", "Share capital")]))
        ledger.post(JournalEntry("J1", date(2026, 4, 1), [
            JournalLine("1", debit=D("100")),
            JournalLine("2", credit=D("100"))]))
        return schedule_iii_balance_sheet(ledger)

    def test_deferred_tax_asset_stays_on_balance_sheet(self):
        sheet = self._sheet("Deferred tax assets")
        self.assertTrue(sheet["balanced"])
        self.assertEqual(sheet["unmapped_groups"], {})

    def test_profit_and_loss_line_reported_as_unmapped(self):
        self.assertEqual(self._sheet("Tax recoverable")["unmapped_groups"],
                         {"Tax recoverable": D("100.00")})


class ImporterTests(unittest.TestCase):
    HDFC = """HDFC BANK Ltd.,Account Statement
Date,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance
01/04/2026,NEFT CR-CAPITAL,NEFT881001,01/04/2026,,700000.00,700000.00
05/04/2026,RTGS DR-VENDOR,RTGS552010,05/04/2026,600000.00,,100000.00
30/04/2026,BANK CHARGES,,30/04/2026,850.00,,99150.00
"""

    def test_hdfc_layout_with_preamble(self):
        from open_ledger.importers import parse_bank_statement
        result = parse_bank_statement(self.HDFC)
        self.assertEqual(result["bank"], "HDFC")
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["total_credits"], D("700000.00"))
        self.assertEqual(result["closing_balance"], D("99150.00"))
        self.assertEqual(result["transactions"][0]["reference"],
                         "NEFT881001")

    def test_icici_layout_and_reference_extraction(self):
        from open_ledger.importers import parse_bank_statement
        result = parse_bank_statement(
            "Transaction Date,Transaction Remarks,Debit Amount,"
            "Credit Amount,Balance\n"
            "02/04/2026,UPI/612345678901/Customer B,,45000.00,45000.00\n"
            "09/04/2026,CHQ PAID 1057 Supplier,60000.00,,(15000.00)\n")
        self.assertEqual(result["bank"], "ICICI")
        self.assertEqual(result["transactions"][0]["reference"],
                         "612345678901")
        self.assertEqual(result["transactions"][1]["amount"],
                         D("-60000.00"))

    def test_auto_matching(self):
        from open_ledger.importers import (
            match_bank_to_books, parse_bank_statement)
        transactions = parse_bank_statement(self.HDFC)["transactions"]
        books = [
            {"date": "2026-04-01", "reference": "NEFT881001",
             "description": "Capital", "amount": "700000"},
            {"date": "2026-04-30", "reference": "",
             "description": "Bank charges", "amount": "-850"},
        ]
        result = match_bank_to_books(transactions, books)
        self.assertEqual(len(result["matched"]), 1)
        self.assertEqual(len(result["suggested"]), 1)
        self.assertEqual(len(result["unmatched_bank"]), 1)


class StandardsTests(unittest.TestCase):
    def test_registry_covers_all_ind_as(self):
        from open_ledger.standards import registry, standard
        rows = registry()
        self.assertEqual(len(rows), 40)
        numbers = {r["ind_as"] for r in rows}
        for expected in ("2", "7", "12", "16", "109", "110", "115",
                         "116", "117", "118"):
            self.assertIn(expected, numbers)
        self.assertIn("2027", standard("118")["key_difference"])

    def test_lease_116(self):
        from open_ledger.standards import lease_schedule_116
        result = lease_schedule_116(D("100000"), 3, D("10"))
        # PV of 3 annual payments of 100,000 at 10% in arrears.
        self.assertEqual(result["initial_liability"], D("248685.20"))
        self.assertEqual(
            result["schedule"][-1]["closing_liability"], D("0.00"))

    def test_revenue_115_and_deferred_tax_12(self):
        from open_ledger.standards import (
            deferred_tax_12, revenue_allocation_115)
        allocation = revenue_allocation_115(D("90000"), [
            {"name": "Equipment", "standalone_price": "80000"},
            {"name": "Service", "standalone_price": "20000"},
        ])
        self.assertEqual(allocation["allocations"][0]["allocated"],
                         D("72000.00"))
        tax = deferred_tax_12([
            {"item": "PPE", "carrying_amount": "500000",
             "tax_base": "400000", "type": "asset"},
            {"item": "Provision", "carrying_amount": "100000",
             "tax_base": "0", "type": "liability"},
        ], D("25"))
        self.assertEqual(tax["deferred_tax_liabilities"], D("25000.00"))
        self.assertEqual(tax["deferred_tax_assets"], D("25000.00"))

    def test_framework_toggle_bridge(self):
        from open_ledger.standards import ConversionAdjustment, convert_books
        chart = ChartOfAccounts([
            Account("1001", "Cash and bank", "asset",
                    "Cash and cash equivalents"),
            Account("1101", "Trade receivables", "asset",
                    "Trade receivables"),
            Account("2001", "Share capital", "equity", "Share capital"),
            Account("3001", "Revenue", "revenue", "Revenue"),
            Account("3101", "Expenses", "expense", "Other expenses"),
        ])
        entries = [
            JournalEntry("1", date(2026, 4, 1), [
                JournalLine("1001", debit=D("700000")),
                JournalLine("2001", credit=D("700000")),
            ]),
            JournalEntry("2", date(2026, 4, 20), [
                JournalLine("1101", debit=D("500000")),
                JournalLine("3001", credit=D("500000")),
            ]),
            JournalEntry("3", date(2026, 4, 25), [
                JournalLine("3101", debit=D("400000")),
                JournalLine("1001", credit=D("400000")),
            ]),
        ]
        result = convert_books(chart, entries, [
            ConversionAdjustment("ECL", "Ind AS 109", "3101",
                                 debit=D("5000")),
            ConversionAdjustment("ECL", "Ind AS 109", "1101",
                                 credit=D("5000")),
        ])
        self.assertEqual(result["indian-gaap"]["profit"], D("100000.00"))
        self.assertEqual(result["ind-as"]["profit"], D("95000.00"))
        self.assertEqual(
            result["profit_bridge"]["adjustments_by_standard"]["Ind AS 109"],
            D("-5000.00"))
        self.assertTrue(result["ind-as"]["balanced"])


class RatioLibraryTests(unittest.TestCase):
    def test_full_ratio_pack(self):
        from open_ledger.ratios import compute_ratios
        ratios = compute_ratios({
            "revenue": "1000000", "net_profit": "150000",
            "current_assets": "500000", "current_liabilities": "250000",
            "inventory": "200000", "cost_of_goods_sold": "600000",
            "total_equity": "900000", "total_debt": "600000",
            "shares_outstanding": "10000", "market_price": "320",
        })
        self.assertEqual(len(ratios), 48)
        self.assertEqual(ratios["current_ratio"]["value"], D("2.0000"))
        self.assertTrue(ratios["current_ratio"]["schedule_iii_mandated"])
        self.assertEqual(ratios["eps"]["value"], D("15.0000"))
        self.assertIsNone(ratios["interest_coverage_ratio"]["value"])


class SubledgerTests(unittest.TestCase):
    def test_party_invoice_journal_ageing(self):
        from open_ledger.subledger import InvoiceLine, Subledger
        sub = Subledger()
        customer = sub.create_party(
            "Customer A", "customer", gstin="27AAKCS1234F1Z5")
        invoice = sub.create_sales_invoice(
            customer.party_id,
            [InvoiceLine("Consulting", D("1"), D("100000"), D("18"))],
            invoice_date=date(2026, 12, 1), seller_state="27")
        self.assertEqual(invoice.total, D("118000.00"))
        self.assertEqual(invoice.tax_split()["cgst"], D("9000.00"))
        journal = sub.invoice_journal(invoice)
        self.assertEqual(journal.total_debit, journal.total_credit)
        self.assertEqual(sub.control_totals()["trade_receivables"],
                         D("118000.00"))
        sub.record_payment(invoice.invoice_id, D("18000"))
        self.assertEqual(invoice.status, "part-paid")
        ageing = sub.outstanding_ageing(date(2027, 2, 15))
        self.assertEqual(ageing["total"], D("100000.00"))
        with self.assertRaises(ValueError):
            sub.create_party("Bad", "vendor", gstin="INVALID")

    def test_interstate_igst_and_duplicate_block(self):
        from open_ledger.subledger import Invoice, InvoiceLine, Subledger
        sub = Subledger()
        vendor = sub.create_party(
            "Vendor B", "vendor", gstin="29ABCDE1234F1Z5")
        invoice = Invoice(
            invoice_id="PI-1", party_id=vendor.party_id,
            invoice_type="purchase", invoice_number="B-77",
            invoice_date=date(2026, 12, 5),
            lines=[InvoiceLine("Goods", D("1"), D("50000"), D("18"))],
            seller_state="29", place_of_supply_state="27")
        sub.add_invoice(invoice)
        self.assertEqual(invoice.tax_split()["igst"], D("9000.00"))
        duplicate = Invoice(
            invoice_id="PI-2", party_id=vendor.party_id,
            invoice_type="purchase", invoice_number="B-77",
            invoice_date=date(2026, 12, 6),
            lines=[InvoiceLine("Goods", D("1"), D("50000"), D("18"))])
        with self.assertRaises(ValueError):
            sub.add_invoice(duplicate)


class OcrCaptureTests(unittest.TestCase):
    TEXT = """Example Supplier Pvt Ltd
GSTIN: 27ABCDE1234F1Z5
Tax Invoice
Invoice No: INV-2026-114
Invoice Date: 20/12/2026
Taxable Value: 50,000.00
CGST @9%: 4,500.00
SGST @9%: 4,500.00
Grand Total: 59,000.00
"""

    def test_parse_and_capture(self):
        from open_ledger.ocr import capture_vendor_invoice, parse_invoice_text
        from open_ledger.subledger import Subledger
        parsed = parse_invoice_text(self.TEXT)
        self.assertEqual(parsed["confidence_percent"], 100)
        self.assertEqual(parsed["total"], D("59000.00"))
        sub = Subledger()
        result = capture_vendor_invoice(sub, self.TEXT)
        self.assertTrue(result["created_vendor"])
        self.assertEqual(result["journal"].total_debit, D("59000.00"))
        self.assertEqual(sub.control_totals()["trade_payables"],
                         D("59000.00"))
        with self.assertRaises(ValueError):
            capture_vendor_invoice(sub, self.TEXT)  # duplicate blocked

    def test_mismatch_flagged_for_review(self):
        from open_ledger.ocr import parse_invoice_text
        parsed = parse_invoice_text(
            "Vendor X\nInvoice No: A-1\nTaxable Value: 10,000\n"
            "CGST: 900\nGrand Total: 99,999\n")
        self.assertTrue(parsed["needs_review"])


class StoreTests(unittest.TestCase):
    FLAGGED = ("Acme Supplies\nInvoice No: A-100\nTaxable Value: 100.00\n"
               "CGST: 9.00\nSGST: 9.00\nTotal: 118.00\n")

    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "data.json"

    def test_flagged_capture_saved_only_when_forced(self):
        from open_ledger.ocr import capture_and_post
        from open_ledger.store import Store
        self.assertFalse(capture_and_post(
            Store(self.path), self.FLAGGED)["posted"])
        store = Store(self.path)
        self.assertEqual(store.subledger().invoices, {})
        self.assertTrue(capture_and_post(
            store, self.FLAGGED, force=True)["posted"])
        reloaded = Store(self.path)
        self.assertEqual(len(reloaded.subledger().invoices), 1)
        self.assertEqual(len(reloaded.journal_entries()), 1)
        with self.assertRaises(ValueError):  # genuine duplicate
            capture_and_post(reloaded, self.FLAGGED, force=True)

    def test_capture_stranded_by_1_6_0_can_be_posted(self):
        from open_ledger.ocr import capture_and_post, capture_vendor_invoice
        from open_ledger.store import Store
        store = Store(self.path)
        sub = store.subledger()
        invoice = capture_vendor_invoice(sub, self.FLAGGED)["invoice"]
        del sub.invoices[invoice.invoice_id]
        invoice.invoice_id = "PI-OCR-A-100"  # 1.6.0 id format
        sub.invoices[invoice.invoice_id] = invoice
        store.save_subledger(sub)
        capture_and_post(store, self.FLAGGED, force=True)
        self.assertEqual(len(store.subledger().invoices), 1)
        self.assertEqual(len(store.subledger().parties), 1)
        self.assertEqual(len(store.journal_entries()), 1)

    def test_two_vendors_can_share_an_invoice_number(self):
        from open_ledger.ocr import capture_and_post
        from open_ledger.store import Store
        store = Store(self.path)
        capture_and_post(store, self.FLAGGED, force=True)
        capture_and_post(store, self.FLAGGED.replace("Acme", "Zenith"),
                         force=True)
        self.assertEqual(len(store.subledger().invoices), 2)
        self.assertEqual(len(store.journal_entries()), 2)

    def test_posted_1_6_0_invoice_still_blocks_duplicates(self):
        from open_ledger.ocr import capture_and_post, capture_vendor_invoice
        from open_ledger.store import Store
        store = Store(self.path)
        sub = store.subledger()
        invoice = capture_vendor_invoice(sub, self.FLAGGED)["invoice"]
        del sub.invoices[invoice.invoice_id]
        invoice.invoice_id = "PI-OCR-A-100"
        sub.invoices[invoice.invoice_id] = invoice
        store.post_journal(sub.invoice_journal(invoice))
        store.save_subledger(sub)
        with self.assertRaises(ValueError):
            capture_and_post(store, self.FLAGGED, force=True)

    def test_payroll_posts_to_default_and_older_charts(self):
        from open_ledger.compliance import (
            Employee, payroll_journal, payroll_register)
        from open_ledger.store import Store
        store = Store(self.path)
        store.data["chart"] = [row for row in store.data["chart"]
                               if row["account_code"] < "2261"]
        store.save()
        register = payroll_register([
            Employee("E1", "Asha", D("18000"), monthly_tds=D("500"))],
            "2026-12")
        upgraded = Store(self.path)
        upgraded.post_journal(payroll_journal(register, date(2026, 12, 31)))
        self.assertEqual(len(upgraded.journal_entries()), 1)

    def test_store_round_trip(self):
        import tempfile
        from pathlib import Path
        from open_ledger.store import Store
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.json"
            store = Store(path)
            sub = store.subledger()
            party = sub.create_party("Customer A", "customer")
            store.save_subledger(sub)
            reloaded = Store(path)
            self.assertIn(party.party_id, reloaded.subledger().parties)
            self.assertEqual(reloaded.settings["framework"], "ind-as")


class ComplianceTests(unittest.TestCase):
    def test_payroll_register_and_journal(self):
        from open_ledger.compliance import (
            Employee, payroll_journal, payroll_register)
        register = payroll_register([
            Employee("E1", "Asha", D("60000"), monthly_tds=D("3000")),
            Employee("E2", "Ravi", D("18000")),
        ], "2026-12")
        asha, ravi = register["payslips"]
        self.assertEqual(asha.employee_pf, D("1800.00"))  # ceiling applied
        self.assertEqual(asha.employee_esi, D("0.00"))  # above ESI ceiling
        self.assertEqual(ravi.employee_esi, D("135.00"))
        self.assertEqual(ravi.net_pay, D("16585.00"))
        journal = payroll_journal(register, date(2026, 12, 31))
        self.assertEqual(journal.total_debit, journal.total_credit)

    def test_gst_workings(self):
        from open_ledger.compliance import gstr1_summary, gstr3b_summary
        from open_ledger.ocr import capture_vendor_invoice
        from open_ledger.subledger import InvoiceLine, Subledger
        sub = Subledger()
        customer = sub.create_party(
            "Cust", "customer", gstin="27AAKCS1234F1Z5")
        sub.create_sales_invoice(
            customer.party_id,
            [InvoiceLine("Svc", D(1), D("100000"), D("18"))],
            invoice_date=date(2026, 12, 10), seller_state="27")
        capture_vendor_invoice(
            sub, "Vend\nGSTIN: 27ABCDE1234F1Z5\nInvoice No: V-1\n"
                 "Invoice Date: 05/12/2026\nTaxable Value: 50,000\n"
                 "CGST: 4,500\nSGST: 4,500\nGrand Total: 59,000")
        g1 = gstr1_summary(sub, "2026-12")
        self.assertEqual(g1["total_tax"], D("18000.00"))
        self.assertEqual(len(g1["b2b"]), 1)
        g3 = gstr3b_summary(sub, "2026-12")
        self.assertEqual(g3["total_cash_payable"], D("9000.00"))

    def test_tds_register_due_dates(self):
        from open_ledger.compliance import (
            TdsDeduction, compliance_calendar, tds_register)
        register = tds_register([
            TdsDeduction("Contractor", "ABCDE1234F", "194C",
                         date(2026, 12, 15), D("200000"),
                         rate_percent=D("2")),
            TdsDeduction("Consultant", "FGHIJ5678K", "194J",
                         date(2026, 3, 20), D("100000")),
        ], as_on=date(2026, 12, 26))
        self.assertEqual(register["total_tds"], D("14000.00"))
        self.assertEqual(register["rows"][0]["challan_due_date"],
                         "2027-01-07")
        self.assertEqual(register["rows"][1]["challan_due_date"],
                         "2026-04-30")
        self.assertEqual(register["overdue_count"], 1)
        self.assertEqual(len(compliance_calendar(2027)), 52)
