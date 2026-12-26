"""Local web UI — control the suite from a browser on your network.

    python -m open_ledger serve                 # this computer only
    python -m open_ledger serve --lan           # whole local network
    python -m open_ledger serve --lan --token SECRET

Zero dependencies (standard-library HTTP server). Data lives in a
local JSON store. Binding to the LAN exposes your books to everyone on
that network — use --token and a trusted network only.
"""

from __future__ import annotations

import json
import secrets
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .compliance import (Employee, TdsDeduction, compliance_calendar,
                         gstr1_summary, gstr3b_summary, payroll_register,
                         tds_register)
from .core import GeneralLedger, format_money, money
from .ocr import capture_vendor_invoice, extract_text, parse_invoice_text
from .ratios import compute_ratios
from .reporting import mis_pack
from .statements import financial_statements, render_statements_text
from .store import Store
from .subledger import InvoiceLine, render_sales_invoice_html

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Open Ledger — Local Suite</title>
<style>
*{box-sizing:border-box}
body{font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;
background:#f4f5f9;color:#191c24}
.layout{display:flex;min-height:100vh}
aside{width:228px;background:#fff;padding:22px 16px;position:sticky;top:0;
height:100vh;border-right:1px solid #eceef4;display:flex;flex-direction:column}
.logo{display:flex;align-items:center;gap:10px;font-weight:800;font-size:19px;
padding:2px 8px 22px}
.logo .mark{width:34px;height:34px;border-radius:10px;background:#ff5a1f;
color:#fff;display:grid;place-items:center;font-size:18px}
nav{display:flex;flex-direction:column;gap:4px}
nav button{border:0;background:transparent;padding:11px 14px;border-radius:12px;
cursor:pointer;font-size:14px;text-align:left;color:#5b6070;font-weight:600}
nav button:hover{background:#f4f5f9}
nav button.active{background:#191c24;color:#fff}
.side-note{margin-top:auto;background:#fff3ec;border-radius:16px;padding:16px;
font-size:13px;color:#7a3a1c}
.content{flex:1;min-width:0}
header{padding:22px 30px 6px;display:flex;justify-content:space-between;
align-items:center;flex-wrap:wrap;gap:12px}
header h1{font-size:24px;margin:0;letter-spacing:-.02em}
header .sub{color:#8a8f9e;font-size:13px;margin-top:3px}
.toggle{display:flex;align-items:center;gap:10px;font-size:13px;font-weight:700;
background:#fff;padding:9px 14px;border-radius:999px;
box-shadow:0 1px 3px rgba(20,24,40,.06)}
.switch{position:relative;width:52px;height:28px;background:#d8dbe4;
border-radius:999px;cursor:pointer;transition:.2s;flex:none}
.switch.on{background:#ff5a1f}
.switch::after{content:"";position:absolute;top:3px;left:3px;width:22px;
height:22px;background:#fff;border-radius:50%;transition:.2s;
box-shadow:0 1px 3px rgba(0,0,0,.2)}
.switch.on::after{left:27px}
main{max-width:1120px;margin:0 auto;padding:18px 30px 40px}
.card{background:#fff;border-radius:20px;padding:22px;margin-bottom:16px;
box-shadow:0 1px 3px rgba(20,24,40,.05)}
.card h3{margin-top:0;letter-spacing:-.01em}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));
gap:14px;margin-bottom:16px}
.kpi{background:#fff;border-radius:20px;padding:20px;
box-shadow:0 1px 3px rgba(20,24,40,.05)}
.kpi:first-child{background:#ff5a1f;color:#fff}
.kpi:first-child .label{color:#ffd9c9}
.kpi .label{font-size:12px;text-transform:uppercase;letter-spacing:.06em;
color:#8a8f9e;font-weight:700}
.kpi .value{font-size:26px;font-weight:800;letter-spacing:-.02em;margin-top:7px}
table{width:100%;border-collapse:collapse}
th{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#8a8f9e;
text-align:left;padding:9px 8px}
td{padding:10px 8px;border-top:1px solid #f0f1f6;font-size:14px}
input,select,textarea{padding:10px 12px;border:1px solid #e3e6ee;
border-radius:12px;margin:4px 4px 4px 0;font-size:14px;background:#fbfbfc}
button.primary{background:#191c24;color:#fff;border:0;padding:11px 20px;
border-radius:999px;cursor:pointer;font-size:14px;font-weight:700}
button.primary:hover{background:#ff5a1f}
pre{background:#191c24;color:#e8ecf6;padding:18px;border-radius:16px;overflow:auto}
.msg{padding:12px 16px;border-radius:14px;margin:10px 0;display:none;font-weight:600}
.msg.ok{background:#e2f2e7}.msg.err{background:#fbe4e4}
a{color:#ff5a1f;font-weight:700;text-decoration:none}
@media(max-width:820px){aside{width:74px;padding:18px 10px}
.logo span,.side-note{display:none}nav button{font-size:0;padding:13px}
nav button::first-letter{font-size:15px}main{padding:14px}header{padding:16px}}
</style></head><body>
<div class="layout">
<aside>
<div class="logo"><div class="mark">◈</div><span>Open Ledger</span></div>
<nav>
<button data-tab="dashboard" class="active">Overview</button>
<button data-tab="parties">Customers &amp; Vendors</button>
<button data-tab="invoices">Invoices</button>
<button data-tab="ocr">Vendor Invoice OCR</button>
<button data-tab="statements">Statements</button>
<button data-tab="ratios">Ratios</button>
<button data-tab="compliance">Payroll · GST · TDS</button>
</nav>
<div class="side-note"><strong>Your books, your computer.</strong><br>
Data stays local. Back up open_ledger_data.json regularly.</div>
</aside>
<div class="content">
<header><div><h1 id="company">…</h1>
<div class="sub">Stay on top of your books, monitor progress, and track status.</div></div>
<div class="toggle"><span>Indian GAAP</span>
<div id="frameworkSwitch" class="switch on" title="Framework toggle"></div>
<span>Ind AS</span></div></header>
<main><div id="msg" class="msg"></div><section id="view"></section></main>
</div></div>
<script>
const token = new URLSearchParams(location.search).get("token") || "";
async function api(path, options={}) {
  const sep = path.includes("?") ? "&" : "?";
  const res = await fetch(path + (token ? sep + "token=" + token : ""), {
    headers: {"Content-Type": "application/json"}, ...options});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}
function msg(text, ok=true) {
  const el = document.getElementById("msg");
  el.textContent = text; el.className = "msg " + (ok ? "ok" : "err");
  el.style.display = "block";
  setTimeout(() => el.style.display = "none", 6000);
}
const esc = s => String(s ?? "").replace(/[&<>"]/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let framework = "ind-as";

async function refreshHeader() {
  const s = await api("/api/settings");
  document.getElementById("company").textContent = s.company_name;
  framework = s.framework;
  document.getElementById("frameworkSwitch").classList.toggle(
    "on", framework === "ind-as");
}
document.getElementById("frameworkSwitch").onclick = async () => {
  framework = framework === "ind-as" ? "indian-gaap" : "ind-as";
  await api("/api/settings", {method: "POST",
    body: JSON.stringify({framework})});
  await refreshHeader();
  msg("Framework: " + (framework === "ind-as" ? "Ind AS" : "Indian GAAP"));
  show(currentTab);
};

const views = {
  async dashboard(el) {
    const d = await api("/api/dashboard");
    el.innerHTML = `<div class="cards">${Object.entries(d.kpis).map(
      ([k,v]) => `<div class="kpi"><div class="label">${esc(k.replaceAll("_"," "))}</div>
      <div class="value">${esc(v)}</div></div>`).join("")}</div>
      <div class="card"><h3>Outstanding</h3>
      <p>Receivables: <strong>${esc(d.receivables)}</strong> ·
      Payables: <strong>${esc(d.payables)}</strong></p></div>`;
  },
  async parties(el) {
    const parties = await api("/api/parties");
    el.innerHTML = `<div class="card"><h3>Add customer / vendor</h3>
      <input id="pname" placeholder="Name">
      <select id="ptype"><option>customer</option><option>vendor</option>
      <option>both</option></select>
      <input id="pgstin" placeholder="GSTIN (optional)">
      <input id="pemail" placeholder="Email">
      <input id="pdays" type="number" value="30" title="Credit days">
      <button class="primary" onclick="addParty()">Add</button></div>
      <div class="card"><table><tr><th>ID</th><th>Name</th><th>Type</th>
      <th>GSTIN</th><th>Outstanding</th></tr>
      ${parties.map(p => `<tr><td>${esc(p.party_id)}</td><td>${esc(p.name)}</td>
      <td>${esc(p.party_type)}</td><td>${esc(p.gstin)}</td>
      <td>${esc(p.outstanding)}</td></tr>`).join("")}</table></div>`;
  },
  async invoices(el) {
    const [invoices, parties] = await Promise.all(
      [api("/api/invoices"), api("/api/parties")]);
    const customers = parties.filter(p => p.party_type !== "vendor");
    el.innerHTML = `<div class="card"><h3>Create revenue (sales) invoice</h3>
      <select id="customer">${customers.map(p =>
        `<option value="${esc(p.party_id)}">${esc(p.name)}</option>`).join("")}</select>
      <input id="idesc" placeholder="Description" value="Professional services">
      <input id="iqty" type="number" value="1" title="Qty">
      <input id="irate" type="number" placeholder="Rate">
      <input id="igst" type="number" value="18" title="GST %">
      <button class="primary" onclick="createInvoice()">Create invoice</button>
      </div>
      <div class="card"><table><tr><th>Number</th><th>Party</th><th>Type</th>
      <th>Date</th><th>Total</th><th>Outstanding</th><th>Status</th><th></th></tr>
      ${invoices.map(i => `<tr><td>${esc(i.invoice_number)}</td>
      <td>${esc(i.party_name)}</td><td>${esc(i.invoice_type)}</td>
      <td>${esc(i.invoice_date)}</td><td>${esc(i.total)}</td>
      <td>${esc(i.outstanding)}</td><td>${esc(i.status)}</td>
      <td>${i.invoice_type === "sales"
        ? `<a target="_blank" href="/api/invoice-html?id=${esc(i.invoice_id)}${token ? "&token=" + token : ""}">Print</a>` : ""}</td></tr>`).join("")}
      </table></div>`;
  },
  async ocr(el) {
    el.innerHTML = `<div class="card"><h3>Upload vendor invoice</h3>
      <p>Image or text file. OCR extracts vendor, GSTIN, invoice number,
      taxable value and GST, creates the vendor if new, registers the
      purchase invoice, and drafts the journal. Low-confidence captures
      are flagged for review before posting.</p>
      <input type="file" id="ocrfile">
      <select id="engine"><option value="auto">Auto engine</option>
      <option value="lighton">LightOnOCR-2</option>
      <option value="tesseract">Tesseract</option></select>
      <button class="primary" onclick="uploadOcr()">Capture invoice</button>
      <div id="ocrresult"></div></div>
      <div class="card"><h3>Or paste invoice text</h3>
      <textarea id="ocrtext" rows="8" style="width:96%"></textarea><br>
      <button class="primary" onclick="pasteOcr()">Capture from text</button></div>`;
  },
  async statements(el) {
    const s = await api("/api/statements");
    el.innerHTML = `<div class="card"><h3>Financial statements
      (${framework === "ind-as" ? "Ind AS" : "Indian GAAP"})</h3>
      <pre>${esc(s.text)}</pre></div>`;
  },
  async ratios(el) {
    const ratios = await api("/api/ratios");
    el.innerHTML = `<div class="card"><table><tr><th>Ratio</th>
      <th>Category</th><th>Value</th></tr>
      ${Object.entries(ratios).map(([name, r]) =>
        `<tr><td>${esc(name.replaceAll("_"," "))}${r.schedule_iii_mandated ? " ★" : ""}</td>
        <td>${esc(r.category)}</td><td>${r.value ?? "—"}</td></tr>`).join("")}
      </table><p>★ Schedule III mandated ratio</p></div>`;
  },
  async compliance(el) {
    const month = new Date().toISOString().slice(0, 7);
    const [payroll, gst, tds] = await Promise.all([
      api("/api/payroll?month=" + month),
      api("/api/gst?month=" + month),
      api("/api/tds")]);
    el.innerHTML = `
    <div class="card"><h3>Add employee</h3>
      <input id="ename" placeholder="Name">
      <input id="egross" type="number" placeholder="Monthly gross">
      <input id="etds" type="number" placeholder="Monthly TDS" value="0">
      <button class="primary" onclick="addEmployee()">Add</button>
      <h3>Payroll ${month}</h3>
      <table><tr><th>Employee</th><th>Gross</th><th>PF</th><th>ESI</th>
      <th>Net pay</th></tr>
      ${payroll.payslips.map(p => `<tr><td>${esc(p.name)}</td>
      <td>${esc(p.gross)}</td><td>${esc(p.employee_pf)}</td>
      <td>${esc(p.employee_esi)}</td><td>${esc(p.net_pay)}</td></tr>`).join("")}
      </table><p>Total net pay: <strong>${esc(payroll.totals.net_pay)}</strong>
      · Cost to company: <strong>${esc(payroll.totals.cost_to_company)}</strong></p></div>
    <div class="card"><h3>GST workings ${month}</h3>
      <p>GSTR-1: ${gst.gstr1.invoice_count} invoices, taxable
      <strong>${esc(gst.gstr1.total_taxable)}</strong>, tax
      <strong>${esc(gst.gstr1.total_tax)}</strong></p>
      <p>GSTR-3B net cash payable:
      <strong>${esc(gst.gstr3b.total_cash_payable)}</strong></p></div>
    <div class="card"><h3>TDS tracking</h3>
      <input id="tdeductee" placeholder="Deductee">
      <input id="tpan" placeholder="PAN">
      <select id="tsection"><option>194C</option><option>194J</option>
      <option>194I</option><option>194H</option><option>194A</option>
      <option>194Q</option></select>
      <input id="tamount" type="number" placeholder="Amount paid">
      <button class="primary" onclick="addTds()">Record deduction</button>
      <table><tr><th>Deductee</th><th>Section</th><th>TDS</th>
      <th>Challan due</th><th>Status</th></tr>
      ${tds.rows.map(r => `<tr><td>${esc(r.deductee)}</td>
      <td>${esc(r.section)}</td><td>${esc(r.tds_amount)}</td>
      <td>${esc(r.challan_due_date)}</td>
      <td>${r.deposited ? "Deposited" : r.overdue ? "OVERDUE" : "Pending"}</td></tr>`).join("")}
      </table><p>Pending deposit: <strong>${esc(tds.pending_deposit)}</strong></p></div>`;
  },
};
let currentTab = "dashboard";
async function show(tab) {
  currentTab = tab;
  document.querySelectorAll("nav button").forEach(b =>
    b.classList.toggle("active", b.dataset.tab === tab));
  try { await views[tab](document.getElementById("view")); }
  catch (e) { msg(e.message, false); }
}
document.querySelectorAll("nav button").forEach(b =>
  b.onclick = () => show(b.dataset.tab));

async function addParty() {
  try {
    await api("/api/parties", {method: "POST", body: JSON.stringify({
      name: pname.value, party_type: ptype.value, gstin: pgstin.value,
      email: pemail.value, credit_days: Number(pdays.value)})});
    msg("Party added."); show("parties");
  } catch (e) { msg(e.message, false); }
}
async function createInvoice() {
  try {
    const inv = await api("/api/invoices/sales", {method: "POST",
      body: JSON.stringify({party_id: customer.value, lines: [{
        description: idesc.value, quantity: iqty.value,
        rate: irate.value, gst_rate_percent: igst.value}]})});
    msg("Invoice " + inv.invoice_number + " created and posted.");
    show("invoices");
  } catch (e) { msg(e.message, false); }
}
async function uploadOcr() {
  const file = document.getElementById("ocrfile").files[0];
  if (!file) return msg("Choose a file first.", false);
  const form = new FormData();
  form.append("file", file);
  form.append("engine", document.getElementById("engine").value);
  try {
    const res = await fetch("/api/ocr" + (token ? "?token=" + token : ""),
      {method: "POST", body: form});
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    document.getElementById("ocrresult").innerHTML =
      "<pre>" + esc(JSON.stringify(data, null, 2)) + "</pre>";
    msg(data.needs_review
      ? "Captured — review needed before posting."
      : "Captured and posted.");
  } catch (e) { msg(e.message, false); }
}
async function pasteOcr() {
  try {
    const data = await api("/api/ocr-text", {method: "POST",
      body: JSON.stringify({text: ocrtext.value})});
    msg(data.needs_review ? "Captured — review needed."
                          : "Captured and posted.");
    show("invoices");
  } catch (e) { msg(e.message, false); }
}
async function addEmployee() {
  try {
    await api("/api/employees", {method: "POST", body: JSON.stringify({
      name: ename.value, monthly_gross: egross.value,
      monthly_tds: etds.value})});
    msg("Employee added."); show("compliance");
  } catch (e) { msg(e.message, false); }
}
async function addTds() {
  try {
    await api("/api/tds", {method: "POST", body: JSON.stringify({
      deductee: tdeductee.value, pan: tpan.value,
      section: tsection.value, amount_paid: tamount.value})});
    msg("TDS deduction recorded."); show("compliance");
  } catch (e) { msg(e.message, false); }
}
refreshHeader().then(() => show("dashboard"));
</script></body></html>
"""


def _ledger(store: Store) -> GeneralLedger:
    ledger = GeneralLedger(store.chart())
    entries = store.journal_entries()
    if entries:
        ledger.post_many(entries)
    return ledger


class Handler(BaseHTTPRequestHandler):
    store: Store = None  # set by serve()
    token: str = ""

    def log_message(self, *args):  # keep console clean
        pass

    def _authorised(self, query: dict) -> bool:
        if not self.token:
            return True
        supplied = (query.get("token", [""])[0]
                    or self.headers.get("X-Open-Ledger-Token", ""))
        return secrets.compare_digest(supplied, self.token)

    def _send(self, status: int, body, content_type="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, default=str).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if not self._authorised(query):
            return self._send(401, {"error": "Invalid or missing token."})
        store = self.store
        try:
            if parsed.path == "/api/settings":
                return self._send(200, store.settings)
            if parsed.path == "/api/dashboard":
                subledger = store.subledger()
                entries = store.journal_entries()
                pack = mis_pack(store.chart(), entries) if entries else None
                kpis = {}
                if pack:
                    raw = pack["kpis"]
                    kpis = {
                        "revenue": format_money(raw["revenue"]),
                        "profit": format_money(raw["profit"]),
                        "profit_margin": f"{raw['profit_margin_percent']}%",
                        "cash_and_bank": format_money(raw["cash_and_bank"]),
                        "current_ratio": str(raw["current_ratio"] or "—"),
                    }
                totals = subledger.control_totals()
                return self._send(200, {
                    "kpis": kpis or {"revenue": "0.00", "profit": "0.00"},
                    "receivables": format_money(totals["trade_receivables"]),
                    "payables": format_money(totals["trade_payables"]),
                })
            if parsed.path == "/api/parties":
                subledger = store.subledger()
                return self._send(200, [
                    {**party.to_dict(),
                     "outstanding": format_money(
                         subledger.party_outstanding(party.party_id))}
                    for party in subledger.parties.values()])
            if parsed.path == "/api/invoices":
                subledger = store.subledger()
                return self._send(200, [
                    {**inv.to_dict(),
                     "party_name": subledger.parties[inv.party_id].name,
                     "total": format_money(inv.total),
                     "outstanding": format_money(inv.outstanding)}
                    for inv in subledger.invoices.values()])
            if parsed.path == "/api/invoice-html":
                subledger = store.subledger()
                invoice = subledger.invoices[query["id"][0]]
                buyer = subledger.parties[invoice.party_id]
                seller = {"name": store.settings["company_name"],
                          "gstin": store.settings.get("company_gstin", ""),
                          "address": ""}
                return self._send(
                    200, render_sales_invoice_html(invoice, seller, buyer),
                    "text/html; charset=utf-8")
            if parsed.path == "/api/statements":
                division = (2 if store.settings["framework"] == "ind-as"
                            else 1)
                statements = financial_statements(
                    _ledger(store), division=division)
                return self._send(200, {"text": render_statements_text(
                    statements, store.settings["company_name"])})
            if parsed.path == "/api/ratios":
                ledger = _ledger(store)
                pack = mis_pack(store.chart(), store.journal_entries()) \
                    if store.journal_entries() else None
                inputs = {}
                if pack:
                    k = pack["kpis"]
                    inputs = {
                        "revenue": k["revenue"], "net_profit": k["profit"],
                        "total_assets": k["total_assets"],
                        "total_equity": k["equity_including_profit"],
                        "total_liabilities": k["total_liabilities"],
                        "receivables": k["trade_receivables"],
                        "payables": k["trade_payables"],
                        "cash": k["cash_and_bank"],
                    }
                ratios = compute_ratios(inputs)
                return self._send(200, {
                    name: {**info,
                           "value": str(info["value"])
                           if info["value"] is not None else None}
                    for name, info in ratios.items()})
            if parsed.path == "/api/payroll":
                month = query.get("month", [date.today().strftime("%Y-%m")])[0]
                employees = [Employee(**row)
                             for row in store.data.get("employees", [])]
                register = payroll_register(employees, month)
                return self._send(200, {
                    "month": month,
                    "payslips": [{
                        "name": slip.employee.name,
                        "gross": format_money(slip.gross),
                        "employee_pf": format_money(slip.employee_pf),
                        "employee_esi": format_money(slip.employee_esi),
                        "net_pay": format_money(slip.net_pay),
                    } for slip in register["payslips"]],
                    "totals": {key: format_money(value) for key, value
                               in register["totals"].items()},
                })
            if parsed.path == "/api/gst":
                month = query.get("month", [date.today().strftime("%Y-%m")])[0]
                subledger = store.subledger()
                g1 = gstr1_summary(subledger, month)
                g3 = gstr3b_summary(subledger, month)
                return self._send(200, {
                    "gstr1": {"invoice_count": g1["invoice_count"],
                              "total_taxable": format_money(g1["total_taxable"]),
                              "total_tax": format_money(g1["total_tax"])},
                    "gstr3b": {"total_cash_payable": format_money(
                        g3["total_cash_payable"])},
                })
            if parsed.path == "/api/tds":
                deductions = [TdsDeduction(**row) for row
                              in store.data.get("tds_deductions", [])]
                register = tds_register(deductions)
                return self._send(200, {
                    "rows": [{**row,
                              "amount_paid": format_money(row["amount_paid"]),
                              "tds_amount": format_money(row["tds_amount"])}
                             for row in register["rows"]],
                    "pending_deposit": format_money(
                        register["pending_deposit"]),
                    "total_tds": format_money(register["total_tds"]),
                })
            if parsed.path == "/api/compliance-calendar":
                year = int(query.get("year", [date.today().year])[0])
                return self._send(200, compliance_calendar(year))
            return self._send(404, {"error": "Not found."})
        except Exception as error:  # surface as JSON, never crash server
            return self._send(400, {"error": str(error)})

    def do_POST(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if not self._authorised(query):
            return self._send(401, {"error": "Invalid or missing token."})
        store = self.store
        try:
            if parsed.path == "/api/ocr":
                return self._handle_ocr_upload(query)
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length) or b"{}")
            if parsed.path == "/api/settings":
                for key in ("company_name", "company_gstin",
                            "company_state", "framework"):
                    if key in payload:
                        store.settings[key] = payload[key]
                store.save()
                return self._send(200, store.settings)
            if parsed.path == "/api/parties":
                subledger = store.subledger()
                party = subledger.create_party(
                    payload["name"], payload.get("party_type", "customer"),
                    gstin=payload.get("gstin", ""),
                    email=payload.get("email", ""),
                    credit_days=int(payload.get("credit_days", 30)))
                store.save_subledger(subledger)
                return self._send(201, party.to_dict())
            if parsed.path == "/api/invoices/sales":
                subledger = store.subledger()
                lines = [InvoiceLine(
                    description=line.get("description", "Services"),
                    quantity=Decimal(str(line.get("quantity", 1))),
                    rate=money(line.get("rate", 0)),
                    gst_rate_percent=Decimal(
                        str(line.get("gst_rate_percent", 18))),
                    hsn_sac=line.get("hsn_sac", ""))
                    for line in payload["lines"]]
                invoice = subledger.create_sales_invoice(
                    payload["party_id"], lines,
                    seller_state=store.settings.get("company_state", ""))
                store.save_subledger(subledger)
                store.post_journal(subledger.invoice_journal(invoice))
                return self._send(201, {
                    **invoice.to_dict(),
                    "total": format_money(invoice.total)})
            if parsed.path == "/api/employees":
                employees = store.data.setdefault("employees", [])
                employee = Employee(
                    employee_id=f"EMP-{len(employees) + 1:04d}",
                    name=payload["name"],
                    monthly_gross=money(payload["monthly_gross"]),
                    monthly_tds=money(payload.get("monthly_tds") or 0))
                employees.append({
                    "employee_id": employee.employee_id,
                    "name": employee.name,
                    "monthly_gross": str(employee.monthly_gross),
                    "monthly_tds": str(employee.monthly_tds)})
                store.save()
                return self._send(201, {"employee_id": employee.employee_id})
            if parsed.path == "/api/tds":
                deduction = TdsDeduction(
                    deductee=payload["deductee"], pan=payload.get("pan", ""),
                    section=payload["section"],
                    payment_date=payload.get(
                        "payment_date", date.today().isoformat()),
                    amount_paid=money(payload["amount_paid"]),
                    rate_percent=payload.get("rate_percent"))
                store.data.setdefault("tds_deductions", []).append({
                    "deductee": deduction.deductee, "pan": deduction.pan,
                    "section": deduction.section,
                    "payment_date": deduction.payment_date.isoformat(),
                    "amount_paid": str(deduction.amount_paid),
                    "rate_percent": str(deduction.rate_percent)})
                store.save()
                return self._send(201, {
                    "tds_amount": format_money(deduction.tds_amount),
                    "challan_due_date":
                        deduction.challan_due_date.isoformat()})
            if parsed.path == "/api/ocr-text":
                return self._capture_and_maybe_post(payload["text"])
            return self._send(404, {"error": "Not found."})
        except Exception as error:
            return self._send(400, {"error": str(error)})

    def _capture_and_maybe_post(self, text: str):
        store = self.store
        subledger = store.subledger()
        result = capture_vendor_invoice(subledger, text)
        store.save_subledger(subledger)
        posted = False
        if not result["parse"]["needs_review"]:
            store.post_journal(result["journal"])
            posted = True
        return self._send(201, {
            "vendor": result["party"].name,
            "created_vendor": result["created_vendor"],
            "invoice_number": result["invoice"].invoice_number,
            "total": format_money(result["invoice"].total),
            "confidence_percent": result["parse"]["confidence_percent"],
            "warnings": result["parse"]["warnings"],
            "needs_review": result["parse"]["needs_review"],
            "journal_posted": posted,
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
                        filename = token.split(b"=", 1)[1].strip(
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
