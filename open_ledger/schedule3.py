"""Complete Schedule III pack for a period, built from journal entries.

Balance sheet, statement of profit and loss, statement of changes in
equity, cash flow statement (indirect method, with the cash entries
behind each figure), and notes to accounts with comparatives. Every
figure carries the accounts behind it, so a reader can go from a
statement line to its note, to the account ledger, to the voucher.

This prepares the statements from the books. Classification, policies
and narrative disclosures remain the preparer's responsibility.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from .core import (ZERO, Account, ChartOfAccounts, GeneralLedger,
                   JournalEntry, JournalLine, money)
from .ratios import compute_ratios
from .reporting import _is_cash_account, cash_flow_category, cash_movements
from .statements import (BALANCE_SHEET_SECTIONS, DIVISION_TITLES,
                         account_line, presented_amount)
from .subledger import Subledger

BROUGHT_FORWARD = "B/F"

FA = "Financial assets — "
FL = "Financial liabilities — "
PPE = "Property, plant and equipment"
CASH = FA + "cash and cash equivalents"
RECEIVABLES = FA + "trade receivables"
PAYABLES = FL + "trade payables"
PAYABLES_MSME = "Trade payables — micro and small enterprises"

# (part, [(section, [(label printed, [lines it adds up])])])
LAYOUT_IND_AS = [
    ("ASSETS", [
        ("Non-current assets", [
            (PPE, [PPE]),
            ("Right-of-use assets", ["Right-of-use assets"]),
            ("Capital work-in-progress", ["Capital work-in-progress"]),
            ("Investment property", ["Investment property"]),
            ("Goodwill", ["Goodwill"]),
            ("Other intangible assets", ["Intangible assets"]),
            ("Financial assets: Investments", [FA + "investments"]),
            ("Financial assets: Loans", [FA + "loans"]),
            ("Deferred tax assets (net)", ["Deferred tax assets (net)"]),
            ("Other non-current assets", ["Other non-current assets"]),
        ]),
        ("Current assets", [
            ("Inventories", ["Inventories"]),
            ("Financial assets: Investments",
             [FA + "investments (current)"]),
            ("Financial assets: Trade receivables", [RECEIVABLES]),
            ("Financial assets: Cash and cash equivalents", [CASH]),
            ("Financial assets: Bank balances other than above",
             [FA + "bank balances other than cash"]),
            ("Financial assets: Loans", [FA + "loans (current)"]),
            ("Current tax assets (net)", ["Current tax assets (net)"]),
            ("Other current assets", ["Other current assets"]),
        ]),
    ]),
    ("EQUITY AND LIABILITIES", [
        ("Equity", [
            ("Equity share capital", ["Equity share capital"]),
            ("Other equity", ["Other equity"]),
        ]),
        ("Non-current liabilities", [
            ("Financial liabilities: Borrowings",
             [FL + "borrowings (non-current)"]),
            ("Financial liabilities: Lease liabilities",
             ["Lease liabilities (non-current)"]),
            ("Provisions", ["Provisions (non-current)"]),
            ("Deferred tax liabilities (net)",
             ["Deferred tax liabilities (net)"]),
            ("Other non-current liabilities",
             ["Other non-current liabilities"]),
        ]),
        ("Current liabilities", [
            ("Financial liabilities: Borrowings",
             [FL + "borrowings (current)"]),
            ("Financial liabilities: Lease liabilities",
             ["Lease liabilities (current)"]),
            ("Trade payables: total outstanding dues of micro and small "
             "enterprises", [PAYABLES_MSME]),
            ("Trade payables: total outstanding dues of creditors other "
             "than micro and small enterprises", [PAYABLES]),
            ("Other financial liabilities", ["Other financial liabilities"]),
            ("Other current liabilities", ["Other current liabilities"]),
            ("Provisions", ["Provisions (current)"]),
            ("Current tax liabilities (net)",
             ["Current tax liabilities (net)"]),
        ]),
    ]),
]
LAYOUT_INDIAN_GAAP = [
    ("EQUITY AND LIABILITIES", [
        ("Shareholders' funds", [
            ("Share capital", ["Equity share capital"]),
            ("Reserves and surplus", ["Other equity"]),
        ]),
        ("Non-current liabilities", [
            ("Long-term borrowings", [FL + "borrowings (non-current)"]),
            ("Deferred tax liabilities (net)",
             ["Deferred tax liabilities (net)"]),
            ("Other long-term liabilities",
             ["Other non-current liabilities",
              "Lease liabilities (non-current)"]),
            ("Long-term provisions", ["Provisions (non-current)"]),
        ]),
        ("Current liabilities", [
            ("Short-term borrowings", [FL + "borrowings (current)"]),
            ("Trade payables: total outstanding dues of micro and small "
             "enterprises", [PAYABLES_MSME]),
            ("Trade payables: total outstanding dues of creditors other "
             "than micro and small enterprises", [PAYABLES]),
            ("Other current liabilities",
             ["Other financial liabilities", "Other current liabilities",
              "Lease liabilities (current)"]),
            ("Short-term provisions",
             ["Provisions (current)", "Current tax liabilities (net)"]),
        ]),
    ]),
    ("ASSETS", [
        ("Non-current assets", [
            (PPE, [PPE, "Right-of-use assets"]),
            ("Intangible assets", ["Intangible assets", "Goodwill"]),
            ("Capital work-in-progress", ["Capital work-in-progress"]),
            ("Non-current investments",
             [FA + "investments", "Investment property"]),
            ("Deferred tax assets (net)", ["Deferred tax assets (net)"]),
            ("Long-term loans and advances", [FA + "loans"]),
            ("Other non-current assets", ["Other non-current assets"]),
        ]),
        ("Current assets", [
            ("Current investments", [FA + "investments (current)"]),
            ("Inventories", ["Inventories"]),
            ("Trade receivables", [RECEIVABLES]),
            ("Cash and cash equivalents",
             [CASH, FA + "bank balances other than cash"]),
            ("Short-term loans and advances",
             [FA + "loans (current)", "Current tax assets (net)"]),
            ("Other current assets", ["Other current assets"]),
        ]),
    ]),
]
EXPENSES = [
    "Cost of materials consumed", "Purchases of stock-in-trade",
    "Changes in inventories", "Employee benefits expense", "Finance costs",
    "Depreciation and amortisation expense", "Other expenses"]
FIXED_ASSET_LINES = {
    PPE, "Right-of-use assets", "Capital work-in-progress",
    "Investment property", "Goodwill", "Intangible assets"}
TAX_LINES = {
    "Tax expense", "Current tax assets (net)",
    "Current tax liabilities (net)", "Deferred tax assets (net)",
    "Deferred tax liabilities (net)"}
DEBT_LINES = {FL + "borrowings (non-current)", FL + "borrowings (current)"}

TEXT_NOTES = {
    "corporate_information": (
        "Corporate information",
        ""),
    "accounting_policies": (
        "Basis of preparation and significant accounting policies",
        ""),
    "contingent_liabilities": (
        "Contingent liabilities and commitments", ""),
    "related_parties": ("Related party disclosures", ""),
    "other_statutory": ("Other statutory information", ""),
}


# ------------------------------------------------------------------ periods

def financial_year(day: date) -> tuple[date, date]:
    """The Indian financial year (April to March) containing a date."""
    start = day.year if day.month >= 4 else day.year - 1
    return date(start, 4, 1), date(start + 1, 3, 31)


def previous_period(start: date, end: date) -> tuple[date, date]:
    """The same period one year earlier."""
    def back(day: date) -> date:
        next_day = day + timedelta(days=1)
        if next_day.day == 1:  # month end stays month end (February)
            return date(next_day.year - 1, next_day.month,
                        1) - timedelta(days=1)
        return date(day.year - 1, day.month, min(day.day, 28)
                    if day.month == 2 else day.day)
    return back(start), back(end)


def period_ledger(chart: ChartOfAccounts, entries: list[JournalEntry],
                  start: date, end: date) -> GeneralLedger:
    """Balances at `end` with income and expenses of this period only:
    profit earned before `start` is carried to equity as a surplus
    brought forward, which is what a year-end closing entry would do."""
    accounts = [replace(account, is_active=True) for account in chart]
    accounts.append(Account(BROUGHT_FORWARD, "Surplus brought forward",
                            "equity", "Other equity"))
    full = ChartOfAccounts(accounts)
    before = GeneralLedger(full)
    before.post_many([e for e in entries if e.entry_date < start])
    ledger = GeneralLedger(full)
    ledger.post_many([e for e in entries if e.entry_date <= end])
    lines, surplus = [], ZERO
    for account in full:
        balance = before.balance(account.code)
        if account.account_type in ("revenue", "expense") and balance:
            surplus -= balance
            lines.append(JournalLine(
                account.code, debit=max(-balance, ZERO),
                credit=max(balance, ZERO)))
    if surplus:
        lines.append(JournalLine(
            BROUGHT_FORWARD, debit=max(-surplus, ZERO),
            credit=max(surplus, ZERO)))
    if lines:
        ledger.post(JournalEntry(
            BROUGHT_FORWARD, start, lines, "Surplus brought forward"))
    return ledger


class _Period:
    """Line and account amounts for one period."""

    def __init__(self, chart, entries, start, end, mapping=None):
        self.start, self.end = start, end
        self.entries = [e for e in entries if start <= e.entry_date <= end]
        self.has_books = any(e.entry_date <= end for e in entries)
        self.ledger = period_ledger(chart, entries, start, end)
        # Opening = closing of the day before, with that surplus closed off.
        day_before = start - timedelta(days=1)
        self.opening = period_ledger(chart, entries, start, day_before)
        self.accounts: dict[str, list[tuple[Account, Decimal]]] = {}
        self.unmapped: dict[str, Decimal] = {}
        for account in self.ledger.chart:
            balance = self.ledger.balance(account.code)
            line = account_line(account, mapping)
            if line is None:
                if balance:
                    group = account.reporting_group
                    self.unmapped[group] = (
                        self.unmapped.get(group, ZERO) + balance)
                if account.account_type == "revenue":
                    line = "Other income"
                elif account.account_type == "expense":
                    line = "Other expenses"
                else:
                    continue
            self.accounts.setdefault(line, []).append(
                (account, presented_amount(line, balance)))
        total = self.line
        self.revenue = total("Revenue from operations")
        self.income = self.revenue + total("Other income")
        self.expenses = sum((total(line) for line in EXPENSES), ZERO)
        self.before_exceptional = self.income - self.expenses
        self.before_tax = self.before_exceptional - total("Exceptional items")
        self.profit = self.before_tax - total("Tax expense")
        self.oci = total("Other comprehensive income")

    def line(self, line: str) -> Decimal:
        return sum((amount for _, amount in self.accounts.get(line, [])),
                   ZERO)

    def lines(self, lines) -> Decimal:
        """Lines as they stand on the balance sheet (profit included)."""
        total = sum((self.line(line) for line in lines), ZERO)
        if "Other equity" in lines:
            total += self.profit + self.oci
        return total

    def section(self, *sections: str) -> Decimal:
        return self.lines([line for line, section
                           in BALANCE_SHEET_SECTIONS.items()
                           if section in sections])

    def opening_line(self, line: str) -> Decimal:
        return sum((presented_amount(line, self.opening.balance(a.code))
                    for a, _ in self.accounts.get(line, [])), ZERO)


# ---------------------------------------------------------------- cash flow

def _cash_flow(period: _Period) -> dict:
    """Indirect method. Investing, financing and the change in cash come
    straight from cash entries. Operating starts from profit and is
    reconciled to the same cash, with non-cash investing and financing
    transactions shown on their own line, so the statement always ties
    to the bank and cash ledgers."""
    ledger, opening = period.ledger, period.opening
    chart = ledger.chart
    ids = {entry.entry_id for entry in period.entries}
    entries = [  # a voucher and its reversal in one period cancel out
        e for e in period.entries
        if not (f"REV-{e.entry_id}" in ids
                or (e.entry_id.startswith("REV-") and e.entry_id[4:] in ids))]
    movements = cash_movements(chart, entries)
    totals = {"operating": ZERO, "investing": ZERO, "financing": ZERO}
    grouped: dict[tuple, dict] = {}
    for item in movements:
        category, amount = item["category"], item["amount"]
        totals[category] += amount
        account = item["account"]
        line = account_line(account) or account.reporting_group
        name = line.removeprefix(FA).removeprefix(FL).split(" (")[0].lower()
        if line == "Finance costs":
            label = "Finance costs paid"
        elif category == "investing":
            label = ("Purchase of / additions to " if amount < 0
                     else "Proceeds from ") + name
        elif category == "financing":
            label = (("Repayment / reduction of " if amount < 0
                      else "Proceeds from ") + name)
        else:
            label = account.name
        row = grouped.setdefault((category, label), {
            "label": label, "amount": ZERO, "entries": []})
        row["amount"] += amount
        row["entries"].append({key: item[key] for key in (
            "date", "entry_id", "narration", "amount")})

    def rows(category):
        return [row for (cat, _), row in grouped.items()
                if cat == category and row["amount"]]

    adjustments = [
        {"label": "Depreciation and amortisation expense",
         "amount": period.line("Depreciation and amortisation expense"),
         "line": "Depreciation and amortisation expense"},
        {"label": "Finance costs", "amount": period.line("Finance costs"),
         "line": "Finance costs"},
    ]
    working_capital, tax = [], -period.line("Tax expense")
    for line, accounts in period.accounts.items():
        if line not in BALANCE_SHEET_SECTIONS:
            continue
        # Credit movement: positive releases cash, negative absorbs it.
        change = sum(
            (opening.balance(a.code) - ledger.balance(a.code)
             for a, _ in accounts
             if not _is_cash_account(chart, a.code)
             and cash_flow_category(a) == "operating"), ZERO)
        if line in TAX_LINES:
            tax += change
        elif change:
            asset = BALANCE_SHEET_SECTIONS[line].endswith("assets")
            name = line.removeprefix(FA).removeprefix(FL)
            word = ("Decrease" if (change > 0) == asset else "Increase")
            working_capital.append({
                "label": f"{word} in {name[0].lower() + name[1:]}",
                "amount": change, "line": line})
    before_wc = period.before_tax + sum(
        (row["amount"] for row in adjustments), ZERO)
    residual = (totals["operating"] - before_wc - tax
                - sum((row["amount"] for row in working_capital), ZERO))
    if residual:
        adjustments.append({
            "label": "Non-cash investing and financing items and accruals",
            "amount": residual, "line": None})
        before_wc += residual

    def cash_at(books):
        return sum((books.balance(a.code) for a in chart
                    if _is_cash_account(chart, a.code)), ZERO)
    opening_cash, closing_cash = cash_at(opening), cash_at(ledger)
    net = sum(totals.values(), ZERO)
    return {
        "profit_before_tax": period.before_tax,
        "adjustments": [row for row in adjustments if row["amount"]],
        "before_working_capital": before_wc,
        "working_capital": working_capital,
        "generated_from_operations": totals["operating"] - tax,
        "tax_paid": tax,
        "operating_direct": rows("operating"),
        "investing_rows": rows("investing"),
        "financing_rows": rows("financing"),
        **totals,
        "net_change": net,
        "opening_cash": opening_cash,
        "closing_cash": closing_cash,
        "reconciled": opening_cash + net == closing_cash,
    }


# -------------------------------------------------------- changes in equity

def _changes_in_equity(period: _Period) -> dict:
    result = {"share_capital": [], "other_equity": []}
    for key, line in (("share_capital", "Equity share capital"),
                      ("other_equity", "Other equity")):
        for account, closing in period.accounts.get(line, []):
            if account.code == BROUGHT_FORWARD:
                opening = closing
            else:
                opening = presented_amount(
                    line, period.opening.balance(account.code))
            if opening or closing:
                result[key].append({
                    "code": account.code, "name": account.name,
                    "opening": opening, "profit": ZERO, "oci": ZERO,
                    "other": closing - opening, "closing": closing})
    if period.profit or period.oci:
        result["other_equity"].append({
            "code": None, "name": "Surplus for the period",
            "opening": ZERO, "profit": period.profit, "oci": period.oci,
            "other": ZERO, "closing": period.profit + period.oci})
    return result


# ------------------------------------------------------------------- ageing

def schedule_iii_ageing(subledger: Subledger, journal: list[dict],
                        invoice_type: str, as_on: date) -> dict:
    """Trade receivable / payable ageing from the due date in the
    Schedule III buckets, at a past or present date. `journal` is the
    store's rows: payments after the date are added back."""
    buckets = (["Not due", "Less than 6 months", "6 months - 1 year",
                "1-2 years", "2-3 years", "More than 3 years"]
               if invoice_type == "sales" else
               ["Not due", "Less than 1 year", "1-2 years", "2-3 years",
                "More than 3 years"])
    limits = [0, 182, 365, 730, 1095] if invoice_type == "sales" \
        else [0, 365, 730, 1095]
    paid_later: dict[str, Decimal] = {}
    cancelled_on: dict[str, str] = {}
    reversed_ids = {row["reversal_of"]: row["date"] for row in journal
                    if row.get("reversal_of")}
    for row in journal:
        invoice_id = row.get("invoice_id")
        if not invoice_id:
            continue
        reversed_on = reversed_ids.get(row["entry_id"])
        if row.get("payment_amount"):
            amount = money(row["payment_amount"])
            paid_on_date = (row["date"] <= as_on.isoformat() and not (
                reversed_on and reversed_on <= as_on.isoformat()))
            counted_now = reversed_on is None
            paid_later[invoice_id] = paid_later.get(invoice_id, ZERO) + (
                (amount if counted_now else ZERO)
                - (amount if paid_on_date else ZERO))
        elif reversed_on:
            cancelled_on[invoice_id] = reversed_on
    rows: dict[tuple, dict] = {}
    for invoice in subledger.invoices.values():
        if (invoice.invoice_type != invoice_type
                or invoice.invoice_date > as_on):
            continue
        if (invoice.status == "cancelled" and cancelled_on.get(
                invoice.invoice_id, "") <= as_on.isoformat()):
            continue
        amount = (invoice.total - invoice.amount_paid
                  + paid_later.get(invoice.invoice_id, ZERO))
        if not amount:
            continue
        party = subledger.parties[invoice.party_id]
        row = rows.setdefault(party.party_id, {
            "party": party.name, "msme": party.msme,
            "buckets": [ZERO] * len(buckets), "total": ZERO})
        days = (as_on - (invoice.due_date or invoice.invoice_date)).days
        index = next((i for i, limit in enumerate(limits) if days <= limit),
                     len(limits))
        row["buckets"][index] += amount
        row["total"] += amount
    ordered = sorted(rows.values(), key=lambda row: row["party"].lower())
    return {
        "headings": buckets, "rows": ordered,
        "totals": [sum((row["buckets"][i] for row in ordered), ZERO)
                   for i in range(len(buckets))],
        "total": sum((row["total"] for row in ordered), ZERO)}


