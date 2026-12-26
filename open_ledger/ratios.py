"""Comprehensive ratio library.

Covers the Schedule III mandated ratios (flagged), plus liquidity,
solvency, profitability, efficiency, coverage, cash-flow, and market
ratios. Inputs are a dict of named amounts; missing inputs yield None
for the affected ratios instead of crashing the pack.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from .core import money

# name -> (category, schedule_iii_mandated, formula description)
RATIO_DEFINITIONS = {
    "current_ratio": ("Liquidity", True, "Current assets / Current liabilities"),
    "quick_ratio": ("Liquidity", False, "(Current assets - Inventory) / Current liabilities"),
    "cash_ratio": ("Liquidity", False, "Cash & equivalents / Current liabilities"),
    "net_working_capital": ("Liquidity", False, "Current assets - Current liabilities"),
    "working_capital_ratio": ("Liquidity", False, "Net working capital / Revenue"),
    "debt_equity_ratio": ("Solvency", True, "Total debt / Total equity"),
    "debt_ratio": ("Solvency", False, "Total liabilities / Total assets"),
    "equity_ratio": ("Solvency", False, "Total equity / Total assets"),
    "financial_leverage": ("Solvency", False, "Total assets / Total equity"),
    "proprietary_ratio": ("Solvency", False, "Shareholders' funds / Total assets"),
    "capital_gearing_ratio": ("Solvency", False, "Long-term debt / Equity"),
    "interest_coverage_ratio": ("Coverage", False, "EBIT / Interest expense"),
    "debt_service_coverage_ratio": ("Coverage", True,
        "(PAT + Depreciation + Interest) / (Interest + Principal repayments)"),
    "fixed_charge_coverage": ("Coverage", False,
        "(EBIT + Lease payments) / (Interest + Lease payments)"),
    "gross_margin_percent": ("Profitability", False, "Gross profit / Revenue x 100"),
    "operating_margin_percent": ("Profitability", False, "Operating profit / Revenue x 100"),
    "ebitda_margin_percent": ("Profitability", False, "EBITDA / Revenue x 100"),
    "ebit_margin_percent": ("Profitability", False, "EBIT / Revenue x 100"),
    "net_profit_ratio_percent": ("Profitability", True, "Net profit / Revenue x 100"),
    "return_on_equity_percent": ("Profitability", True, "Net profit / Average equity x 100"),
    "return_on_assets_percent": ("Profitability", False, "Net profit / Total assets x 100"),
    "return_on_capital_employed_percent": ("Profitability", True,
        "EBIT / Capital employed x 100"),
    "return_on_investment_percent": ("Profitability", True,
        "Net profit / Total investment x 100"),
    "return_on_net_worth_percent": ("Profitability", False,
        "Net profit / Net worth x 100"),
    "asset_turnover": ("Efficiency", False, "Revenue / Total assets"),
    "fixed_asset_turnover": ("Efficiency", False, "Revenue / Net fixed assets"),
    "capital_employed_turnover": ("Efficiency", False, "Revenue / Capital employed"),
    "net_capital_turnover": ("Efficiency", True, "Revenue / Working capital"),
    "inventory_turnover": ("Efficiency", True, "COGS / Average inventory"),
    "receivables_turnover": ("Efficiency", True, "Credit sales / Average receivables"),
    "payables_turnover": ("Efficiency", True, "Credit purchases / Average payables"),
    "days_inventory_outstanding": ("Efficiency", False, "365 / Inventory turnover"),
    "days_sales_outstanding": ("Efficiency", False, "365 / Receivables turnover"),
    "days_payables_outstanding": ("Efficiency", False, "365 / Payables turnover"),
    "cash_conversion_cycle": ("Efficiency", False, "DIO + DSO - DPO"),
    "operating_cycle": ("Efficiency", False, "DIO + DSO"),
    "operating_cash_flow_ratio": ("Cash flow", False,
        "Operating cash flow / Current liabilities"),
    "cash_flow_to_debt": ("Cash flow", False, "Operating cash flow / Total debt"),
    "free_cash_flow": ("Cash flow", False, "Operating cash flow - Capex"),
    "capex_to_sales_percent": ("Cash flow", False, "Capex / Revenue x 100"),
    "dividend_payout_percent": ("Market", False, "Dividends / Net profit x 100"),
    "retention_ratio_percent": ("Market", False, "100 - Dividend payout %"),
    "eps": ("Market", False, "Net profit / Shares outstanding"),
    "book_value_per_share": ("Market", False, "Total equity / Shares outstanding"),
    "price_earnings_ratio": ("Market", False, "Market price per share / EPS"),
    "price_to_book_ratio": ("Market", False, "Market price / Book value per share"),
    "dividend_yield_percent": ("Market", False,
        "Dividend per share / Market price x 100"),
    "market_capitalisation": ("Market", False, "Market price x Shares outstanding"),
}


def _get(inputs: dict, *names: str):
    for name in names:
        if name in inputs and inputs[name] not in (None, ""):
            return money(inputs[name])
    return None


def compute_ratios(inputs: dict) -> dict:
    """inputs: named amounts, e.g. revenue, net_profit, current_assets,
    current_liabilities, inventory, receivables, payables, total_assets,
    total_equity, total_debt, total_liabilities, ebit, ebitda, interest,
    depreciation, principal_repayments, operating_cash_flow, capex,
    shares_outstanding, market_price, dividends, gross_profit,
    operating_profit, cost_of_goods_sold, credit_sales,
    credit_purchases, cash, fixed_assets, capital_employed, lease_payments.
    Averages: average_equity / average_inventory etc. fall back to the
    closing balance when not supplied."""
    g = lambda *names: _get(inputs, *names)  # noqa: E731

    def ratio(numerator, denominator, percent=False):
        if numerator is None or denominator in (None, 0):
            return None
        value = numerator / denominator
        if percent:
            value *= 100
        return Decimal(str(round(float(value), 4)))

    def sub(a, b):
        return None if a is None or b is None else a - b

    def add(*values):
        if any(v is None for v in values):
            return None
        return sum(values)

    revenue = g("revenue")
    net_profit = g("net_profit", "pat")
    current_assets = g("current_assets")
    current_liabilities = g("current_liabilities")
    inventory = g("average_inventory", "inventory")
    receivables = g("average_receivables", "receivables")
    payables = g("average_payables", "payables")
    total_assets = g("total_assets")
    total_equity = g("total_equity", "net_worth")
    average_equity = g("average_equity") or total_equity
    total_debt = g("total_debt")
    total_liabilities = g("total_liabilities")
    ebit = g("ebit")
    interest = g("interest", "interest_expense", "finance_costs")
    working_capital = sub(current_assets, current_liabilities)
    capital_employed = g("capital_employed") or add(
        total_equity, g("long_term_debt"))
    shares = g("shares_outstanding")
    market_price = g("market_price", "market_price_per_share")
    eps = ratio(net_profit, shares)
    bvps = ratio(total_equity, shares)
    inventory_turnover = ratio(g("cost_of_goods_sold", "cogs"), inventory)
    receivables_turnover = ratio(
        g("credit_sales") or revenue, receivables)
    payables_turnover = ratio(
        g("credit_purchases") or g("cost_of_goods_sold", "cogs"), payables)

    def days(turnover):
        if not turnover:
            return None
        return Decimal(str(round(float(Decimal(365) / turnover), 2)))

    dio, dso, dpo = (days(inventory_turnover), days(receivables_turnover),
                     days(payables_turnover))
    values = {
        "current_ratio": ratio(current_assets, current_liabilities),
        "quick_ratio": ratio(sub(current_assets, g("inventory")),
                             current_liabilities),
        "cash_ratio": ratio(g("cash", "cash_and_equivalents"),
                            current_liabilities),
        "net_working_capital": working_capital,
        "working_capital_ratio": ratio(working_capital, revenue),
        "debt_equity_ratio": ratio(total_debt, total_equity),
        "debt_ratio": ratio(total_liabilities, total_assets),
        "equity_ratio": ratio(total_equity, total_assets),
        "financial_leverage": ratio(total_assets, total_equity),
        "proprietary_ratio": ratio(total_equity, total_assets),
        "capital_gearing_ratio": ratio(g("long_term_debt"), total_equity),
        "interest_coverage_ratio": ratio(ebit, interest),
        "debt_service_coverage_ratio": ratio(
            add(net_profit, g("depreciation"), interest),
            add(interest, g("principal_repayments"))),
        "fixed_charge_coverage": ratio(
            add(ebit, g("lease_payments")),
            add(interest, g("lease_payments"))),
        "gross_margin_percent": ratio(g("gross_profit"), revenue, True),
        "operating_margin_percent": ratio(g("operating_profit"), revenue, True),
        "ebitda_margin_percent": ratio(g("ebitda"), revenue, True),
        "ebit_margin_percent": ratio(ebit, revenue, True),
        "net_profit_ratio_percent": ratio(net_profit, revenue, True),
        "return_on_equity_percent": ratio(net_profit, average_equity, True),
        "return_on_assets_percent": ratio(net_profit, total_assets, True),
        "return_on_capital_employed_percent": ratio(
            ebit, capital_employed, True),
        "return_on_investment_percent": ratio(
            net_profit, g("total_investment") or capital_employed, True),
        "return_on_net_worth_percent": ratio(net_profit, total_equity, True),
        "asset_turnover": ratio(revenue, total_assets),
        "fixed_asset_turnover": ratio(revenue, g("fixed_assets",
                                                 "net_fixed_assets")),
        "capital_employed_turnover": ratio(revenue, capital_employed),
        "net_capital_turnover": ratio(revenue, working_capital),
        "inventory_turnover": inventory_turnover,
        "receivables_turnover": receivables_turnover,
        "payables_turnover": payables_turnover,
        "days_inventory_outstanding": dio,
        "days_sales_outstanding": dso,
        "days_payables_outstanding": dpo,
        "cash_conversion_cycle": (
            dio + dso - dpo if None not in (dio, dso, dpo) else None),
        "operating_cycle": dio + dso if None not in (dio, dso) else None,
        "operating_cash_flow_ratio": ratio(g("operating_cash_flow"),
                                           current_liabilities),
        "cash_flow_to_debt": ratio(g("operating_cash_flow"), total_debt),
        "free_cash_flow": sub(g("operating_cash_flow"), g("capex")),
        "capex_to_sales_percent": ratio(g("capex"), revenue, True),
        "dividend_payout_percent": ratio(g("dividends"), net_profit, True),
        "eps": eps,
        "book_value_per_share": bvps,
        "price_earnings_ratio": ratio(market_price, eps),
        "price_to_book_ratio": ratio(market_price, bvps),
        "dividend_yield_percent": ratio(
            ratio(g("dividends"), shares), market_price, True),
        "market_capitalisation": (
            money(market_price * shares)
            if market_price is not None and shares is not None else None),
    }
    payout = values["dividend_payout_percent"]
    values["retention_ratio_percent"] = (
        Decimal("100") - payout if payout is not None else None)

    return {
        name: {
            "value": values.get(name),
            "category": category,
            "schedule_iii_mandated": mandated,
            "formula": formula,
        }
        for name, (category, mandated, formula) in RATIO_DEFINITIONS.items()
    }


def load_ratio_inputs_csv(path: Path) -> dict:
    """CSV with two columns: item, amount."""
    inputs = {}
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            item = (row.get("item") or "").strip().lower().replace(" ", "_")
            if item:
                inputs[item] = row.get("amount")
    return inputs


def render_ratios_text(ratios: dict) -> str:
    lines, current_category = [], None
    for name, info in ratios.items():
        if info["category"] != current_category:
            current_category = info["category"]
            lines.append(f"\n{current_category.upper()}")
        value = info["value"]
        display = "—" if value is None else f"{value:,.4f}".rstrip("0").rstrip(".")
        flag = " [Schedule III]" if info["schedule_iii_mandated"] else ""
        lines.append(f"  {name:<42} {display:>16}{flag}")
    return "\n".join(lines).strip()
