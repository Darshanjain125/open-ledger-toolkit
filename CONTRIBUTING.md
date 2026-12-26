# Contributing

Thank you for improving Open Ledger Toolkit.

## Ground rules

- **No real data.** Examples must use invented company names and figures. Never commit client, employer, or personal financial data.
- **Keep templates inspectable.** Prefer CSV and documented Power Query (`.pq`) files over binary workbooks, so every change can be reviewed in a diff.
- **Explain the accounting.** A new template or mapping row should say, in its notes column or the pull-request description, what it represents and when it applies.

## Good first contributions

- Additional Schedule III mapping rows (Division I or III)
- Reconciliation templates for other common areas (GST credits, fixed assets, payroll)
- Power Query functions for recurring clean-up tasks, with examples in the file header
- Fixes and extra checks for `tools/validate_trial_balance.py`, with a test in `tests/`

## Pull requests

1. Fork the repository and create a branch.
2. Make your change; run `python -m unittest discover -s tests` if you touched the validator.
3. Open a pull request describing the accounting problem your change solves.


## Documentation rule

Every new feature must update `docs/USER_MANUAL.md` (including its
"What's new" section) in the same change, in language a non-technical
user can follow, with exact commands and troubleshooting notes.
