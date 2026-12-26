"""Reporting pack: monthly MIS, financial statements, cash-flow summary,
KPI pack, and a self-contained HTML dashboard.

One journal CSV in, a management reporting pack out:

    python -m open_ledger report examples/chart_of_accounts.csv \
        examples/journal.csv --company "Example Pvt Ltd" --out dashboard.html

Cash-flow classification is a documented heuristic based on the
counterparty account type of entries touching cash/bank accounts.
Review it before using the output in statutory statements.
"""

from __future__ import annotations

import html
from collections import defaultdict
from decimal import Decimal

from .core import (ZERO, Account, ChartOfAccounts, GeneralLedger, JournalEntry,
                   format_money, money)
from .statements import account_line

CASH_KEYWORDS = ("cash", "bank")
CASH_LINE = "Financial assets — cash and cash equivalents"


def _is_cash_account(chart: ChartOfAccounts, code: str) -> bool:
    """Cash and cash equivalents: an asset grouped as such, or named
    cash/bank inside a general current-assets group. Bank charges, bank
    loans and long-term deposits are not cash."""
    account = chart.get(code)
    if account.account_type != "asset":
        return False
    line = account_line(account)
    return line == CASH_LINE or (
        line in ("Other current assets", None)
        and any(word in account.name.lower() for word in CASH_KEYWORDS))


FINANCING_LINES = {
    "Equity share capital", "Other equity", "Finance costs",
    "Financial liabilities — borrowings (non-current)",
    "Financial liabilities — borrowings (current)",
    "Lease liabilities (non-current)", "Lease liabilities (current)"}
INVESTING_LINES = {
    "Property, plant and equipment", "Right-of-use assets",
    "Capital work-in-progress", "Investment property", "Goodwill",
    "Intangible assets", "Financial assets — investments",
    "Financial assets — loans", "Other non-current assets",
    "Financial assets — investments (current)",
    "Financial assets — loans (current)",
    "Financial assets — bank balances other than cash"}


def cash_flow_category(account: Account) -> str:
    """Ind AS 7 / AS 3 activity for the non-cash side of a cash entry."""
    line = account_line(account)
    if line in FINANCING_LINES or account.account_type == "equity":
        return "financing"
    if line in INVESTING_LINES:
        return "investing"
    return "operating"


def cash_movements(chart: ChartOfAccounts,
                   entries: list[JournalEntry]) -> list[dict]:
    """Every cash movement split by the accounts on its other side, so a
    mixed entry (loan principal plus interest) lands in the right places
    and the items always add up to the change in cash."""
    items = []
    for entry in sorted(entries, key=lambda e: e.entry_date):
        if not any(_is_cash_account(chart, line.account_code)
                   for line in entry.lines):
            continue
        for line in entry.lines:
            if _is_cash_account(chart, line.account_code):
                continue
            account = chart.get(line.account_code)
            items.append({
                "date": entry.entry_date.isoformat(),
                "entry_id": entry.entry_id,
                "narration": line.narration or entry.narration,
                "category": cash_flow_category(account),
                "account": account,
                "amount": line.credit - line.debit,
            })
    return items


def monthly_profit_and_loss(
    chart: ChartOfAccounts, entries: list[JournalEntry]
) -> list[dict]:
    """Revenue, expenses, and profit per calendar month (YYYY-MM),
    with a group breakdown and month-on-month revenue growth."""
    months: dict[str, dict] = {}
    for entry in sorted(entries, key=lambda e: e.entry_date):
        key = entry.entry_date.strftime("%Y-%m")
        bucket = months.setdefault(key, {
            "month": key,
            "revenue_by_group": defaultdict(lambda: ZERO),
            "expenses_by_group": defaultdict(lambda: ZERO),
        })
        for line in entry.lines:
            account = chart.get(line.account_code)
            if account.account_type == "revenue":
                bucket["revenue_by_group"][account.reporting_group] += (
                    line.credit - line.debit
                )
            elif account.account_type == "expense":
                bucket["expenses_by_group"][account.reporting_group] += (
                    line.debit - line.credit
                )
    result, previous_revenue = [], None
    for key in sorted(months):
        bucket = months[key]
        revenue = sum(bucket["revenue_by_group"].values(), ZERO)
        expenses = sum(bucket["expenses_by_group"].values(), ZERO)
        growth = None
        if previous_revenue not in (None, ZERO):
            growth = Decimal(str(round(
                float((revenue - previous_revenue) / previous_revenue * 100), 2
            )))
        result.append({
            "month": key,
            "revenue": revenue,
            "expenses": expenses,
            "profit": revenue - expenses,
            "profit_margin_percent": (
                Decimal(str(round(float((revenue - expenses) / revenue * 100), 2)))
                if revenue else None
            ),
            "revenue_growth_percent": growth,
            "revenue_by_group": dict(bucket["revenue_by_group"]),
            "expenses_by_group": dict(bucket["expenses_by_group"]),
        })
        previous_revenue = revenue
    return result


