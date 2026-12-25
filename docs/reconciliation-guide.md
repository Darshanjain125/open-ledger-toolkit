# Reconciliation guide

Reconciling two lists — books vs. bank, sub-ledger vs. control account, your records vs. a counterparty's — is the same job every time: match what agrees, then explain what is left. This toolkit gives you two ways to do the matching.

## Option 1: the command-line matcher

```bash
python tools/reconcile.py examples/books_ledger.csv examples/bank_statement.csv
```

Output for the example files:

```text
Exact matches: 3
Suggested matches (same amount, check reference): 0
Unmatched in books_ledger.csv: 1
  - CHQ-1057: -60,000.00
Unmatched in bank_statement.csv: 1
  - BANK-CHG: -850.00
Unmatched totals: left -60,000.00, right -850.00, difference -59,150.00
```

Reading it like an accountant: the cheque for the consultant fee is in the books but has not cleared the bank yet, and bank charges hit the statement but are not booked. Book the charges, carry the cheque as a reconciling item, and the difference is explained.

Matching rules:

1. **Exact** — same reference and same amount (within 0.01). Reference comparison ignores case, spaces, and punctuation, so `CHQ-1042`, `chq 1042`, and `CHQ/1042` are the same reference.
2. **Suggested** — same amount, different or blank reference. Reported for you to confirm, never auto-matched, because equal amounts are common by coincidence.
3. Matching is one-to-one: a statement line can clear only one book entry, even if duplicates exist.

Useful flags: `--reference-col` and `--amount-col` if your export uses different headers, `--tolerance` for rounding, and `--output reconciliation` to write matched/unmatched CSVs you can file with the month-end pack.

## Option 2: inside Excel with Power Query

Load both lists as queries (say `BooksLedger` and `BankStatement`), add `power-query/fnReconcile.pq` as a function query named `fnReconcile`, then:

```powerquery
= fnReconcile(BooksLedger, BankStatement, "reference", "amount")
```

You get the books table back with a `MatchStatus` column. Filter to `Unmatched` for reconciling items; swap the two tables to see unmatched statement lines. Amounts must be numbers first — run them through `fnCleanAmount` if your export gives you text like `(45,000)` or `45,000 Dr`.

## Good practice

- Reconcile to a date, and keep the unmatched list with ageing (`fnAgeingBucket` helps) — an unexplained item older than 30 days deserves an owner and a deadline.
- Never force a match by editing an amount. Book the correction as its own entry so the audit trail survives.
- Save the output with the month's close pack; next month, start from last month's unmatched list and clear it first.
