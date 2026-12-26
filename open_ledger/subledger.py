"""Customer/vendor master and invoice subledger.

Parties (customers and vendors), sales and purchase invoice registers,
payment allocation, outstanding ageing, journal generation, and
printable GST revenue invoices. The subledger is the detail behind the
trade receivables / trade payables control accounts.
"""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from .core import ZERO, JournalEntry, JournalLine, format_money, money
from .operations import OpenItem, ageing_summary

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


def validate_gstin(gstin: str) -> bool:
    return bool(GSTIN_RE.match((gstin or "").strip().upper()))


def gstin_state_code(gstin: str) -> str:
    return (gstin or "").strip().upper()[:2]


@dataclass
class Party:
    party_id: str
    name: str
    party_type: str  # customer | vendor | both
    gstin: str = ""
    pan: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    state_code: str = ""
    credit_days: int = 30
    credit_limit: Decimal = ZERO
    opening_balance: Decimal = ZERO  # + receivable / - payable convention
    is_active: bool = True
    msme: bool = False  # registered micro/small enterprise (vendors)

    def __post_init__(self):
        if self.party_type not in ("customer", "vendor", "both"):
            raise ValueError("party_type must be customer, vendor, or both.")
        self.gstin = self.gstin.strip().upper()
        self.pan = self.pan.strip().upper()
        if self.gstin and not validate_gstin(self.gstin):
            raise ValueError(f"Invalid GSTIN format: {self.gstin}")
        if self.pan and not PAN_RE.match(self.pan):
            raise ValueError(f"Invalid PAN format: {self.pan}")
        if not self.state_code and self.gstin:
            self.state_code = gstin_state_code(self.gstin)
        self.credit_limit = money(self.credit_limit)
        self.opening_balance = money(self.opening_balance)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["credit_limit"] = str(self.credit_limit)
        data["opening_balance"] = str(self.opening_balance)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Party":
        return cls(**data)


@dataclass
class InvoiceLine:
    description: str
    quantity: Decimal = Decimal("1")
    rate: Decimal = ZERO
    gst_rate_percent: Decimal = Decimal("18")
    hsn_sac: str = ""

    @property
    def taxable_value(self) -> Decimal:
        return money(Decimal(str(self.quantity)) * money(self.rate))

    @property
    def tax_amount(self) -> Decimal:
        return money(self.taxable_value
                     * Decimal(str(self.gst_rate_percent)) / 100)