def cash_flow_summary(
    chart: ChartOfAccounts,
    entries: list[JournalEntry],
    opening_cash: Decimal = ZERO,
) -> dict:
    """Direct-method summary of entries touching cash/bank, classified by
    the Schedule III line of the accounts on the other side."""
    flows = {"operating": ZERO, "investing": ZERO, "financing": ZERO}
    detail: list[dict] = []
    for item in cash_movements(chart, entries):
        flows[item["category"]] += item["amount"]
        detail.append({key: value for key, value in item.items()
                       if key != "account"})
    net = sum(flows.values(), ZERO)
    return {
        "operating": flows["operating"],
        "investing": flows["investing"],
        "financing": flows["financing"],
        "net_change": net,
        "opening_cash": money(opening_cash),
        "closing_cash": money(opening_cash) + net,
        "detail": detail,
    }


def kpi_pack(ledger: GeneralLedger, monthly: list[dict]) -> dict:
    """Headline KPIs from the ledger and monthly MIS."""
    pnl = ledger.profit_and_loss()
    sheet = ledger.balance_sheet()
    revenue = pnl["total_revenue"]
    def _is_non_current(account) -> bool:
        text = f"{account.reporting_group} {account.name}".lower()
        return any(word in text for word in (
            "non-current", "property", "plant", "equipment", "intangible",
            "capital work", "long-term", "deferred tax",
        ))

    current_assets = sum(
        (ledger.balance(a.code) for a in ledger.chart
         if a.account_type == "asset" and not _is_non_current(a)),
        ZERO,
    )
    current_liabilities = -sum(
        (ledger.balance(a.code) for a in ledger.chart
         if a.account_type == "liability" and not _is_non_current(a)),
        ZERO,
    )
    cash = sum(
        (ledger.balance(account.code) for account in ledger.chart
         if _is_cash_account(ledger.chart, account.code)),
        ZERO,
    )
    receivables = sum(
        (ledger.balance(account.code) for account in ledger.chart
         if account.account_type == "asset"
         and ("trade receivable" in account.name.lower()
              or account_line(account)
              == "Financial assets — trade receivables")),
        ZERO,
    )
    payables = -sum(
        (ledger.balance(account.code) for account in ledger.chart
         if account.account_type == "liability"
         and ("trade payable" in account.name.lower()
              or "trade payables" in (account_line(account) or "").lower())),
        ZERO,
    )

    def percent(numerator, denominator):
        if not denominator:
            return None
        return Decimal(str(round(float(numerator / denominator * 100), 2)))

    def ratio(numerator, denominator):
        if not denominator:
            return None
        return Decimal(str(round(float(numerator / denominator), 2)))

    return {
        "revenue": revenue,
        "profit": pnl["profit"],
        "profit_margin_percent": percent(pnl["profit"], revenue),
        "total_assets": sheet["total_assets"],
        "total_liabilities": sheet["total_liabilities"],
        "equity_including_profit": sheet["total_equity_including_profit"],
        "cash_and_bank": cash,
        "trade_receivables": receivables,
        "trade_payables": payables,
        "current_ratio": ratio(current_assets, current_liabilities),
        "debt_equity_ratio": ratio(
            sheet["total_liabilities"], sheet["total_equity_including_profit"]
        ),
        "return_on_equity_percent": percent(
            pnl["profit"], sheet["total_equity_including_profit"]
        ),
        "return_on_assets_percent": percent(pnl["profit"], sheet["total_assets"]),
        "months_reported": len(monthly),
        "latest_month": monthly[-1]["month"] if monthly else None,
        "latest_month_profit": monthly[-1]["profit"] if monthly else None,
    }


