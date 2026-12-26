"""Local web UI — control the suite from a browser on your network.

    python -m open_ledger serve                 # this computer only
    python -m open_ledger serve --lan           # whole local network
    python -m open_ledger serve --lan --token SECRET

Zero dependencies (standard-library HTTP server). The pages live in
static/; this module is the JSON API behind them. Data lives in a
local JSON store. Binding to the LAN exposes your books to everyone on
that network — use --token and a trusted network only.
"""

from __future__ import annotations

import json
import secrets
import threading
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .compliance import (TDS_SECTIONS, Employee, TdsDeduction,
                         compliance_calendar, compute_payslip,
                         gstr1_summary, gstr3b_summary, payroll_journal,
                         payroll_register, render_payslip_html,
                         tds_register)
from .core import ZERO, JournalLine, format_money, money
from .ocr import capture_and_post, extract_text
from .reporting import _is_cash_account, monthly_profit_and_loss
from .schedule3 import (TEXT_NOTES, build_pack, financial_year,
                        period_ledger, schedule_iii_ageing)
from .statements import (ASSET_LINES, BALANCE_SHEET_SECTIONS, INCOME_LINES,
                         PL_LINES)
from .store import DOCUMENT_CATEGORIES, Store
from .subledger import InvoiceLine, render_sales_invoice_html

STATIC = Path(__file__).with_name("static")
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
MAX_BODY = 25 * 1024 * 1024
LOOPBACK = {"127.0.0.1", "localhost", "[::1]"}
SETTINGS = ("company_name", "company_gstin", "company_state",
            "company_address", "company_cin", "framework",
            "shares_outstanding", "face_value")


def _date(text, default: date | None = None) -> date:
    if not text:
        if default is None:
            raise ValueError("Enter a date.")
        return default
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise ValueError(f"Not a valid date: {text}") from None


def _period(query: dict) -> tuple[date, date]:
    start, end = financial_year(date.today())
    return (_date(query.get("from", [""])[0], start),
            _date(query.get("to", [""])[0], end))


def _month(query_or_value) -> str:
    text = query_or_value or date.today().strftime("%Y-%m")
    _date(f"{text}-01")
    return text


def _pack(store: Store, start: date, end: date) -> dict:
    settings = store.settings

    def number(key):
        return Decimal(settings[key]) if settings.get(key) else None
    return build_pack(
        store.chart(), store.journal_entries(), start, end,
        division=2 if settings["framework"] == "ind-as" else 1,
        subledger=store.subledger(), journal=store.data["journal"],
        note_texts=store.data["notes"],
        shares=number("shares_outstanding"),
        face_value=number("face_value"))


def _invoice_dict(subledger, invoice) -> dict:
    return {**invoice.to_dict(),
            "party_name": subledger.parties[invoice.party_id].name,
            "taxable": invoice.taxable_value, "tax": invoice.tax_amount,
            "total": invoice.total, "outstanding": invoice.outstanding}


# --------------------------------------------------------------- GET routes

def get_settings(store, query):
    return store.settings


def get_dashboard(store, query):
    start, end = _period(query)
    entries = store.journal_entries()
    pack = _pack(store, start, end)
    monthly = monthly_profit_and_loss(
        store.reporting_chart(),
        [e for e in entries if start <= e.entry_date <= end])
    return {
        **pack["summary"],
        "months": [{key: row[key] for key in (
            "month", "revenue", "expenses", "profit")} for row in monthly],
        "current_ratio": next(r["value"] for r in pack["ratios"]
                              if r["name"] == "current_ratio"),
        "operating": pack["cash_flow"]["operating"],
        "investing": pack["cash_flow"]["investing"],
        "financing": pack["cash_flow"]["financing"],
        "balanced": pack["balanced"],
        "unmapped_groups": pack["unmapped_groups"],
        "recent": _voucher_list(store, start, end)[:8],
    }


def get_accounts(store, query):
    used = {line["account_code"] for row in store.data["journal"]
            for line in row["lines"]}
    chart = store.chart()
    ledger = period_ledger(chart, store.journal_entries(), *_period(query))
    return {
        "accounts": sorted(({
            "code": account.code, "name": account.name,
            "type": account.account_type, "group": account.reporting_group,
            "is_active": account.is_active, "used": account.code in used,
            "is_cash": _is_cash_account(chart, account.code),
            "balance": ledger.balance(account.code),
        } for account in chart), key=lambda row: row["code"]),
        "lines": {
            "asset": [line for line in BALANCE_SHEET_SECTIONS
                      if line in ASSET_LINES],
            "liability": [line for line, section
                          in BALANCE_SHEET_SECTIONS.items()
                          if section.endswith("liabilities")],
            "equity": [line for line, section
                       in BALANCE_SHEET_SECTIONS.items()
                       if section == "Equity"],
            "revenue": [line for line in PL_LINES if line in INCOME_LINES]
            + ["Exceptional items"],
            "expense": [line for line in PL_LINES
                        if line not in INCOME_LINES]
            + ["Other comprehensive income"],
        }}


