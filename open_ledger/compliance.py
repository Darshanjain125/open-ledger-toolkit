"""Payroll, GST return workings, and TDS tracking.

Working-paper support for Indian compliance: payroll register with
PF/ESI/professional-tax/TDS deductions and payslips, GSTR-1 and
GSTR-3B summaries from the invoice subledger, TDS deduction register
with challan/return due dates, and a compliance calendar.

Rates and thresholds change by notification — defaults reflect widely
used values and every rate is overridable. Verify against current law
before filing; this module prepares workings, it does not file returns.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .core import ZERO, JournalEntry, JournalLine, format_money, money
from .subledger import Subledger

# ------------------------------------------------------------------ payroll

@dataclass
class Employee:
    employee_id: str
    name: str
    monthly_gross: Decimal
    basic_percent: Decimal = Decimal("50")  # basic as % of gross
    pf_applicable: bool = True
    esi_applicable: bool = True
    professional_tax: Decimal = Decimal("200")
    monthly_tds: Decimal = ZERO
    pan: str = ""
    bank_account_last4: str = ""

    def __post_init__(self):
        self.monthly_gross = money(self.monthly_gross)
        self.professional_tax = money(self.professional_tax)
        self.monthly_tds = money(self.monthly_tds)


@dataclass
class Payslip:
    employee: Employee
    month: str  # YYYY-MM
    gross: Decimal
    basic: Decimal
    employee_pf: Decimal
    employer_pf: Decimal
    employee_esi: Decimal
    employer_esi: Decimal
    professional_tax: Decimal
    tds: Decimal
    net_pay: Decimal
    cost_to_company: Decimal


def compute_payslip(
    employee: Employee, month: str,
    pf_rate_percent: Decimal = Decimal("12"),
    pf_wage_ceiling: Decimal = Decimal("15000"),
    esi_employee_percent: Decimal = Decimal("0.75"),
    esi_employer_percent: Decimal = Decimal("3.25"),
    esi_wage_ceiling: Decimal = Decimal("21000"),
) -> Payslip:
    gross = employee.monthly_gross
    basic = money(gross * Decimal(str(employee.basic_percent)) / 100)
    pf_wage = min(basic, money(pf_wage_ceiling))
    employee_pf = (money(pf_wage * pf_rate_percent / 100)
                   if employee.pf_applicable else ZERO)
    employer_pf = employee_pf
    esi_applies = (employee.esi_applicable
                   and gross <= money(esi_wage_ceiling))
    employee_esi = (money(gross * esi_employee_percent / 100)
                    if esi_applies else ZERO)
    employer_esi = (money(gross * esi_employer_percent / 100)
                    if esi_applies else ZERO)
    deductions = (employee_pf + employee_esi
                  + employee.professional_tax + employee.monthly_tds)
    return Payslip(
        employee=employee, month=month, gross=gross, basic=basic,
        employee_pf=employee_pf, employer_pf=employer_pf,
        employee_esi=employee_esi, employer_esi=employer_esi,
        professional_tax=employee.professional_tax,
        tds=employee.monthly_tds,
        net_pay=gross - deductions,
        cost_to_company=gross + employer_pf + employer_esi,
    )


def payroll_register(employees: list[Employee], month: str) -> dict:
    slips = [compute_payslip(employee, month) for employee in employees]
    totals = {
        key: sum((getattr(slip, key) for slip in slips), ZERO)
        for key in ("gross", "employee_pf", "employer_pf", "employee_esi",
                    "employer_esi", "professional_tax", "tds", "net_pay",
                    "cost_to_company")
    }
    return {"month": month, "payslips": slips, "totals": totals}


def payroll_journal(register: dict, entry_date: date,
                    accounts: dict[str, str] | None = None) -> JournalEntry:
    codes = {"salary_expense": "3201", "pf_payable": "2261",
             "esi_payable": "2262", "pt_payable": "2263",
             "tds_payable": "2264", "salary_payable": "2265"}
    codes.update(accounts or {})
    t = register["totals"]
    lines = [
        JournalLine(codes["salary_expense"], debit=t["cost_to_company"],
                    narration=f"Payroll {register['month']}"),
    ]
    pf_total = t["employee_pf"] + t["employer_pf"]
    esi_total = t["employee_esi"] + t["employer_esi"]
    for code, amount, label in (
            (codes["pf_payable"], pf_total, "PF payable"),
            (codes["esi_payable"], esi_total, "ESI payable"),
            (codes["pt_payable"], t["professional_tax"], "PT payable"),
            (codes["tds_payable"], t["tds"], "TDS payable"),
            (codes["salary_payable"], t["net_pay"], "Net salary payable")):
        if amount:
            lines.append(JournalLine(code, credit=amount, narration=label))
    return JournalEntry(
        entry_id=f"JE-PAYROLL-{register['month']}",
        entry_date=entry_date, voucher_type="PAY",
        narration=f"Payroll register {register['month']}", lines=lines)


def render_payslip_html(slip: Payslip, company_name: str) -> str:
    rows = [
        ("Gross salary", slip.gross), ("Basic (for PF)", slip.basic),
        ("Employee PF", -slip.employee_pf),
        ("Employee ESI", -slip.employee_esi),
        ("Professional tax", -slip.professional_tax),
        ("TDS", -slip.tds), ("Net pay", slip.net_pay),
    ]
    body = "".join(
        f"<tr><td>{html.escape(label)}</td>"
        f"<td>{format_money(amount)}</td></tr>"
        for label, amount in rows)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Payslip {html.escape(slip.employee.name)} {slip.month}</title>
<style>body{{font-family:system-ui,sans-serif;margin:40px;color:#1a2332}}
h1{{color:#1f3864}} table{{width:420px;border-collapse:collapse}}
td{{padding:8px;border-bottom:1px solid #e4eaf2}} td:last-child{{text-align:right}}
tr:last-child{{font-weight:700;font-size:17px}}</style></head><body>
<h1>{html.escape(company_name)}</h1>
<p>Payslip for <strong>{html.escape(slip.employee.name)}</strong>
({html.escape(slip.employee.employee_id)}) — {slip.month}</p>
<table>{body}</table>
<p>Generated by Open Ledger Toolkit.</p></body></html>
"""

