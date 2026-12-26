# Reporting guide — monthly MIS, statements, KPIs, dashboard

## One command, full pack
```bash
python -m open_ledger report examples/chart_of_accounts.csv examples/journal.csv \
    --company "Example Pvt Ltd" --out dashboard.html
```
This prints headline KPIs and writes a single self-contained `dashboard.html`
(no scripts, no internet needed — safe to email to management) containing:

- **KPI cards** — revenue, profit, margin, cash & bank, receivables, payables,
  current ratio, debt/equity, ROE, ROA
- **Monthly performance** — revenue/expenses bar chart and a month table with
  profit, margin, and month-on-month revenue growth
- **Profit and loss** by reporting group
- **Balance sheet** with current-year profit in equity and a balanced check
- **Cash-flow summary** — operating / investing / financing, opening to closing cash
- **Trial balance** with reporting groups

## Monthly routine
1. Post the month's journals (CSV or the Excel workbook's Journal sheet).
2. Run reconciliations and ageing (see the month-end checklist).
3. Generate the dashboard; review KPI movement and monthly margin.
4. File the HTML with the month's working papers — it is your MIS snapshot.

## Excel alternative
The workbook's `MIS_Dashboard` sheet gives the same monthly table, KPI block,
and a revenue-vs-expenses chart with live formulas, for teams that live in Excel.

## Honest limits
Cash-flow classification is a heuristic based on the counterparty account type
of entries touching cash/bank accounts; review it before statutory use.
Statement presentation follows your reporting groups — map them to Schedule III
using `templates/schedule_iii_mapping.csv`. Comparative periods, notes to
accounts, and segment MIS are on the roadmap (ROADMAP.md).