def get_document_types(store, query):
    counts: dict[str, int] = {}
    for row in store.data["journal"]:
        kind = row.get("voucher_type", "JV")
        counts[kind] = counts.get(kind, 0) + 1
    return {"categories": DOCUMENT_CATEGORIES,
            "types": [{**row, "used": counts.get(row["code"], 0)}
                      for row in store.data["document_types"]]}


def _voucher_list(store, start, end) -> list[dict]:
    reversed_ids = {row["reversal_of"] for row in store.data["journal"]
                    if row.get("reversal_of")}
    rows = [{
        "entry_id": row["entry_id"], "date": row["date"],
        "voucher_type": row.get("voucher_type", "JV"),
        "narration": row.get("narration", ""),
        "party": next((line["party"] for line in row["lines"]
                       if line.get("party")), ""),
        "reference": next((line["reference"] for line in row["lines"]
                           if line.get("reference")), ""),
        "amount": sum((money(line["debit"]) for line in row["lines"]), ZERO),
        "reversed": row["entry_id"] in reversed_ids,
        "reversal_of": row.get("reversal_of", ""),
    } for row in store.data["journal"]
        if start.isoformat() <= row["date"] <= end.isoformat()]
    # Newest first; same-day vouchers in reverse order of posting.
    return sorted(reversed(rows), key=lambda row: row["date"], reverse=True)


def get_vouchers(store, query):
    return _voucher_list(store, *_period(query))


def get_voucher(store, query):
    row = store.journal_row(query["id"][0])
    chart = store.chart()
    return {
        **row,
        "reversed_by": next(
            (other["entry_id"] for other in store.data["journal"]
             if other.get("reversal_of") == row["entry_id"]), ""),
        "type_name": next(
            (kind["name"] for kind in store.data["document_types"]
             if kind["code"] == row.get("voucher_type")), "Voucher"),
        "lines": [{**line,
                   "account_name": chart.get(line["account_code"]).name}
                  for line in row["lines"]]}


def get_ledger(store, query):
    start, end = _period(query)
    chart = store.chart()
    account = chart.get(query["code"][0])
    # Income and expense accounts restart each period, like the books.
    carries = account.account_type in ("asset", "liability", "equity")
    opening, rows = ZERO, []
    for entry in sorted(store.journal_entries(),
                        key=lambda e: (e.entry_date, e.entry_id)):
        for line in entry.lines:
            if line.account_code != account.code or entry.entry_date > end:
                continue
            if entry.entry_date < start:
                opening += (line.debit - line.credit) if carries else ZERO
                continue
            others = {other.account_code for other in entry.lines
                      if other.account_code != account.code}
            rows.append({
                "date": entry.entry_date, "entry_id": entry.entry_id,
                "voucher_type": entry.voucher_type,
                "particulars": ", ".join(
                    chart.get(code).name
                    for code in sorted(others)),
                "narration": line.narration or entry.narration,
                "party": line.party, "reference": line.reference,
                "debit": line.debit, "credit": line.credit})
    balance = opening
    for row in rows:
        balance += row["debit"] - row["credit"]
        row["balance"] = balance
    return {"code": account.code, "name": account.name,
            "type": account.account_type, "group": account.reporting_group,
            "opening": opening, "rows": rows,
            "debit": sum((row["debit"] for row in rows), ZERO),
            "credit": sum((row["credit"] for row in rows), ZERO),
            "closing": balance}


def get_trial_balance(store, query):
    ledger = period_ledger(store.chart(), store.journal_entries(),
                           *_period(query))
    debit, credit = ledger.trial_balance_totals()
    return {"rows": ledger.trial_balance(), "debit": debit,
            "credit": credit}


def get_financials(store, query):
    return _pack(store, *_period(query))


def get_parties(store, query):
    subledger = store.subledger()
    return [{**party.to_dict(),
             "outstanding": subledger.party_outstanding(party.party_id)}
            for party in subledger.parties.values()]


