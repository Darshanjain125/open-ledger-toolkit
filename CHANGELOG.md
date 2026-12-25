# Changelog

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
