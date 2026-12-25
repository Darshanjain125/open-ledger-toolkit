# User guide

## Install / run
No installation and no dependencies: clone or download the repository and run Python 3.10+ from its root.

```bash
python -m open_ledger demo
python -m unittest discover -s tests
```

## Your first set of books in 10 minutes
1. Copy `templates/chart_of_accounts.csv` and adapt codes, names, types, and reporting groups. Reporting groups drive the P&L and balance-sheet presentation, so keep them consistent with your Schedule III mapping (`templates/schedule_iii_mapping.csv`).
2. Record transactions in the journal format (`templates/journal_entry.csv`): one row per journal line, same `entry_id` for lines of one entry, debit XOR credit per line.
3. Generate statements:
   ```bash
   python -m open_ledger statements my_chart.csv my_journal.csv
   ```
   Unbalanced entries, unknown accounts, and duplicates are rejected with the entry id named.
4. Before reporting, validate any exported trial balance:
   ```bash
   python tools/validate_trial_balance.py my_trial_balance.csv
   ```

## Month-end workflow
Follow `docs/month-end-close-checklist.md`. The suite supports each step: bank and intercompany reconciliations (`tools/reconcile.py`, `docs/reconciliation-guide.md`), ageing and ECL for receivables, depreciation schedules, GST ITC reconciliation against GSTR-2B before filing, prepaid releases, FX revaluation, and budget variance for the reporting pack.

## Using the library in your own scripts
```python
from decimal import Decimal
from open_ledger.finance import loan_amortisation, ratio_analysis
from open_ledger.operations import gst_itc_reconciliation

result = loan_amortisation(Decimal("100000"), Decimal("12"), 12)
print(result["emi"])  # 8884.88
```

All money is `Decimal`; pass strings for exact values. Every tax rate is a parameter — check current notifications before relying on defaults.

## Data safety
The toolkit works entirely offline on files you supply. Never commit real company, client, or personal financial data to a public repository; examples in this project use invented figures.
