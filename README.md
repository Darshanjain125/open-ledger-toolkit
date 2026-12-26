# Open Ledger Toolkit

**A free, open-source accounting and finance suite** — double-entry ledger, financial statements, reconciliations, GST, depreciation, inventory, payroll estimates, group consolidation, ratio analysis, and Excel/Power Query automation, in one inspectable toolkit with zero dependencies.

Built for accountants, bookkeepers, and small finance teams. Most small teams do not need another expensive ERP module; they need clean templates, repeatable checks, and automation they can inspect. This suite provides exactly that — see [FEATURES.md](FEATURES.md) for the full feature map and [docs/user-guide.md](docs/user-guide.md) to get started.

```bash
python -m open_ledger demo
python -m open_ledger statements examples/chart_of_accounts.csv examples/journal.csv
```

## The suite

| Module | What it does |
| --- | --- |
| `open_ledger/core.py` | Chart of accounts, validated double-entry journals, general ledger, trial balance, profit & loss, balance sheet |
| `open_ledger/operations.py` | Ageing + expected credit loss, SLM/WDV depreciation, FIFO/weighted-average inventory, GST ITC reconciliation vs. GSTR-2B, GST summary, TDS summary, payroll estimate, prepaid schedules |
| `open_ledger/finance.py` | Loan EMI amortisation, NPV, IRR, CAGR, payback, ratio analysis, working-capital cycle, break-even, budget variance, FX revaluation, indirect cash-flow builder |
| `open_ledger/consolidation.py` | Entity trial-balance aggregation, intercompany differences, elimination journals, NCI, goodwill |
| `open_ledger/reporting.py` | Monthly MIS, cash-flow summary, KPI pack, and a self-contained HTML dashboard from one journal CSV |
| `open_ledger/statements.py` | Schedule III balance sheet & P&L (Division I/II/III), comparatives with variance, basic EPS |
| `open_ledger/importers.py` | Bank-statement importers (HDFC/ICICI/SBI/Axis/Kotak/generic) with auto-matching to books |
| `open_ledger/standards.py` | All 40 Ind AS registered with Indian GAAP counterparts, calculators (115/116/12/36/37/102/33…), and the Indian GAAP <-> Ind AS conversion toggle with profit/equity bridge |
| `open_ledger/ratios.py` | 48-ratio library across liquidity, solvency, coverage, profitability, efficiency, cash flow and market, Schedule III ratios flagged |
| `open_ledger/subledger.py` | Customer/vendor master, sales/purchase invoice registers, payment allocation, ageing, printable GST revenue invoices |
| `open_ledger/ocr.py` | Vendor-invoice OCR capture (LightOnOCR-2 / Tesseract / text), field extraction, duplicate blocking, review flags, auto journal drafting |
| `open_ledger/schedule3.py` | Full Schedule III pack for any period: balance sheet, P&L, cash flow, changes in equity, and notes with comparatives and drill-down |
| `open_ledger/web.py` + `static/` + `store.py` | Local-network web UI: voucher entry, document types, invoices, printable statements; JSON data store |
| `open_ledger/compliance.py` | Payroll register/payslips, GSTR-1 & GSTR-3B workings, TDS register with due dates, compliance calendar |
| `tools/` | Trial-balance validator and two-list reconciler CLIs |
| `templates/` + `power-query/` | Excel-ready templates, reusable Power Query functions, and `Open_Ledger_Toolkit_Workbook.xlsx` — an 11-sheet workbook with live formulas, validation, and conditional formatting (yellow = input, blue = formula) |

71 unit tests cover the suite: `python -m unittest discover -s tests`

Generate a management dashboard from the example books:

```bash
python -m open_ledger report examples/chart_of_accounts.csv examples/journal.csv --company "Example Pvt Ltd" --out dashboard.html
```

**New here? Start with the [complete user manual](docs/USER_MANUAL.md)** — written for non-technical users, from installing Python to OCR invoice capture. Or run the local web UI:

```bash
python -m open_ledger serve          # this computer
python -m open_ledger serve --lan --token SECRET   # office network
```

See [ROADMAP.md](ROADMAP.md) for where this is heading.

## What is included