def mis_pack(
    chart: ChartOfAccounts,
    entries: list[JournalEntry],
    opening_cash: Decimal = ZERO,
) -> dict:
    """The full pack: trial balance, P&L, balance sheet, monthly MIS,
    cash-flow summary, and KPIs, from one set of journal entries."""
    ledger = GeneralLedger(chart)
    ledger.post_many(entries)
    monthly = monthly_profit_and_loss(chart, entries)
    return {
        "trial_balance": ledger.trial_balance(),
        "profit_and_loss": ledger.profit_and_loss(),
        "balance_sheet": ledger.balance_sheet(),
        "monthly_mis": monthly,
        "cash_flow": cash_flow_summary(chart, entries, opening_cash),
        "kpis": kpi_pack(ledger, monthly),
    }


# ------------------------------------------------------------- HTML output

def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _bar_chart(monthly: list[dict]) -> str:
    if not monthly:
        return ""
    peak = max(
        (max(abs(float(m["revenue"])), abs(float(m["expenses"])))
         for m in monthly),
        default=1,
    ) or 1
    bars = []
    for month in monthly:
        revenue_h = abs(float(month["revenue"])) / peak * 120
        expense_h = abs(float(month["expenses"])) / peak * 120
        bars.append(
            f'<div class="bar-group" title="{html.escape(month["month"])}">'
            f'<div class="bar revenue" style="height:{revenue_h:.0f}px"></div>'
            f'<div class="bar expense" style="height:{expense_h:.0f}px"></div>'
            f'<span>{html.escape(month["month"])}</span></div>'
        )
    return (
        '<div class="chart">' + "".join(bars) + "</div>"
        '<p class="legend"><span class="swatch revenue"></span>Revenue '
        '<span class="swatch expense"></span>Expenses</p>'
    )


