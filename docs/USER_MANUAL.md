# Open Ledger Toolkit — Complete User Manual

*Written for non-technical users. No programming knowledge needed.
This manual is updated with every release — see "What's new" at the end.
Current version: 1.8.0.*

---

## 1. What is this application?

Open Ledger Toolkit is a free accounting system that runs on **your own
computer**. It helps you:

- Maintain customers and vendors (the "master list")
- Create sales (revenue) invoices for customers and print them
- Upload vendor invoices — the system reads them automatically (OCR),
  creates the vendor if new, and passes the accounting entry
- Maintain complete books: journal, ledger, trial balance
- Produce monthly MIS, dashboards, KPIs, cash-flow summary
- Prepare financial statements in Schedule III format, with comparatives
- Switch the whole books between **Indian GAAP** and **Ind AS** with one toggle
- Compute 48 financial ratios
- Reconcile bank statements, GST input credit, ageing, depreciation, and more
- Control everything from a web page on your computer or local network

Your data never leaves your computer. There is no subscription and no
internet connection is needed for daily use.

---

## 2. Installing on your computer (one time, ~10 minutes)

### Step 1 — Install Python (the engine the application runs on)

**Windows**
1. Go to https://www.python.org/downloads/ and download Python 3.12 or newer.
2. Run the installer. **Important:** tick the box **"Add python.exe to PATH"**
   on the first screen, then click Install.
3. After installation, press the Windows key, type `cmd`, and press Enter.
   A black window (Command Prompt) opens.
4. Type `python --version` and press Enter. You should see something like
   `Python 3.12.x`. If you see an error, see Troubleshooting (Section 12).

**Mac**
1. Download Python from https://www.python.org/downloads/ and install it, or
   open Terminal and type `brew install python` if you use Homebrew.
2. Open Terminal (Applications → Utilities → Terminal).
3. Type `python3 --version` and press Enter.

**Linux (Ubuntu)**
1. Open Terminal and type: `sudo apt install python3 python3-pip`
2. Type `python3 --version` to confirm.

> In this manual, commands start with `python`. On Mac/Linux, if `python`
> does not work, use `python3` instead — everything else stays the same.

### Step 2 — Download Open Ledger Toolkit

Option A (easiest, no Git needed):
1. Go to https://github.com/Darshanjain125/open-ledger-toolkit
2. Click the green **Code** button → **Download ZIP**.
3. Unzip it somewhere simple, for example `C:\OpenLedger` on Windows or
   `~/OpenLedger` on Mac/Linux. Avoid folders with spaces if possible.

Option B (if you use Git): `git clone https://github.com/Darshanjain125/open-ledger-toolkit`

### Step 3 — Open the command prompt in that folder

**Windows:** open the unzipped folder in File Explorer, click in the address
bar, type `cmd`, press Enter. The black window opens already pointing at
the folder.

**Mac/Linux:** open Terminal and type `cd ~/OpenLedger` (adjust the path).

### Step 4 — Check it works

Type this and press Enter:

```
python -m open_ledger demo
```

You should see a trial balance, profit and loss, and balance sheet of a
sample company, ending with `Balanced: YES`. If yes — installation is done.

Optional but recommended — run the built-in tests:

```
python -m unittest discover -s tests
```

You should see `OK` at the end.

---

## 3. The easiest way to use it: the web page

You do not need to type commands for daily work. Start the web page:

```
python -m open_ledger serve
```

Then open your browser and go to **http://127.0.0.1:8765/**

You will see the dashboard. The blue menu on the left has every screen:

| Menu group | What is there |
|---|---|
| Transactions | New voucher, Day book, Invoices, Vendor invoice OCR |
| Masters | Chart of accounts, Customers & vendors, Document types |
| Financial statements | Balance sheet, Profit & loss, Cash flow, Changes in equity, Notes to accounts, Print full set |
| Reports | Trial balance, Account ledger, Ageing, Ratios |
| Compliance | Payroll, GST workings, TDS, Due dates |
| System | Settings (company name, address, CIN, number of shares) |

At the top, choose the **financial year** (or your own From and To
dates). Every report follows it. The **Indian GAAP / Ind AS** switch is
at the top right, next to the light/dark button.

**First time?** Open **Settings** and enter your company name, address,
GSTIN and state code. Then enter opening balances (Section 3A).

To stop the web page later, go back to the black window and press
**Ctrl + C**.

### Using it from other computers/phones on your office network

