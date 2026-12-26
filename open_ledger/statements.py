"""Schedule III financial statements with comparatives.

Maps reporting groups from the ledger into the Schedule III (Companies
Act, 2013) balance-sheet and profit-and-loss structure for Division I
(AS), Division II (Ind AS), and Division III (NBFC, Ind AS) — starter
presentation scaffolding, not a substitute for the preparer's judgement
on classification, notes, and disclosures.

Custom mapping: pass {reporting_group: schedule_iii_line} to override
the defaults. Unmapped groups are reported, never silently dropped.
"""

from __future__ import annotations

import html
from decimal import Decimal

from .core import ZERO, Account, GeneralLedger, format_money

# Schedule III line -> section, in presentation order (Division II shape).
BALANCE_SHEET_STRUCTURE = [
    ("ASSETS", None),
    ("Non-current assets", None),
    ("Property, plant and equipment", "Non-current assets"),
    ("Right-of-use assets", "Non-current assets"),
    ("Capital work-in-progress", "Non-current assets"),
    ("Investment property", "Non-current assets"),
    ("Goodwill", "Non-current assets"),
    ("Intangible assets", "Non-current assets"),
    ("Financial assets — investments", "Non-current assets"),
    ("Financial assets — loans", "Non-current assets"),
    ("Deferred tax assets (net)", "Non-current assets"),
    ("Other non-current assets", "Non-current assets"),
    ("Current assets", None),
    ("Inventories", "Current assets"),
    ("Financial assets — investments (current)", "Current assets"),
    ("Financial assets — trade receivables", "Current assets"),
    ("Financial assets — cash and cash equivalents", "Current assets"),
    ("Financial assets — bank balances other than cash", "Current assets"),
    ("Financial assets — loans (current)", "Current assets"),
    ("Current tax assets (net)", "Current assets"),
    ("Other current assets", "Current assets"),
    ("EQUITY AND LIABILITIES", None),
    ("Equity", None),
    ("Equity share capital", "Equity"),
    ("Other equity", "Equity"),
    ("Non-current liabilities", None),
    ("Financial liabilities — borrowings (non-current)", "Non-current liabilities"),
    ("Lease liabilities (non-current)", "Non-current liabilities"),
    ("Provisions (non-current)", "Non-current liabilities"),
    ("Deferred tax liabilities (net)", "Non-current liabilities"),
    ("Other non-current liabilities", "Non-current liabilities"),
    ("Current liabilities", None),
    ("Financial liabilities — borrowings (current)", "Current liabilities"),
    ("Lease liabilities (current)", "Current liabilities"),
    ("Trade payables — micro and small enterprises", "Current liabilities"),
    ("Financial liabilities — trade payables", "Current liabilities"),
    ("Other financial liabilities", "Current liabilities"),
    ("Other current liabilities", "Current liabilities"),
    ("Provisions (current)", "Current liabilities"),
    ("Current tax liabilities (net)", "Current liabilities"),
]

PL_STRUCTURE = [
    "Revenue from operations",
    "Other income",
    "Total income",
    "Cost of materials consumed",
    "Purchases of stock-in-trade",
    "Changes in inventories",
    "Employee benefits expense",
    "Finance costs",
    "Depreciation and amortisation expense",
    "Other expenses",
    "Total expenses",
    "Profit before exceptional items and tax",
    "Exceptional items",
    "Profit before tax",
    "Tax expense",
    "Profit for the period",
    "Other comprehensive income",
    "Total comprehensive income",
]

