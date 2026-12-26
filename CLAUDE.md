# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Open Ledger Toolkit is an accounting and finance suite for small Indian finance teams: double-entry ledger, Schedule III statements, GST/TDS/payroll workings, Ind AS conversion, and Excel/Power Query templates.

## Commands

Run from the repository root; no install or build step is needed (Python 3.10+). No linter is configured.

```bash
python -m unittest discover -s tests                 # all tests
python -m unittest tests.test_suite.CoreTests        # one class (append .test_name for one test)

python -m open_ledger demo
python -m open_ledger financial-statements examples/chart_of_accounts.csv examples/journal.csv
python -m open_ledger serve --data scratch.json      # web UI on http://127.0.0.1:8765

python tools/build_workbook.py                       # regenerate the .xlsx (needs openpyxl)
```

`tests/test_suite.py` covers the whole `open_ledger` package; the other two test files cover the scripts in `tools/`.

## Project rules

- **Zero runtime dependencies.** The package and the `tools/` CLIs use only the standard library. OCR models and openpyxl are optional extras (`[ocr]`, `[workbook]`).
- **Every new feature must update `docs/USER_MANUAL.md`** in the same change, including its "What's new" section, in language a non-technical user can follow, with exact commands and troubleshooting notes.
- **No real company or client data** in examples, templates or tests; use invented figures. `open_ledger_data.json` (the web UI's live books, created in the working directory) must never be committed.
- Prefer CSV and `.pq` files over binaries. `templates/Open_Ledger_Toolkit_Workbook.xlsx` is generated: change `tools/build_workbook.py`, not the workbook.
- New templates or mapping rows should explain the accounting (what the row represents, when it applies).
- The version is repeated in `pyproject.toml`, `open_ledger/__init__.py`, the top of `docs/USER_MANUAL.md`, and `CHANGELOG.md`.

## Architecture

Everything builds on `open_ledger/core.py`: `ChartOfAccounts` + `JournalEntry` → `GeneralLedger.post()` (validates, rejects duplicates) → trial balance, P&L, balance sheet. Other modules either consume a `GeneralLedger`, produce `JournalEntry` objects, or are standalone calculators returning plain dicts.

There are two ways data gets in, and they do not share state:

1. **CSV, stateless**: `statements`, `financial-statements` and `report` load a chart and journal CSV on each run.
2. **JSON store, persistent**: `serve`, `ocr-invoice` and `gst-summary` use `store.Store`, one JSON file holding settings, chart, subledger, journal, employees and TDS deductions. `web._ledger(store)` rebuilds a `GeneralLedger` from it per request.

In the store, the subledger (parties, invoices) and the journal are separate records. An invoice reaches the financial statements only when its `Subledger.invoice_journal()` entry is also passed to `Store.post_journal()`. `store.subledger()` returns a fresh copy, so changes are lost without `save_subledger()`. OCR captures go through `ocr.capture_and_post()`, which saves both together, or neither when review is needed.

`web.py` is a single stdlib HTTP handler with the whole frontend inlined in the `PAGE` string; routes are `if parsed.path == ...` branches in `do_GET`/`do_POST`. `cli.py` is likewise one `main()` with a branch per subcommand.

### Conventions that matter

- Amounts are `Decimal`, always passed through `core.money()`, which rounds to paise and parses export formats such as `(1,234.50)`, `₹ 2,000 Cr`. Amounts are stored in JSON as strings.
- `GeneralLedger.balance()` is signed: debit positive, credit negative. Statement methods flip credit-normal accounts so presented figures are positive.
- **Account codes are hardcoded defaults** in `Subledger.invoice_journal` (1101, 2201, 3001, 3101, 2251, 1151) and `compliance.payroll_journal` (3201, 2261–2265). Both accept an `accounts` override. Keep `store.DEFAULT_CHART` in step with both; missing default accounts are added to existing data files on load.
- **Reporting groups drive Schedule III placement.** `statements.DEFAULT_GROUP_MAP` is an ordered substring match where the first hit wins, so order matters when adding rows. Groups that match nothing, or match a line outside the statement being built, are reported in `unmapped_groups`. Pass an explicit `mapping` to override.
- The framework toggle means different things in each interface: in the CLI, `--adjustments` runs `standards.convert_books()` on a copy of the books; in the web UI, the setting only switches the Schedule III division (I or II) and applies no adjustments.
- Tax rates, ECL rates and ceilings are illustrative, overridable parameters, not authoritative values.
