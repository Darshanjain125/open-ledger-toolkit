"""Day-to-day accounting operations: ageing and expected credit loss,
depreciation, inventory valuation, GST input-credit reconciliation,
TDS summaries, payroll estimates, and prepaid/accrual schedules.

Tax rates and rules change; every rate here is a parameter with a
documented default, never hard-coded law. Verify against current
notifications before filing anything.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .core import ZERO, money

# ---------------------------------------------------------------- ageing

AGEING_BUCKETS = ["Not due", "0-30", "31-60", "61-90", "91-180", "181-365", "365+"]


def ageing_bucket(due_date: date, as_on: date) -> str:
    days = (as_on - due_date).days
    if days <= 0:
        return "Not due"
    if days <= 30:
        return "0-30"
    if days <= 60:
        return "31-60"
    if days <= 90:
        return "61-90"
    if days <= 180:
        return "91-180"
    if days <= 365:
        return "181-365"
    return "365+"


@dataclass
class OpenItem:
    party: str
    reference: str
    due_date: date
    amount: Decimal  # positive = receivable/payable outstanding


def ageing_summary(items: list[OpenItem], as_on: date) -> dict:
    by_bucket = {bucket: ZERO for bucket in AGEING_BUCKETS}
    by_party: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {bucket: ZERO for bucket in AGEING_BUCKETS}
    )
    for item in items:
        bucket = ageing_bucket(item.due_date, as_on)
        amount = money(item.amount)
        by_bucket[bucket] += amount
        by_party[item.party][bucket] += amount
    return {
        "as_on": as_on.isoformat(),
        "by_bucket": by_bucket,
        "by_party": dict(by_party),
        "total": sum(by_bucket.values(), ZERO),
        "overdue": sum(
            (v for k, v in by_bucket.items() if k != "Not due"), ZERO
        ),
    }


# Default provision-matrix rates (%) for a simplified ECL estimate.
# These are illustrative starting points, not a substitute for an
# Ind AS 109 / IFRS 9 loss-rate study.
DEFAULT_ECL_RATES = {
    "Not due": Decimal("0.5"),
    "0-30": Decimal("1"),
    "31-60": Decimal("3"),
    "61-90": Decimal("7"),
    "91-180": Decimal("15"),
    "181-365": Decimal("35"),
    "365+": Decimal("75"),
}


def expected_credit_loss(
    items: list[OpenItem],
    as_on: date,
    rates_percent: dict[str, Decimal] | None = None,
) -> dict:
    rates = rates_percent or DEFAULT_ECL_RATES
    summary = ageing_summary(items, as_on)
    provision_by_bucket = {
        bucket: money(amount * Decimal(str(rates.get(bucket, 0))) / 100)
        for bucket, amount in summary["by_bucket"].items()
    }
    return {
        "ageing": summary,
        "rates_percent": {k: str(v) for k, v in rates.items()},
        "provision_by_bucket": provision_by_bucket,
        "total_provision": sum(provision_by_bucket.values(), ZERO),
    }


# ------------------------------------------------------------ depreciation

@dataclass
class FixedAsset:
    asset_id: str
    name: str
    cost: Decimal
    purchase_date: date
    useful_life_years: Decimal
    residual_value: Decimal = ZERO
    method: str = "SLM"  # SLM (straight line) or WDV (written down value)
    wdv_rate_percent: Decimal | None = None


def depreciation_schedule(
    asset: FixedAsset, years: int, fiscal_year_start_month: int = 4
) -> list[dict]:
    """Annual schedule. SLM spreads (cost - residual) evenly; WDV applies
    the rate to opening book value and never goes below residual value.
    First year is pro-rated by months in use within the fiscal year
    (default April-March, purchase month counts)."""
    cost, residual = money(asset.cost), money(asset.residual_value)
    if asset.method not in ("SLM", "WDV"):
        raise ValueError("method must be SLM or WDV")
    if asset.method == "WDV" and asset.wdv_rate_percent is None:
        # Rate that writes cost down to residual over the useful life.
        if residual <= 0 or asset.useful_life_years <= 0:
            raise ValueError("WDV needs wdv_rate_percent or a positive residual/life.")
        ratio = float(residual / cost) ** (1 / float(asset.useful_life_years))
        rate = Decimal(str(round((1 - ratio) * 100, 4)))
    else:
        rate = asset.wdv_rate_percent or ZERO

    months_first_year = (
        (fiscal_year_start_month - asset.purchase_date.month - 1) % 12
    ) + 1
    book, accumulated, rows = cost, ZERO, []
    for year in range(1, years + 1):
        if asset.method == "SLM":
            annual = (cost - residual) / asset.useful_life_years
        else:
            annual = book * rate / 100
        if year == 1:
            annual = annual * months_first_year / 12
        charge = min(money(annual), max(book - residual, ZERO))
        book -= charge
        accumulated += charge
        rows.append({
            "year": year,
            "opening_book_value": book + charge,
            "depreciation": charge,
            "accumulated_depreciation": accumulated,
            "closing_book_value": book,
        })
        if book <= residual:
            break
    return rows


# --------------------------------------------------------------- inventory

@dataclass
class InventoryMovement:
    item: str
    movement_date: date
    quantity: Decimal  # positive = receipt, negative = issue
    unit_cost: Decimal = ZERO  # required for receipts


def inventory_valuation(
    movements: list[InventoryMovement], method: str = "FIFO"
) -> dict:
    """FIFO or weighted-average valuation per item. Returns closing
    quantity, closing value, and cost of goods issued."""
    if method not in ("FIFO", "WAVG"):
        raise ValueError("method must be FIFO or WAVG")
    by_item: dict[str, list[InventoryMovement]] = defaultdict(list)
    for movement in movements:
        by_item[movement.item].append(movement)

    result = {}
    for item, rows in by_item.items():
        rows.sort(key=lambda m: m.movement_date)
        cogs = ZERO
        if method == "FIFO":
            layers: deque[list] = deque()  # [quantity, unit_cost]
            for row in rows:
                qty = Decimal(str(row.quantity))
                if qty > 0:
                    layers.append([qty, money(row.unit_cost)])
                else:
                    to_issue = -qty
                    while to_issue > 0:
                        if not layers:
                            raise ValueError(f"{item}: issue exceeds stock on hand.")
                        layer_qty, layer_cost = layers[0]
                        taken = min(layer_qty, to_issue)
                        cogs += taken * layer_cost
                        layer_qty -= taken
                        to_issue -= taken
                        if layer_qty == 0:
                            layers.popleft()
                        else:
                            layers[0][0] = layer_qty
            closing_qty = sum((layer[0] for layer in layers), ZERO)
            closing_value = sum((layer[0] * layer[1] for layer in layers), ZERO)
        else:  # weighted average, recomputed on each receipt
            qty_on_hand, value_on_hand = ZERO, ZERO
            for row in rows:
                qty = Decimal(str(row.quantity))
                if qty > 0:
                    value_on_hand += qty * money(row.unit_cost)
                    qty_on_hand += qty
                else:
                    if qty_on_hand <= 0:
                        raise ValueError(f"{item}: issue exceeds stock on hand.")
                    average = value_on_hand / qty_on_hand
                    issued = -qty
                    cogs += issued * average
                    value_on_hand -= issued * average
                    qty_on_hand -= issued
            closing_qty, closing_value = qty_on_hand, value_on_hand
        result[item] = {
            "closing_quantity": closing_qty,
            "closing_value": money(closing_value),
            "cost_of_goods_issued": money(cogs),
        }
    return result


# --------------------------------------------------------------------- GST

@dataclass
class GstInvoice:
    supplier_gstin: str
    invoice_number: str
    invoice_date: date
    taxable_value: Decimal
    tax_amount: Decimal  # total GST (CGST+SGST or IGST)

    @property
    def key(self) -> tuple[str, str]:
        return (
            self.supplier_gstin.strip().upper(),
            "".join(ch for ch in self.invoice_number.upper() if ch.isalnum()),
        )


def gst_itc_reconciliation(
    books: list[GstInvoice],
    gstr2b: list[GstInvoice],
    tolerance: Decimal = Decimal("1.00"),
) -> dict:
    """Match purchase-register (books) ITC against GSTR-2B on
    GSTIN + invoice number; flag amount differences and one-sided items."""
    books_by_key = {inv.key: inv for inv in books}
    portal_by_key = {inv.key: inv for inv in gstr2b}
    matched, differences = [], []
    for key, book in books_by_key.items():
        portal = portal_by_key.get(key)
        if portal is None:
            continue
        tax_diff = money(book.tax_amount) - money(portal.tax_amount)
        value_diff = money(book.taxable_value) - money(portal.taxable_value)
        row = {
            "supplier_gstin": book.supplier_gstin,
            "invoice_number": book.invoice_number,
            "books_tax": money(book.tax_amount),
            "gstr2b_tax": money(portal.tax_amount),
            "tax_difference": tax_diff,
            "taxable_value_difference": value_diff,
        }
        if abs(tax_diff) <= tolerance and abs(value_diff) <= tolerance:
            matched.append(row)
        else:
            differences.append(row)
    only_books = [books_by_key[k] for k in books_by_key.keys() - portal_by_key.keys()]
    only_portal = [portal_by_key[k] for k in portal_by_key.keys() - books_by_key.keys()]
    return {
        "matched": matched,
        "amount_differences": differences,
        "only_in_books": only_books,      # ITC claimed, not in 2B: reversal risk
        "only_in_gstr2b": only_portal,    # available, not yet claimed
        "matched_itc": sum((r["books_tax"] for r in matched), ZERO),
        "itc_at_risk": sum((money(i.tax_amount) for i in only_books), ZERO),
        "itc_unclaimed": sum((money(i.tax_amount) for i in only_portal), ZERO),
    }


def gst_summary(
    output_tax: Decimal,
    itc_available: Decimal,
    itc_reversed: Decimal = ZERO,
    opening_credit: Decimal = ZERO,
) -> dict:
    """Net GST payable / credit carried forward for a period."""
    net_itc = money(itc_available) - money(itc_reversed) + money(opening_credit)
    payable = money(output_tax) - net_itc
    return {
        "output_tax": money(output_tax),
        "net_itc": net_itc,
        "tax_payable_in_cash": max(payable, ZERO),
        "credit_carried_forward": max(-payable, ZERO),
    }


# --------------------------------------------------------------------- TDS

def tds_summary(payments: list[dict]) -> dict:
    """payments: [{section, party, amount, rate_percent}]. Groups the
    deduction by section; rates are supplied per payment because they
    depend on section, party status, and current notifications."""
    by_section: dict[str, dict] = defaultdict(
        lambda: {"gross": ZERO, "tds": ZERO, "count": 0}
    )
    for payment in payments:
        gross = money(payment["amount"])
        rate = Decimal(str(payment["rate_percent"]))
        section = str(payment["section"]).strip()
        by_section[section]["gross"] += gross
        by_section[section]["tds"] += money(gross * rate / 100)
        by_section[section]["count"] += 1
    return {
        "by_section": dict(by_section),
        "total_gross": sum((v["gross"] for v in by_section.values()), ZERO),
        "total_tds": sum((v["tds"] for v in by_section.values()), ZERO),
    }


# ------------------------------------------------------------------ payroll

def payroll_estimate(
    monthly_gross: Decimal,
    basic_percent: Decimal = Decimal("50"),
    pf_rate_percent: Decimal = Decimal("12"),
    pf_wage_ceiling: Decimal = Decimal("15000"),
    esi_rate_percent: Decimal = Decimal("0.75"),
    esi_wage_limit: Decimal = Decimal("21000"),
    professional_tax: Decimal = ZERO,
) -> dict:
    """Simplified India payroll estimate: employee PF on basic (capped at
    the wage ceiling), ESI if gross is within the limit, professional tax
    as supplied. Excludes income-tax TDS, which needs the employee's
    regime, declarations, and annualisation."""
    gross = money(monthly_gross)
    basic = money(gross * Decimal(str(basic_percent)) / 100)
    pf_wage = min(basic, money(pf_wage_ceiling))
    pf = money(pf_wage * Decimal(str(pf_rate_percent)) / 100)
    esi = (
        money(gross * Decimal(str(esi_rate_percent)) / 100)
        if gross <= money(esi_wage_limit) else ZERO
    )
    deductions = pf + esi + money(professional_tax)
    return {
        "gross": gross,
        "basic": basic,
        "employee_pf": pf,
        "employee_esi": esi,
        "professional_tax": money(professional_tax),
        "total_deductions_before_income_tax": deductions,
        "net_before_income_tax": gross - deductions,
    }


# ------------------------------------------------------- prepaid / accruals

def prepaid_schedule(
    amount: Decimal, start: date, months: int
) -> list[dict]:
    """Straight-line monthly release of a prepaid expense."""
    if months <= 0:
        raise ValueError("months must be positive")
    total = money(amount)
    monthly = money(total / months)
    rows, released = [], ZERO
    year, month = start.year, start.month
    for index in range(months):
        charge = monthly if index < months - 1 else total - released
        released += charge
        rows.append({
            "period": f"{year:04d}-{month:02d}",
            "expense_recognised": charge,
            "prepaid_balance": total - released,
        })
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return rows