# Default reporting-group -> Schedule III line guesses (case-insensitive,
# substring match, first hit wins). Override with an explicit mapping.
DEFAULT_GROUP_MAP = [
    ("deferred tax asset", "Deferred tax assets (net)"),
    ("deferred tax liabilit", "Deferred tax liabilities (net)"),
    ("current tax asset", "Current tax assets (net)"),
    ("current tax liabilit", "Current tax liabilities (net)"),
    ("other than cash", "Financial assets — bank balances other than cash"),
    ("right-of-use", "Right-of-use assets"),
    ("investment property", "Investment property"),
    ("goodwill", "Goodwill"),
    ("non-current lease liabilit", "Lease liabilities (non-current)"),
    ("lease liabilit", "Lease liabilities (current)"),
    ("capital work", "Capital work-in-progress"),
    ("intangible", "Intangible assets"),
    ("property", "Property, plant and equipment"),
    ("plant", "Property, plant and equipment"),
    ("equipment", "Property, plant and equipment"),
    ("non-current assets", "Other non-current assets"),
    ("inventor", "Inventories"),
    ("receivable", "Financial assets — trade receivables"),
    ("cash", "Financial assets — cash and cash equivalents"),
    ("bank", "Financial assets — cash and cash equivalents"),
    ("current assets", "Other current assets"),
    ("share capital", "Equity share capital"),
    ("retained", "Other equity"),
    ("reserves", "Other equity"),
    ("equity", "Other equity"),
    ("long-term borrowing", "Financial liabilities — borrowings (non-current)"),
    ("short-term borrowing", "Financial liabilities — borrowings (current)"),
    ("non-current liabilities", "Other non-current liabilities"),
    ("payable", "Financial liabilities — trade payables"),
    ("statutory", "Other current liabilities"),
    ("current liabilities", "Other current liabilities"),
    ("revenue", "Revenue from operations"),
    ("other income", "Other income"),
    ("material", "Cost of materials consumed"),
    ("employee", "Employee benefits expense"),
    ("finance cost", "Finance costs"),
    ("depreciation", "Depreciation and amortisation expense"),
    ("tax", "Tax expense"),
    ("expense", "Other expenses"),
]

DIVISION_TITLES = {
    1: "Schedule III, Division I (Accounting Standards)",
    2: "Schedule III, Division II (Ind AS)",
    3: "Schedule III, Division III (NBFC, Ind AS)",
}


BALANCE_SHEET_SECTIONS = {
    line: section for line, section in BALANCE_SHEET_STRUCTURE if section}
ASSET_LINES = {line for line, section in BALANCE_SHEET_SECTIONS.items()
               if section.endswith("assets")}
PL_TOTAL_LINES = {
    "Total income", "Total expenses", "Profit for the period",
    "Profit before exceptional items and tax", "Profit before tax",
    "Total comprehensive income"}
PL_LINES = [line for line in PL_STRUCTURE if line not in PL_TOTAL_LINES]
# Lines presented with income positive; every other line is a cost.
INCOME_LINES = {"Revenue from operations", "Other income",
                "Other comprehensive income"}


def _map_group(group: str, mapping: dict[str, str] | None) -> str | None:
    if mapping and group in mapping:
        return mapping[group]
    lowered = group.lower()
    for line in (*BALANCE_SHEET_SECTIONS, *PL_LINES):
        if lowered == line.lower():
            return line
    for needle, line in DEFAULT_GROUP_MAP:
        if needle in lowered:
            return line
    return None


def account_line(account: Account,
                 mapping: dict[str, str] | None = None) -> str | None:
    """The Schedule III line an account is presented on, or None when its
    group maps to nothing on the statement it belongs to."""
    line = _map_group(account.reporting_group, mapping)
    if account.account_type in ("revenue", "expense"):
        return line if line in PL_LINES else None
    return line if line in BALANCE_SHEET_SECTIONS else None


def presented_amount(line: str, balance: Decimal) -> Decimal:
    """Signed ledger balance (debit positive) as shown on a line. The
    line decides the sign, so an account on the "wrong" side reduces
    its line and the statements still tie to the ledger."""
    debit_side = (line in ASSET_LINES
                  or (line in PL_LINES and line not in INCOME_LINES))
    return balance if debit_side else -balance


def _line_amounts(ledger: GeneralLedger, mapping: dict[str, str] | None,
                  account_types: set[str]) -> tuple[dict, dict]:
    amounts: dict[str, Decimal] = {}
    unmapped: dict[str, Decimal] = {}
    for account in ledger.chart:
        balance = ledger.balance(account.code)
        if account.account_type not in account_types or not balance:
            continue
        line = account_line(account, mapping)
        if line is None:
            group = account.reporting_group
            unmapped[group] = unmapped.get(group, ZERO) + (
                balance if account.debit_normal else -balance)
            if account.account_type in ("revenue", "expense"):
                line = ("Other income" if account.account_type == "revenue"
                        else "Other expenses")
            else:
                continue
        amounts[line] = amounts.get(line, ZERO) + presented_amount(
            line, balance)
    return amounts, unmapped