```
python -m open_ledger serve --lan --token choose-a-secret-word
```

The window will show an address like `http://0.0.0.0:8765/?token=...`.
On another device on the same Wi-Fi/LAN, open
`http://<this-computer-IP>:8765/?token=choose-a-secret-word`
(find the IP with `ipconfig` on Windows or `ifconfig` on Mac/Linux).

**Safety:** anyone on the network with the token can see and change the
books. Always use a token on LAN, use only trusted networks, and never
expose this to the public internet.

### Where is my data?

Everything is saved in one file, `open_ledger_data.json`, in the folder
where you started the application. **Back up this file regularly**
(copy it to a pen drive / cloud folder). To use a different file:
`python -m open_ledger serve --data mycompany.json`

---

## 3A. Passing entries (vouchers)

1. Click **+ New voucher** (top right).
2. Choose the **document type**: Journal, Payment, Receipt, Contra,
   Credit note, Debit note, or Opening balances.
3. Enter the date and, if you have one, a reference (cheque or UTR number).
4. On each line type an account code or name, pick it from the list, and
   enter a debit **or** a credit. Use **+ Add line** for more lines.
5. When the total shows **Balanced** in green, click **Post voucher**.

The voucher opens with its number, ready to print. All vouchers are in
the **Day book**.

**Made a mistake?** Posted vouchers cannot be edited or deleted, so that
the record stays honest. Open the voucher, click **Reverse**, then post
the correct one. Reversing an invoice cancels it. Reversing a payment
re-opens its invoice.

**Opening balances:** use the **OB** type and date it the day *before* your
first year starts (for example 31-03-2026). Otherwise the cash flow
statement treats opening cash as money received during the year.

### Document types

**Document types** (under Masters) controls the vouchers you can post. For
each type you set a short code, a name, the number prefix, the next
number, whether a reference is compulsory, and the posting rule:

| Rule | Meaning |
|---|---|
| journal | Any accounts |
| payment | Must credit a cash or bank account |
| receipt | Must debit a cash or bank account |
| contra | Cash and bank accounts only |

A type that already has vouchers cannot be deleted; untick **Active**
instead. Sales invoice, purchase invoice, payroll and reversal are
numbered by the system.

### Chart of accounts

Click **+ Add account**, give it a code and name, and choose its type and
its **Schedule III line**. That line decides where the account appears in
the financial statements. Put every bank account under *cash and cash
equivalents*, or it will not count as cash.

---

## 4. Customers and vendors (master list / subledger)

In the web page, open **Customers & Vendors**:

1. Type the name, choose Customer / Vendor / Both, enter GSTIN if available
   (the system checks the format and picks the state automatically),
   email, and credit days.
   Tick **Micro or small enterprise** for MSME vendors: Schedule III shows
   what you owe them separately.
2. Click **Add**. The party gets an ID like `CUS-0001` or `VEN-0001`.
3. The table shows each party's outstanding balance — this is your
   subledger, the detail behind trade receivables/payables.

Tips:
- GSTIN must be exactly 15 characters in the standard format; a wrong
  GSTIN is rejected with a clear message.
- Set a credit limit to block sales invoices that would go over it.

---

## 5. Sales and purchase invoices

In the web page, open **Invoices**:

1. Click **+ Sales invoice**. Select the customer, date and income
   account, then type the description, quantity, rate, and GST %.
2. Click **Create and post**. The system:
   - assigns the next invoice number (INV-0001, INV-0002, …),
   - calculates CGST+SGST (same state) or IGST (different state)
     automatically from the customer's state,
   - sets the due date from the customer's credit days,
   - **passes the journal entry automatically**
     (Debit Receivables, Credit Revenue, Credit GST output tax),
   - updates the dashboard and outstanding balances.
3. Click **Print** next to the invoice to open a printable GST tax
   invoice; use the browser's Print → Save as PDF to send it.
4. For a vendor's bill click **+ Purchase invoice** and enter the vendor's
   own invoice number. Choose the expense or asset account it belongs to.
5. When money moves, click **Receive** or **Pay** next to the invoice. This
   posts the receipt or payment voucher and reduces the outstanding
   amount. It only records the entry; it does not move any money.

---

## 6. Vendor invoices by OCR (automatic capture)

### Option A — in the web page
1. Open **Vendor Invoice OCR**, choose the invoice file (photo/scan image
   or a text file), keep engine on **Auto**, click **Capture invoice**.
