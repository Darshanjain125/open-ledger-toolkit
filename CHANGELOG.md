# Changelog

## 1.8.0 - 2026-12-26

Voucher entry, document types, a full Schedule III pack, and a new web UI.

- Web UI rebuilt (`open_ledger/static/`), side-menu layout inspired by the MIT-licensed Harbor dashboard; light/dark, phone layout, A4 print styles on every report
- Vouchers: post, view, print and reverse; document type maintenance (number series, posting rules, compulsory reference, active flag); chart of accounts maintenance
- Purchase invoices, and receipts/payments against invoices; reversing them re-opens or cancels the invoice
- New `open_ledger/schedule3.py`: balance sheet, P&L, changes in equity, cash flow and notes with comparatives for any period; separate Division I and II layouts; MSME payables, receivable/payable ageing, asset movement, EPS and ratio notes; drill-down from note to ledger to voucher
- Payroll posting, payslip printing, TDS challan recording, ageing and ledger reports in the web UI
- Fixed: `money("Rs. 500")` returned 0.50; `1e5` is now rejected
- Fixed: income and expenses of earlier years were included in the current year in the web UI
- Fixed: buying property, plant and equipment was classed as operating cash flow; accounts named "bank ..." such as bank charges and bank loans counted as cash
- Fixed: exceptional items were shown but not deducted from profit
- Fixed: trade payables KPI included GST, PF and salary payable
- Fixed: OCR invoices with IGST were split into CGST/SGST; rounding the GST rate could change the invoice total
- Security: the server refuses requests made by other web sites; data file is written atomically

## 1.7.0 - 2026-12-26

Modern dashboard UI refresh. Replaced by the 1.8.0 web UI.

- Web UI redesigned with left sidebar navigation, KPI cards and a responsive layout
- Known issue, fixed in 1.8.0: the 1.6.1 fixes to OCR capture in the web UI were missing from this release

## 1.6.1 - 2026-12-26

Bug fixes.

- Fixed: OCR captures flagged for review could never be posted. The invoice and its journal are now saved together, only once posted (`ocr-invoice --post`, or "Post after review" in the web UI); invoices left stuck by 1.6.0 can be captured again
- Fixed: deferred/current tax groups were mapped to the P&L "Tax expense" line and vanished from the Schedule III balance sheet; any balance-sheet group mapped to a non-balance-sheet line is now reported as unmapped
- Fixed: payroll accounts (2261-2265, 3201) added to the default chart, and to existing data files on load
- Fixed: uploading a text-file invoice in the web UI was treated as an image and failed
- Fixed: two vendors using the same invoice number no longer collide in OCR capture; OCR invoice ids now include the vendor id
- `open_ledger_data.json` added to `.gitignore`

## 1.6.0 - 2026-12-26

Payroll, GST return workings, and TDS tracking.

- New `open_ledger/compliance.py`: payroll register (PF with wage ceiling, ESI with wage ceiling, professional tax, salary TDS, net pay, cost to company), balanced payroll journal, printable payslips
- GSTR-1 summary from the subledger (B2B/B2C split, rate-wise) and GSTR-3B summary (outward tax, ITC, simplified Rule 88A-style set-off, net cash payable, credit carried forward)
- TDS register: common sections (192/194A/194C/194H/194I/194J/194Q) with overridable default rates, challan due dates (7th of next month, 30 April for March), overdue flags; compliance calendar (TDS challan/returns, GSTR-1/3B, PF/ESI)
- Web UI gains Payroll · GST · TDS tab; CLI `gst-summary --month YYYY-MM` and `compliance-calendar YEAR`
- User manual updated (Section 8A) per the every-release rule
- 46 unit tests total, all passing

## 1.5.0 - 2026-12-26

Subledgers, OCR invoice capture, revenue invoices, local web UI, user manual.

- New `open_ledger/subledger.py`: customer/vendor master (GSTIN/PAN validation, credit days/limits, opening balances), sales/purchase invoice registers, payment allocation, outstanding ageing, control totals, journal generation, printable GST revenue invoice (CGST/SGST vs IGST by state)
- New `open_ledger/ocr.py`: vendor-invoice capture with pluggable engines — LightOnOCR-2-1B via Transformers (optional `[ocr]` extra, Apache-2.0 model), Tesseract fallback, text fallback; field extraction (vendor, GSTIN, number/date, taxable, CGST/SGST/IGST, total) with confidence scoring, reconciliation validation, auto vendor creation, duplicate blocking, review flags before posting
- New `open_ledger/web.py` + `store.py`: zero-dependency local web UI (dashboard, parties, invoices, OCR upload, statements, ratios, Indian GAAP ⇄ Ind AS toggle switch), LAN mode with token, JSON data store
- CLI: `serve [--lan] [--token]`, `ocr-invoice FILE [--engine] [--post]`
- `docs/USER_MANUAL.md`: very detailed non-technical manual (installation, commands, daily routine, troubleshooting); CONTRIBUTING now requires updating it with every feature
- 43 unit tests total, all passing

## 1.4.0 - 2026-12-26

Ind AS coverage, framework toggle, and the full ratio library.

