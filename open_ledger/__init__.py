"""Open Ledger Toolkit — a free, open-source accounting and finance suite.

Modules:
    core          double-entry journals, ledger, trial balance, statements
    operations    ageing/ECL, depreciation, inventory, GST, TDS, payroll
    finance       loans, NPV/IRR, ratios, break-even, FX, cash flow
    consolidation group aggregation, intercompany, NCI, goodwill
"""

__version__ = "1.8.0"

from .core import (  # noqa: F401
    Account,
    ChartOfAccounts,
    GeneralLedger,
    JournalEntry,
    JournalLine,
    format_money,
    load_journal_csv,
    money,
)
