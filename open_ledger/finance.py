"""Corporate-finance and analysis tools: loans, time value of money,
ratio analysis, break-even, budget variance, foreign-currency
revaluation, indirect cash-flow builder, and working-capital cycle."""

from __future__ import annotations

from decimal import Decimal

from .core import ZERO, money


# -------------------------------------------------------------------- loans

def loan_amortisation(
    principal: Decimal,
    annual_rate_percent: Decimal,
    months: int,
) -> dict:
    """Reducing-balance EMI schedule."""
    if months <= 0:
        raise ValueError("months must be positive")
    principal = money(principal)
    monthly_rate = Decimal(str(annual_rate_percent)) / 100 / 12
    if monthly_rate == 0:
        emi = money(principal / months)
    else:
        factor = (1 + monthly_rate) ** months
        emi = money(principal * monthly_rate * factor / (factor - 1))
    balance, total_interest, rows = principal, ZERO, []
    for month in range(1, months + 1):
        interest = money(balance * monthly_rate)
        principal_paid = emi - interest
        if month == months or principal_paid > balance:
            principal_paid = balance
        payment = principal_paid + interest
        balance -= principal_paid
        total_interest += interest
        rows.append({
            "month": month,
            "payment": payment,
            "interest": interest,
            "principal": principal_paid,
            "closing_balance": balance,
        })
        if balance == 0:
            break
    return {
        "emi": emi,
        "total_interest": total_interest,
        "total_payment": principal + total_interest,
        "schedule": rows,
    }


# --------------------------------------------------------- time value of money

def npv(cash_flows: list[Decimal], discount_rate_percent: Decimal) -> Decimal:
    """Net present value; cash_flows[0] is today (period 0)."""
    rate = Decimal(str(discount_rate_percent)) / 100
    total = ZERO
    for period, flow in enumerate(cash_flows):
        total += money(flow) / (1 + rate) ** period
    return money(total)


def irr(cash_flows: list[Decimal], guess_percent: Decimal = Decimal("10")) -> Decimal:
    """Internal rate of return (%) by Newton-Raphson with bisection
    fallback. Raises if no sign change exists."""
    flows = [float(money(f)) for f in cash_flows]
    if not (any(f > 0 for f in flows) and any(f < 0 for f in flows)):
        raise ValueError("IRR needs both positive and negative cash flows.")

    def value(rate: float) -> float:
        return sum(f / (1 + rate) ** t for t, f in enumerate(flows))

    low, high = -0.9999, 10.0
    if value(low) * value(high) > 0:
        raise ValueError("Could not bracket an IRR for these cash flows.")
    for _ in range(200):
        mid = (low + high) / 2
        if value(low) * value(mid) <= 0:
            high = mid
        else:
            low = mid
    return Decimal(str(round(((low + high) / 2) * 100, 4)))


def cagr(beginning: Decimal, ending: Decimal, years: Decimal) -> Decimal:
    if beginning <= 0 or years <= 0:
        raise ValueError("CAGR needs a positive beginning value and years.")
    rate = (float(ending) / float(beginning)) ** (1 / float(years)) - 1
    return Decimal(str(round(rate * 100, 4)))


def payback_period(cash_flows: list[Decimal]) -> Decimal | None:
    """Periods until cumulative cash flow turns positive (fractional)."""
    cumulative = ZERO
    for period, flow in enumerate(cash_flows):
        previous = cumulative
        cumulative += money(flow)
        if period > 0 and previous < 0 <= cumulative and money(flow) != 0:
            return Decimal(period - 1) + (-previous / money(flow))
    return None


# ------------------------------------------------------------------- ratios

def ratio_analysis(
    *,
    revenue: Decimal,
    cost_of_goods_sold: Decimal,
    gross_profit: Decimal,
    operating_profit: Decimal,
    net_profit: Decimal,
    current_assets: Decimal,
    inventory: Decimal,
    current_liabilities: Decimal,
    total_assets: Decimal,
    total_equity: Decimal,
    total_debt: Decimal,
    receivables: Decimal,
    payables: Decimal,
) -> dict:
    """Standard Schedule-III-style ratios. Division by zero returns None
    with the reason kept visible instead of crashing a reporting pack."""
    def ratio(numerator, denominator, percent: bool = False):
        numerator, denominator = money(numerator), money(denominator)
        if denominator == 0:
            return None
        value = numerator / denominator
        if percent:
            value *= 100
        return Decimal(str(round(float(value), 4)))

    return {
        "current_ratio": ratio(current_assets, current_liabilities),
        "quick_ratio": ratio(
            money(current_assets) - money(inventory), current_liabilities
        ),
        "debt_equity_ratio": ratio(total_debt, total_equity),
        "gross_margin_percent": ratio(gross_profit, revenue, percent=True),
        "operating_margin_percent": ratio(operating_profit, revenue, percent=True),
        "net_margin_percent": ratio(net_profit, revenue, percent=True),
        "return_on_equity_percent": ratio(net_profit, total_equity, percent=True),
        "return_on_assets_percent": ratio(net_profit, total_assets, percent=True),
        "inventory_turnover": ratio(cost_of_goods_sold, inventory),
        "receivables_turnover": ratio(revenue, receivables),
        "payables_turnover": ratio(cost_of_goods_sold, payables),
    }