# ---------------------------------------------------------------------- GST

def _in_month(invoice_date: date, month: str) -> bool:
    return invoice_date.strftime("%Y-%m") == month


def gstr1_summary(subledger: Subledger, month: str) -> dict:
    """Outward supplies summary: B2B (with GSTIN) vs B2C, rate-wise."""
    b2b, b2c = [], []
    rate_wise: dict[str, dict] = {}
    for invoice in subledger.invoices.values():
        if (invoice.invoice_type != "sales"
                or invoice.status == "cancelled"
                or not _in_month(invoice.invoice_date, month)):
            continue
        party = subledger.parties[invoice.party_id]
        row = {
            "invoice_number": invoice.invoice_number,
            "date": invoice.invoice_date.isoformat(),
            "party": party.name, "gstin": party.gstin,
            "place_of_supply": invoice.place_of_supply_state,
            "taxable_value": invoice.taxable_value,
            "tax": invoice.tax_amount, "total": invoice.total,
            **invoice.tax_split(),
        }
        (b2b if party.gstin else b2c).append(row)
        for line in invoice.lines:
            key = str(line.gst_rate_percent)
            bucket = rate_wise.setdefault(key, {
                "taxable_value": ZERO, "tax": ZERO})
            bucket["taxable_value"] += line.taxable_value
            bucket["tax"] += line.tax_amount
    return {
        "month": month, "b2b": b2b, "b2c": b2c,
        "rate_wise": rate_wise,
        "total_taxable": sum((r["taxable_value"] for r in b2b + b2c), ZERO),
        "total_tax": sum((r["tax"] for r in b2b + b2c), ZERO),
        "invoice_count": len(b2b) + len(b2c),
    }


def gstr3b_summary(subledger: Subledger, month: str) -> dict:
    """Outward tax, ITC from purchase register, and net cash payable
    with a simplified set-off (IGST credit first, then CGST/SGST)."""
    outward = {"taxable": ZERO, "cgst": ZERO, "sgst": ZERO, "igst": ZERO}
    itc = {"cgst": ZERO, "sgst": ZERO, "igst": ZERO}
    for invoice in subledger.invoices.values():
        if invoice.status == "cancelled" or not _in_month(
                invoice.invoice_date, month):
            continue
        split = invoice.tax_split()
        if invoice.invoice_type == "sales":
            outward["taxable"] += invoice.taxable_value
            for key in ("cgst", "sgst", "igst"):
                outward[key] += split[key]
        else:
            for key in ("cgst", "sgst", "igst"):
                itc[key] += split[key]
    # Simplified utilisation: IGST ITC against IGST, then CGST, then SGST;
    # CGST ITC against CGST then IGST; SGST ITC against SGST then IGST.
    payable = {key: outward[key] for key in ("cgst", "sgst", "igst")}
    credit = dict(itc)
    for credit_head, order in (("igst", ("igst", "cgst", "sgst")),
                               ("cgst", ("cgst", "igst")),
                               ("sgst", ("sgst", "igst"))):
        for head in order:
            used = min(credit[credit_head], payable[head])
            credit[credit_head] -= used
            payable[head] -= used
    return {
        "month": month, "outward": outward, "itc_available": itc,
        "net_payable": payable,
        "total_cash_payable": sum(payable.values(), ZERO),
        "credit_carried_forward": credit,
        "note": "Simplified set-off for workings; verify Rule 88A order "
                "and blocked credits before filing.",
    }