def get_invoices(store, query):
    subledger = store.subledger()
    return [_invoice_dict(subledger, invoice)
            for invoice in reversed(subledger.invoices.values())]


def get_ageing(store, query):
    as_on = _date(query.get("to", [""])[0], date.today())
    return {kind: schedule_iii_ageing(
        store.subledger(), store.data["journal"], kind, as_on)
        for kind in ("sales", "purchase")}


def _employees(store) -> list[Employee]:
    return [Employee(**row) for row in store.data["employees"]]


def _payroll_entry_id(store, month: str) -> tuple[str, str]:
    """(posted entry id or "", id to use for the next posting). A month
    can be posted again only after its journal is reversed."""
    base = f"JE-PAYROLL-{month}"
    reversed_ids = {row.get("reversal_of") for row in store.data["journal"]}
    posted = [row["entry_id"] for row in store.data["journal"]
              if row["entry_id"] == base
              or row["entry_id"].startswith(f"{base}-R")]
    live = [entry_id for entry_id in posted if entry_id not in reversed_ids]
    return (live[0] if live else "",
            f"{base}-R{len(posted)}" if posted else base)


def get_payroll(store, query):
    month = _month(query.get("month", [""])[0])
    register = payroll_register(_employees(store), month)
    return {
        "month": month,
        "payslips": [{
            "employee_id": slip.employee.employee_id,
            "name": slip.employee.name, "gross": slip.gross,
            "employee_pf": slip.employee_pf,
            "employee_esi": slip.employee_esi,
            "professional_tax": slip.professional_tax, "tds": slip.tds,
            "net_pay": slip.net_pay,
            "cost_to_company": slip.cost_to_company,
        } for slip in register["payslips"]],
        "totals": register["totals"],
        "posted": _payroll_entry_id(store, month)[0]}


def get_gst(store, query):
    month = _month(query.get("month", [""])[0])
    subledger = store.subledger()
    return {"gstr1": gstr1_summary(subledger, month),
            "gstr3b": gstr3b_summary(subledger, month)}


def get_tds(store, query):
    return {**tds_register([TdsDeduction(**row) for row
                            in store.data["tds_deductions"]]),
            "sections": {code: info["description"]
                         for code, info in TDS_SECTIONS.items()}}


def get_calendar(store, query):
    return compliance_calendar(
        int(query.get("year", [date.today().year])[0]))


def get_invoice_html(store, query) -> str:
    subledger = store.subledger()
    invoice = subledger.invoices[query["id"][0]]
    settings = store.settings
    return render_sales_invoice_html(
        invoice, {"name": settings["company_name"],
                  "gstin": settings.get("company_gstin", ""),
                  "address": settings.get("company_address", "")},
        subledger.parties[invoice.party_id])


def get_payslip_html(store, query) -> str:
    month = _month(query.get("month", [""])[0])
    for employee in _employees(store):
        if employee.employee_id == query["id"][0]:
            return render_payslip_html(compute_payslip(employee, month),
                                       store.settings["company_name"])
    raise ValueError("Employee not found.")


# -------------------------------------------------------------- POST routes

def post_settings(store, payload):
    changes = {key: str(payload[key]).strip() for key in SETTINGS
               if key in payload}
    if changes.get("framework", "ind-as") not in ("ind-as", "indian-gaap"):
        raise ValueError("Unknown framework.")
    if "company_name" in changes and not changes["company_name"]:
        raise ValueError("Company name is required.")
    for key in ("shares_outstanding", "face_value"):
        if changes.get(key):
            value = money(changes[key])
            if value <= 0:
                raise ValueError("Shares and face value must be above zero.")
            changes[key] = str(value)
    store.settings.update(changes)
    store.save()
    return store.settings


def post_account(store, payload):
    if payload.get("is_new") and payload["code"].strip() in store.chart():
        raise ValueError(f"Account {payload['code']} already exists.")
    return store.save_account(
        payload["code"], payload["name"], payload["type"],
        payload["group"], payload.get("is_active", True))


def post_document_type(store, payload):
    if payload.get("is_new") and any(
            row["code"] == payload["code"].strip().upper()
            for row in store.data["document_types"]):
        raise ValueError(
            f"Document type {payload['code'].upper()} already exists.")
    return store.save_document_type(
        payload["code"], payload["name"], payload["category"],
        payload["prefix"], payload.get("next_number") or 1,
        payload.get("reference_required", False),
        payload.get("is_active", True))


def post_document_type_delete(store, payload):
    store.delete_document_type(payload["code"])
    return {"deleted": payload["code"]}