# ------------------------------------------------------------------- ratios

def ratio_inputs(period: _Period, cash_flow: dict,
                 shares: Decimal | None = None) -> dict:
    line = period.line
    interest = line("Finance costs")
    depreciation = line("Depreciation and amortisation expense")
    debt = sum((line(name) for name in DEBT_LINES), ZERO)
    equity = period.section("Equity")
    cogs = (line("Cost of materials consumed")
            + line("Purchases of stock-in-trade")
            + line("Changes in inventories"))
    long_debt = line(FL + "borrowings (non-current)")
    payables = line(PAYABLES) + line(PAYABLES_MSME)
    opening_equity = sum(
        (period.opening_line(name) for name in (
            "Equity share capital", "Other equity")), ZERO)

    def average(opening, closing):
        return (opening + closing) / 2 if opening else closing
    ebit = period.before_tax + interest
    inputs = {
        "revenue": period.revenue, "net_profit": period.profit,
        "current_assets": period.section("Current assets"),
        "current_liabilities": period.section("Current liabilities"),
        "inventory": line("Inventories"),
        "average_inventory": average(period.opening_line("Inventories"),
                                     line("Inventories")),
        "receivables": line(RECEIVABLES),
        "average_receivables": average(period.opening_line(RECEIVABLES),
                                       line(RECEIVABLES)),
        "payables": payables,
        "average_payables": average(
            period.opening_line(PAYABLES)
            + period.opening_line(PAYABLES_MSME), payables),
        "total_assets": period.section("Non-current assets",
                                       "Current assets"),
        "total_equity": equity,
        "average_equity": average(opening_equity, equity),
        "total_debt": debt, "long_term_debt": long_debt,
        "capital_employed": equity + long_debt,
        "total_liabilities": period.section("Non-current liabilities",
                                            "Current liabilities"),
        "ebit": ebit, "ebitda": ebit + depreciation,
        "operating_profit": ebit - line("Other income"),
        "interest": interest, "depreciation": depreciation,
        "cost_of_goods_sold": cogs or None,
        "gross_profit": period.revenue - cogs if cogs else None,
        "cash": line(CASH),
        "fixed_assets": sum((line(n) for n in FIXED_ASSET_LINES), ZERO),
        "operating_cash_flow": cash_flow["operating"],
        "capex": -sum(
            (item["amount"] for item in cash_movements(
                period.ledger.chart, period.entries)
             if account_line(item["account"]) in FIXED_ASSET_LINES
             and item["amount"] < 0), ZERO),
    }
    if shares:
        inputs["shares_outstanding"] = shares
    return inputs