2. The system reads the invoice and extracts vendor name, GSTIN, invoice
   number and date, taxable value, CGST/SGST/IGST, and total.
3. If the vendor is not in your master, it is **created automatically**.
4. The purchase invoice is registered in the subledger and the journal
   (Debit Expense, Debit GST input credit, Credit Payables) is
   **posted automatically when the capture is clean**.
5. If anything looks doubtful — amounts not reconciling, missing GSTIN,
   low confidence — **nothing is saved yet**. The text that was read
   appears in the **Review or paste invoice text** box. Compare it with
   the invoice, correct any mistakes, then click **Post after review**.
   Duplicate invoices are blocked automatically.

### Option B — command prompt
```
python -m open_ledger ocr-invoice C:\invoices\supplier1.png
```
If the capture is flagged, nothing is saved. Check the figures shown, then
run the same command again with `--post` at the end:
```
python -m open_ledger ocr-invoice C:\invoices\supplier1.png --post
```

### Which OCR engine is used?
- **LightOnOCR-2** (recommended for scans/photos): a modern AI OCR model.
  Install once with:
  ```
  pip install "open-ledger-toolkit[ocr]"
  ```
  The model (about 2 GB) downloads automatically on first use, then works
  offline. It runs on CPU for small volumes; a GPU makes it fast.
- **Tesseract** (lighter alternative): install the Tesseract program
  (Windows: UB-Mannheim build; Mac: `brew install tesseract`;
  Ubuntu: `sudo apt install tesseract-ocr`).
- **Text files** (digital invoices saved as text) need no engine at all.

If neither engine is installed and you upload an image, the system tells
you exactly what to install — it never fails silently.

---

## 7. The Indian GAAP ⇄ Ind AS toggle

At the top right of the web page is a switch: left = Indian GAAP,
right = Ind AS. Flip it and the Statements tab immediately presents
under that framework (Schedule III Division I for Indian GAAP,
Division II for Ind AS).

For full conversion with adjustment entries (for example Ind AS 116
lease capitalisation, Ind AS 109 expected credit loss, Ind AS 12
deferred tax), use the command prompt with an adjustments file:

```
python -m open_ledger financial-statements examples/chart_of_accounts.csv examples/journal.csv --framework ind-as --adjustments examples/conversion_adjustments.csv
```

You get a reconciliation bridge: profit as per Indian GAAP, each
standard's effect, profit as per Ind AS — plus statements under Ind AS.
The adjustments file format is shown in
`examples/conversion_adjustments.csv`. Every one of the 40 Ind AS is
registered in the system; see `docs/ind-as-guide.md` or run
`python -m open_ledger standards`.

---

## 8. Statements, MIS, dashboard, and ratios

From the web page, under **Financial statements**:

- **Balance sheet** and **Profit & loss** in Schedule III format with last
  year's figures: Division II for Ind AS, Division I for Indian GAAP.
- **Cash flow** by the indirect method. Click a line in investing or
  financing, or the operating total, to see the cash entries behind it.
- **Changes in equity**.
- **Notes to accounts**. Every line has a numbered note.
- **Print full set** prints all of them together.

**Seeing the detail behind a figure:** click the note number → click the
account → click the voucher.

**Printing:** every report has **Print / Save as PDF**. In the window that
opens, choose your printer or "Save as PDF" (A4). You can show amounts in
₹, thousands, lakhs or crores.

**Notes you must write yourself:** company information, accounting
policies, contingent liabilities, related parties and other statutory
information say "To be completed by the company" until you click
**Add text**. The figures are automatic; these words are not. Have your
Chartered Accountant review the statements before you sign or file them.

**Earnings per share** appears after you enter the number of shares in
**Settings**.

**Ratios** shows 48 ratios; ★ marks those Schedule III requires.

From the command prompt (using your own chart/journal CSV files — formats
are in the `templates/` and `examples/` folders):

```
python -m open_ledger statements chart.csv journal.csv
python -m open_ledger report chart.csv journal.csv --company "My Company" --out dashboard.html
python -m open_ledger financial-statements chart.csv journal.csv --previous lastyear.csv --company "My Company" --shares 10000
python -m open_ledger ratios examples/ratio_inputs.csv
python -m open_ledger import-bank statement.csv --out normalised.csv
python -m open_ledger emi 100000 12 12
```

`report` creates `dashboard.html` — a single file with KPI cards, monthly
MIS chart, statements, and cash flow that you can email to management.