def post_voucher(store, payload):
    lines = []
    for number, row in enumerate(payload["lines"], start=1):
        debit, credit = money(row.get("debit")), money(row.get("credit"))
        code = (row.get("account_code") or "").strip()
        if not (code or debit or credit):
            continue
        if not code:
            raise ValueError(f"Line {number}: choose an account.")
        try:
            lines.append(JournalLine(
                code, debit=debit, credit=credit,
                narration=(row.get("narration") or "").strip(),
                cost_centre=(row.get("cost_centre") or "").strip(),
                party=(row.get("party") or "").strip()))
        except ValueError as error:
            raise ValueError(f"Line {number}: {error}") from None
    entry = store.post_voucher(
        payload["document_type"], _date(payload.get("date")), lines,
        narration=payload.get("narration", ""),
        reference=payload.get("reference", ""))
    return {"entry_id": entry.entry_id}


def post_voucher_reverse(store, payload):
    entry = store.reverse_voucher(payload["id"], _date(payload.get("date")))
    return {"entry_id": entry.entry_id}


def post_note(store, payload):
    key = payload["key"]
    if key not in TEXT_NOTES and key not in (
            "eps", "ratios", *BALANCE_SHEET_SECTIONS, *PL_LINES):
        raise ValueError(f"Unknown note: {key}")
    store.data["notes"][key] = str(payload.get("text", "")).strip()
    store.save()
    return {"key": key}


def post_party(store, payload):
    subledger = store.subledger()
    if not payload["name"].strip():
        raise ValueError("Name is required.")
    party = subledger.create_party(
        payload["name"].strip(), payload.get("party_type", "customer"),
        gstin=payload.get("gstin", ""), pan=payload.get("pan", ""),
        email=payload.get("email", ""), address=payload.get("address", ""),
        state_code=(payload.get("state_code") or "").strip(),
        credit_days=int(payload.get("credit_days") or 0),
        credit_limit=money(payload.get("credit_limit")),
        msme=bool(payload.get("msme")))
    store.save_subledger(subledger)
    return party.to_dict()


def post_invoice(store, payload):
    """Sales or purchase invoice with its journal, saved together."""
    subledger = store.subledger()
    lines = []
    for number, row in enumerate(payload["lines"], start=1):
        line = InvoiceLine(
            description=(row.get("description") or "").strip(),
            quantity=Decimal(str(row.get("quantity") or 1)),
            rate=money(row.get("rate")),
            gst_rate_percent=Decimal(str(row.get("gst_rate_percent") or 0)),
            hsn_sac=(row.get("hsn_sac") or "").strip())
        if not line.description or line.taxable_value <= 0:
            raise ValueError(f"Line {number}: enter a description, and a "
                             "quantity and rate above zero.")
        if not 0 <= line.gst_rate_percent <= 100:
            raise ValueError(f"Line {number}: GST % must be 0 to 100.")
        lines.append(line)
    if not lines:
        raise ValueError("Add at least one line.")
    if payload.get("party_id") not in subledger.parties:
        raise ValueError("Choose a customer or vendor first.")
    state = store.settings.get("company_state", "")
    day = _date(payload.get("date"), date.today())
    accounts = {}
    if payload["type"] == "sales":
        invoice = subledger.create_sales_invoice(
            payload["party_id"], lines, invoice_date=day, seller_state=state)
        expected, key = "revenue", "revenue"
    elif payload["type"] == "purchase":
        invoice = subledger.create_purchase_invoice(
            payload["party_id"], lines, payload.get("invoice_number", ""),
            invoice_date=day, buyer_state=state)
        expected, key = None, "expense"
    else:
        raise ValueError("Invoice type must be sales or purchase.")
    if payload.get("account_code"):
        account = store.chart().get(payload["account_code"])
        if expected and account.account_type != expected:
            raise ValueError(f"{account.name} is not an income account.")
        accounts[key] = account.code
    entry = subledger.invoice_journal(invoice, accounts)
    store.post_journal(entry, subledger=subledger,
                       invoice_id=invoice.invoice_id)
    return {**_invoice_dict(subledger, invoice), "entry_id": entry.entry_id}


def post_invoice_payment(store, payload):
    entry = store.record_invoice_payment(
        payload["invoice_id"], money(payload.get("amount")),
        _date(payload.get("date")), payload["cash_account"],
        reference=payload.get("reference", ""))
    return {"entry_id": entry.entry_id}


