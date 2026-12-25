# Open Ledger Toolkit

Free, open-source templates and automation for month-end close, reconciliations, and financial reporting — built for accountants, bookkeepers, and small finance teams who work in Excel.

Most small finance teams do not need another expensive ERP module. They need clean templates, repeatable checks, and automation they can inspect. This toolkit provides exactly that: documented CSV/Excel-ready templates, reusable Power Query functions, and a small validator that catches common trial-balance errors before reporting starts.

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

- [ ] Excel workbook version of each template with data validation and conditional formatting
- [x] Reconciliation matching on amount + reference with unmatched reporting — `tools/reconcile.py` and `power-query/fnReconcile.pq` (v0.2.0)
- [ ] Schedule III Division I and Division III mapping starters
- [ ] GST input-credit reconciliation template (books vs. GSTR-2B)
- [ ] Ageing summary that feeds expected-credit-loss workings

## Contributing

Issues and pull requests are welcome — especially new mapping rows, additional reconciliation templates, and fixes to the Power Query functions. See [CONTRIBUTING.md](CONTRIBUTING.md). Please never include real company or client data in examples; use invented figures.

## Licence

MIT — see [LICENSE](LICENSE). Use it commercially, modify it, and share it; attribution is appreciated but not required beyond the licence notice.