@dataclass
class Invoice:
    invoice_id: str
    party_id: str
    invoice_type: str  # sales | purchase
    invoice_number: str
    invoice_date: date
    lines: list[InvoiceLine] = field(default_factory=list)
    due_date: date | None = None
    place_of_supply_state: str = ""
    seller_state: str = ""
    amount_paid: Decimal = ZERO
    status: str = "open"  # open | part-paid | paid | cancelled
    source: str = "manual"  # manual | ocr | import
    narration: str = ""

    def __post_init__(self):
        if self.invoice_type not in ("sales", "purchase"):
            raise ValueError("invoice_type must be sales or purchase.")
        if isinstance(self.invoice_date, str):
            self.invoice_date = date.fromisoformat(self.invoice_date)
        if isinstance(self.due_date, str):
            self.due_date = date.fromisoformat(self.due_date)
        self.amount_paid = money(self.amount_paid)
        self.lines = [
            line if isinstance(line, InvoiceLine) else InvoiceLine(**line)
            for line in self.lines
        ]

    @property
    def taxable_value(self) -> Decimal:
        return sum((line.taxable_value for line in self.lines), ZERO)

    @property
    def tax_amount(self) -> Decimal:
        return sum((line.tax_amount for line in self.lines), ZERO)

    @property
    def total(self) -> Decimal:
        return self.taxable_value + self.tax_amount

    @property
    def outstanding(self) -> Decimal:
        if self.status == "cancelled":
            return ZERO
        return self.total - self.amount_paid

    @property
    def is_interstate(self) -> bool:
        return bool(self.seller_state and self.place_of_supply_state
                    and self.seller_state != self.place_of_supply_state)

    def tax_split(self) -> dict:
        """CGST+SGST for intra-state, IGST for inter-state."""
        if self.is_interstate:
            return {"cgst": ZERO, "sgst": ZERO, "igst": self.tax_amount}
        half = money(self.tax_amount / 2)
        return {"cgst": half, "sgst": self.tax_amount - half, "igst": ZERO}

    def refresh_status(self) -> None:
        if self.status == "cancelled":
            return
        if self.amount_paid >= self.total and self.total > 0:
            self.status = "paid"
        elif self.amount_paid > 0:
            self.status = "part-paid"
        else:
            self.status = "open"

    def to_dict(self) -> dict:
        return {
            "invoice_id": self.invoice_id,
            "party_id": self.party_id,
            "invoice_type": self.invoice_type,
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat(),
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "place_of_supply_state": self.place_of_supply_state,
            "seller_state": self.seller_state,
            "amount_paid": str(self.amount_paid),
            "status": self.status,
            "source": self.source,
            "narration": self.narration,
            "lines": [{
                "description": line.description,
                "quantity": str(line.quantity),
                "rate": str(line.rate),
                "gst_rate_percent": str(line.gst_rate_percent),
                "hsn_sac": line.hsn_sac,
            } for line in self.lines],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Invoice":
        return cls(**data)


class Subledger:
    """Party master + invoice registers with control-account tie-out."""

    def __init__(self):
        self.parties: dict[str, Party] = {}
        self.invoices: dict[str, Invoice] = {}
        self._party_seq = 0
        self._invoice_seq = 0
        self._sales_number_seq = 0

    # ------------------------------------------------------------ parties
    def add_party(self, party: Party) -> Party:
        if party.party_id in self.parties:
            raise ValueError(f"Duplicate party id: {party.party_id}")
        self.parties[party.party_id] = party
        return party

    def create_party(self, name: str, party_type: str, **kwargs) -> Party:
        self._party_seq += 1
        prefix = "CUS" if party_type == "customer" else "VEN"
        party = Party(party_id=f"{prefix}-{self._party_seq:04d}",
                      name=name, party_type=party_type, **kwargs)
        return self.add_party(party)

    def find_party_by_gstin(self, gstin: str) -> Party | None:
        gstin = (gstin or "").strip().upper()
        for party in self.parties.values():
            if party.gstin and party.gstin == gstin:
                return party
        return None

    def find_party_by_name(self, name: str) -> Party | None:
        needle = " ".join((name or "").lower().split())
        for party in self.parties.values():
            if " ".join(party.name.lower().split()) == needle:
                return party
        return None

    # ----------------------------------------------------------- invoices
    def next_sales_invoice_number(self, prefix: str = "INV",
                                  financial_year: str = "") -> str:
        self._sales_number_seq += 1
        suffix = f"/{financial_year}" if financial_year else ""
        return f"{prefix}-{self._sales_number_seq:04d}{suffix}"

    def add_invoice(self, invoice: Invoice) -> Invoice:
        if invoice.party_id not in self.parties:
            raise ValueError(f"Unknown party: {invoice.party_id}")
        if invoice.invoice_id in self.invoices:
            raise ValueError(f"Duplicate invoice id: {invoice.invoice_id}")
        for existing in self.invoices.values():
            if (existing.party_id == invoice.party_id
                    and existing.invoice_type == invoice.invoice_type
                    and existing.invoice_number == invoice.invoice_number
                    and existing.status != "cancelled"):
                raise ValueError(
                    f"Duplicate {invoice.invoice_type} invoice "
                    f"{invoice.invoice_number} for this party — "
                    "possible double entry, not posted.")
        party = self.parties[invoice.party_id]
        if invoice.due_date is None:
            invoice.due_date = invoice.invoice_date + timedelta(
                days=party.credit_days)
        if invoice.invoice_type == "sales" and party.credit_limit:
            exposure = (self.party_outstanding(party.party_id)
                        + invoice.total)
            if exposure > party.credit_limit:
                raise ValueError(
                    f"Credit limit exceeded for {party.name}: exposure "
                    f"{exposure} > limit {party.credit_limit}.")
        invoice.refresh_status()
        self.invoices[invoice.invoice_id] = invoice
        return invoice

    def create_sales_invoice(
        self, party_id: str, lines: list[InvoiceLine],
        invoice_date: date | None = None, seller_state: str = "",
        invoice_number: str | None = None, **kwargs,
    ) -> Invoice:
        party = self.parties[party_id]
        self._invoice_seq += 1
        invoice = Invoice(
            invoice_id=f"SI-{self._invoice_seq:05d}",
            party_id=party_id,
            invoice_type="sales",
            invoice_number=invoice_number or self.next_sales_invoice_number(),
            invoice_date=invoice_date or date.today(),
            lines=lines,
            seller_state=seller_state,
            place_of_supply_state=kwargs.pop(
                "place_of_supply_state", party.state_code),
            **kwargs,
        )
        return self.add_invoice(invoice)

    def create_purchase_invoice(
        self, party_id: str, lines: list[InvoiceLine], invoice_number: str,
        invoice_date: date | None = None, buyer_state: str = "", **kwargs,
    ) -> Invoice:
        if not (invoice_number or "").strip():
            raise ValueError("The vendor's invoice number is required.")
        party = self.parties[party_id]
        self._invoice_seq += 1
        return self.add_invoice(Invoice(
            invoice_id=f"PI-{self._invoice_seq:05d}",
            party_id=party_id,
            invoice_type="purchase",
            invoice_number=invoice_number.strip(),
            invoice_date=invoice_date or date.today(),
            lines=lines,
            seller_state=party.state_code,
            place_of_supply_state=buyer_state or party.state_code,
            **kwargs,
        ))

    def control_account(self, invoice: Invoice) -> str:
        """Default receivable/payable account code for an invoice. MSME
        vendors are kept apart because Schedule III shows them apart."""
        if invoice.invoice_type == "sales":
            return "1101"
        return "2202" if self.parties[invoice.party_id].msme else "2201"

    def record_payment(self, invoice_id: str, amount: Decimal) -> Invoice:
        invoice = self.invoices[invoice_id]
        invoice.amount_paid += money(amount)
        if invoice.amount_paid > invoice.total:
            invoice.amount_paid = invoice.total
        invoice.refresh_status()
        return invoice

    # ---------------------------------------------------------- reporting
    def party_outstanding(self, party_id: str) -> Decimal:
        party = self.parties[party_id]
        total = party.opening_balance
        for invoice in self.invoices.values():
            if invoice.party_id != party_id:
                continue
            sign = 1 if invoice.invoice_type == "sales" else -1
            total += sign * invoice.outstanding
        return total

    def outstanding_ageing(self, as_on: date | None = None,
                           invoice_type: str = "sales") -> dict:
        as_on = as_on or date.today()
        items = [
            OpenItem(
                party=self.parties[inv.party_id].name,
                reference=inv.invoice_number,
                due_date=inv.due_date or inv.invoice_date,
                amount=inv.outstanding,
            )
            for inv in self.invoices.values()
            if inv.invoice_type == invoice_type and inv.outstanding > 0
        ]
        return ageing_summary(items, as_on)

    def control_totals(self) -> dict:
        receivables = sum(
            (inv.outstanding for inv in self.invoices.values()
             if inv.invoice_type == "sales"), ZERO)
        payables = sum(
            (inv.outstanding for inv in self.invoices.values()
             if inv.invoice_type == "purchase"), ZERO)
        return {"trade_receivables": receivables,
                "trade_payables": payables}

    # ------------------------------------------------------------ journals
    def invoice_journal(
        self, invoice: Invoice,
        accounts: dict[str, str] | None = None,
    ) -> JournalEntry:
        """Balanced journal for an invoice. Default account codes match
        the example chart; pass your own mapping to override."""
        codes = {
            "receivables": "1101",
            "payables": ("2202" if self.parties[invoice.party_id].msme
                         else "2201"),
            "revenue": "3001", "expense": "3101",
            "gst_output": "2251", "gst_input": "1151",
        }
        codes.update(accounts or {})
        party = self.parties[invoice.party_id]
        split = invoice.tax_split()
        lines: list[JournalLine] = []
        if invoice.invoice_type == "sales":
            lines.append(JournalLine(
                codes["receivables"], debit=invoice.total,
                party=party.name, reference=invoice.invoice_number,
                narration=f"Sales invoice {invoice.invoice_number}"))
            lines.append(JournalLine(
                codes["revenue"], credit=invoice.taxable_value,
                party=party.name, reference=invoice.invoice_number))
            if invoice.tax_amount:
                lines.append(JournalLine(
                    codes["gst_output"], credit=invoice.tax_amount,
                    party=party.name, reference=invoice.invoice_number,
                    narration="GST output tax "
                    + ("IGST" if split["igst"] else "CGST+SGST")))
        else:
            lines.append(JournalLine(
                codes["expense"], debit=invoice.taxable_value,
                party=party.name, reference=invoice.invoice_number,
                narration=f"Purchase invoice {invoice.invoice_number}"))
            if invoice.tax_amount:
                lines.append(JournalLine(
                    codes["gst_input"], debit=invoice.tax_amount,
                    party=party.name, reference=invoice.invoice_number,
                    narration="GST input tax credit "
                    + ("IGST" if split["igst"] else "CGST+SGST")))
            lines.append(JournalLine(
                codes["payables"], credit=invoice.total,
                party=party.name, reference=invoice.invoice_number))
        return JournalEntry(
            entry_id=f"JE-{invoice.invoice_id}",
            entry_date=invoice.invoice_date,
            voucher_type="SI" if invoice.invoice_type == "sales" else "PI",
            narration=f"{invoice.invoice_type.title()} invoice "
                      f"{invoice.invoice_number} — {party.name}",
            lines=lines,
        )

    # -------------------------------------------------------- persistence
    def to_dict(self) -> dict:
        return {
            "parties": [p.to_dict() for p in self.parties.values()],
            "invoices": [i.to_dict() for i in self.invoices.values()],
            "party_seq": self._party_seq,
            "invoice_seq": self._invoice_seq,
            "sales_number_seq": self._sales_number_seq,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Subledger":
        subledger = cls()
        for party in data.get("parties", []):
            subledger.parties[party["party_id"]] = Party.from_dict(party)
        for invoice in data.get("invoices", []):
            subledger.invoices[invoice["invoice_id"]] = Invoice.from_dict(
                invoice)
        subledger._party_seq = data.get("party_seq", len(subledger.parties))
        subledger._invoice_seq = data.get(
            "invoice_seq", len(subledger.invoices))
        subledger._sales_number_seq = data.get("sales_number_seq", 0)
        return subledger


def render_sales_invoice_html(
    invoice: Invoice, seller: dict, buyer: Party
) -> str:
    """Printable GST tax invoice (single HTML file, print to PDF)."""
    split = invoice.tax_split()
    rows = "".join(
        f"<tr><td>{html.escape(line.description)}</td>"
        f"<td>{html.escape(line.hsn_sac)}</td>"
        f"<td>{line.quantity}</td><td>{format_money(line.rate)}</td>"
        f"<td>{line.gst_rate_percent}%</td>"
        f"<td>{format_money(line.taxable_value)}</td>"
        f"<td>{format_money(line.tax_amount)}</td></tr>"
        for line in invoice.lines
    )
    tax_rows = ""
    if split["igst"]:
        tax_rows = f"<tr><td colspan='6'>IGST</td><td>{format_money(split['igst'])}</td></tr>"
    elif invoice.tax_amount:
        tax_rows = (
            f"<tr><td colspan='6'>CGST</td><td>{format_money(split['cgst'])}</td></tr>"
            f"<tr><td colspan='6'>SGST</td><td>{format_money(split['sgst'])}</td></tr>"
        )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Tax Invoice {html.escape(invoice.invoice_number)}</title>
<style>body{{font-family:system-ui,sans-serif;margin:40px;color:#1a2332}}
h1{{color:#1f3864}} table{{width:100%;border-collapse:collapse;margin:18px 0}}
th{{background:#1f3864;color:#fff;padding:9px;text-align:left}}
td{{padding:8px;border-bottom:1px solid #e4eaf2}}
td:nth-child(n+3){{text-align:right}} .total{{font-weight:700;font-size:18px}}
.meta{{display:flex;justify-content:space-between;gap:30px}}
@media print{{button{{display:none}}}}</style></head><body>
<h1>Tax Invoice</h1>
<div class="meta"><div><strong>{html.escape(seller.get('name',''))}</strong><br>
{html.escape(seller.get('address',''))}<br>
GSTIN: {html.escape(seller.get('gstin',''))}</div>
<div>Invoice No: <strong>{html.escape(invoice.invoice_number)}</strong><br>
Date: {invoice.invoice_date.isoformat()}<br>
Due date: {invoice.due_date.isoformat() if invoice.due_date else ''}<br>
Place of supply: {html.escape(invoice.place_of_supply_state)}</div></div>
<p><strong>Bill to:</strong> {html.escape(buyer.name)}<br>
{html.escape(buyer.address)}<br>GSTIN: {html.escape(buyer.gstin)}</p>
<table><thead><tr><th>Description</th><th>HSN/SAC</th><th>Qty</th>
<th>Rate</th><th>GST</th><th>Taxable</th><th>Tax</th></tr></thead>
<tbody>{rows}
<tr><td colspan="5">Taxable value</td><td>{format_money(invoice.taxable_value)}</td><td></td></tr>
{tax_rows}
<tr class="total"><td colspan="6">Total payable</td>
<td>{format_money(invoice.total)}</td></tr>
</tbody></table>
<p>Generated by Open Ledger Toolkit. Verify GST rates and place of supply before issuing.</p>
<button onclick="window.print()">Print / Save as PDF</button>
</body></html>
"""
