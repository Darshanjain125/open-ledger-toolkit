"use strict";
/* Pages are functions in `pages`, chosen by the address after "#/".
   Clicks and forms are handled by name in `actions` and `forms`.
   Everything from the server goes through esc() before it reaches HTML. */
const token = new URLSearchParams(location.search).get("token") || "";
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? "").replace(/[&<>"']/g,
  c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const enc = encodeURIComponent;
const state = {settings: {}, accounts: [], lines: {}, parties: [], types: [], categories: {}};
const store = {
  get: (key, fallback) => { try { return localStorage.getItem("ol-" + key) ?? fallback; } catch { return fallback; } },
  set: (key, value) => { try { localStorage.setItem("ol-" + key, value); } catch { /* private mode */ } },
};

// ---------------------------------------------------------------- server
function url(path, query = {}) {
  const q = new URLSearchParams(query);
  if (token) q.set("token", token);
  return path + (String(q) ? "?" + q : "");
}
async function api(path, query, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
  const response = await fetch(url("/api/" + path, query), options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}
const post = (path, body) => api(path, {}, body);
const period = () => ({from: $("#from").value, to: $("#to").value});

// ------------------------------------------------------------ formatting
const inr = new Intl.NumberFormat("en-IN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
function money(value, unit = 1, blankZero = false) {
  if (value === null || value === undefined || value === "") return "";
  const n = Number(value) / unit;
  if (blankZero && !Number(value)) return "–";
  const text = inr.format(Math.abs(n));
  return n < 0 && text !== "0.00" ? `(${text})` : text;
}
const count = value => Number(value).toLocaleString("en-IN");
const day = iso => iso ? iso.split("-").reverse().join("-") : "";
const longDay = iso => new Date(iso + "T00:00:00").toLocaleDateString("en-IN",
  {day: "numeric", month: "long", year: "numeric"});
const pad = n => String(n).padStart(2, "0");
const isoToday = () => { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const drCr = value => Number(value) ? `${inr.format(Math.abs(value))} ${Number(value) > 0 ? "Dr" : "Cr"}` : "0.00";
/* A date to offer in forms: today, or the period end when viewing another year. */
const entryDay = () => { const t = isoToday(), p = period(); return t < p.from || t > p.to ? p.to : t; };
const accountName = code => state.accounts.find(a => a.code === code)?.name || code;
const pill = (text, tone = "") => `<span class="pill ${tone}">${esc(text)}</span>`;

function table(headings, rows, {foot = "", empty = "Nothing here yet.", cls = ""} = {}) {
  const head = headings.map(h => h.startsWith("#") ? `<th class="num">${esc(h.slice(1))}</th>` : `<th>${esc(h)}</th>`).join("");
  return `<div class="scroll"><table class="${cls}"><thead><tr>${head}</tr></thead><tbody>${
    rows.length ? rows.join("") : `<tr><td class="empty" colspan="${headings.length}">${esc(empty)}</td></tr>`
  }</tbody>${foot && rows.length ? `<tfoot>${foot}</tfoot>` : ""}</table></div>`;
}
const num = (value, unit) => `<td class="num">${money(value, unit)}</td>`;
const head = (title, text = "", buttons = "") => `<div class="head"><div><h1>${esc(title)}</h1>
  ${text ? `<p>${esc(text)}</p>` : ""}</div><div class="row no-print">${buttons}</div></div>`;
const printButton = `<button class="btn" data-action="print">Print / Save as PDF</button>`;
const voucherLink = id => `<a href="#/voucher?id=${enc(id)}">${esc(id)}</a>`;
const ledgerLink = (code, name) => code ? `<a href="#/ledger?code=${enc(code)}">${esc(name)}</a>` : esc(name);
const options = (values, selected) => values.map(v => {
  const [value, label] = Array.isArray(v) ? v : [v, v];
  return `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(label)}</option>`; }).join("");
const field = (label, name, attributes = "") => `<label>${esc(label)}<input name="${name}" ${attributes}></label>`;
const printHead = title => `<div class="print-only"><h1>${esc(state.settings.company_name)}</h1><h2>${esc(title)}</h2>
  <p>${longDay(period().from)} to ${longDay(period().to)}</p></div>`;

function message(text, error = false) {
  const box = $("#message");
  box.textContent = text; box.className = error ? "error" : ""; box.hidden = false;
  clearTimeout(message.timer);
  message.timer = setTimeout(() => { box.hidden = true; }, error ? 12000 : 6000);
  if (error) box.scrollIntoView({block: "nearest"});
}
function dialog(html) { const d = $("#dialog"); d.innerHTML = html; d.showModal(); }
const closeButton = `<button type="button" class="btn" data-action="close">Cancel</button>`;

// ------------------------------------------------------------ navigation
const NAV = [
  ["Overview", [["dashboard", "Dashboard"]]],
  ["Transactions", [["voucher-new", "New voucher"], ["vouchers", "Day book"], ["invoices", "Invoices"], ["ocr", "Vendor invoice OCR"]]],
  ["Masters", [["accounts", "Chart of accounts"], ["parties", "Customers & vendors"], ["document-types", "Document types"]]],
  ["Financial statements", [["balance-sheet", "Balance sheet"], ["profit-and-loss", "Profit & loss"], ["cash-flow", "Cash flow"],
    ["equity", "Changes in equity"], ["notes", "Notes to accounts"], ["full-set", "Print full set"]]],
  ["Reports", [["trial-balance", "Trial balance"], ["ledger", "Account ledger"], ["ageing", "Ageing"], ["ratios", "Ratios"]]],
  ["Compliance", [["payroll", "Payroll"], ["gst", "GST workings"], ["tds", "TDS"], ["calendar", "Due dates"]]],
  ["System", [["settings", "Settings"]]],
];
function route() {
  const [name, query] = location.hash.replace(/^#\/?/, "").split("?");
  return [name || "dashboard", Object.fromEntries(new URLSearchParams(query))];
}
let renderCount = 0;
async function render() {
  const [name, query] = route();
  const mine = ++renderCount;
  $("#nav").innerHTML = NAV.map(([label, items]) => `<div class="nav-label">${label}</div>` + items.map(([id, text]) =>
    `<a href="#/${id}"${id === name ? ' aria-current="page"' : ""}>${esc(text)}</a>`).join("")).join("");
  $("#side").classList.remove("open");
  try {
    if (!pages[name]) throw new Error("Page not found.");
    const html = await pages[name](query);
    if (mine !== renderCount) return;  // the user has moved on
    $("#view").innerHTML = html;
    document.title = `${$("#view h1")?.textContent || "Open Ledger"} – Open Ledger`;
    afterRender[name]?.(query);
  } catch (error) {
    if (mine === renderCount) $("#view").innerHTML = `<div class="alert">${esc(error.message)}</div>`;
  }
}
async function loadMasters() {
  const [accounts, parties, types] = await Promise.all([api("accounts", period()), api("parties"), api("document-types")]);
  Object.assign(state, {accounts: accounts.accounts, lines: accounts.lines, parties, types: types.types, categories: types.categories});
  $("#account-list").innerHTML = state.accounts.filter(a => a.is_active).map(a => `<option value="${esc(a.code)} - ${esc(a.name)}">`).join("");
  $("#party-list").innerHTML = parties.map(p => `<option value="${esc(p.name)}">`).join("");
}
/* "1001 - Cash" or "1001" or an exact name -> the account code. */
function accountCode(text) {
  text = text.trim();
  if (!text) return "";
  const found = state.accounts.find(a => text === a.code || text === `${a.code} - ${a.name}` || text.toLowerCase() === a.name.toLowerCase());
  if (!found) throw new Error(`"${text}" is not an account. Pick one from the list, or add it under Chart of accounts.`);
  return found.code;
}
const cashOptions = () => options(state.accounts.filter(a => a.is_cash && a.is_active).map(a => [a.code, `${a.code} - ${a.name}`]));

// ------------------------------------------------------------- dashboard
function barChart(months) {
  const W = 720, H = 250, left = 62, bottom = 26, top = 10;
  const max = Math.max(...months.flatMap(m => [Number(m.revenue), Number(m.expenses)]), 1);
  const step = 10 ** Math.floor(Math.log10(max));
  const ceiling = [1, 2, 2.5, 5, 10].map(k => k * step).find(v => v >= max);
  const y = v => top + (H - top - bottom) * (1 - Math.max(v, 0) / ceiling);
  const short = v => v >= 1e7 ? +(v / 1e7).toFixed(2) + " Cr" : v >= 1e5 ? +(v / 1e5).toFixed(2) + " L" : v >= 1e3 ? +(v / 1e3).toFixed(1) + " K" : String(+v.toFixed(2));
  const slot = (W - left) / months.length, width = Math.min(24, slot / 2 - 4);
  const bar = (x, v, cls) => Number(v) > 0 ? `<path class="${cls}" d="M${x} ${y(0)}V${y(v) + 3}q0-3 3-3h${width - 6}q3 0 3 3V${y(0)}z"/>` : "";
  const label = m => new Date(m + "-01T00:00:00").toLocaleDateString("en-IN", {month: "short", year: "2-digit"});
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Revenue and expenses by month; figures in the table below">
    ${[0, .25, .5, .75, 1].map(f => `<line class="grid" x1="${left}" x2="${W}" y1="${y(f * ceiling)}" y2="${y(f * ceiling)}"/>
      <text x="${left - 8}" y="${y(f * ceiling) + 4}" text-anchor="end">${short(f * ceiling)}</text>`).join("")}
    ${months.map((m, i) => { const x = left + slot * (i + .5); return `<g>
      <title>${label(m.month)}: revenue ${money(m.revenue)}, expenses ${money(m.expenses)}, profit ${money(m.profit)}</title>
      <rect class="hit" x="${left + slot * i}" y="${top}" width="${slot}" height="${H - top - bottom}"/>
      ${bar(x - width - 1, m.revenue, "s1")}${bar(x + 1, m.expenses, "s2")}
      <text x="${x}" y="${H - 8}" text-anchor="middle">${label(m.month)}</text></g>`; }).join("")}</svg>
    <div class="legend"><span><i class="s1"></i>Revenue</span><span><i class="s2"></i>Expenses</span></div>
    <details><summary class="hint">Show figures</summary>${table(["Month", "#Revenue", "#Expenses", "#Profit"],
      months.map(m => `<tr><td>${label(m.month)}</td>${num(m.revenue)}${num(m.expenses)}${num(m.profit)}</tr>`))}</details>`;
}
const kpi = (label, value, sub, link) => `<a class="card kpi" href="#/${link}"><div class="label">${esc(label)}</div>
  <div class="value">${esc(value)}</div><div class="sub">${esc(sub)}</div></a>`;
function voucherRows(rows) {
  return rows.map(v => `<tr><td>${day(v.date)}</td><td>${voucherLink(v.entry_id)}</td><td>${esc(v.voucher_type)}</td>
    <td>${esc(v.party)}</td><td>${esc(v.narration)} ${v.reversed ? pill("Reversed", "warn") : ""}</td><td>${esc(v.reference)}</td>${num(v.amount)}</tr>`);
}
const VOUCHER_COLUMNS = ["Date", "Voucher", "Type", "Party", "Narration", "Reference", "#Amount"];
const statementAlerts = d => (d.unmapped_groups.length ? `<div class="alert warn no-print">Accounts in these groups have no Schedule III line:
    ${esc(d.unmapped_groups.join(", "))}. Set the line under <a href="#/accounts">Chart of accounts</a>.</div>` : "")
  + (d.balanced ? "" : `<div class="alert no-print">The balance sheet does not balance. Check the unmapped groups.</div>`);

const pages = {
  async dashboard() {
    const d = await api("dashboard", period());
    return head("Dashboard", `${longDay(period().from)} to ${longDay(period().to)}`) + statementAlerts(d) + `
      <div class="cards">
        ${kpi("Revenue", money(d.revenue), `Last year ${money(d.previous_revenue)}`, "profit-and-loss")}
        ${kpi("Profit / (loss)", money(d.profit), `Last year ${money(d.previous_profit)}`, "profit-and-loss")}
        ${kpi("Cash and bank", money(d.cash), "At period end", "cash-flow")}
        ${kpi("Trade receivables", money(d.receivables), "At period end", "ageing")}
        ${kpi("Trade payables", money(d.payables), "At period end", "ageing")}
        ${kpi("Current ratio", d.current_ratio === null ? "–" : Number(d.current_ratio).toFixed(2), "Current assets / liabilities", "ratios")}
      </div>
      <div class="split"><div class="card"><h2>Revenue and expenses <small>by month, ₹</small></h2>
        ${d.months.length ? barChart(d.months) : `<p class="empty">No entries in this period. <a href="#/voucher-new">Post the first voucher</a>.</p>`}</div>
      <div class="card"><h2>Cash flow <a class="btn small" href="#/cash-flow">Open statement</a></h2>
        ${table(["Activity", "#Amount"], [["Operating", d.operating], ["Investing", d.investing], ["Financing", d.financing]].map(
          ([label, value]) => `<tr><td>${label}</td>${num(value)}</tr>`),
          {foot: `<tr><td>Net change in cash</td>${num(Number(d.operating) + Number(d.investing) + Number(d.financing))}</tr>`})}</div></div>
      <div class="card"><h2>Recent vouchers <a class="btn small" href="#/vouchers">Day book</a></h2>
        ${table(VOUCHER_COLUMNS, voucherRows(d.recent), {empty: "No vouchers in this period."})}</div>`;
  },

  // -------------------------------------------------------- transactions
  async "voucher-new"(query) {
    await loadMasters();
    const manual = state.types.filter(t => t.category !== "system" && t.is_active);
    if (!manual.length) throw new Error("No active document type. Add one under Document types.");
    const selected = manual.some(t => t.code === query.type) ? query.type : manual[0].code;
    return head("New voucher", "Debits and credits must agree before you can post.") + `
      <form class="card" data-form="voucher" autocomplete="off"><div class="fields">
        <label>Document type<select name="document_type">${options(manual.map(t => [t.code, `${t.code} - ${t.name}`]), selected)}</select></label>
        ${field("Date", "date", `type="date" required value="${entryDay()}"`)}
        ${field("Reference", "reference", 'placeholder="Cheque, UTR or bill number"')}
      </div><p class="hint" id="type-rule"></p>
      <div class="scroll"><table class="lines"><thead><tr><th>Account</th><th class="num">Debit</th><th class="num">Credit</th>
        <th>Party</th><th>Cost centre</th><th>Line narration</th><th></th></tr></thead><tbody id="lines"></tbody>
        <tfoot><tr><td class="balance" id="difference"></td><td class="num" id="debit-total"></td><td class="num" id="credit-total"></td><td colspan="4"></td></tr></tfoot></table></div>
      <button type="button" class="btn small" data-action="add-line">+ Add line</button>
      <label class="stack">Narration<textarea name="narration" rows="2"></textarea></label>
      <div class="actions"><button class="btn primary" id="post-voucher">Post voucher</button>
        <span class="hint">A posted voucher cannot be edited. To correct it, reverse it and post again.</span></div></form>`;
  },
  async vouchers(query) {
    const [rows, types] = await Promise.all([api("vouchers", period()), api("document-types")]);
    const shown = rows.filter(v => (!query.type || v.voucher_type === query.type) && (!query.q ||
      [v.entry_id, v.party, v.narration, v.reference].join(" ").toLowerCase().includes(query.q.toLowerCase())));
    const total = shown.reduce((sum, v) => sum + Number(v.amount), 0);
    return head("Day book", "Every voucher posted in the period.", printButton) + printHead("Day book") + `
      <form class="card row no-print" data-form="voucher-filter"><select name="type" aria-label="Document type">
        ${options([["", "All document types"], ...types.types.map(t => [t.code, `${t.code} - ${t.name}`])], query.type || "")}</select>
        <input name="q" placeholder="Search number, party, narration" value="${esc(query.q)}"><button class="btn">Filter</button></form>
      <div class="card">${table(VOUCHER_COLUMNS, voucherRows(shown), {foot: `<tr><td colspan="6">${shown.length} vouchers</td>${num(total)}</tr>`})}</div>`;
  },
  async voucher(query) {
    const v = await api("voucher", {id: query.id});
    const total = v.lines.reduce((sum, l) => sum + Number(l.debit), 0);
    const reversible = !v.reversed_by && !v.reversal_of;
    return head(v.entry_id, v.type_name, printButton + (reversible
      ? `<button class="btn danger" data-action="reverse" data-id="${esc(v.entry_id)}" data-date="${esc(v.date)}">Reverse</button>` : "")) + `
      ${v.reversed_by ? `<div class="alert warn">Reversed by ${voucherLink(v.reversed_by)}</div>` : ""}
      ${v.reversal_of ? `<div class="alert warn">This reverses ${voucherLink(v.reversal_of)}</div>` : ""}
      <article class="sheet"><header><h1>${esc(state.settings.company_name)}</h1><h2>${esc(v.type_name)}</h2>
        <p>No. ${esc(v.entry_id)} &middot; Date ${day(v.date)}${v.lines[0].reference ? ` &middot; Ref. ${esc(v.lines[0].reference)}` : ""}</p></header>
        ${table(["Account", "Details", "#Debit (₹)", "#Credit (₹)"], v.lines.map(l => `<tr>
          <td>${ledgerLink(l.account_code, `${l.account_code} - ${l.account_name}`)}</td>
          <td>${esc([l.party, l.cost_centre, l.narration].filter(Boolean).join(" · "))}</td>
          <td class="num">${Number(l.debit) ? money(l.debit) : ""}</td><td class="num">${Number(l.credit) ? money(l.credit) : ""}</td></tr>`),
          {foot: `<tr><td colspan="2">Total</td>${num(total)}${num(total)}</tr>`})}
        <p class="foot">${esc(v.narration)}</p>
        <div class="signatures"><div><span>Prepared by</span></div><div><span>Approved by</span></div></div></article>`;
  },
  async invoices() {
    await loadMasters();
    const rows = await api("invoices");
    const tone = {paid: "good", "part-paid": "warn", cancelled: "bad"};
    return head("Invoices", "Sales and purchase invoices. Each posts its own journal.",
      `<button class="btn primary" data-action="invoice" data-type="sales">+ Sales invoice</button>
       <button class="btn" data-action="invoice" data-type="purchase">+ Purchase invoice</button>`) + `
      <div class="card">${table(["Number", "Party", "Type", "Date", "Due", "#Total", "#Outstanding", "Status", ""], rows.map(i => `<tr>
        <td>${voucherLinkFor(i)}</td><td>${esc(i.party_name)}</td><td>${esc(i.invoice_type)}</td><td>${day(i.invoice_date)}</td>
        <td>${day(i.due_date)}</td>${num(i.total)}${num(i.status === "cancelled" ? 0 : i.outstanding)}<td>${pill(i.status, tone[i.status])}</td>
        <td class="row">${Number(i.outstanding) > 0 && i.status !== "cancelled" ? `<button class="btn small" data-action="pay" data-id="${esc(i.invoice_id)}"
            data-amount="${esc(i.outstanding)}" data-type="${esc(i.invoice_type)}">${i.invoice_type === "sales" ? "Receive" : "Pay"}</button>` : ""}
          ${i.invoice_type === "sales" ? `<a class="btn small" target="_blank" href="${esc(url("/api/invoice-html", {id: i.invoice_id}))}">Print</a>` : ""}</td></tr>`),
        {empty: "No invoices yet."})}</div>`;
  },
  async ocr() {
    return head("Vendor invoice OCR", "Reads a scanned or text invoice and drafts the purchase entry.") + `
      <form class="card" data-form="ocr-upload"><h2>1. Upload the invoice</h2><div class="fields">
        ${field("Image or text file", "file", 'type="file" required')}
        <label>Engine<select name="engine">${options([["auto", "Automatic"], ["lighton", "LightOnOCR-2"], ["tesseract", "Tesseract"]])}</select></label></div>
        <div class="actions"><button class="btn primary">Capture invoice</button><span class="hint">A clean capture posts straight away. A doubtful one waits for you below.</span></div></form>
      <form class="card" data-form="ocr-text"><h2>2. Review the text, or paste your own</h2><textarea name="text" rows="10" required></textarea>
        <div class="actions"><button class="btn" value="check">Capture from text</button><button class="btn primary" value="post">Post after review</button></div></form>
      <div id="ocr-result"></div>`;
  },

  // ------------------------------------------------------------- masters
  async accounts() {
    await loadMasters();
    return head("Chart of accounts", "Each account is tied to a Schedule III line, which decides where it appears in the statements.",
      `<button class="btn primary" data-action="account">+ Add account</button>${printButton}`) + printHead("Chart of accounts") + `
      <div class="card">${table(["Code", "Name", "Type", "Schedule III line", "#Balance", "Status", ""], state.accounts.map(a => `<tr>
        <td>${esc(a.code)}</td><td>${ledgerLink(a.code, a.name)}</td><td>${esc(a.type)}</td><td>${esc(a.group)}</td><td class="num">${drCr(a.balance)}</td>
        <td>${a.is_active ? pill("Active", "good") : pill("Inactive")}</td><td class="no-print"><button class="btn small" data-action="account" data-code="${esc(a.code)}">Edit</button></td></tr>`))}</div>`;
  },
  async parties() {
    await loadMasters();
    return head("Customers & vendors", "", printButton) + printHead("Customers and vendors") + `
      <form class="card no-print" data-form="party"><h2>Add customer or vendor</h2><div class="fields">
        ${field("Name", "name", "required")}<label>Type<select name="party_type">${options([["customer", "Customer"], ["vendor", "Vendor"], ["both", "Both"]])}</select></label>
        ${field("GSTIN (optional)", "gstin", 'maxlength="15"')}${field("PAN (optional)", "pan", 'maxlength="10"')}
        ${field("State code, if no GSTIN", "state_code", 'maxlength="2" placeholder="27"')}${field("Email", "email", 'type="email"')}
        ${field("Credit days", "credit_days", 'type="number" min="0" value="30"')}${field("Credit limit (0 = none)", "credit_limit", 'inputmode="decimal" value="0"')}
        ${field("Address", "address")}<label class="check"><input type="checkbox" name="msme"> Micro or small enterprise (vendor)</label></div>
        <div class="actions"><button class="btn primary">Add</button></div></form>
      <div class="card">${table(["ID", "Name", "Type", "GSTIN", "MSME", "#Outstanding"], state.parties.map(p => `<tr><td>${esc(p.party_id)}</td><td>${esc(p.name)}</td>
        <td>${esc(p.party_type)}</td><td>${esc(p.gstin)}</td><td>${p.msme ? "Yes" : ""}</td><td class="num">${drCr(p.outstanding)}</td></tr>`))}</div>`;
  },
  async "document-types"() {
    await loadMasters();
    return head("Document types", "Each type has its own number series and posting rule.",
      `<button class="btn primary" data-action="document-type">+ Add document type</button>`) + `
      <div class="card">${table(["Code", "Name", "Posting rule", "Next number", "Reference", "Vouchers", "Status", ""], state.types.map(t => `<tr>
        <td><strong>${esc(t.code)}</strong></td><td>${esc(t.name)}</td><td>${esc(t.category)}<br><span class="hint">${esc(state.categories[t.category])}</span></td>
        <td>${t.category === "system" ? "Automatic" : esc(t.prefix + String(t.next_number).padStart(5, "0"))}</td><td>${t.reference_required ? "Required" : "Optional"}</td>
        <td>${t.used ? `<a href="#/vouchers?type=${enc(t.code)}">${t.used}</a>` : "0"}</td><td>${t.is_active ? pill("Active", "good") : pill("Inactive")}</td>
        <td class="row"><button class="btn small" data-action="document-type" data-code="${esc(t.code)}">Edit</button>
          ${t.category !== "system" && !t.used ? `<button class="btn small danger" data-action="document-type-delete" data-code="${esc(t.code)}">Delete</button>` : ""}</td></tr>`))}</div>`;
  },

  // ---------------------------------------------------------- statements
  "balance-sheet": () => statementPage("Balance sheet", balanceSheet),
  "profit-and-loss": () => statementPage("Statement of profit and loss", profitAndLoss),
  "cash-flow": () => statementPage("Cash flow statement", cashFlow),
  equity: () => statementPage("Statement of changes in equity", changesInEquity),
  notes: () => statementPage("Notes to accounts", notesToAccounts),
  "full-set": () => statementPage("Financial statements", (d, u) =>
    [balanceSheet, profitAndLoss, cashFlow, changesInEquity, notesToAccounts].map(f => f(d, u)).join("")),

  // ------------------------------------------------------------- reports
  async "trial-balance"() {
    const d = await api("trial-balance", period());
    return head("Trial balance", `As at ${longDay(period().to)}. Income and expenses are for the period.`, printButton) + `<article class="sheet">${sheetHead("Trial balance", `As at ${longDay(period().to)}`)}
      ${table(["Code", "Account", "Group", "#Debit (₹)", "#Credit (₹)"], d.rows.map(r => `<tr><td>${esc(r.account_code)}</td>
        <td>${ledgerLink(r.account_code === "B/F" ? "" : r.account_code, r.account_name)}</td><td>${esc(r.reporting_group)}</td>
        <td class="num">${Number(r.debit) ? money(r.debit) : ""}</td><td class="num">${Number(r.credit) ? money(r.credit) : ""}</td></tr>`),
        {foot: `<tr><td colspan="3">Total</td>${num(d.debit)}${num(d.credit)}</tr>`})}</article>`;
  },
  async ledger(query) {
    await loadMasters();
    const picker = `<form class="card row no-print" data-form="ledger-pick"><input class="grow" name="account" list="account-list" required
      placeholder="Type an account code or name" value="${query.code ? esc(`${query.code} - ${accountName(query.code)}`) : ""}"><button class="btn primary">Open ledger</button></form>`;
    if (!query.code) return head("Account ledger", "Pick an account to see its entries.") + picker;
    const d = await api("ledger", {...period(), code: query.code});
    return head("Account ledger", "", printButton) + picker + `<article class="sheet">
      ${sheetHead(`${d.code} - ${d.name}`, `${longDay(period().from)} to ${longDay(period().to)} · ${d.group}`)}
      ${table(["Date", "Voucher", "Particulars", "#Debit (₹)", "#Credit (₹)", "#Balance (₹)"], [
        `<tr class="section"><td colspan="5">Opening balance</td><td class="num">${drCr(d.opening)}</td></tr>`,
        ...d.rows.map(r => `<tr><td>${day(r.date)}</td><td>${voucherLink(r.entry_id)}</td>
          <td>${esc(r.particulars)}<br><span class="hint">${esc([r.party, r.reference, r.narration].filter(Boolean).join(" · "))}</span></td>
          <td class="num">${Number(r.debit) ? money(r.debit) : ""}</td><td class="num">${Number(r.credit) ? money(r.credit) : ""}</td><td class="num">${drCr(r.balance)}</td></tr>`)],
        {foot: `<tr><td colspan="3">Closing balance</td>${num(d.debit)}${num(d.credit)}<td class="num">${drCr(d.closing)}</td></tr>`})}</article>`;
  },
  async ageing() {
    const d = await api("ageing", {to: period().to});
    return head("Ageing", "Open invoices by days past the due date.", printButton) + ["sales", "purchase"].map(kind =>
      `<article class="sheet landscape">${sheetHead(kind === "sales" ? "Trade receivables ageing" : "Trade payables ageing", `As at ${longDay(period().to)}`)}${ageingTable(d[kind], 1)}</article>`).join("");
  },
  async ratios() {
    const d = await api("financials", period());
    return head("Ratios", "Worked out from the books for the period.", printButton) + `<article class="sheet">
      ${sheetHead("Ratio analysis", `${longDay(d.from)} to ${longDay(d.to)}`)}${ratioTable(d.ratios, true)}
      <p class="foot">★ Ratio required by Schedule III. A dash means the books do not hold the inputs.</p></article>`;
  },

  // ---------------------------------------------------------- compliance
  async payroll(query) {
    const month = query.month || isoToday().slice(0, 7);
    const d = await api("payroll", {month});
    const keys = ["gross", "employee_pf", "employee_esi", "professional_tax", "tds", "net_pay", "cost_to_company"];
    return head("Payroll", "", `${d.posted ? `<span>Posted: ${voucherLink(d.posted)}</span>` : `<button class="btn primary" data-action="payroll-post" data-month="${esc(month)}">Post payroll journal</button>`}${printButton}`) + `
      ${monthForm(month)}<form class="card no-print" data-form="employee"><h2>Add employee</h2><div class="fields">${field("Name", "name", "required")}
        ${field("Monthly gross", "monthly_gross", 'inputmode="decimal" required')}${field("Monthly TDS", "monthly_tds", 'inputmode="decimal" value="0"')}
        <button class="btn primary">Add employee</button></div></form>
      <div class="card"><h2>Payroll register ${esc(month)}</h2>${table(["Employee", "#Gross", "#PF", "#ESI", "#Prof. tax", "#TDS", "#Net pay", "#Cost to company", ""],
        d.payslips.map(p => `<tr><td>${esc(p.name)}</td>${keys.map(k => num(p[k])).join("")}
          <td class="no-print"><a class="btn small" target="_blank" href="${esc(url("/api/payslip-html", {id: p.employee_id, month}))}">Payslip</a></td></tr>`),
        {foot: `<tr><td>Total</td>${keys.map(k => num(d.totals[k])).join("")}<td class="no-print"></td></tr>`, empty: "No employees yet."})}</div>`;
  },
  async gst(query) {
    const month = query.month || isoToday().slice(0, 7);
    const {gstr1, gstr3b} = await api("gst", {month});
    const heads = [["CGST", "cgst"], ["SGST", "sgst"], ["IGST", "igst"]];
    return head("GST workings", `For ${month}. Check against the portal before filing.`, printButton) + monthForm(month) + `
      <div class="card"><h2>GSTR-3B summary</h2>${table(["Tax", "#Output tax", "#Input credit", "#Payable in cash", "#Credit carried forward"], heads.map(([label, k]) =>
        `<tr><td>${label}</td>${num(gstr3b.outward[k])}${num(gstr3b.itc_available[k])}${num(gstr3b.net_payable[k])}${num(gstr3b.credit_carried_forward[k])}</tr>`),
        {foot: `<tr><td colspan="3">Total payable in cash</td>${num(gstr3b.total_cash_payable)}<td></td></tr>`})}<p class="hint">${esc(gstr3b.note)}</p></div>
      <div class="card"><h2>GSTR-1 outward supplies</h2>${table(["Invoice", "Date", "Customer", "GSTIN", "#Taxable", "#CGST", "#SGST", "#IGST", "#Total"], [...gstr1.b2b, ...gstr1.b2c].map(r =>
        `<tr><td>${esc(r.invoice_number)}</td><td>${day(r.date)}</td><td>${esc(r.party)}</td><td>${esc(r.gstin || "B2C")}</td>${num(r.taxable_value)}${num(r.cgst)}${num(r.sgst)}${num(r.igst)}${num(r.total)}</tr>`),
        {empty: "No sales invoices in this month."})}</div>`;
  },
  async tds() {
    const d = await api("tds");
    return head("TDS", `Pending deposit: ₹ ${money(d.pending_deposit)}`, printButton) + `
      <form class="card no-print" data-form="tds"><h2>Record a deduction</h2><div class="fields">${field("Deductee", "deductee", "required")}${field("PAN", "pan", 'maxlength="10"')}
        <label>Section<select name="section">${options(Object.entries(d.sections).map(([code, text]) => [code, `${code} - ${text}`]))}</select></label>
        ${field("Payment date", "payment_date", `type="date" value="${entryDay()}" required`)}${field("Amount paid", "amount_paid", 'inputmode="decimal" required')}
        ${field("Rate % (blank = default)", "rate_percent", 'inputmode="decimal"')}</div>
        <div class="actions"><button class="btn primary">Record deduction</button><span class="hint">This is a register. Post the accounting entry as a voucher (credit TDS payable).</span></div></form>
      <div class="card">${table(["Deductee", "PAN", "Section", "Paid on", "#Amount", "#Rate %", "#TDS", "Due", "Status", ""], d.rows.map((r, i) => `<tr><td>${esc(r.deductee)}</td><td>${esc(r.pan)}</td>
        <td>${esc(r.section)}</td><td>${day(r.payment_date)}</td>${num(r.amount_paid)}<td class="num">${esc(r.rate_percent)}</td>${num(r.tds_amount)}<td>${day(r.challan_due_date)}</td>
        <td>${r.deposited ? pill("Deposited", "good") : r.overdue ? pill("Overdue", "bad") : pill("Pending", "warn")}</td>
        <td class="no-print">${r.deposited ? "" : `<button class="btn small" data-action="challan" data-index="${i}">Mark deposited</button>`}</td></tr>`))}</div>`;
  },
  async calendar() {
    const year = period().to.slice(0, 4);
    const rows = await api("compliance-calendar", {year});
    return head("Due dates", `Standard dates for ${year}. Check current notifications.`, printButton) + `<div class="card">${table(["Due", "Item", "Period"],
      rows.map(r => `<tr><td>${day(r.due)}</td><td>${esc(r.item)}</td><td>${esc(r.period)}</td></tr>`))}</div>`;
  },
  async settings() {
    const s = state.settings;
    const f = (label, name, attributes = "") => field(label, name, `value="${esc(s[name])}" ${attributes}`);
    return head("Settings") + `<form class="card" data-form="settings"><h2>Company</h2><div class="fields">
      ${f("Company name", "company_name", "required")}${f("CIN", "company_cin")}${f("GSTIN", "company_gstin", 'maxlength="15"')}
      ${f("GST state code", "company_state", 'maxlength="2"')}${f("Registered office address", "company_address")}
      ${f("Equity shares outstanding (for EPS)", "shares_outstanding", 'inputmode="decimal"')}${f("Face value per share", "face_value", 'inputmode="decimal"')}</div>
      <div class="actions"><button class="btn primary">Save settings</button></div></form>`;
  },
};
const voucherLinkFor = i => `<a href="#/voucher?id=${enc("JE-" + i.invoice_id)}">${esc(i.invoice_number)}</a>`;
const monthForm = month => `<form class="card row no-print" data-form="month"><label>Month <input type="month" name="month" value="${esc(month)}" required></label><button class="btn">Show</button></form>`;

// ------------------------------------------------------------ statements
const UNITS = [["1", "₹"], ["1000", "₹ thousands"], ["100000", "₹ lakhs"], ["10000000", "₹ crores"]];
async function statementPage(title, body) {
  const d = await api("financials", period());
  const unit = store.get("unit", "1"), nil = store.get("nil", "") === "1";
  return head(title, "Click a note number for the detail, then an account, then a voucher.", `
    <select id="unit" aria-label="Amounts in">${options(UNITS, unit)}</select>
    <label class="row"><input type="checkbox" id="nil"${nil ? " checked" : ""}> Show nil lines</label>${printButton}`)
    + statementAlerts(d) + body(d, {by: Number(unit), name: UNITS.find(u => u[0] === unit)[1], nil});
}
const sheetHead = (title, line) => `<header><h1>${esc(state.settings.company_name)}</h1>
  ${state.settings.company_cin ? `<p>CIN: ${esc(state.settings.company_cin)}</p>` : ""}${state.settings.company_address ? `<p>${esc(state.settings.company_address)}</p>` : ""}
  <h2>${esc(title)}</h2><p>${esc(line)}</p></header>`;
const noteLink = no => no ? `<a href="#/notes?no=${no}">${no}</a>` : "";
const cell = (value, u) => `<td class="num">${money(value, u.by, true)}</td>`;
function statementTable(rows, d, u, columns, extra = "") {
  const nothing = r => r.kind === "line" && !Number(r.current) && !Number(r.previous);
  return `<table><thead><tr><th>Particulars</th><th class="note-ref">Note</th><th class="num">${columns[0]}<br>(${u.name})</th><th class="num">${columns[1]}<br>(${u.name})</th></tr></thead><tbody>
    ${rows.filter(r => u.nil || !nothing(r)).map(r => `<tr class="${r.kind}"><td>${esc(r.label)}</td><td class="note-ref">${noteLink(r.note)}</td>
      ${r.current === undefined ? "<td></td><td></td>" : cell(r.current, u) + cell(r.previous, u)}</tr>`).join("")}${extra}</tbody></table>`;
}
const asAt = d => [`As at ${longDay(d.to)}`, `As at ${longDay(d.previous_to)}`];
const forPeriod = d => [`Period ended ${longDay(d.to)}`, `Period ended ${longDay(d.previous_to)}`];
const sheetFoot = () => `<p class="foot">The accompanying notes form an integral part of the financial statements.</p>
  <div class="signatures"><div>As per our report of even date<span>Chartered Accountants</span></div>
  <div>For and on behalf of the Board of Directors<span>Director &emsp;&emsp;&emsp; Director</span></div></div>`;

function balanceSheet(d, u) {
  return `<article class="sheet">${sheetHead(`Balance sheet as at ${longDay(d.to)}`, d.title)}${statementTable(d.balance_sheet, d, u, asAt(d))}${sheetFoot()}</article>`;
}
function profitAndLoss(d, u) {
  const eps = d.eps.basic === null ? `<p class="foot no-print">Enter the number of shares in <a href="#/settings">Settings</a> to show earnings per share.</p>`
    : "";
  const epsRow = eps ? "" : `<tr class="subtotal"><td>Basic earnings per equity share (₹)</td><td class="note-ref">${noteLink(d.eps.note)}</td>${cell(d.eps.basic, {by: 1})}${cell(d.eps.previous, {by: 1})}</tr>`;
  return `<article class="sheet">${sheetHead(`Statement of profit and loss for the period ended ${longDay(d.to)}`, d.title)}
    ${statementTable(d.profit_and_loss, d, u, forPeriod(d), epsRow)}${eps}${sheetFoot()}</article>`;
}
function cashFlow(d, u) {
  const c = d.cash_flow, p = d.previous_cash_flow;
  /* Rows of this and last year are matched by label; one-sided rows keep a dash. */
  const pair = (now, then) => { const map = new Map(now.map(r => [r.label, {...r, previous: 0}]));
    then.forEach(r => map.has(r.label) ? map.get(r.label).previous = r.amount : map.set(r.label, {...r, amount: 0, previous: r.amount, entries: []}));
    return [...map.values()]; };
  const row = (cls, label, now, then, note = "") => `<tr class="${cls}"><td>${label}</td><td class="note-ref">${note}</td>${cell(now, u)}${cell(then, u)}</tr>`;
  const plain = (now, then) => pair(now, then).map(r => row("line", esc(r.label), r.amount, r.previous, noteLink(r.note))).join("");
  const title = text => `<tr class="part"><td colspan="4">${text}</td></tr>`;
  const entryLink = (key, r) => r.entries?.length ? `<a href="#/cash-entries?part=${key}&label=${enc(r.label)}">${esc(r.label)}</a>` : esc(r.label);
  const linked = key => pair(c[key], p[key]).map(r => row("line", entryLink(key, r), r.amount, r.previous)).join("");
  const columns = forPeriod(d);
  return `<article class="sheet">${sheetHead(`Cash flow statement for the period ended ${longDay(d.to)}`, `Indirect method, ${d.division === 1 ? "AS 3" : "Ind AS 7"}`)}
    <table><thead><tr><th>Particulars</th><th class="note-ref">Note</th><th class="num">${columns[0]}<br>(${u.name})</th><th class="num">${columns[1]}<br>(${u.name})</th></tr></thead><tbody>
    ${title("A. Cash flow from operating activities")}${row("line", "Profit / (loss) before tax", c.profit_before_tax, p.profit_before_tax)}
    ${plain(c.adjustments, p.adjustments)}${row("subtotal", "Operating profit before working capital changes", c.before_working_capital, p.before_working_capital)}
    ${plain(c.working_capital, p.working_capital)}${row("subtotal", "Cash generated from operations", c.generated_from_operations, p.generated_from_operations)}
    ${row("line", "Income taxes (paid) / refunded", c.tax_paid, p.tax_paid)}${row("subtotal", `<a href="#/cash-entries?part=operating_direct">Net cash from operating activities (A)</a>`, c.operating, p.operating)}
    ${title("B. Cash flow from investing activities")}${linked("investing_rows")}${row("subtotal", "Net cash from investing activities (B)", c.investing, p.investing)}
    ${title("C. Cash flow from financing activities")}${linked("financing_rows")}${row("subtotal", "Net cash from financing activities (C)", c.financing, p.financing)}
    ${row("subtotal", "Net increase / (decrease) in cash (A + B + C)", c.net_change, p.net_change)}
    ${row("line", "Cash and cash equivalents at the beginning", c.opening_cash, p.opening_cash)}
    ${row("total", "Cash and cash equivalents at the end", c.closing_cash, p.closing_cash)}</tbody></table>
    ${c.reconciled ? "" : `<div class="alert">The closing cash does not agree with the ledger.</div>`}
    <p class="foot">Investing and financing figures come from the cash and bank entries. Interest and dividend income, and any gain or loss on selling assets, stay within operating activities unless reclassified by the preparer.</p>${sheetFoot()}</article>`;
}
pages["cash-entries"] = async query => {
  const d = await api("financials", period());
  const names = {operating_direct: "operating", investing_rows: "investing", financing_rows: "financing"};
  if (!names[query.part]) throw new Error("Page not found.");
  const rows = d.cash_flow[query.part].filter(r => !query.label || r.label === query.label);
  return head("Cash flow detail", "", `<a class="btn" href="#/cash-flow">Back to cash flow</a>${printButton}`) + `<article class="sheet">
    ${sheetHead(`Cash from ${names[query.part]} activities`, `${longDay(d.from)} to ${longDay(d.to)}`)}
    ${rows.map(r => `<section class="note"><h3>${esc(r.label)}</h3>${table(["Date", "Voucher", "Narration", "#Inflow / (outflow) (₹)"],
      r.entries.map(e => `<tr><td>${day(e.date)}</td><td>${voucherLink(e.entry_id)}</td><td>${esc(e.narration)}</td>${num(e.amount)}</tr>`),
      {foot: `<tr><td colspan="3">Total</td>${num(r.amount)}</tr>`})}</section>`).join("") || `<p class="empty">No cash entries.</p>`}</article>`;
};
function changesInEquity(d, u) {
  const add = (rows, key) => rows.reduce((sum, r) => sum + Number(r[key]), 0);
  const block = (data, label) => {
    const capital = data.share_capital, other = data.other_equity;
    const total = (rows, keys) => `<tr class="total"><td>Total</td>${keys.map(k => cell(add(rows, k), u)).join("")}</tr>`;
    const line = (r, keys) => `<tr class="line"><td>${ledgerLink(r.code, r.name)}</td>${keys.map(k => cell(r[k], u)).join("")}</tr>`;
    const a = ["opening", "other", "closing"], b = ["opening", "profit", "oci", "other", "closing"];
    const heads = names => `<thead><tr><th></th>${names.map(n => `<th class="num">${n}<br>(${u.name})</th>`).join("")}</tr></thead>`;
    return `<h3>${label}</h3><section class="note"><h4>A. Equity share capital</h4><table>${heads(["Opening balance", "Changes in the period", "Closing balance"])}
      <tbody>${capital.map(r => line(r, a)).join("")}${total(capital, a)}</tbody></table>
      <h4>B. Other equity</h4><table>${heads(["Opening balance", "Profit / (loss)", "Other comprehensive income", "Other movements", "Closing balance"])}
      <tbody>${other.map(r => line(r, b)).join("")}${total(other, b)}</tbody></table></section>`;
  };
  return `<article class="sheet">${sheetHead(`Statement of changes in equity for the period ended ${longDay(d.to)}`, d.title)}
    ${block(d.changes_in_equity.current, `${longDay(d.from)} to ${longDay(d.to)}`)}
    ${d.has_previous ? block(d.changes_in_equity.previous, `${longDay(d.previous_from)} to ${longDay(d.previous_to)}`) : ""}${sheetFoot()}</article>`;
}
const NOTE_HINTS = {
  corporate_information: "Legal form, country of incorporation, registered office, and main activities.",
  accounting_policies: "Statement of compliance, basis of measurement, revenue, property and depreciation, inventories, leases, taxes, provisions.",
  contingent_liabilities: "Claims not acknowledged as debts, guarantees, and capital commitments, or state that there are none.",
  related_parties: "Names, relationships, transactions, and balances with related parties and key management.",
  other_statutory: "Title deeds, benami property, struck-off companies, charges, crypto-assets, undisclosed income, and CSR, as applicable.",
};
function ageingTable(a, by) {
  return table(["Party", ...a.headings.map(h => "#" + h), "#Total"], a.rows.map(r => `<tr><td>${esc(r.party)}</td>${r.buckets.map(b => `<td class="num">${money(b, by, true)}</td>`).join("")}${num(r.total, by)}</tr>`),
    {foot: `<tr><td>Total</td>${a.totals.map(b => `<td class="num">${money(b, by, true)}</td>`).join("")}${num(a.total, by)}</tr>`, empty: "No open invoices."});
}
function ratioTable(rows, all, explained) {
  const value = v => v === null || v === undefined ? "–" : inr.format(v);
  const words = r => { const t = r.name.replaceAll("_", " ").replace(/ percent$/, " (%)"); return t[0].toUpperCase() + t.slice(1) + (all && r.schedule_iii_mandated ? " ★" : ""); };
  return table(["Ratio", "Formula", "#Current", "#Previous", "#Change %", ...(all ? [] : ["Reason if over 25%"])], rows.map(r => `<tr><td>${esc(words(r))}</td><td>${esc(r.formula)}</td>
    <td class="num">${value(r.value)}</td><td class="num">${value(r.previous)}</td><td class="num">${value(r.change_percent)}</td>
    ${all ? "" : `<td>${Math.abs(r.change_percent) > 25 ? explained ? "See below" : `<span class="todo">Explain in this note</span>` : ""}</td>`}</tr>`));
}
function noteBody(n, d, u) {
  const c = d.profit_and_loss.some(r => r.note === n.no) ? forPeriod(d) : asAt(d);
  if (n.kind === "ratios") return ratioTable(n.rows, false, n.text);
  if (n.kind === "eps") return `<table><tbody>${[["Profit / (loss) for the period (₹)", n.profit.current, n.profit.previous], ["Number of equity shares", null, null],
    ["Face value per share (₹)", n.face_value || "", n.face_value || ""], ["Basic earnings per share (₹)", n.eps.basic, n.eps.previous]].map(
      r => `<tr><td>${r[0]}</td>${r[1] === null ? `<td class="num">${count(n.shares)}</td>`.repeat(2) : cell(r[1], {by: 1}) + cell(r[2], {by: 1})}</tr>`).join("")}</tbody></table>
      <p class="hint">Uses the share count in Settings for both periods. Diluted EPS is not worked out.</p>`;
  if (n.kind !== "accounts") return "";
  let html = `<table><thead><tr><th>Particulars</th><th class="num">${c[0]}<br>(${u.name})</th><th class="num">${c[1]}<br>(${u.name})</th></tr></thead><tbody>
    ${n.rows.map(r => `<tr><td>${ledgerLink(r.code, r.name)}</td>${cell(r.current, u)}${cell(r.previous, u)}</tr>`).join("")}
    <tr class="total"><td>Total</td>${cell(n.total.current, u)}${cell(n.total.previous, u)}</tr></tbody></table>`;
  if (n.shares?.shares) html += `<p class="text">Shares outstanding: ${count(n.shares.shares)}${n.shares.face_value ? ` of ₹ ${money(n.shares.face_value)} each` : ""}.</p>`;
  if (n.movement?.length) html += `<h4>Movement in the period</h4><table><thead><tr><th>Account</th>${["Opening", "Additions / debits", "Deductions, depreciation / credits", "Closing"].map(
    h => `<th class="num">${h}<br>(${u.name})</th>`).join("")}</tr></thead><tbody>${n.movement.map(m => `<tr><td>${ledgerLink(m.code, m.name)}</td>${cell(m.opening, u)}${cell(m.additions, u)}${cell(m.deductions, u)}${cell(m.closing, u)}</tr>`).join("")}</tbody></table>`;
  if (n.ageing) html += `<h4>Ageing from due date (${u.name})</h4>${ageingTable(n.ageing, u.by)}${Number(n.ageing.difference)
    ? `<p class="todo">${money(n.ageing.difference, u.by)} of the ledger balance is not backed by an invoice (for example, entries posted by voucher).</p>` : ""}`;
  return html;
}
function notesToAccounts(d, u) {
  return `<article class="sheet">${sheetHead("Notes to the financial statements", `For the period ended ${longDay(d.to)} · ${d.title}`)}
    ${d.notes.map(n => `<section class="note" id="note-${n.no}"><h3>${n.no}. ${esc(n.title)}</h3>${noteBody(n, d, u)}
      ${n.text ? `<p class="text">${esc(n.text)}</p>` : n.kind === "text" ? `<p class="todo">To be completed by the company. ${esc(NOTE_HINTS[n.key])}</p>` : ""}
      <button class="btn small no-print" data-action="note" data-key="${esc(n.key)}" data-title="${esc(n.title)}" data-text="${esc(n.text)}">${n.text ? "Edit text" : "Add text"}</button></section>`).join("")}</article>`;
}

// ---------------------------------------------------------- voucher form
const lineRow = () => `<tr><td><input class="account" name="account" list="account-list" aria-label="Account" placeholder="Code or name"></td>
  <td><input class="amount" name="debit" inputmode="decimal" aria-label="Debit"></td><td><input class="amount" name="credit" inputmode="decimal" aria-label="Credit"></td>
  <td><input name="party" list="party-list" aria-label="Party"></td><td><input name="cost_centre" aria-label="Cost centre"></td>
  <td><input name="narration" aria-label="Line narration"></td><td><button type="button" class="btn small" data-action="remove-line" aria-label="Remove line">✕</button></td></tr>`;
const paise = text => { const clean = text.replace(/[,\s₹]/g, ""); if (!clean) return 0;
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return NaN; return Math.round(Number(clean) * 100); };
function voucherTotals() {
  const sum = name => $$(`#lines [name=${name}]`).reduce((total, input) => total + paise(input.value), 0);
  const debit = sum("debit"), credit = sum("credit"), box = $("#difference");
  $("#debit-total").textContent = Number.isNaN(debit) ? "?" : money(debit / 100);
  $("#credit-total").textContent = Number.isNaN(credit) ? "?" : money(credit / 100);
  const bad = Number.isNaN(debit + credit), ok = !bad && debit === credit && debit > 0;
  box.textContent = bad ? "Check the amounts: digits only, up to 2 decimals" : ok ? "Balanced" : `Difference ${money((debit - credit) / 100)}`;
  box.className = "balance " + (ok ? "ok" : "off");
  $("#post-voucher").disabled = !ok;
}
function typeRule() {
  const type = state.types.find(t => t.code === $("[name=document_type]").value);
  $("#type-rule").textContent = `Next number ${type.prefix}${String(type.next_number).padStart(5, "0")}. ${state.categories[type.category]}.${type.reference_required ? " Reference is required." : ""}`;
  $("[name=reference]").required = type.reference_required;
}
const invoiceLine = () => `<tr><td><input name="description" required aria-label="Description"></td><td><input name="hsn_sac" aria-label="HSN or SAC"></td>
  <td><input name="quantity" inputmode="decimal" value="1" required aria-label="Quantity"></td><td><input name="rate" inputmode="decimal" required aria-label="Rate"></td>
  <td><input name="gst_rate_percent" inputmode="decimal" value="18" required aria-label="GST percent"></td>
  <td><button type="button" class="btn small" data-action="remove-line" aria-label="Remove line">✕</button></td></tr>`;
const afterRender = {
  "voucher-new"() { $("#lines").innerHTML = lineRow() + lineRow(); typeRule(); voucherTotals(); },
  notes(query) { if (query.no) $(`#note-${CSS.escape(query.no)}`)?.scrollIntoView(); },
};

// --------------------------------------------------------------- actions
const go = hash => { if (location.hash === hash) render(); else location.hash = hash; };
const actions = {
  menu() { $("#side").classList.toggle("open"); },
  print() { window.print(); },
  close() { $("#dialog").close(); },
  theme() { const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = next; store.set("theme", next); },
  async framework(el) { state.settings = await post("settings", {framework: el.dataset.value}); showSettings(); await render(); },
  "add-line"(el) { const form = el.closest("form"); $("tbody", form).insertAdjacentHTML("beforeend", form.dataset.form === "invoice" ? invoiceLine() : lineRow()); $("tbody tr:last-child input", form).focus(); },
  "remove-line"(el) { const body = el.closest("tbody"); if (body.children.length > 1) el.closest("tr").remove(); if (body.id === "lines") voucherTotals(); },
  reverse(el) {
    dialog(`<form data-form="reverse"><h2>Reverse ${esc(el.dataset.id)}?</h2><p>This posts an equal and opposite voucher. The original stays on record.
      Reversing an invoice cancels it, and reversing a payment re-opens its invoice.</p><input type="hidden" name="id" value="${esc(el.dataset.id)}"><div class="fields">
      ${field("Reversal date", "date", `type="date" required min="${esc(el.dataset.date)}" value="${esc(el.dataset.date)}"`)}</div>
      <div class="actions"><button class="btn primary">Reverse voucher</button>${closeButton}</div></form>`);
  },
  invoice(el) {
    const sales = el.dataset.type === "sales";
    const parties = state.parties.filter(p => p.party_type !== (sales ? "vendor" : "customer"));
    if (!parties.length) { message(`Add a ${sales ? "customer" : "vendor"} first.`, true); return go("#/parties"); }
    const accounts = state.accounts.filter(a => a.is_active && (sales ? a.type === "revenue" : ["expense", "asset"].includes(a.type) && !a.is_cash));
    dialog(`<form data-form="invoice" data-type="${sales ? "sales" : "purchase"}"><h2>${sales ? "Sales" : "Purchase"} invoice</h2><div class="fields">
      <label>${sales ? "Customer" : "Vendor"}<select name="party_id">${options(parties.map(p => [p.party_id, p.name]))}</select></label>
      ${field("Invoice date", "date", `type="date" required value="${entryDay()}"`)}${sales ? "" : field("Vendor's invoice number", "invoice_number", "required")}
      <label>${sales ? "Income" : "Expense or asset"} account<select name="account_code">${options(accounts.map(a => [a.code, `${a.code} - ${a.name}`]), sales ? "3001" : "3101")}</select></label></div>
      <div class="scroll"><table class="lines"><thead><tr><th>Description</th><th>HSN/SAC</th><th>Qty</th><th>Rate</th><th>GST %</th><th></th></tr></thead><tbody>${invoiceLine()}</tbody></table></div>
      <button type="button" class="btn small" data-action="add-line">+ Add line</button>
      <div class="actions"><button class="btn primary">Create and post</button>${closeButton}</div></form>`);
  },
  pay(el) {
    const sales = el.dataset.type === "sales";
    dialog(`<form data-form="payment"><h2>${sales ? "Receive from customer" : "Pay vendor"}</h2><input type="hidden" name="invoice_id" value="${esc(el.dataset.id)}"><div class="fields">
      ${field("Amount", "amount", `inputmode="decimal" required value="${esc(el.dataset.amount)}"`)}${field("Date", "date", `type="date" required value="${entryDay()}"`)}
      <label>Cash or bank account<select name="cash_account">${cashOptions()}</select></label>${field("Reference (UTR, cheque)", "reference")}</div>
      <p class="hint">Records the entry in your books. No money is moved.</p><div class="actions"><button class="btn primary">Post ${sales ? "receipt" : "payment"}</button>${closeButton}</div></form>`);
  },
  account(el) {
    const a = state.accounts.find(x => x.code === el.dataset.code) || {code: "", name: "", type: "expense", group: "", is_active: true};
    const isNew = !el.dataset.code;
    dialog(`<form data-form="account"${isNew ? " data-new" : ""}><h2>${isNew ? "Add account" : `Edit ${esc(a.code)}`}</h2><div class="fields">
      ${field("Code", "code", `required maxlength="20" value="${esc(a.code)}"${isNew ? "" : " readonly"}`)}${field("Name", "name", `required value="${esc(a.name)}"`)}
      <label>Type<select name="type"${a.used ? " disabled" : ""}>${options(["asset", "liability", "equity", "revenue", "expense"], a.type)}</select></label>
      <label>Schedule III line<select name="group">${groupOptions(a.type, a.group)}</select></label>
      <label class="check"><input type="checkbox" name="is_active"${a.is_active ? " checked" : ""}> Active</label></div>
      <p class="hint">${a.used ? "The type is fixed because the account has postings." : "Put bank and cash accounts under cash and cash equivalents."}</p>
      <div class="actions"><button class="btn primary">Save account</button>${closeButton}</div></form>`);
  },
  "document-type"(el) {
    const t = state.types.find(x => x.code === el.dataset.code) || {code: "", name: "", category: "journal", prefix: "", next_number: 1, is_active: true};
    const isNew = !el.dataset.code, system = t.category === "system";
    const kinds = Object.entries(state.categories).filter(([k]) => system || k !== "system").map(([k, text]) => [k, `${k} - ${text}`]);
    dialog(`<form data-form="document-type"${isNew ? " data-new" : ""}><h2>${isNew ? "Add document type" : `Edit ${esc(t.code)}`}</h2><div class="fields">
      ${field("Code (1-4 characters)", "code", `required maxlength="4" value="${esc(t.code)}"${isNew ? "" : " readonly"}`)}${field("Name", "name", `required value="${esc(t.name)}"`)}
      <label class="wide">Posting rule<select name="category"${system ? " disabled" : ""}>${options(kinds, t.category)}</select></label>
      ${field("Number prefix", "prefix", `required maxlength="15" value="${esc(t.prefix)}" placeholder="JV-"${system ? " readonly" : ""}`)}
      ${field("Next number", "next_number", `type="number" min="1" required value="${esc(t.next_number)}"${system ? " readonly" : ""}`)}
      <label class="check"><input type="checkbox" name="reference_required"${t.reference_required ? " checked" : ""}${system ? " disabled" : ""}> Reference required</label>
      <label class="check"><input type="checkbox" name="is_active"${t.is_active ? " checked" : ""}${system ? " disabled" : ""}> Active</label></div>
      <div class="actions"><button class="btn primary">Save document type</button>${closeButton}</div></form>`);
  },
  async "document-type-delete"(el) { await post("document-types/delete", {code: el.dataset.code}); message(`${el.dataset.code} deleted.`); await render(); },
  note(el) {
    dialog(`<form data-form="note"><h2>${esc(el.dataset.title)}</h2><input type="hidden" name="key" value="${esc(el.dataset.key)}">
      <p class="hint">${esc(NOTE_HINTS[el.dataset.key] || "Shown under the figures in this note.")}</p><textarea name="text" rows="12" aria-label="Note text">${esc(el.dataset.text)}</textarea>
      <div class="actions"><button class="btn primary">Save text</button>${closeButton}</div></form>`);
  },
  async "payroll-post"(el) { const r = await post("payroll", {month: el.dataset.month}); message(`Payroll posted as ${r.entry_id}.`); await render(); },
  challan(el) {
    dialog(`<form data-form="challan"><h2>Mark as deposited</h2><input type="hidden" name="index" value="${esc(el.dataset.index)}"><div class="fields">${field("Challan number", "challan_number", "required")}</div>
      <div class="actions"><button class="btn primary">Save</button>${closeButton}</div></form>`);
  },
};
function groupOptions(type, selected) {
  const lines = state.lines[type] || [];
  /* Older accounts may use a free-text group; keep it selectable. */
  return options(selected && !lines.includes(selected) ? [selected, ...lines] : lines, selected);
}

// ----------------------------------------------------------------- forms
const values = form => { const data = Object.fromEntries(new FormData(form)); $$("input[type=checkbox]", form).forEach(c => { data[c.name] = c.checked; }); return data; };
const rowsOf = form => $$("tbody tr", form).map(tr => Object.fromEntries($$("input", tr).map(i => [i.name, i.value])));
const done = async text => { $("#dialog").close(); message(text); await render(); };
const forms = {
  async voucher(form) {
    const data = values(form);
    const lines = rowsOf(form).map(({account, ...row}) => ({...row, account_code: accountCode(account)}));
    const r = await post("vouchers", {document_type: data.document_type, date: data.date, reference: data.reference,
      narration: $("textarea[name=narration]", form).value, lines});
    message(`${r.entry_id} posted.`); go(`#/voucher?id=${enc(r.entry_id)}`);
  },
  "voucher-filter"(form) { go(`#/vouchers?${new URLSearchParams(new FormData(form))}`); },
  "ledger-pick"(form) { go(`#/ledger?code=${enc(accountCode(values(form).account))}`); },
  month(form) { go(`#/${route()[0]}?month=${enc(values(form).month)}`); },
  async reverse(form) { const r = await post("vouchers/reverse", values(form)); $("#dialog").close(); message(`Reversed by ${r.entry_id}.`); await render(); },
  async invoice(form) {
    const {party_id, date, invoice_number, account_code} = values(form);
    const r = await post("invoices", {type: form.dataset.type, party_id, date, invoice_number, account_code, lines: rowsOf(form)});
    await done(`Invoice ${r.invoice_number} for ₹ ${money(r.total)} posted.`);
  },
  async payment(form) { const r = await post("invoices/payment", values(form)); await done(`${r.entry_id} posted.`); },
  async account(form) {
    const type = $("[name=type]", form).value;
    await post("accounts", {...values(form), type, is_new: "new" in form.dataset}); await done("Account saved.");
  },
  async "document-type"(form) {
    await post("document-types", {...values(form), category: $("[name=category]", form).value, is_new: "new" in form.dataset}); await done("Document type saved.");
  },
  async note(form) { await post("notes", values(form)); await done("Note saved."); },
  async party(form) { const p = await post("parties", values(form)); await done(`${p.name} added as ${p.party_id}.`); },
  async employee(form) { await post("employees", values(form)); await done("Employee added."); },
  async tds(form) { const r = await post("tds", values(form)); await done(`TDS of ₹ ${money(r.tds_amount)} recorded.`); },
  async challan(form) { await post("tds/challan", values(form)); await done("Marked as deposited."); },
  async settings(form) { state.settings = await post("settings", values(form)); showSettings(); message("Settings saved."); },
  async "ocr-upload"(form) {
    const response = await fetch(url("/api/ocr"), {method: "POST", body: new FormData(form)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    ocrResult(data);
  },
  async "ocr-text"(form, button) { ocrResult(await post("ocr-text", {text: $("textarea", form).value, post: button?.value === "post"})); },
};
function ocrResult(d) {
  if (!d.journal_posted) $("[data-form=ocr-text] textarea").value = d.text;
  message(d.journal_posted ? "Captured and posted." : "Not saved yet. Check the text, then choose Post after review.");
  $("#ocr-result").innerHTML = `<div class="card"><h2>Captured ${pill(d.journal_posted ? "Posted" : "Not saved", d.journal_posted ? "good" : "warn")}</h2>
    ${table(["Field", "Value"], [["Vendor", d.vendor + (d.created_vendor ? " (new)" : "")], ["Invoice number", d.invoice_number], ["Total", d.total], ["Confidence", d.confidence_percent + "%"],
      ...d.warnings.map(w => ["Warning", w])].map(([k, v]) => `<tr><td>${k}</td><td>${esc(v)}</td></tr>`))}</div>`;
}

// ---------------------------------------------------------------- wiring
document.addEventListener("click", async event => {
  const el = event.target.closest("[data-action]");
  if (!el) return;
  el.disabled = true;
  try { await actions[el.dataset.action](el); } catch (error) { message(error.message, true); } finally { el.disabled = false; }
});
document.addEventListener("submit", async event => {
  const form = event.target.closest("form[data-form]");
  if (!form) return;
  event.preventDefault();
  if (form.dataset.busy) return;  // a double click must not post twice
  form.dataset.busy = "1";
  $(".form-error", form)?.remove();
  try { await forms[form.dataset.form](form, event.submitter); } catch (error) {
    if (form.closest("dialog")) form.insertAdjacentHTML("beforeend", `<p class="alert form-error" role="alert">${esc(error.message)}</p>`);
    else message(error.message, true);
  } finally { delete form.dataset.busy; }
});
document.addEventListener("input", event => { if (event.target.closest("#lines")) voucherTotals(); });
document.addEventListener("change", event => {
  const el = event.target;
  if (el.name === "document_type") typeRule();
  if (el.name === "type" && el.closest("[data-form=account]")) $("[name=group]", el.form).innerHTML = groupOptions(el.value, "");
  if (el.id === "unit") { store.set("unit", el.value); render(); }
  if (el.id === "nil") { store.set("nil", el.checked ? "1" : ""); render(); }
  if (el.id === "year") { $("#from").value = `${el.value}-04-01`; $("#to").value = `${Number(el.value) + 1}-03-31`; periodChanged(); }
  if (el.id === "from" || el.id === "to") periodChanged();
});
function periodChanged() {
  const p = period();
  if (!p.from || !p.to) return;
  if (p.to < p.from) return message("The To date is before the From date.", true);
  store.set("from", p.from); store.set("to", p.to); showYear();
  /* Do not wipe a half-typed voucher. */
  if (route()[0] !== "voucher-new") render();
}
function showYear() {
  const p = period(), now = new Date(), current = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
  const exact = p.from.endsWith("-04-01") && p.to === `${Number(p.from.slice(0, 4)) + 1}-03-31` ? p.from.slice(0, 4) : "";
  const years = [...new Set([current + 1, current, current - 1, current - 2, current - 3, ...(exact ? [Number(exact)] : [])])].sort((a, b) => b - a);
  $("#year").innerHTML = (exact ? "" : `<option value="" selected disabled>Custom period</option>`) + options(years.map(y => [String(y), `FY ${y}-${pad((y + 1) % 100)}`]), exact);
  return current;
}
function showSettings() {
  $("#company").textContent = state.settings.company_name;
  $$("[data-action=framework]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.value === state.settings.framework)));
}
window.addEventListener("hashchange", () => { if ($("#dialog").open) $("#dialog").close(); window.scrollTo(0, 0); render(); });
(async () => {
  document.documentElement.dataset.theme = store.get("theme", "light");
  const now = new Date(), year = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
  $("#from").value = store.get("from", `${year}-04-01`); $("#to").value = store.get("to", `${year + 1}-03-31`);
  showYear();
  try { state.settings = await api("settings"); showSettings(); } catch (error) { message(error.message, true); }
  await render();
})();
