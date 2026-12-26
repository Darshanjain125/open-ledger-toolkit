"""Ind AS registry, standard-specific calculators, and the
Indian GAAP <-> Ind AS framework toggle.

Every notified Ind AS is registered with its Indian GAAP (AS)
counterpart, what the system does for it (calculator, checklist, or
disclosure scaffold), and the key conversion difference. Calculators
cover the standards with recurring measurement work; the rest are
structured checklists so nothing is silently ignored.

This is working-paper support, not a substitute for reading the
standard and applying professional judgement.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from .core import (
    ZERO, ChartOfAccounts, GeneralLedger, JournalEntry, JournalLine, money,
)

# support: calculator | checklist | presentation | consolidation
IND_AS_REGISTRY = [
    # number, title, Indian GAAP counterpart, support, key difference / note
    ("1", "Presentation of Financial Statements", "AS 1 / Schedule III Div I",
     "presentation",
     "Replaced by Ind AS 118 for periods beginning on or after 1 Apr 2027 "
     "(MCA G.S.R. 1068(E), 16 Dec 2026)."),
    ("2", "Inventories", "AS 2", "calculator",
     "Lower of cost and NRV; FIFO/weighted average (LIFO prohibited in both)."),
    ("7", "Statement of Cash Flows", "AS 3", "calculator",
     "Ind AS allows interest/dividends classification choices for "
     "non-financial entities; AS 3 is more prescriptive."),
    ("8", "Accounting Policies, Changes in Accounting Estimates and Errors",
     "AS 5", "checklist",
     "Retrospective restatement of prior-period errors under Ind AS."),
    ("10", "Events after the Reporting Period", "AS 4", "checklist",
     "Proposed dividends are not a liability at period end under Ind AS."),
    ("12", "Income Taxes", "AS 22", "calculator",
     "Balance-sheet approach on temporary differences vs AS 22 timing "
     "differences (P&L approach)."),
    ("16", "Property, Plant and Equipment", "AS 10", "calculator",
     "Component accounting and revaluation model; major inspection costs "
     "capitalised."),
    ("19", "Employee Benefits", "AS 15", "checklist",
     "Remeasurements of defined-benefit plans go to OCI under Ind AS, "
     "P&L under AS 15."),
    ("20", "Accounting for Government Grants", "AS 12", "checklist",
     "Grants related to assets: deferred income or deduction from asset; "
     "below-market loans at fair value under Ind AS."),
    ("21", "The Effects of Changes in Foreign Exchange Rates", "AS 11",
     "calculator",
     "Functional currency concept; AS 11 has no equivalent distinction."),
    ("23", "Borrowing Costs", "AS 16", "calculator",
     "Qualifying asset definition broadly aligned; Ind AS suspends "
     "capitalisation during extended interruptions."),
    ("24", "Related Party Disclosures", "AS 18", "checklist",
     "Wider related-party definition under Ind AS (incl. KMP relatives, "
     "post-employment plans)."),
    ("27", "Separate Financial Statements", "AS 13 (part)", "checklist",
     "Investments in subsidiaries at cost or fair value (Ind AS 109)."),
    ("28", "Investments in Associates and Joint Ventures", "AS 23",
     "consolidation",
     "Equity method also for joint ventures under Ind AS 28/111."),
    ("29", "Financial Reporting in Hyperinflationary Economies", "—",
     "checklist", "No Indian GAAP equivalent; rarely applicable in India."),
    ("32", "Financial Instruments: Presentation", "—", "checklist",
     "Debt vs equity classification by substance; compound instruments "
     "split under Ind AS."),
    ("33", "Earnings per Share", "AS 20", "calculator",
     "Basic and diluted EPS broadly aligned; Ind AS adds OCI per share."),
    ("34", "Interim Financial Reporting", "AS 25", "checklist",
     "Year-to-date measurement; same policies as annual statements."),
    ("36", "Impairment of Assets", "AS 28", "calculator",
     "Recoverable amount is higher of fair value less costs of disposal "
     "and value in use; CGU concept in both."),
    ("37", "Provisions, Contingent Liabilities and Contingent Assets",
     "AS 29", "calculator",
     "Discounting of long-term provisions required under Ind AS where "
     "material; AS 29 prohibits discounting."),
    ("38", "Intangible Assets", "AS 26", "calculator",
     "Indefinite-life intangibles not amortised under Ind AS; AS 26 "
     "presumes a finite life."),
    ("40", "Investment Property", "AS 13 (part)", "checklist",
     "Cost model with fair-value disclosure under Ind AS 40."),
    ("41", "Agriculture", "—", "checklist",
     "Biological assets at fair value less costs to sell; no AS equivalent."),
    ("101", "First-time Adoption of Indian Accounting Standards", "—",
     "checklist", "Opening Ind AS balance sheet with optional exemptions."),
    ("102", "Share-based Payment", "Guidance Note", "calculator",
     "Fair value of equity instruments at grant date expensed over "
     "vesting; intrinsic value not permitted."),
    ("103", "Business Combinations", "AS 14", "consolidation",
     "Acquisition method, fair value of consideration and net assets, "
     "goodwill not amortised (tested for impairment)."),
    ("105", "Non-current Assets Held for Sale and Discontinued Operations",
     "AS 24", "checklist",
     "Measured at lower of carrying amount and fair value less costs to sell."),
    ("106", "Exploration for and Evaluation of Mineral Resources", "—",
     "checklist", "Industry-specific; no AS equivalent."),
    ("107", "Financial Instruments: Disclosures", "—", "checklist",
     "Risk, liquidity, and fair-value hierarchy disclosures."),
    ("108", "Operating Segments", "AS 17", "checklist",
     "Management approach (CODM) vs AS 17 risks-and-rewards approach."),
    ("109", "Financial Instruments", "AS 13 / AS 30 (not notified)",
     "calculator",
     "Classification by business model + SPPI, expected-credit-loss "
     "impairment, hedge accounting."),
    ("110", "Consolidated Financial Statements", "AS 21", "consolidation",
     "Control model (power, variable returns, ability to affect returns) "
     "vs AS 21 voting-power approach."),
    ("111", "Joint Arrangements", "AS 27", "consolidation",
     "Joint operations vs joint ventures by rights/obligations; "
     "proportionate consolidation eliminated."),
    ("112", "Disclosure of Interests in Other Entities", "—", "checklist",
     "Judgements, NCI, and structured-entity disclosures."),
    ("113", "Fair Value Measurement", "—", "checklist",
     "Exit price, highest and best use, Level 1/2/3 hierarchy."),
    ("114", "Regulatory Deferral Accounts", "—", "checklist",
     "First-time adopters in rate-regulated activities only."),
    ("115", "Revenue from Contracts with Customers", "AS 9", "calculator",
     "Five-step model, performance obligations, variable consideration, "
     "contract assets/liabilities."),
    ("116", "Leases", "AS 19", "calculator",
     "Single lessee model: right-of-use asset and lease liability for "
     "almost all leases; AS 19 keeps operating leases off balance sheet."),
    ("117", "Insurance Contracts", "—", "checklist",
     "Insurance-specific measurement; no AS equivalent."),
    ("118", "Presentation and Disclosure in Financial Statements", "—",
     "presentation",
     "Notified 16 Dec 2026 (G.S.R. 1068(E)); replaces Ind AS 1 for "
     "periods beginning on or after 1 Apr 2027. Five P&L categories "
     "(operating, investing, financing, income taxes, discontinued "
     "operations) and defined subtotals incl. operating profit."),
]


def registry() -> list[dict]:
    return [
        {"ind_as": number, "title": title, "indian_gaap": gaap,
         "system_support": support, "key_difference": note}
        for number, title, gaap, support, note in IND_AS_REGISTRY
    ]


def standard(number: str) -> dict:
    for row in registry():
        if row["ind_as"] == str(number):
            return row
    raise ValueError(f"Ind AS {number} is not in the registry.")


# ------------------------------------------------------------- calculators

def lease_schedule_116(
    annual_payment: Decimal,
    years: int,
    discount_rate_percent: Decimal,
    payments_in_advance: bool = False,
) -> dict:
    """Ind AS 116 lessee: lease liability at PV of payments, ROU asset
    depreciated straight-line, interest on the liability."""
    payment = money(annual_payment)
    rate = Decimal(str(discount_rate_percent)) / 100
    pv = sum(
        (payment / (1 + rate) ** (year if payments_in_advance else year + 1)
         for year in range(years)),
        ZERO,
    )
    liability = money(pv)
    rou = liability
    depreciation = money(rou / years) if years else ZERO
    rows, rou_book = [], rou
    for year in range(1, years + 1):
        interest = ZERO if (payments_in_advance and year == 1) else money(
            liability * rate)
        principal = payment - interest
        liability -= principal
        rou_book -= depreciation
        rows.append({
            "year": year, "payment": payment, "interest": interest,
            "principal": principal,
            "closing_liability": max(liability, ZERO),
            "rou_depreciation": depreciation,
            "rou_book_value": max(rou_book, ZERO),
            "total_pnl_charge": interest + depreciation,
        })
    return {"initial_liability": money(pv), "initial_rou_asset": rou,
            "schedule": rows}


def revenue_allocation_115(
    transaction_price: Decimal,
    performance_obligations: list[dict],
) -> dict:
    """Ind AS 115 step 4: allocate the transaction price by relative
    stand-alone selling prices."""
    total_ssp = sum(
        (money(po["standalone_price"]) for po in performance_obligations),
        ZERO,
    )
    if total_ssp == 0:
        raise ValueError("Stand-alone prices cannot total zero.")
    price = money(transaction_price)
    allocated, rows = ZERO, []
    for index, po in enumerate(performance_obligations):
        if index == len(performance_obligations) - 1:
            amount = price - allocated
        else:
            amount = money(price * money(po["standalone_price"]) / total_ssp)
        allocated += amount
        rows.append({"obligation": po["name"],
                     "standalone_price": money(po["standalone_price"]),
                     "allocated": amount})
    return {"transaction_price": price, "allocations": rows}


def revenue_over_time_115(
    contract_value: Decimal,
    costs_incurred: Decimal,
    total_expected_costs: Decimal,
    previously_recognised: Decimal = ZERO,
) -> dict:
    """Ind AS 115 input method: progress = costs incurred / total
    expected costs."""
    if money(total_expected_costs) == 0:
        raise ValueError("Total expected costs cannot be zero.")
    progress = money(costs_incurred) / money(total_expected_costs)
    cumulative = money(money(contract_value) * progress)
    return {
        "progress_percent": Decimal(str(round(float(progress * 100), 2))),
        "cumulative_revenue": cumulative,
        "revenue_this_period": cumulative - money(previously_recognised),
    }


def deferred_tax_12(
    temporary_differences: list[dict],
    tax_rate_percent: Decimal,
) -> dict:
    """Ind AS 12 balance-sheet approach. Each item:
    {item, carrying_amount, tax_base, type: asset|liability}.
    Taxable temporary difference -> DTL; deductible -> DTA."""
    rate = Decimal(str(tax_rate_percent)) / 100
    rows, total_dta, total_dtl = [], ZERO, ZERO
    for item in temporary_differences:
        difference = money(item["carrying_amount"]) - money(item["tax_base"])
        if item.get("type", "asset") == "liability":
            difference = -difference
        tax = money(abs(difference) * rate)
        kind = "DTL" if difference > 0 else "DTA" if difference < 0 else "—"
        if kind == "DTL":
            total_dtl += tax
        elif kind == "DTA":
            total_dta += tax
        rows.append({"item": item["item"],
                     "temporary_difference": difference,
                     "kind": kind, "amount": tax})
    return {"rows": rows, "deferred_tax_assets": total_dta,
            "deferred_tax_liabilities": total_dtl,
            "net": total_dta - total_dtl}


def impairment_36(
    carrying_amount: Decimal,
    fair_value_less_costs_of_disposal: Decimal,
    value_in_use: Decimal,
) -> dict:
    recoverable = max(money(fair_value_less_costs_of_disposal),
                      money(value_in_use))
    loss = max(money(carrying_amount) - recoverable, ZERO)
    return {"recoverable_amount": recoverable,
            "impairment_loss": loss,
            "revised_carrying_amount": money(carrying_amount) - loss}


def provision_37(
    expected_outflow: Decimal,
    years_until_settlement: Decimal,
    discount_rate_percent: Decimal,
) -> dict:
    """Ind AS 37: discount where the time value is material (AS 29
    prohibits discounting — a classic GAAP/Ind AS conversion item)."""
    rate = Decimal(str(discount_rate_percent)) / 100
    years = float(years_until_settlement)
    present = money(
        float(money(expected_outflow)) / (1 + float(rate)) ** years)
    return {"undiscounted": money(expected_outflow),
            "provision_recognised": present,
            "unwinding_total": money(expected_outflow) - present}


def inventory_nrv_2(
    cost_per_unit: Decimal,
    estimated_selling_price: Decimal,
    costs_to_complete_and_sell: Decimal,
    quantity: Decimal,
) -> dict:
    nrv = money(estimated_selling_price) - money(costs_to_complete_and_sell)
    carrying = min(money(cost_per_unit), nrv)
    return {"nrv_per_unit": nrv, "carrying_per_unit": carrying,
            "write_down_per_unit": money(cost_per_unit) - carrying,
            "total_carrying_value": money(carrying * Decimal(str(quantity)))}


def borrowing_cost_23(
    borrowings: list[dict],
    qualifying_expenditure: Decimal,
    months: int = 12,
) -> dict:
    """Ind AS 23: specific borrowings first, then weighted-average
    capitalisation rate on general borrowings."""
    specific_interest, general_pool, general_interest = ZERO, ZERO, ZERO
    for borrowing in borrowings:
        principal = money(borrowing["principal"])
        interest = money(principal
                         * Decimal(str(borrowing["rate_percent"])) / 100
                         * months / 12)
        if borrowing.get("specific"):
            specific_interest += interest
        else:
            general_pool += principal
            general_interest += interest
    expenditure = money(qualifying_expenditure)
    general_expenditure = max(expenditure - sum(
        (money(b["principal"]) for b in borrowings if b.get("specific")),
        ZERO), ZERO)
    cap_rate = (general_interest / general_pool * 12 / months
                if general_pool else ZERO)
    general_capitalised = money(
        min(general_expenditure, general_pool) * cap_rate * months / 12)
    return {
        "specific_interest_capitalised": specific_interest,
        "capitalisation_rate_percent": Decimal(
            str(round(float(cap_rate * 100), 4))),
        "general_interest_capitalised": general_capitalised,
        "total_capitalised": specific_interest + general_capitalised,
    }


def eps_33(
    profit_attributable: Decimal,
    weighted_average_shares: Decimal,
    dilutive_shares: Decimal = ZERO,
    profit_adjustment_for_dilution: Decimal = ZERO,
) -> dict:
    shares = Decimal(str(weighted_average_shares))
    if shares <= 0:
        raise ValueError("Weighted average shares must be positive.")
    basic = Decimal(str(round(float(money(profit_attributable) / shares), 2)))
    diluted_profit = (money(profit_attributable)
                      + money(profit_adjustment_for_dilution))
    diluted_shares = shares + Decimal(str(dilutive_shares))
    diluted = Decimal(str(round(float(diluted_profit / diluted_shares), 2)))
    # Anti-dilutive instruments are ignored under Ind AS 33.
    if diluted > basic and money(profit_attributable) > 0:
        diluted = basic
    return {"basic_eps": basic, "diluted_eps": diluted}


def share_based_payment_102(
    options_granted: int,
    fair_value_per_option: Decimal,
    vesting_years: int,
    expected_vesting_percent: Decimal = Decimal("100"),
) -> dict:
    total = money(Decimal(options_granted)
                  * money(fair_value_per_option)
                  * Decimal(str(expected_vesting_percent)) / 100)
    annual = money(total / vesting_years) if vesting_years else total
    return {"total_expense": total, "annual_expense": annual,
            "schedule": [{"year": y + 1, "expense": annual}
                         for y in range(vesting_years)]}


# ------------------------------------------------------- framework toggle

FRAMEWORKS = ("ind-as", "indian-gaap")


@dataclass
class ConversionAdjustment:
    description: str
    standard: str
    account_code: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO


def load_adjustments_csv(path: Path) -> list[ConversionAdjustment]:
    adjustments = []
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            adjustments.append(ConversionAdjustment(
                description=(row.get("description") or "").strip(),
                standard=(row.get("standard") or "").strip(),
                account_code=(row.get("account_code") or "").strip(),
                debit=money(row.get("debit") or ""),
                credit=money(row.get("credit") or ""),
            ))
    return adjustments


def convert_books(
    chart: ChartOfAccounts,
    entries: list[JournalEntry],
    adjustments: list[ConversionAdjustment],
    from_framework: str = "indian-gaap",
    to_framework: str = "ind-as",
    adjustment_date: date | None = None,
) -> dict:
    """The toggle: apply conversion adjustments (e.g. Ind AS 116 lease
    capitalisation, Ind AS 109 ECL, Ind AS 12 deferred tax) to a copy
    of the books and return both frameworks' statements plus a
    profit/equity reconciliation bridge.

    Adjustments must balance in total. Reversing the toggle is the
    same call with from/to swapped and debit/credit flipped, or simply
    reporting the unadjusted books.
    """
    if from_framework not in FRAMEWORKS or to_framework not in FRAMEWORKS:
        raise ValueError(f"Frameworks must be one of {FRAMEWORKS}.")
    if from_framework == to_framework:
        raise ValueError("Source and target frameworks must differ.")
    total_debit = sum((a.debit for a in adjustments), ZERO)
    total_credit = sum((a.credit for a in adjustments), ZERO)
    if total_debit != total_credit:
        raise ValueError(
            f"Conversion adjustments do not balance: debits {total_debit} "
            f"!= credits {total_credit}.")

    base = GeneralLedger(chart)
    base.post_many(entries)

    converted = GeneralLedger(chart)
    converted.post_many(entries)
    if adjustments:
        converted.post(JournalEntry(
            entry_id=f"CONV-{to_framework.upper()}",
            entry_date=adjustment_date or max(
                e.entry_date for e in entries),
            voucher_type="CONV",
            narration=f"Conversion {from_framework} -> {to_framework}",
            lines=[
                JournalLine(account_code=a.account_code, debit=a.debit,
                            credit=a.credit,
                            narration=f"{a.standard}: {a.description}")
                for a in adjustments
                if a.debit or a.credit
            ],
        ))

    def summary(ledger: GeneralLedger) -> dict:
        pnl = ledger.profit_and_loss()
        sheet = ledger.balance_sheet()
        return {
            "profit": pnl["profit"],
            "total_assets": sheet["total_assets"],
            "total_liabilities": sheet["total_liabilities"],
            "equity_including_profit": sheet["total_equity_including_profit"],
            "balanced": sheet["balanced"],
        }

    base_summary, converted_summary = summary(base), summary(converted)
    by_standard: dict[str, Decimal] = {}
    for adjustment in adjustments:
        account = chart.get(adjustment.account_code)
        if account.account_type == "revenue":
            effect = adjustment.credit - adjustment.debit
        elif account.account_type == "expense":
            effect = adjustment.debit - adjustment.credit
            effect = -effect
        else:
            continue
        by_standard[adjustment.standard] = (
            by_standard.get(adjustment.standard, ZERO) + effect)
    return {
        "from_framework": from_framework,
        "to_framework": to_framework,
        from_framework: base_summary,
        to_framework: converted_summary,
        "profit_bridge": {
            f"profit_as_per_{from_framework}": base_summary["profit"],
            "adjustments_by_standard": by_standard,
            f"profit_as_per_{to_framework}": converted_summary["profit"],
        },
        "equity_bridge": {
            f"equity_as_per_{from_framework}":
                base_summary["equity_including_profit"],
            f"equity_as_per_{to_framework}":
                converted_summary["equity_including_profit"],
            "difference": (converted_summary["equity_including_profit"]
                           - base_summary["equity_including_profit"]),
        },
        "converted_ledger": converted,
    }
