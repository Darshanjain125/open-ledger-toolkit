# Month-end close checklist for small finance teams

A practical sequence. Adjust the day numbers to your reporting calendar; keep the order, because each step feeds the next.

## Before close (last 2 working days of the month)

- [ ] Confirm cut-off instructions with operations: last goods-receipt, invoice, and payment dates for the month
- [ ] Chase missing supplier invoices and customer receipts
- [ ] Freeze master-data changes (new vendors, bank details) until after close

## Day 1-2: sub-ledgers and reconciliations

- [ ] Bank reconciliations for every account; clear or explain every item older than 30 days
- [ ] Receivables and payables ageing reviewed; agree control accounts to sub-ledgers
- [ ] Inventory / work-in-progress movement recorded, if applicable
- [ ] Intercompany balances confirmed with each counterparty; differences logged with an owner

## Day 2-3: accruals and adjustments

- [ ] Accrue recurring expenses (rent, utilities, professional fees, interest)
- [ ] Depreciation and amortisation run
- [ ] Prepaid expenses released for the month
- [ ] Provisions updated: doubtful receivables, employee benefits, tax
- [ ] Foreign-currency balances restated at closing rates, if applicable

## Day 3-4: trial balance and reporting

- [ ] Export the trial balance and run `tools/validate_trial_balance.py` — fix every problem it reports
- [ ] Map every account to a reporting group; no unmapped balances
- [ ] Compare each line with last month and budget; write a one-line reason for every movement above your threshold
- [ ] Prepare the reporting pack: profit and loss, balance sheet, cash summary, ageing, and open reconciling items

## After close

- [ ] Lock the period in the accounting system
- [ ] File reconciliations and confirmations in one folder per month
- [ ] Note one process improvement for next month and assign an owner