| Area | File | Purpose |
| --- | --- | --- |
| Trial balance | `templates/trial_balance_template.csv` | Standard columns for account code, name, debit, credit, and reporting group |
| Schedule III mapping | `templates/schedule_iii_mapping.csv` | Starter mapping from common ledger groups to Schedule III (Division II) presentation lines |
| Bank reconciliation | `templates/bank_reconciliation_template.csv` | Book vs. bank items with ageing and status tracking |
| Intercompany reconciliation | `templates/intercompany_reconciliation_template.csv` | Counterparty-wise balances, differences, and confirmation status |
| Power Query | `power-query/fnCleanAmount.pq` | Converts messy amount text such as `(1,234.50)`, `₹ 2,000`, and `1,000 Cr` into numbers |
| Power Query | `power-query/fnAgeingBucket.pq` | Buckets open items into 0-30, 31-60, 61-90, and 90+ day ageing |
| Power Query | `power-query/fnReconcile.pq` | Flags each row of one list Matched/Unmatched against another, on reference + amount |
| Validator | `tools/validate_trial_balance.py` | Checks that debits equal credits, flags blank groups, duplicate account codes, and negative debit/credit entries |
| Reconciler | `tools/reconcile.py` | Matches two transaction lists one-to-one, suggests amount-only matches, and reports unmatched items with totals |
| Examples | `examples/` | Worked examples for the validator and the reconciler |
| Checklist | `docs/month-end-close-checklist.md` | A practical month-end close sequence for small teams |
| Guide | `docs/reconciliation-guide.md` | How the matching rules work, in the CLI and in Power Query |

## Quick start

### 1. Validate a trial balance

```bash
python tools/validate_trial_balance.py examples/sample_trial_balance.csv
```

Expected output:

```text
OK: 8 accounts, total debits = total credits = 1,650,000.00
```

The validator exits with a non-zero status and prints one line per problem when it finds an imbalance, a duplicate account code, a missing reporting group, or a negative amount.

### 2. Reconcile two lists

```bash
python tools/reconcile.py examples/books_ledger.csv examples/bank_statement.csv
```

```text
Exact matches: 3
Suggested matches (same amount, check reference): 0
Unmatched in books_ledger.csv: 1
  - CHQ-1057: -60,000.00
Unmatched in bank_statement.csv: 1
  - BANK-CHG: -850.00
Unmatched totals: left -60,000.00, right -850.00, difference -59,150.00
```

Exact matches need the same reference and amount (reference comparison ignores case, spacing, and punctuation, because bank narrations mangle references). Amount-only matches are suggested for you to confirm, never auto-matched. See [docs/reconciliation-guide.md](docs/reconciliation-guide.md).

### 3. Use the templates in Excel

1. Open any CSV in `templates/` with Excel, or load it through **Data > From Text/CSV** so Power Query keeps the column types.
2. Replace the sample rows with your ledger export.
3. Keep the header row unchanged — the validator and the Power Query functions rely on those column names.

### 4. Use the Power Query functions

1. In Excel, open **Data > Get Data > Launch Power Query Editor**.
2. Choose **Home > New Source > Other Sources > Blank Query**, then **View > Advanced Editor**.
3. Paste the contents of a `.pq` file, name the query after the function (for example `fnCleanAmount`), and invoke it from your other queries:

```powerquery
= Table.TransformColumns(Source, {{"Amount", each fnCleanAmount(_), type number}})
```

## Why this exists

Financial reporting quality usually fails at the boring layer: unmapped accounts, unbalanced trial balances, stale reconciling items, and amounts pasted as text. These are exactly the checks a small team can automate for free. The toolkit is maintained from real corporate-accounts and financial-reporting experience — group reporting, Ind AS statements, Schedule III presentation, intercompany eliminations, and SAP-based close processes — distilled into templates that contain no company data and work anywhere Excel does.

## Roadmap

- [x] Reconciliation matching on amount + reference with unmatched reporting (v0.2.0)
- [x] Full accounting suite: ledger, statements, GST ITC vs. GSTR-2B, ageing/ECL, depreciation, inventory, consolidation, analysis (v1.0.0)
- [x] Excel workbook with data validation, conditional formatting, and live formulas (v1.1.0)
- [ ] Schedule III Division I and Division III mapping starters
- [ ] Multi-currency ledger with period-end revaluation journals
- [ ] HTML/PDF reporting pack generator
- [ ] Importers for common ERP/tally-style exports

## Contributing

Issues and pull requests are welcome — especially new mapping rows, additional reconciliation templates, and fixes to the Power Query functions. See [CONTRIBUTING.md](CONTRIBUTING.md). Please never include real company or client data in examples; use invented figures.

## Licence

MIT — see [LICENSE](LICENSE). Use it commercially, modify it, and share it; attribution is appreciated but not required beyond the licence notice.
