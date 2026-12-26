# Changelog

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
