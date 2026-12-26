"""Command-line interface: python -m open_ledger <command> ...

Commands:
    demo                 run a full worked example end to end
    statements CHART JOURNAL   trial balance + P&L + balance sheet from CSVs
    emi PRINCIPAL RATE MONTHS  loan amortisation summary
    npv RATE FLOW...     net present value of cash flows (first is today)
    irr FLOW...          internal rate of return
    breakeven FIXED PRICE VARIABLE
    report CHART JOURNAL [--company NAME] [--out FILE]
                                 monthly MIS + statements + KPIs +
                                 HTML dashboard
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import __version__
from .core import (
    Account,
    ChartOfAccounts,
    GeneralLedger,
    JournalEntry,
    JournalLine,
    format_money,
    load_journal_csv,
)
from .finance import break_even, irr, loan_amortisation, npv
from .importers import parse_bank_statement_file, write_normalised_csv
from .reporting import mis_pack, render_html_dashboard
from .ratios import compute_ratios, load_ratio_inputs_csv, render_ratios_text
from .standards import convert_books, load_adjustments_csv, registry
from .statements import financial_statements, render_statements_html, render_statements_text


def _print_statements(ledger: GeneralLedger) -> None:
    print("TRIAL BALANCE")
    for row in ledger.trial_balance():
        print(f"  {row['account_code']}  {row['account_name']:<36} "
              f"Dr {format_money(row['debit']):>16}  "
              f"Cr {format_money(row['credit']):>16}")
    debit, credit = ledger.trial_balance_totals()
    print(f"  Totals: Dr {format_money(debit)}  Cr {format_money(credit)}")

    pnl = ledger.profit_and_loss()
    print("\nPROFIT AND LOSS")
    for group, amount in pnl["revenue"].items():
        print(f"  {group:<40} {format_money(amount):>16}")
    for group, amount in pnl["expenses"].items():
        print(f"  {group:<40} ({format_money(amount):>15})")
    print(f"  {'Profit for the period':<40} {format_money(pnl['profit']):>16}")

    sheet = ledger.balance_sheet()
    print("\nBALANCE SHEET")
    print(f"  Total assets:      {format_money(sheet['total_assets']):>16}")
    print(f"  Total liabilities: {format_money(sheet['total_liabilities']):>16}")
    print(f"  Equity incl. profit:{format_money(sheet['total_equity_including_profit']):>15}")
    print(f"  Balanced: {'YES' if sheet['balanced'] else 'NO — difference ' + format_money(sheet['difference'])}")


def demo() -> int:
    chart = ChartOfAccounts([
        Account("1001", "Cash and bank", "asset", "Current assets"),
        Account("1101", "Trade receivables", "asset", "Current assets"),
        Account("1201", "Equipment", "asset", "Non-current assets"),
        Account("2001", "Share capital", "equity", "Equity"),
        Account("2201", "Trade payables", "liability", "Current liabilities"),
        Account("3001", "Revenue", "revenue", "Revenue"),
        Account("3101", "Operating expenses", "expense", "Expenses"),
    ])
    ledger = GeneralLedger(chart)
    ledger.post_many([
        JournalEntry("JV-001", date(2026, 4, 1), [
            JournalLine("1001", debit=Decimal("700000")),
            JournalLine("2001", credit=Decimal("700000")),
        ], narration="Capital introduced"),
        JournalEntry("JV-002", date(2026, 4, 5), [
            JournalLine("1201", debit=Decimal("600000")),
            JournalLine("1001", credit=Decimal("600000")),
        ], narration="Equipment purchased"),
        JournalEntry("JV-003", date(2026, 4, 20), [
            JournalLine("1101", debit=Decimal("500000")),
            JournalLine("3001", credit=Decimal("500000")),
        ], narration="Services invoiced"),
        JournalEntry("JV-004", date(2026, 4, 25), [
            JournalLine("3101", debit=Decimal("400000")),
            JournalLine("2201", credit=Decimal("400000")),
        ], narration="Operating costs accrued"),
        JournalEntry("JV-005", date(2026, 4, 28), [
            JournalLine("1001", debit=Decimal("250000")),
            JournalLine("1101", credit=Decimal("250000")),
        ], narration="Customer receipt"),
    ])
    _print_statements(ledger)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="open_ledger",
        description=f"Open Ledger Toolkit v{__version__} — accounting suite CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="run a full worked example")
    statements = sub.add_parser("statements", help="statements from CSV files")
    statements.add_argument("chart", type=Path)
    statements.add_argument("journal", type=Path)
    emi = sub.add_parser("emi", help="loan amortisation summary")
    emi.add_argument("principal")
    emi.add_argument("annual_rate_percent")
    emi.add_argument("months", type=int)
    npv_cmd = sub.add_parser("npv", help="net present value")
    npv_cmd.add_argument("rate_percent")
    npv_cmd.add_argument("flows", nargs="+")
    irr_cmd = sub.add_parser("irr", help="internal rate of return")
    irr_cmd.add_argument("flows", nargs="+")
    be = sub.add_parser("breakeven", help="break-even analysis")
    be.add_argument("fixed_costs")
    be.add_argument("price_per_unit")
    be.add_argument("variable_cost_per_unit")
    report = sub.add_parser("report", help="MIS pack + HTML dashboard")
    report.add_argument("chart", type=Path)
    report.add_argument("journal", type=Path)
    report.add_argument("--company", default="Company")
    report.add_argument("--out", type=Path, default=Path("dashboard.html"))
    fs = sub.add_parser("financial-statements",
                        help="Schedule III statements with comparatives")
    fs.add_argument("chart", type=Path)
    fs.add_argument("journal", type=Path)
    fs.add_argument("--previous", type=Path, default=None,
                    help="previous-period journal CSV for comparatives")
    fs.add_argument("--company", default="Company")
    fs.add_argument("--division", type=int, default=2, choices=[1, 2, 3])
    fs.add_argument("--shares", default=None,
                    help="shares outstanding, for basic EPS")
    fs.add_argument("--out", type=Path, default=None,
                    help="also write an HTML copy to this file")
    bank = sub.add_parser("import-bank",
                          help="normalise a bank-statement CSV")
    bank.add_argument("statement", type=Path)
    bank.add_argument("--out", type=Path, default=None,
                      help="write normalised CSV to this file")
    fs.add_argument("--framework", default="ind-as",
                    choices=["ind-as", "indian-gaap"],
                    help="reporting framework toggle")
    fs.add_argument("--adjustments", type=Path, default=None,
                    help="conversion adjustments CSV to toggle frameworks")
    ratios_cmd = sub.add_parser("ratios", help="full ratio library")
    ratios_cmd.add_argument("inputs", type=Path,
                            help="CSV with item,amount columns")
    standards_cmd = sub.add_parser(
        "standards", help="list every Ind AS and system support")
    serve_cmd = sub.add_parser("serve", help="local web UI")
    serve_cmd.add_argument("--lan", action="store_true",
                           help="allow other devices on the local network")
    serve_cmd.add_argument("--port", type=int, default=8765)
    serve_cmd.add_argument("--data", default="open_ledger_data.json")
    serve_cmd.add_argument("--token", default="",
                           help="access token (recommended with --lan)")
    ocr_cmd = sub.add_parser("ocr-invoice",
                             help="capture a vendor invoice via OCR")
    ocr_cmd.add_argument("file", type=Path)
    ocr_cmd.add_argument("--engine", default="auto",
                         choices=["auto", "lighton", "tesseract"])
    ocr_cmd.add_argument("--data", default="open_ledger_data.json")
    ocr_cmd.add_argument("--post", action="store_true",
                         help="post the journal even if review is flagged")
    gst_cmd = sub.add_parser("gst-summary",
                             help="GSTR-1 / GSTR-3B workings for a month")
    gst_cmd.add_argument("--month", required=True, help="YYYY-MM")
    gst_cmd.add_argument("--data", default="open_ledger_data.json")
    cal_cmd = sub.add_parser("compliance-calendar",
                             help="GST/TDS/PF due dates for a year")
    cal_cmd.add_argument("year", type=int)

    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            return demo()
        if args.command == "statements":
            ledger = GeneralLedger(ChartOfAccounts.from_csv(args.chart))
            ledger.post_many(load_journal_csv(args.journal))
            _print_statements(ledger)
            return 0
        if args.command == "emi":
            result = loan_amortisation(
                Decimal(args.principal), Decimal(args.annual_rate_percent),
                args.months,
            )
            print(f"EMI: {format_money(result['emi'])}")
            print(f"Total interest: {format_money(result['total_interest'])}")
            print(f"Total payment: {format_money(result['total_payment'])}")
            return 0
        if args.command == "npv":
            flows = [Decimal(f) for f in args.flows]
            print(f"NPV: {format_money(npv(flows, Decimal(args.rate_percent)))}")
            return 0
        if args.command == "irr":
            flows = [Decimal(f) for f in args.flows]
            print(f"IRR: {irr(flows)}%")
            return 0
        if args.command == "breakeven":
            result = break_even(
                Decimal(args.fixed_costs), Decimal(args.price_per_unit),
                Decimal(args.variable_cost_per_unit),
            )
            for key, value in result.items():
                print(f"{key}: {value}")
            return 0
        if args.command == "report":
            chart = ChartOfAccounts.from_csv(args.chart)
            entries = load_journal_csv(args.journal)
            pack = mis_pack(chart, entries)
            kpis = pack["kpis"]
            print(f"Revenue: {format_money(kpis['revenue'])}")
            print(f"Profit: {format_money(kpis['profit'])} "
                  f"({kpis['profit_margin_percent']}% margin)")
            print(f"Cash & bank: {format_money(kpis['cash_and_bank'])}")
            print(f"Current ratio: {kpis['current_ratio']}")
            print(f"Months reported: {kpis['months_reported']}")
            args.out.write_text(
                render_html_dashboard(pack, args.company), encoding="utf-8"
            )
            print(f"Dashboard written to {args.out}")
            return 0
        if args.command == "financial-statements":
            chart = ChartOfAccounts.from_csv(args.chart)
            current = GeneralLedger(chart)
            current.post_many(load_journal_csv(args.journal))
            previous = None
            if args.previous:
                previous = GeneralLedger(chart)
                previous.post_many(load_journal_csv(args.previous))
            if args.adjustments:
                target = ("indian-gaap" if args.framework == "indian-gaap"
                          else "ind-as")
                source = ("ind-as" if target == "indian-gaap"
                          else "indian-gaap")
                conversion = convert_books(
                    chart, load_journal_csv(args.journal),
                    load_adjustments_csv(args.adjustments),
                    from_framework=source, to_framework=target)
                current = conversion["converted_ledger"]
                bridge = conversion["profit_bridge"]
                print(f"Framework toggle: {source} -> {target}")
                print(f"  Profit as per {source}: "
                      f"{format_money(bridge[f'profit_as_per_{source}'])}")
                for standard, effect in bridge[
                        "adjustments_by_standard"].items():
                    print(f"  {standard}: {format_money(effect)}")
                print(f"  Profit as per {target}: "
                      f"{format_money(bridge[f'profit_as_per_{target}'])}")
                print()
            statements = financial_statements(
                current, previous, division=args.division,
                shares_outstanding=(
                    Decimal(args.shares) if args.shares else None),
            )
            print(render_statements_text(statements, args.company))
            if args.out:
                args.out.write_text(
                    render_statements_html(statements, args.company),
                    encoding="utf-8")
                print(f"\nHTML statements written to {args.out}")
            return 0
        if args.command == "import-bank":
            result = parse_bank_statement_file(args.statement)
            print(f"Detected layout: {result['bank']}")
            print(f"Transactions: {result['count']}")
            print(f"Total debits: {format_money(result['total_debits'])}")
            print(f"Total credits: {format_money(result['total_credits'])}")
            if result["closing_balance"] is not None:
                print(f"Closing balance: "
                      f"{format_money(result['closing_balance'])}")
            for txn in result["transactions"]:
                print(f"  {txn['date']}  {txn['reference']:<14} "
                      f"{format_money(txn['amount']):>14}  "
                      f"{txn['description'][:48]}")
            if args.out:
                write_normalised_csv(result["transactions"], args.out)
                print(f"Normalised CSV written to {args.out}")
            return 0
        if args.command == "ratios":
            ratios = compute_ratios(load_ratio_inputs_csv(args.inputs))
            print(render_ratios_text(ratios))
            computed = sum(1 for r in ratios.values()
                           if r["value"] is not None)
            print(f"\n{computed} of {len(ratios)} ratios computed.")
            return 0
        if args.command == "standards":
            for row in registry():
                print(f"Ind AS {row['ind_as']:<4} {row['title']}")
                print(f"           Indian GAAP: {row['indian_gaap']} | "
                      f"System: {row['system_support']}")
            print(f"\n{len(registry())} standards registered.")
            return 0
        if args.command == "serve":
            from .web import serve
            serve(host="0.0.0.0" if args.lan else "127.0.0.1",
                  port=args.port, data_path=args.data, token=args.token)
            return 0
        if args.command == "ocr-invoice":
            from .ocr import capture_vendor_invoice, extract_text
            from .store import Store
            store = Store(args.data)
            extracted = extract_text(args.file, args.engine)
            subledger = store.subledger()
            result = capture_vendor_invoice(subledger, extracted["text"])
            store.save_subledger(subledger)
            parsed = result["parse"]
            print(f"Engine: {extracted['engine']}")
            print(f"Vendor: {result['party'].name} "
                  f"({'created in master' if result['created_vendor'] else 'matched in master'})")
            print(f"Invoice: {result['invoice'].invoice_number}  "
                  f"Total: {format_money(result['invoice'].total)}")
            print(f"Confidence: {parsed['confidence_percent']}%")
            for warning in parsed["warnings"]:
                print(f"  WARNING: {warning}")
            if parsed["needs_review"] and not args.post:
                print("Journal drafted but NOT posted (review needed). "
                      "Re-run with --post after checking, or post from "
                      "the web UI.")
            else:
                store.post_journal(result["journal"])
                print("Journal posted to the books.")
            return 0
        if args.command == "gst-summary":
            from .compliance import gstr1_summary, gstr3b_summary
            from .store import Store
            subledger = Store(args.data).subledger()
            g1 = gstr1_summary(subledger, args.month)
            g3 = gstr3b_summary(subledger, args.month)
            print(f"GSTR-1 {args.month}: {g1['invoice_count']} invoices "
                  f"({len(g1['b2b'])} B2B, {len(g1['b2c'])} B2C), "
                  f"taxable {format_money(g1['total_taxable'])}, "
                  f"tax {format_money(g1['total_tax'])}")
            print(f"GSTR-3B outward taxable "
                  f"{format_money(g3['outward']['taxable'])}, "
                  f"net cash payable "
                  f"{format_money(g3['total_cash_payable'])}")
            print(g3["note"])
            return 0
        if args.command == "compliance-calendar":
            from .compliance import compliance_calendar
            for item in compliance_calendar(args.year):
                print(f"{item['due']}  {item['item']}  ({item['period']})")
            return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