# ---------------------------------------------------------------------- TDS

# Common sections; rates are defaults to verify against current law.
TDS_SECTIONS = {
    "194C": {"description": "Payments to contractors",
             "rate_percent": Decimal("1"),
             "note": "1% individual/HUF, 2% others"},
    "194J": {"description": "Professional / technical services",
             "rate_percent": Decimal("10"),
             "note": "2% for technical services in specified cases"},
    "194I": {"description": "Rent", "rate_percent": Decimal("10"),
             "note": "2% for plant & machinery"},
    "194H": {"description": "Commission / brokerage",
             "rate_percent": Decimal("5"), "note": ""},
    "194A": {"description": "Interest other than securities",
             "rate_percent": Decimal("10"), "note": ""},
    "194Q": {"description": "Purchase of goods",
             "rate_percent": Decimal("0.1"), "note": "Above threshold"},
    "192": {"description": "Salary", "rate_percent": None,
            "note": "Slab rates"},
}


@dataclass
class TdsDeduction:
    deductee: str
    pan: str
    section: str
    payment_date: date
    amount_paid: Decimal
    rate_percent: Decimal | None = None
    challan_number: str = ""
    challan_date: date | None = None

    def __post_init__(self):
        if self.section not in TDS_SECTIONS:
            raise ValueError(f"Unknown TDS section: {self.section}")
        if isinstance(self.payment_date, str):
            self.payment_date = date.fromisoformat(self.payment_date)
        self.amount_paid = money(self.amount_paid)
        if self.rate_percent is None:
            default = TDS_SECTIONS[self.section]["rate_percent"]
            if default is None:
                raise ValueError(
                    f"Section {self.section} needs an explicit rate.")
            self.rate_percent = default
        self.rate_percent = Decimal(str(self.rate_percent))

    @property
    def tds_amount(self) -> Decimal:
        return money(self.amount_paid * self.rate_percent / 100)

    @property
    def challan_due_date(self) -> date:
        """7th of the following month (30 April for March deductions)."""
        if self.payment_date.month == 3:
            return date(self.payment_date.year, 4, 30)
        year = self.payment_date.year + (self.payment_date.month == 12)
        month = self.payment_date.month % 12 + 1
        return date(year, month, 7)

    @property
    def is_deposited(self) -> bool:
        return bool(self.challan_number)


def tds_register(deductions: list[TdsDeduction],
                 as_on: date | None = None) -> dict:
    as_on = as_on or date.today()
    rows = []
    for deduction in deductions:
        rows.append({
            "deductee": deduction.deductee, "pan": deduction.pan,
            "section": deduction.section,
            "payment_date": deduction.payment_date.isoformat(),
            "amount_paid": deduction.amount_paid,
            "rate_percent": str(deduction.rate_percent),
            "tds_amount": deduction.tds_amount,
            "challan_due_date": deduction.challan_due_date.isoformat(),
            "deposited": deduction.is_deposited,
            "overdue": (not deduction.is_deposited
                        and as_on > deduction.challan_due_date),
        })
    by_section: dict[str, Decimal] = {}
    for deduction in deductions:
        by_section[deduction.section] = (
            by_section.get(deduction.section, ZERO)
            + deduction.tds_amount)
    return {
        "rows": rows, "by_section": by_section,
        "total_tds": sum((d.tds_amount for d in deductions), ZERO),
        "pending_deposit": sum(
            (d.tds_amount for d in deductions if not d.is_deposited), ZERO),
        "overdue_count": sum(1 for row in rows if row["overdue"]),
    }


def compliance_calendar(year: int) -> list[dict]:
    """Standard monthly/quarterly due dates for a calendar year."""
    items = []
    for month in range(1, 13):
        label = date(year, month, 1).strftime("%B %Y")
        items.append({"due": f"{year}-{month:02d}-07",
                      "item": "TDS challan deposit (previous month)",
                      "period": label})
        items.append({"due": f"{year}-{month:02d}-11",
                      "item": "GSTR-1 (monthly filers)", "period": label})
        items.append({"due": f"{year}-{month:02d}-15",
                      "item": "PF/ESI payment (previous month)",
                      "period": label})
        items.append({"due": f"{year}-{month:02d}-20",
                      "item": "GSTR-3B (monthly filers)", "period": label})
    for due, quarter in ((f"{year}-01-31", "Q3 (Oct–Dec)"),
                         (f"{year}-05-31", "Q4 (Jan–Mar)"),
                         (f"{year}-07-31", "Q1 (Apr–Jun)"),
                         (f"{year}-10-31", "Q2 (Jul–Sep)")):
        items.append({"due": due, "item": "TDS return (24Q/26Q)",
                      "period": quarter})
    return sorted(items, key=lambda row: row["due"])