- New `open_ledger/standards.py`: all 40 Ind AS registered (1–41 and 101–118) with Indian GAAP (AS) counterparts, system support level, and key conversion differences — including Ind AS 118 (notified 16 Dec 2026, G.S.R. 1068(E), replacing Ind AS 1 from 1 Apr 2027)
- Calculators: Ind AS 116 lease liability/ROU schedule, Ind AS 115 allocation and over-time revenue, Ind AS 12 deferred tax (balance-sheet approach), Ind AS 36 impairment, Ind AS 37 discounted provisions, Ind AS 2 NRV, Ind AS 23 borrowing-cost capitalisation, Ind AS 33 basic/diluted EPS, Ind AS 102 share-based payment
- Framework toggle: balanced conversion adjustments applied to a copy of the books, statements under the target framework, profit/equity reconciliation bridge by standard (`--framework` + `--adjustments` on `financial-statements`); matching Framework_Toggle sheet in the workbook
- New `open_ledger/ratios.py`: 48 ratios (liquidity, solvency, coverage, profitability, efficiency, cash flow, market) with Schedule III mandated ratios flagged; `python -m open_ledger ratios inputs.csv`; All_Ratios sheet with live formulas (workbook now 14 sheets)
- `docs/ind-as-guide.md` generated from the registry; `python -m open_ledger standards`
- 38 unit tests total, all passing

## 1.3.0 - 2026-12-26

Schedule III statements and bank-statement importers.

- New `open_ledger/statements.py`: Schedule III balance sheet and profit & loss (Division I/II/III titles), reporting-group mapping with explicit overrides and unmapped-group reporting, current-year profit in Other equity, basic EPS, comparative statements with variance ₹ and %, text and HTML rendering
- CLI: `python -m open_ledger financial-statements CHART JOURNAL [--previous JOURNAL] [--company NAME] [--division 1|2|3] [--shares N] [--out FILE]`
- New `open_ledger/importers.py`: bank-statement CSV importers with layout auto-detection (HDFC, ICICI, SBI, Axis, Kotak, generic), preamble skipping, multi-format dates, reference extraction from narrations, normalised CSV export, and auto-matching against book entries (exact reference+amount matched, amount-only suggested)
- CLI: `python -m open_ledger import-bank STATEMENT.csv [--out normalised.csv]`; examples `examples/hdfc_statement.csv`, `examples/icici_statement.csv`
- Example chart reporting groups made specific (Cash and cash equivalents, Trade receivables, …) so Schedule III lines populate properly; KPI current-ratio logic hardened for specific group names
- 33 unit tests total, all passing

## 1.2.0 - 2026-12-26

Reporting pack and dashboards.

- New `open_ledger/reporting.py`: monthly MIS (revenue/expenses/profit/margin/growth by month), cash-flow summary (operating/investing/financing from cash/bank entries), KPI pack (margin, current ratio, debt/equity, ROE, ROA, cash, receivables, payables), and a self-contained HTML dashboard (KPI cards, bar chart, statements, trial balance — no scripts, works offline)
- CLI: `python -m open_ledger report CHART JOURNAL --company NAME --out dashboard.html`; worked example at `examples/dashboard.html`
- Excel workbook gains an `MIS_Dashboard` sheet: monthly MIS table, KPI block linked to Ratios, revenue-vs-expenses chart (12 sheets total)
- `ROADMAP.md`: tiered plan toward full statements, subledgers, and a local web UI; `docs/reporting-guide.md`
- 29 unit tests total, all passing

## 1.1.0 - 2026-12-26

- Excel workbook: `templates/Open_Ledger_Toolkit_Workbook.xlsx` — 11 sheets (README, chart of accounts, journal with balance check, trial balance with difference check, bank reconciliation, ageing/ECL with live bucket and provision formulas, fixed assets, GST ITC status, budget vs. actual, loan EMI, ratios), pale-yellow inputs / pale-blue formulas, data validation, conditional formatting, filters, frozen panes, print setup
- Reproducible builder: `tools/build_workbook.py` (openpyxl); all workbook formulas verified by recalculation

## 1.0.0 - 2026-12-25

The full accounting suite.

- New `open_ledger` package: core double-entry accounting (chart of accounts, validated journals, general ledger, trial balance, P&L, balance sheet), operations (ageing/ECL, SLM/WDV depreciation, FIFO/weighted-average inventory, GST ITC reconciliation vs. GSTR-2B, GST summary, TDS, payroll estimate, prepaid schedules), finance (EMI amortisation, NPV/IRR/CAGR/payback, ratios, working-capital cycle, break-even, budget variance, FX revaluation, indirect cash flow), and consolidation (entity aggregation, intercompany differences, eliminations, NCI, goodwill)
- CLI: `python -m open_ledger demo|statements|emi|npv|irr|breakeven`
- New templates (chart of accounts, journal, fixed-asset register, GST ITC, budget vs. actual), worked chart/journal examples, FEATURES.md, user guide, pyproject packaging
- 26 unit tests total, all passing

## 0.2.0 - 2026-12-25

Reconciliation matching, the first roadmap feature.

- `tools/reconcile.py`: one-to-one matching of two transaction lists on reference + amount, amount-only matches reported as suggestions, unmatched items listed with totals, optional matched/unmatched CSV output
- `power-query/fnReconcile.pq`: the same idea inside Excel, adding a MatchStatus column
- Worked examples (`examples/books_ledger.csv`, `examples/bank_statement.csv`), a reconciliation guide, and 5 new unit tests (12 total)

## 0.1.0 - 2026-12-25

Initial public release.

- Trial balance, Schedule III mapping, bank reconciliation, and intercompany reconciliation templates
- Power Query functions `fnCleanAmount` and `fnAgeingBucket`
- `validate_trial_balance.py` checker with unit tests and a worked example
- Month-end close checklist for small finance teams