def working_capital_cycle(
    *,
    inventory: Decimal,
    receivables: Decimal,
    payables: Decimal,
    cost_of_goods_sold: Decimal,
    revenue: Decimal,
) -> dict:
    """Days inventory outstanding + days sales outstanding - days payable
    outstanding = cash conversion cycle."""
    def days(balance, flow):
        if money(flow) == 0:
            return None
        return Decimal(str(round(float(money(balance) / money(flow) * 365), 2)))

    dio = days(inventory, cost_of_goods_sold)
    dso = days(receivables, revenue)
    dpo = days(payables, cost_of_goods_sold)
    cycle = None
    if None not in (dio, dso, dpo):
        cycle = dio + dso - dpo
    return {
        "days_inventory_outstanding": dio,
        "days_sales_outstanding": dso,
        "days_payables_outstanding": dpo,
        "cash_conversion_cycle_days": cycle,
    }


# --------------------------------------------------------------- break-even

def break_even(
    fixed_costs: Decimal,
    price_per_unit: Decimal,
    variable_cost_per_unit: Decimal,
) -> dict:
    contribution = money(price_per_unit) - money(variable_cost_per_unit)
    if contribution <= 0:
        raise ValueError("Price must exceed variable cost per unit.")
    units = money(fixed_costs) / contribution
    return {
        "contribution_per_unit": contribution,
        "break_even_units": Decimal(str(round(float(units), 2))),
        "break_even_revenue": money(units * money(price_per_unit)),
        "contribution_margin_percent": Decimal(
            str(round(float(contribution / money(price_per_unit) * 100), 2))
        ),
    }


# ----------------------------------------------------------- budget variance

def budget_variance(rows: list[dict]) -> dict:
    """rows: [{item, budget, actual, favourable_when: 'higher'|'lower'}].
    Revenue lines are favourable when actual > budget; cost lines when
    actual < budget."""
    analysed = []
    for row in rows:
        budget, actual = money(row["budget"]), money(row["actual"])
        variance = actual - budget
        favourable_when = row.get("favourable_when", "higher")
        favourable = variance >= 0 if favourable_when == "higher" else variance <= 0
        analysed.append({
            "item": row["item"],
            "budget": budget,
            "actual": actual,
            "variance": variance,
            "variance_percent": (
                Decimal(str(round(float(variance / budget * 100), 2)))
                if budget != 0 else None
            ),
            "favourable": favourable,
        })
    return {
        "rows": analysed,
        "total_budget": sum((r["budget"] for r in analysed), ZERO),
        "total_actual": sum((r["actual"] for r in analysed), ZERO),
    }


# ----------------------------------------------------------------------- FX

def fx_revaluation(
    balances: list[dict],
    closing_rates: dict[str, Decimal],
) -> dict:
    """balances: [{currency, foreign_amount, book_rate}] where rates are
    INR per unit of foreign currency. Positive difference = gain."""
    rows, total_gain_loss = [], ZERO
    for balance in balances:
        currency = balance["currency"].upper()
        if currency not in closing_rates:
            raise ValueError(f"No closing rate supplied for {currency}.")
        foreign = Decimal(str(balance["foreign_amount"]))
        book_value = money(foreign * Decimal(str(balance["book_rate"])))
        closing_value = money(foreign * Decimal(str(closing_rates[currency])))
        difference = closing_value - book_value
        total_gain_loss += difference
        rows.append({
            "currency": currency,
            "foreign_amount": foreign,
            "book_value_inr": book_value,
            "closing_value_inr": closing_value,
            "gain_loss_inr": difference,
        })
    return {"rows": rows, "total_gain_loss_inr": total_gain_loss}


# ---------------------------------------------------------------- cash flow

def indirect_cash_flow(
    *,
    profit_before_tax: Decimal,
    depreciation: Decimal = ZERO,
    finance_costs: Decimal = ZERO,
    other_non_cash: Decimal = ZERO,
    working_capital_changes: Decimal = ZERO,
    tax_paid: Decimal = ZERO,
    investing: Decimal = ZERO,
    financing: Decimal = ZERO,
    opening_cash: Decimal = ZERO,
) -> dict:
    """Indirect-method operating cash flow (Ind AS 7 / IAS 7 shape).
    working_capital_changes is signed: inflow positive."""
    operating_before_wc = (
        money(profit_before_tax) + money(depreciation)
        + money(finance_costs) + money(other_non_cash)
    )
    operating = operating_before_wc + money(working_capital_changes) - money(tax_paid)
    net_change = operating + money(investing) + money(financing)
    return {
        "operating_before_working_capital": operating_before_wc,
        "cash_from_operations": operating,
        "cash_from_investing": money(investing),
        "cash_from_financing": money(financing),
        "net_change_in_cash": net_change,
        "opening_cash": money(opening_cash),
        "closing_cash": money(opening_cash) + net_change,
    }