def schedule_iii_balance_sheet(
    ledger: GeneralLedger,
    mapping: dict[str, str] | None = None,
    division: int = 2,
) -> dict:
    line_amounts, unmapped = _line_amounts(
        ledger, mapping, {"asset", "liability", "equity"})
    # Current-year profit belongs in Other equity.
    profit = ledger.profit_and_loss()["profit"]
    line_amounts["Other equity"] = line_amounts.get("Other equity", ZERO) + profit

    rows, section_totals = [], {}
    for line, section in BALANCE_SHEET_STRUCTURE:
        if section is None:
            rows.append({"line": line, "amount": None, "heading": True})
            continue
        amount = line_amounts.get(line, ZERO)
        rows.append({"line": line, "amount": amount, "heading": False,
                     "section": section})
        section_totals[section] = section_totals.get(section, ZERO) + amount
    total_assets = (section_totals.get("Non-current assets", ZERO)
                    + section_totals.get("Current assets", ZERO))
    total_equity_liabilities = sum(
        section_totals.get(s, ZERO) for s in (
            "Equity", "Non-current liabilities", "Current liabilities")
    )
    return {
        "division": division,
        "title": DIVISION_TITLES.get(division, DIVISION_TITLES[2]),
        "rows": rows,
        "section_totals": section_totals,
        "total_assets": total_assets,
        "total_equity_and_liabilities": total_equity_liabilities,
        "balanced": total_assets == total_equity_liabilities,
        "unmapped_groups": unmapped,
    }


def schedule_iii_profit_and_loss(
    ledger: GeneralLedger,
    mapping: dict[str, str] | None = None,
    shares_outstanding: Decimal | None = None,
) -> dict:
    line_amounts, unmapped = _line_amounts(
        ledger, mapping, {"revenue", "expense"})
    total_income = (line_amounts.get("Revenue from operations", ZERO)
                    + line_amounts.get("Other income", ZERO))
    expense_lines = PL_STRUCTURE[PL_STRUCTURE.index("Total income") + 1:
                                 PL_STRUCTURE.index("Total expenses")]
    total_expenses = sum((line_amounts.get(l, ZERO) for l in expense_lines), ZERO)
    before_exceptional = total_income - total_expenses
    profit_before_tax = before_exceptional - line_amounts.get(
        "Exceptional items", ZERO)
    profit = profit_before_tax - line_amounts.get("Tax expense", ZERO)
    oci = line_amounts.get("Other comprehensive income", ZERO)
    computed = {
        "Total income": total_income,
        "Total expenses": total_expenses,
        "Profit before exceptional items and tax": before_exceptional,
        "Profit before tax": profit_before_tax,
        "Profit for the period": profit,
        "Total comprehensive income": profit + oci,
    }
    rows = [{
        "line": line,
        "amount": computed.get(line, line_amounts.get(line, ZERO)),
        "total": line in computed,
    } for line in PL_STRUCTURE]
    result = {
        "rows": rows,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "profit_before_tax": profit_before_tax,
        "profit_for_period": profit,
        "unmapped_groups": unmapped,
    }
    if shares_outstanding:
        result["basic_eps"] = Decimal(str(round(
            float(profit / Decimal(str(shares_outstanding))), 2)))
    return result


def comparative_rows(
    current_rows: list[dict], previous_rows: list[dict]
) -> list[dict]:
    """Merge two statement row lists into comparative rows with
    variance amount and percent. Headings pass through."""
    previous = {row["line"]: row.get("amount") for row in previous_rows}
    merged = []
    for row in current_rows:
        if row.get("heading"):
            merged.append({**row, "previous": None, "variance": None,
                           "variance_percent": None})
            continue
        current = row.get("amount") or ZERO
        prior = previous.get(row["line"]) or ZERO
        variance = current - prior
        merged.append({
            **row,
            "previous": prior,
            "variance": variance,
            "variance_percent": (
                Decimal(str(round(float(variance / prior * 100), 2)))
                if prior else None
            ),
        })
    return merged