# --------------------------------------------------------------------- pack

def build_pack(
    chart: ChartOfAccounts, entries: list[JournalEntry], start: date,
    end: date, *, division: int = 2, subledger: Subledger | None = None,
    journal: list[dict] | None = None, note_texts: dict | None = None,
    shares: Decimal | None = None, face_value: Decimal | None = None,
) -> dict:
    """The full set of statements and notes for start..end, compared
    with the same period a year earlier."""
    if end < start:
        raise ValueError("The period ends before it starts.")
    current = _Period(chart, entries, start, end)
    previous = _Period(chart, entries, *previous_period(start, end))
    texts = note_texts or {}
    cash = _cash_flow(current)
    previous_cash = _cash_flow(previous)
    notes: list[dict] = []
    note_of: dict[str, int] = {}

    def add_note(key: str, title: str, **content) -> int:
        notes.append({"no": len(notes) + 1, "key": key, "title": title,
                      "text": texts.get(key, ""), **content})
        return len(notes)

    def add_text_note(key: str) -> None:
        add_note(key, TEXT_NOTES[key][0], kind="text")

    def account_rows(lines) -> list[dict]:
        before = {a.code: amount for line in lines
                  for a, amount in previous.accounts.get(line, [])}
        rows = [{"code": a.code if a.code != BROUGHT_FORWARD else None,
                 "name": a.name, "current": amount,
                 "previous": before.get(a.code, ZERO)}
                for line in lines
                for a, amount in current.accounts.get(line, [])
                if amount or before.get(a.code)]
        if "Other equity" in lines:
            rows.append({"code": None, "name": "Surplus for the period",
                         "current": current.profit + current.oci,
                         "previous": previous.profit + previous.oci})
        return rows

    def line_note(label: str, lines: list[str], now, then) -> int | None:
        if not now and not then and not account_rows(lines):
            return None
        content = {"kind": "accounts", "rows": account_rows(lines),
                   "total": {"current": now, "previous": then}}
        if set(lines) & FIXED_ASSET_LINES:
            content["movement"] = [
                movement for line in lines
                for movement in _movement(current, line)]
        for line, kind in ((RECEIVABLES, "sales"), (PAYABLES, "purchase"),
                           (PAYABLES_MSME, "purchase")):
            if line in lines and subledger is not None:
                ageing = schedule_iii_ageing(
                    subledger, journal or [], kind, end)
                if kind == "purchase":
                    ageing = _only(ageing, line == PAYABLES_MSME)
                ageing["difference"] = now - ageing["total"]
                content["ageing"] = ageing
        if "Equity share capital" in lines:
            content["shares"] = {"shares": shares, "face_value": face_value}
        number = add_note(lines[0], label, **content)
        for line in lines:
            note_of[line] = number
        return number

    add_text_note("corporate_information")
    add_text_note("accounting_policies")

    # Balance sheet
    layout = LAYOUT_INDIAN_GAAP if division == 1 else LAYOUT_IND_AS
    sheet = []
    for part, sections in layout:
        sheet.append({"kind": "part", "label": part})
        part_now = part_then = ZERO
        for section, items in sections:
            sheet.append({"kind": "section", "label": section})
            total_now = total_then = ZERO
            for label, lines in items:
                now, then = current.lines(lines), previous.lines(lines)
                sheet.append({
                    "kind": "line", "label": label, "current": now,
                    "previous": then,
                    "note": line_note(label, lines, now, then)})
                total_now += now
                total_then += then
            sheet.append({"kind": "subtotal", "label": f"Total {section[0].lower()}{section[1:]}",
                          "current": total_now, "previous": total_then})
            part_now += total_now
            part_then += total_then
        sheet.append({"kind": "total", "label": f"TOTAL {part}",
                      "current": part_now, "previous": part_then})
    totals = [row for row in sheet if row["kind"] == "total"]

    # Profit and loss
    result = []

    def pl_line(label: str) -> None:
        now, then = current.line(label), previous.line(label)
        result.append({"kind": "line", "label": label, "current": now,
                       "previous": then,
                       "note": line_note(label, [label], now, then)})

    def pl_total(label: str, attribute: str) -> None:
        result.append({"kind": "subtotal", "label": label,
                       "current": getattr(current, attribute),
                       "previous": getattr(previous, attribute)})
    pl_line("Revenue from operations")
    pl_line("Other income")
    pl_total("Total income", "income")
    result.append({"kind": "section", "label": "Expenses"})
    for label in EXPENSES:
        pl_line(label)
    pl_total("Total expenses", "expenses")
    pl_total("Profit / (loss) before exceptional items and tax",
             "before_exceptional")
    pl_line("Exceptional items")
    pl_total("Profit / (loss) before tax", "before_tax")
    pl_line("Tax expense")
    pl_total("Profit / (loss) for the period", "profit")
    if division != 1 or current.oci or previous.oci:
        pl_line("Other comprehensive income")
        result.append({
            "kind": "subtotal",
            "label": "Total comprehensive income for the period",
            "current": current.profit + current.oci,
            "previous": previous.profit + previous.oci})

    def eps(profit):
        return round(profit / shares, 2) if shares else None
    earnings = {"basic": eps(current.profit),
                "previous": eps(previous.profit)}
    if shares:
        number = add_note("eps", "Earnings per equity share", kind="eps",
                          profit={"current": current.profit,
                                  "previous": previous.profit},
                          shares=shares, face_value=face_value,
                          eps=earnings)
        earnings["note"] = number

    ratios = compute_ratios(ratio_inputs(current, cash, shares))
    before = (compute_ratios(ratio_inputs(previous, previous_cash, shares))
              if previous.has_books else {})
    ratio_rows = []
    for name, info in ratios.items():
        value = info["value"]
        prior = before.get(name, {}).get("value")
        ratio_rows.append({
            "name": name, **info, "previous": prior,
            "change_percent": (
                round((value - prior) / abs(prior) * 100, 2)
                if value is not None and prior else None)})
    add_note("ratios", "Analytical ratios", kind="ratios",
             rows=[r for r in ratio_rows if r["schedule_iii_mandated"]])
    for key in ("contingent_liabilities", "related_parties",
                "other_statutory"):
        add_text_note(key)
    for flow in (cash, previous_cash):
        for row in (*flow["adjustments"], *flow["working_capital"]):
            row["note"] = note_of.get(row["line"])

    unmapped = {**previous.unmapped, **current.unmapped}
    return {
        "title": DIVISION_TITLES[division], "division": division,
        "from": start, "to": end,
        "previous_from": previous.start, "previous_to": previous.end,
        "has_previous": previous.has_books,
        "balance_sheet": sheet,
        "balanced": totals[0]["current"] == totals[1]["current"],
        "profit_and_loss": result,
        "eps": earnings,
        "changes_in_equity": {"current": _changes_in_equity(current),
                              "previous": _changes_in_equity(previous)},
        "cash_flow": cash, "previous_cash_flow": previous_cash,
        "notes": notes, "ratios": ratio_rows,
        "unmapped_groups": sorted(unmapped),
        "summary": {
            "revenue": current.revenue, "profit": current.profit,
            "previous_revenue": previous.revenue,
            "previous_profit": previous.profit,
            "cash": cash["closing_cash"],
            "receivables": current.line(RECEIVABLES),
            "payables": (current.line(PAYABLES)
                         + current.line(PAYABLES_MSME))},
    }


def _movement(period: _Period, line: str) -> list[dict]:
    """Opening, debits, credits and closing for each account of a line."""
    debits: dict[str, Decimal] = {}
    credits: dict[str, Decimal] = {}
    for entry in period.entries:
        for item in entry.lines:
            code = item.account_code
            debits[code] = debits.get(code, ZERO) + item.debit
            credits[code] = credits.get(code, ZERO) + item.credit
    return [{"code": a.code, "name": a.name,
             "opening": period.opening.balance(a.code),
             "additions": debits.get(a.code, ZERO),
             "deductions": credits.get(a.code, ZERO), "closing": closing}
            for a, closing in period.accounts.get(line, [])
            if closing or a.code in debits or a.code in credits
            or period.opening.balance(a.code)]


def _only(ageing: dict, msme: bool) -> dict:
    rows = [row for row in ageing["rows"] if row["msme"] == msme]
    return {"headings": ageing["headings"], "rows": rows,
            "totals": [sum((row["buckets"][i] for row in rows), ZERO)
                       for i in range(len(ageing["headings"]))],
            "total": sum((row["total"] for row in rows), ZERO)}
