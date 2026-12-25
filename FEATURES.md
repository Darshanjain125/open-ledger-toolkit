# Open Ledger Toolkit — Feature Map

A free, open-source accounting and finance suite for accountants, bookkeepers, and small finance teams. Everything runs offline, with no dependencies beyond Python 3.10+ and Excel/Power Query for the templates.

## 1. Core accounting (`open_ledger/core.py`)
- Chart of accounts with account types, reporting groups, parent codes, currencies, active/inactive control
- Double-entry journal entries with validation: balanced debits/credits, known active accounts, no negative or two-sided lines, duplicate-entry protection
- General ledger posting, account ledgers with running balances
- Trial balance with debit/credit totals
- Profit & loss and balance sheet by reporting group, with current-year profit folded into equity and a balanced check
- CSV import for chart of accounts and journals
- Amount parsing for real-world exports: `(1,234.50)`, `₹ 2,000 Cr`, `500 Dr`

## 2. Reconciliations (`tools/reconcile.py`, `power-query/fnReconcile.pq`)
- Books-vs-bank (or any two lists) one-to-one matching on reference + amount
- Reference normalisation that survives bank narration mangling
- Amount-only matches suggested, never auto-matched
- Unmatched reporting with totals and optional CSV output
- Trial-balance validator: balance, duplicates, unmapped accounts, negatives

## 3. Operations (`open_ledger/operations.py`)
- Receivables/payables ageing buckets (Not due to 365+) by party
- Expected-credit-loss provision matrix (illustrative rates, fully parameterised)
- Fixed-asset depreciation: SLM and WDV, residual value, fiscal-year pro-rating
- Inventory valuation: FIFO and weighted average, with cost of goods issued
- GST input-credit reconciliation: purchase register vs. GSTR-2B, matched / differences / only-in-books (reversal risk) / only-in-2B (unclaimed)
- GST period summary: output tax, net ITC, cash payable, credit carried forward
- TDS summary by section
- India payroll estimate: PF with wage ceiling, ESI limit, professional tax
- Prepaid-expense release schedules

## 4. Corporate finance & analysis (`open_ledger/finance.py`)
- Loan EMI amortisation (reducing balance)
- NPV, IRR, CAGR, payback period
- Ratio analysis: current, quick, debt-equity, margins, ROE, ROA, turnovers
- Working-capital / cash-conversion cycle
- Break-even units, revenue, contribution margin
- Budget-vs-actual variance with favourable/adverse logic
- Foreign-currency revaluation gain/loss
- Indirect-method cash-flow builder (Ind AS 7 / IAS 7 shape)

## 5. Group consolidation (`open_ledger/consolidation.py`)
- Aggregate entity trial balances with per-entity audit trail
- Intercompany difference reporting by counterparty pair
- Balanced elimination journal generator
- Non-controlling interest (proportionate) on net assets and profit
- Acquisition goodwill / bargain-purchase calculation

## 6. Excel & Power Query
- Templates: chart of accounts, journal entry, trial balance, Schedule III mapping, bank reconciliation, intercompany reconciliation, fixed-asset register, GST ITC reconciliation, budget vs. actual
- Power Query functions: `fnCleanAmount`, `fnAgeingBucket`, `fnReconcile`
- Month-end close checklist and reconciliation guide

## 7. Command line
```bash
python -m open_ledger demo
python -m open_ledger statements examples/chart_of_accounts.csv examples/journal.csv
python -m open_ledger emi 100000 12 12
python -m open_ledger npv 10 -100000 40000 40000 40000
python -m open_ledger irr -100000 40000 40000 40000
python -m open_ledger breakeven 500000 1000 600
```

## Honest limits
This is a working-paper and automation suite, not a statutory ERP. It does not file GST/TDS returns, does not replace professional judgement under Ind AS/IFRS, and tax rates are parameters you must verify against current notifications. See the roadmap in the README for what is coming next.