---

## 8A. Payroll, GST workings, and TDS tracking

Open **Payroll**, **GST workings**, **TDS** or **Due dates** under
Compliance in the web page.

**Payroll:** add each employee with monthly gross salary and monthly TDS.
The register calculates PF (12% of basic, wage ceiling applied), ESI
(0.75% employee / 3.25% employer, only up to the wage ceiling),
professional tax, net pay, and cost to company. Payslips can be
printed per employee. **Post payroll journal** passes the month's entry;
a month can be posted only once unless you reverse it.

**GST workings:** from your sales and purchase invoices the system
prepares a GSTR-1 summary (B2B vs B2C, rate-wise) and a GSTR-3B summary
(outward tax, input tax credit, net cash payable after set-off) for the
month. Command prompt version:

```
python -m open_ledger gst-summary --month 2026-12
```

**TDS tracking:** record each deduction (deductee, PAN, section like
194C/194J, amount paid). The system applies the section's default rate,
shows the challan due date (7th of next month; 30 April for March),
and flags overdue deposits. After paying, click **Mark deposited** and
enter the challan number. This is a register only: pass the accounting
entry as a voucher. Quarterly return due dates are in the
compliance calendar:

```
python -m open_ledger compliance-calendar 2027
```

**Important:** rates, ceilings, and due dates change by government
notification. The system prepares workings with overridable defaults —
always verify current law before paying or filing. It does not file
returns for you.

---

## 9. Excel workbook

Open `templates/Open_Ledger_Toolkit_Workbook.xlsx` in Excel. Yellow cells
are for typing, blue cells are formulas (do not overwrite them). It has
14 sheets including MIS dashboard, framework toggle, and all ratios.
To add rows, insert them **above** the totals row so formulas expand.

---

## 10. Daily / monthly routine (suggested)

**Daily:** capture vendor invoices by OCR; create sales invoices;
record receipts/payments against invoices.
**Weekly:** check outstanding ageing and follow up overdue customers.
**Month-end:** import the bank statement and reconcile; run GST ITC
reconciliation against GSTR-2B; generate the MIS dashboard; review
ratios; back up `open_ledger_data.json`.
**Year-end:** prepare Schedule III statements with comparatives; apply
Ind AS conversion adjustments if applicable; archive the data file.

---

## 11. Command cheat sheet

| What you want | Command |
|---|---|
| Check installation | `python -m open_ledger demo` |
| Start web page (this computer) | `python -m open_ledger serve` |
| Start web page (office network) | `python -m open_ledger serve --lan --token SECRET` |
| Capture vendor invoice | `python -m open_ledger ocr-invoice invoice.png` |
| Statements from CSV books | `python -m open_ledger statements chart.csv journal.csv` |
| MIS dashboard file | `python -m open_ledger report chart.csv journal.csv --out dashboard.html` |
| Schedule III + comparatives | `python -m open_ledger financial-statements chart.csv journal.csv --previous prev.csv` |
| GAAP → Ind AS conversion | add `--framework ind-as --adjustments adjustments.csv` |
| All 48 ratios | `python -m open_ledger ratios ratio_inputs.csv` |
| List all Ind AS | `python -m open_ledger standards` |
| Bank statement import | `python -m open_ledger import-bank statement.csv` |
| Loan EMI | `python -m open_ledger emi 100000 12 12` |
| GST workings for a month | `python -m open_ledger gst-summary --month 2026-12` |
| Compliance due dates | `python -m open_ledger compliance-calendar 2027` |
| Run tests | `python -m unittest discover -s tests` |

---

## 12. Troubleshooting