def post_employee(store, payload):
    if not payload["name"].strip():
        raise ValueError("Name is required.")
    employees = store.data["employees"]
    employee = Employee(
        employee_id=f"EMP-{len(employees) + 1:04d}",
        name=payload["name"].strip(),
        monthly_gross=money(payload["monthly_gross"]),
        monthly_tds=money(payload.get("monthly_tds")))
    if employee.monthly_gross <= 0:
        raise ValueError("Monthly gross must be above zero.")
    employees.append({
        "employee_id": employee.employee_id, "name": employee.name,
        "monthly_gross": str(employee.monthly_gross),
        "monthly_tds": str(employee.monthly_tds)})
    store.save()
    return {"employee_id": employee.employee_id}


def post_payroll(store, payload):
    month = _month(payload.get("month"))
    register = payroll_register(_employees(store), month)
    if not register["payslips"]:
        raise ValueError("Add employees first.")
    posted, entry_id = _payroll_entry_id(store, month)
    if posted:
        raise ValueError(f"Payroll for {month} is already posted "
                         f"({posted}).")
    year, number = map(int, month.split("-"))
    month_end = date.fromordinal(
        date(year + number // 12, number % 12 + 1, 1).toordinal() - 1)
    entry = payroll_journal(register, month_end)
    entry.entry_id = entry_id
    store.post_journal(entry)
    return {"entry_id": entry.entry_id}


def post_tds(store, payload):
    deduction = TdsDeduction(
        deductee=payload["deductee"].strip(), pan=payload.get("pan", ""),
        section=payload["section"],
        payment_date=_date(payload.get("payment_date"), date.today()),
        amount_paid=money(payload["amount_paid"]),
        rate_percent=payload.get("rate_percent") or None)
    if not deduction.deductee or deduction.amount_paid <= 0:
        raise ValueError("Enter the deductee and an amount above zero.")
    store.data["tds_deductions"].append({
        "deductee": deduction.deductee, "pan": deduction.pan,
        "section": deduction.section,
        "payment_date": deduction.payment_date.isoformat(),
        "amount_paid": str(deduction.amount_paid),
        "rate_percent": str(deduction.rate_percent)})
    store.save()
    return {"tds_amount": deduction.tds_amount}


def post_tds_challan(store, payload):
    if not payload["challan_number"].strip():
        raise ValueError("Challan number is required.")
    index = int(payload["index"])
    rows = store.data["tds_deductions"]
    if not 0 <= index < len(rows):
        raise ValueError("Deduction not found.")
    rows[index]["challan_number"] = payload["challan_number"].strip()
    store.save()
    return {"index": index}


GET_ROUTES = {
    "/api/settings": get_settings, "/api/dashboard": get_dashboard,
    "/api/accounts": get_accounts,
    "/api/document-types": get_document_types,
    "/api/vouchers": get_vouchers, "/api/voucher": get_voucher,
    "/api/ledger": get_ledger, "/api/trial-balance": get_trial_balance,
    "/api/financials": get_financials, "/api/parties": get_parties,
    "/api/invoices": get_invoices, "/api/ageing": get_ageing,
    "/api/payroll": get_payroll, "/api/gst": get_gst, "/api/tds": get_tds,
    "/api/compliance-calendar": get_calendar,
    "/api/invoice-html": get_invoice_html,
    "/api/payslip-html": get_payslip_html,
}
POST_ROUTES = {
    "/api/settings": post_settings, "/api/accounts": post_account,
    "/api/document-types": post_document_type,
    "/api/document-types/delete": post_document_type_delete,
    "/api/vouchers": post_voucher,
    "/api/vouchers/reverse": post_voucher_reverse,
    "/api/notes": post_note, "/api/parties": post_party,
    "/api/invoices": post_invoice,
    "/api/invoices/payment": post_invoice_payment,
    "/api/employees": post_employee, "/api/payroll": post_payroll,
    "/api/tds": post_tds, "/api/tds/challan": post_tds_challan,
}


class Handler(BaseHTTPRequestHandler):
    store: Store = None  # set by serve()
    token: str = ""
    # ponytail: one lock for the whole store; fine for an office, move to
    # a database before many people post at once.
    lock = threading.RLock()

    def log_message(self, *args):  # keep console clean
        pass

    def _authorised(self, query: dict) -> bool:
        if not self.token:
            return True
        supplied = (query.get("token", [""])[0]
                    or self.headers.get("X-Open-Ledger-Token", ""))
        return secrets.compare_digest(supplied.encode(),
                                      self.token.encode())

    def _trusted_origin(self) -> bool:
        """Refuse requests other web sites make through this browser."""
        host = self.headers.get("Host", "")
        if (self.server.server_address[0] == "127.0.0.1"
                and host.rsplit(":", 1)[0] not in LOOPBACK):
            return False
        origin = self.headers.get("Origin")
        return origin is None or urlparse(origin).netloc == host

    def _send(self, status: int, body, content_type="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, default=str).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _run(self, work):
        """Run a route; report problems as JSON, never crash the server."""
        try:
            with self.lock:
                return work()
        except KeyError as error:
            return self._send(400, {"error": f"Missing or unknown: {error}"})
        except Exception as error:
            return self._send(400, {"error": str(error) or repr(error)})

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if not self._trusted_origin():
            return self._send(403, {"error": "Request refused."})
        if parsed.path in STATIC_FILES:
            name, content_type = STATIC_FILES[parsed.path]
            return self._send(200, (STATIC / name).read_bytes(),
                              content_type)
        if not self._authorised(query):
            return self._send(401, {"error": "Invalid or missing token."})
        route = GET_ROUTES.get(parsed.path)
        if route is None:
            return self._send(404, {"error": "Not found."})

        def work():
            body = route(self.store, query)
            return self._send(200, body, (
                "text/html; charset=utf-8" if isinstance(body, str)
                else "application/json"))
        return self._run(work)

    def do_POST(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if not self._trusted_origin():
            return self._send(403, {"error": "Request refused."})
        if not self._authorised(query):
            return self._send(401, {"error": "Invalid or missing token."})
        if int(self.headers.get("Content-Length") or 0) > MAX_BODY:
            self.close_connection = True
            return self._send(413, {"error": "File too large (25 MB max)."})
        if parsed.path == "/api/ocr":
            return self._run(lambda: self._handle_ocr_upload(query))

        def work():
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
            if parsed.path == "/api/ocr-text":
                return self._capture_and_maybe_post(
                    payload["text"], force=payload.get("post") is True)
            route = POST_ROUTES.get(parsed.path)
            if route is None:
                return self._send(404, {"error": "Not found."})
            return self._send(201, route(self.store, payload))
        return self._run(work)

    def _capture_and_maybe_post(self, text: str, force: bool = False):
        result = capture_and_post(self.store, text, force=force)
        return self._send(201 if result["posted"] else 200, {
            "vendor": result["party"].name,
            "created_vendor": result["created_vendor"],
            "invoice_number": result["invoice"].invoice_number,
            "total": format_money(result["invoice"].total),
            "confidence_percent": result["parse"]["confidence_percent"],
            "warnings": result["parse"]["warnings"],
            "needs_review": result["parse"]["needs_review"],
            "journal_posted": result["posted"],
            "text": text,
        })

    def _handle_ocr_upload(self, query: dict):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        boundary = content_type.split("boundary=")[-1].encode()
        filename, file_bytes, engine = "upload", b"", "auto"
        for part in body.split(b"--" + boundary):
            if b'name="file"' in part:
                header, _, data = part.partition(b"\r\n\r\n")
                for token in header.split(b";"):
                    if b"filename=" in token:
                        filename = token.split(b"=", 1)[1].split(
                            b"\r\n", 1)[0].strip(
                            b' "\r\n').decode(errors="replace")
                file_bytes = data.rstrip(b"\r\n-")
            elif b'name="engine"' in part:
                engine = part.partition(b"\r\n\r\n")[2].strip(
                    b"\r\n-").decode(errors="replace") or "auto"
        if not file_bytes:
            return self._send(400, {"error": "No file received."})
        suffix = Path(filename).suffix or ".png"
        temp = Path(f".open-ledger-upload{suffix}")
        temp.write_bytes(file_bytes)
        try:
            extracted = extract_text(temp, engine)
        finally:
            temp.unlink(missing_ok=True)
        return self._capture_and_maybe_post(extracted["text"])


def serve(host: str = "127.0.0.1", port: int = 8765,
          data_path: str = "open_ledger_data.json",
          token: str = "") -> None:
    Handler.store = Store(data_path)
    Handler.token = token
    server = ThreadingHTTPServer((host, port), Handler)
    scope = "local network" if host == "0.0.0.0" else "this computer"
    print(f"Open Ledger web UI ({scope}): http://{host}:{port}/"
          + (f"?token={token}" if token else ""))
    if host == "0.0.0.0" and not token:
        print("WARNING: LAN access without a token — anyone on this "
              "network can see and change the books. Use --token.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