def financial_statements(
    current: GeneralLedger,
    previous: GeneralLedger | None = None,
    mapping: dict[str, str] | None = None,
    division: int = 2,
    shares_outstanding: Decimal | None = None,
) -> dict:
    """Balance sheet + P&L in Schedule III format, comparative when a
    previous-period ledger is supplied."""
    balance_sheet = schedule_iii_balance_sheet(current, mapping, division)
    profit_and_loss = schedule_iii_profit_and_loss(
        current, mapping, shares_outstanding)
    result = {"balance_sheet": balance_sheet, "profit_and_loss": profit_and_loss}
    if previous is not None:
        prev_bs = schedule_iii_balance_sheet(previous, mapping, division)
        prev_pl = schedule_iii_profit_and_loss(previous, mapping)
        balance_sheet["comparative_rows"] = comparative_rows(
            balance_sheet["rows"], prev_bs["rows"])
        profit_and_loss["comparative_rows"] = comparative_rows(
            profit_and_loss["rows"], prev_pl["rows"])
        result["previous_balance_sheet"] = prev_bs
        result["previous_profit_and_loss"] = prev_pl
    return result


def render_statements_text(statements: dict, company: str = "Company") -> str:
    lines = [company, statements["balance_sheet"]["title"], "",
             "BALANCE SHEET"]
    bs = statements["balance_sheet"]
    rows = bs.get("comparative_rows", bs["rows"])
    comparative = "comparative_rows" in bs
    for row in rows:
        if row.get("heading"):
            lines.append(f"\n{row['line']}")
        elif row["amount"] or (comparative and row.get("previous")):
            text = f"  {row['line']:<58} {format_money(row['amount']):>16}"
            if comparative:
                text += f"  {format_money(row['previous']):>16}"
                if row["variance_percent"] is not None:
                    text += f"  {row['variance_percent']:+.2f}%"
            lines.append(text)
    lines.append(f"\n  {'TOTAL ASSETS':<58} {format_money(bs['total_assets']):>16}")
    lines.append(
        f"  {'TOTAL EQUITY AND LIABILITIES':<58} "
        f"{format_money(bs['total_equity_and_liabilities']):>16}")
    lines.append(f"  Balanced: {'YES' if bs['balanced'] else 'NO'}")
    if bs["unmapped_groups"]:
        lines.append(f"  Unmapped groups (map them explicitly): "
                     f"{', '.join(bs['unmapped_groups'])}")

    lines += ["", "STATEMENT OF PROFIT AND LOSS"]
    pl = statements["profit_and_loss"]
    rows = pl.get("comparative_rows", pl["rows"])
    comparative = "comparative_rows" in pl
    for row in rows:
        if row["amount"] or row.get("total") or (
                comparative and row.get("previous")):
            text = f"  {row['line']:<58} {format_money(row['amount']):>16}"
            if comparative:
                text += f"  {format_money(row['previous']):>16}"
                if row["variance_percent"] is not None:
                    text += f"  {row['variance_percent']:+.2f}%"
            lines.append(text)
    if "basic_eps" in pl:
        lines.append(f"  {'Basic EPS (₹)':<58} {pl['basic_eps']:>16}")
    return "\n".join(lines)


def render_statements_html(statements: dict, company: str = "Company") -> str:
    text = html.escape(render_statements_text(statements, company))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{html.escape(company)} — Financial Statements</title>
<style>body{{font-family:system-ui,sans-serif;background:#f4f6fa;margin:0}}
main{{max-width:900px;margin:0 auto;padding:28px 20px}}
pre{{background:#fff;border-radius:12px;padding:24px;overflow-x:auto;
box-shadow:0 1px 4px rgba(31,56,100,.10);font-size:14px;line-height:1.55}}
</style></head><body><main><pre>{text}</pre></main></body></html>
"""