| Problem | What to do |
|---|---|
| `'python' is not recognized` (Windows) | Python was installed without PATH. Reinstall and tick "Add python.exe to PATH", or use `py` instead of `python`. |
| `No module named open_ledger` | You are in the wrong folder. `cd` into the unzipped toolkit folder first (the one containing the `open_ledger` folder). |
| Browser page does not open | Is the black window still running `serve`? Start it again, then open http://127.0.0.1:8765/ exactly. |
| "Address already in use" | Another copy is running, or the port is busy. Use `--port 8766` and open that port in the browser. |
| Other device cannot connect on LAN | Check both devices are on the same network, Windows Firewall allowed Python, you used `--lan`, the correct IP, and the token. |
| Invalid GSTIN error | GSTIN must be 15 characters like `27ABCDE1234F1Z5`. Check for typos, especially O vs 0 and I vs 1. |
| OCR says dependencies missing | Run `pip install "open-ledger-toolkit[ocr]"` for LightOnOCR-2, or install Tesseract (Section 6). |
| OCR capture flagged for review | Amounts did not reconcile or fields were missing. Nothing has been saved. Check the figures against the invoice, then click **Post after review** in the web page, or repeat the command with `--post` (Section 6). This is the system protecting your books. |
| Duplicate invoice blocked | The same invoice number already exists for that vendor — almost always a double upload. Check the Invoices tab. |
| **Post voucher** stays grey | Debits and credits are not equal, or an amount has letters in it. The line under the table shows the difference. |
| "is not an account" | Pick the account from the list that drops down, or add it under **Chart of accounts**. |
| "A payment must credit a cash or bank account" | You chose a payment type but no cash/bank account is on the credit side. Use a Journal voucher, or put the bank account under *cash and cash equivalents*. |
| Balance sheet looks empty | Check the financial year at the top of the page. |
| Yellow box: groups have no Schedule III line | Open **Chart of accounts**, click **Edit** on those accounts, and choose a line. |
| Page looks old after an update | Stop the program (Ctrl + C), start it again, and refresh the browser. |
| Journal does not balance | Debits must equal credits for every entry; the error message names the entry. |
| I changed framework and numbers look same | The toggle changes presentation; numeric differences come from conversion adjustments (Section 7). |
| Data file corrupted / lost | Restore your backup copy of `open_ledger_data.json`. This is why backups matter. |

Still stuck? Open an issue at
https://github.com/Darshanjain125/open-ledger-toolkit/issues with the
exact error message and what you typed. Never attach real company data.

---

## 13. Safety and honesty notes

- This is working-paper and bookkeeping support. It does not file GST/TDS
  returns and does not replace a Chartered Accountant's judgement,
  especially for Ind AS classification and disclosures.
- Tax rates in examples are illustrative — verify current rates before use.
- OCR can misread; that is why doubtful captures wait for your review.
- Keep backups. Anyone with the data file has your books.

---

## 14. What's new (manual updated every release)

- **1.8.0** — New web page design with a side menu. You can now pass
  entries (vouchers), reverse them, and maintain document types and the
  chart of accounts. Purchase invoices, receipts and payments. Schedule III
  statements with last year's figures, cash flow, changes in equity and
  notes to accounts; click through from any figure to its voucher, and
  print everything. Fixed: amounts typed as "Rs. 500" were read as 0.50;
  profit of earlier years was mixed into the current year; buying
  equipment was shown under operating cash flow; bank charges and bank
  loans were counted as cash; IGST on scanned invoices was treated as
  CGST and SGST.
- **1.7.0** — Web page redesigned with a side menu (replaced by the
  1.8.0 design). In this version, scanned invoices flagged for review
  could not be posted from the web page; 1.8.0 fixes this.
- **1.6.1** — Fixes. Flagged OCR invoices can now be posted after
  review, from the web page or with `--post`; until then nothing is saved.
  If version 1.6.0 left one stuck, capture it again and post it. Deferred
  tax and current tax balances now appear on the Schedule III balance
  sheet. Two vendors can now use the same invoice number. The default chart of accounts now includes the payroll accounts;
  existing data files gain them automatically.
- **1.6.0** — Payroll register with PF/ESI/PT/TDS and payslips, GSTR-1
  and GSTR-3B workings from the subledger, TDS deduction register with
  challan due dates and overdue flags, compliance calendar, new
  Payroll · GST · TDS web tab.
- **1.5.0** — Customer/vendor master and invoice subledger, revenue
  invoice creation with printable GST invoice, vendor-invoice OCR
  (LightOnOCR-2 / Tesseract / text) with auto vendor creation, duplicate
  blocking and review flags, local-network web UI with framework toggle,
  this manual.
- **1.4.0** — All 40 Ind AS registered with calculators/checklists,
  Indian GAAP ⇄ Ind AS toggle with reconciliation bridge, 48 ratios.
- **1.3.0** — Schedule III statements with comparatives and EPS;
  bank-statement importers (HDFC/ICICI/SBI/Axis/Kotak/generic).
- **1.2.0** — Monthly MIS, cash-flow summary, KPI pack, HTML dashboard.
- **1.1.0** — Excel workbook with live formulas.
- **1.0.0** — Full accounting suite: ledger, statements, operations,
  finance, consolidation.