def render_html_dashboard(pack: dict, company: str = "Company") -> str:
    """A single self-contained HTML file: no scripts, no external assets,
    safe to email or open offline."""
    kpis = pack["kpis"]
    cards = [
        ("Revenue", format_money(kpis["revenue"])),
        ("Profit", format_money(kpis["profit"])),
        ("Profit margin", f'{kpis["profit_margin_percent"]}%'
         if kpis["profit_margin_percent"] is not None else "—"),
        ("Cash & bank", format_money(kpis["cash_and_bank"])),
        ("Receivables", format_money(kpis["trade_receivables"])),
        ("Payables", format_money(kpis["trade_payables"])),
        ("Current ratio", str(kpis["current_ratio"] or "—")),
        ("Debt / equity", str(kpis["debt_equity_ratio"] or "—")),
        ("ROE", f'{kpis["return_on_equity_percent"]}%'
         if kpis["return_on_equity_percent"] is not None else "—"),
        ("ROA", f'{kpis["return_on_assets_percent"]}%'
         if kpis["return_on_assets_percent"] is not None else "—"),
    ]
    card_html = "".join(
        f'<div class="card"><div class="card-label">{html.escape(label)}</div>'
        f'<div class="card-value">{html.escape(value)}</div></div>'
        for label, value in cards
    )
    monthly_rows = [[
        m["month"], format_money(m["revenue"]), format_money(m["expenses"]),
        format_money(m["profit"]),
        f'{m["profit_margin_percent"]}%' if m["profit_margin_percent"] is not None else "—",
        f'{m["revenue_growth_percent"]}%' if m["revenue_growth_percent"] is not None else "—",
    ] for m in pack["monthly_mis"]]
    pnl = pack["profit_and_loss"]
    pnl_rows = (
        [[group, format_money(amount)] for group, amount in pnl["revenue"].items()]
        + [[group, f'({format_money(amount)})']
           for group, amount in pnl["expenses"].items()]
        + [["Profit for the period", format_money(pnl["profit"])]]
    )
    sheet = pack["balance_sheet"]
    bs_rows = (
        [[group, format_money(amount)] for group, amount in sheet["assets"].items()]
        + [["Total assets", format_money(sheet["total_assets"])]]
        + [[group, format_money(amount)]
           for group, amount in sheet["liabilities"].items()]
        + [["Equity including profit",
            format_money(sheet["total_equity_including_profit"])],
           ["Balanced", "Yes" if sheet["balanced"] else "NO — investigate"]]
    )
    cash = pack["cash_flow"]
    cash_rows = [
        ["Operating activities", format_money(cash["operating"])],
        ["Investing activities", format_money(cash["investing"])],
        ["Financing activities", format_money(cash["financing"])],
        ["Net change in cash", format_money(cash["net_change"])],
        ["Opening cash", format_money(cash["opening_cash"])],
        ["Closing cash", format_money(cash["closing_cash"])],
    ]
    tb_rows = [[
        row["account_code"], row["account_name"], row["reporting_group"],
        format_money(row["debit"]), format_money(row["credit"]),
    ] for row in pack["trial_balance"]]

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(company)} — MIS Dashboard</title>
<style>
body{{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;
background:#f4f6fa;color:#1a2332}}
main{{max-width:1100px;margin:0 auto;padding:28px 20px 48px}}
h1{{color:#1f3864;margin:0 0 4px}} h2{{color:#1f3864;margin:34px 0 10px}}
.sub{{color:#5a6a82;margin:0 0 22px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.card{{background:#fff;border-radius:12px;padding:16px;box-shadow:0 1px 4px rgba(31,56,100,.10)}}
.card-label{{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#5a6a82}}
.card-value{{font-size:22px;font-weight:700;color:#1f3864;margin-top:6px}}
table{{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden;
box-shadow:0 1px 4px rgba(31,56,100,.10)}}
th{{background:#1f3864;color:#fff;text-align:left;padding:10px 12px;font-size:13px}}
td{{padding:9px 12px;border-top:1px solid #e4eaf2;font-size:14px}}
td:not(:first-child){{text-align:right;font-variant-numeric:tabular-nums}}
.chart{{display:flex;align-items:flex-end;gap:26px;background:#fff;border-radius:12px;
padding:22px;box-shadow:0 1px 4px rgba(31,56,100,.10);min-height:160px}}
.bar-group{{display:flex;align-items:flex-end;gap:4px;position:relative;padding-bottom:22px}}
.bar{{width:26px;border-radius:4px 4px 0 0}}
.bar.revenue,.swatch.revenue{{background:#2e7d4f}} .bar.expense,.swatch.expense{{background:#c0392b}}
.bar-group span{{position:absolute;bottom:0;left:0;font-size:12px;color:#5a6a82}}
.legend{{color:#5a6a82;font-size:13px}} .swatch{{display:inline-block;width:12px;height:12px;
border-radius:3px;margin:0 5px 0 14px;vertical-align:-1px}}
footer{{margin-top:40px;color:#5a6a82;font-size:13px}}
</style></head><body><main>
<h1>{html.escape(company)}</h1>
<p class="sub">Monthly MIS, financial statements, cash flow and KPIs — generated by Open Ledger Toolkit</p>
<div class="cards">{card_html}</div>
<h2>Monthly performance</h2>
{_bar_chart(pack["monthly_mis"])}
{_table(["Month", "Revenue", "Expenses", "Profit", "Margin", "Revenue growth"], monthly_rows)}
<h2>Profit and loss</h2>
{_table(["Particulars", "Amount"], pnl_rows)}
<h2>Balance sheet</h2>
{_table(["Particulars", "Amount"], bs_rows)}
<h2>Cash flow summary</h2>
{_table(["Particulars", "Amount"], cash_rows)}
<h2>Trial balance</h2>
{_table(["Code", "Account", "Reporting group", "Debit", "Credit"], tb_rows)}
<footer>Cash-flow classification is heuristic (counterparty account type) — review before statutory use.
Generated offline; no data left this machine.</footer>
</main></body></html>
"""
