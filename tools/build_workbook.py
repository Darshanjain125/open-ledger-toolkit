#!/usr/bin/env python3
"""Build templates/Open_Ledger_Toolkit_Workbook.xlsx.

Requires openpyxl (pip install openpyxl). The generated workbook is
committed to the repository so accountants can use it without Python.

Conventions: pale-yellow cells are inputs, pale-blue cells are formulas.
Sample figures are invented; replace them with your own.
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "templates" / "Open_Ledger_Toolkit_Workbook.xlsx"

NAVY = "1F3864"
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(name="Calibri", bold=True, color=NAVY, size=16)
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
FORMULA_FILL = PatternFill("solid", fgColor="DDEBF7")
MONEY = '#,##0.00;[Red](#,##0.00)'
PERCENT = '0.00%'
DATE = 'yyyy-mm-dd'


def setup_sheet(ws, title, headers, widths, freeze="A2"):
    ws.title = title
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:1"
    for column, (header, width) in enumerate(zip(headers, widths), start=1):
        cell = ws.cell(row=1, column=column, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
        ws.column_dimensions[get_column_letter(column)].width = width
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
    return ws


def add_rows(ws, rows, input_columns, money_columns=(), date_columns=(),
             percent_columns=()):
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = Font(name="Calibri", size=11)
            if c in input_columns:
                cell.fill = INPUT_FILL
            elif isinstance(value, str) and value.startswith("="):
                cell.fill = FORMULA_FILL
            if c in money_columns:
                cell.number_format = MONEY
            if c in date_columns:
                cell.number_format = DATE
            if c in percent_columns:
                cell.number_format = PERCENT


def add_validation(ws, formula, cells, prompt):
    validation = DataValidation(type="list", formula1=formula,
                                allow_blank=True, showDropDown=False)
    validation.prompt = prompt
    validation.promptTitle = "Choose"
    ws.add_data_validation(validation)
    validation.add(cells)


def build() -> Path:
    wb = Workbook()

    # ------------------------------------------------------------- README
    ws = wb.active
    ws.title = "README"
    ws.column_dimensions["A"].width = 110
    lines = [
        ("Open Ledger Toolkit — Excel Workbook", TITLE_FONT),
        ("", None),
        ("Pale-yellow cells are inputs. Pale-blue cells are formulas — do not overwrite them.", None),
        ("To add rows, insert them above the totals row so formulas expand automatically.", None),
        ("Sample figures are invented. Replace them with your own data; keep header rows unchanged.", None),
        ("", None),
        ("Sheets: Chart_of_Accounts · Journal · Trial_Balance · Bank_Reconciliation · Ageing_ECL · MIS_Dashboard ·", None),
        ("Fixed_Assets · GST_ITC · Budget_vs_Actual · Loan_EMI · Ratios", None),
        ("", None),
        ("Companion Python suite, Power Query functions and guides: github.com/Darshanjain125/open-ledger-toolkit", None),
        ("Tax rates and rules change — verify against current notifications before filing.", None),
        ("MIT licence. Never share a workbook containing real client data publicly.", None),
    ]
    for row, (text, font) in enumerate(lines, start=1):
        cell = ws.cell(row=row, column=1, value=text)
        cell.font = font or Font(name="Calibri", size=11)
    ws.sheet_properties.tabColor = NAVY

    # ------------------------------------------------- Chart of accounts
    ws = setup_sheet(
        wb.create_sheet(), "Chart_of_Accounts",
        ["Account code", "Account name", "Account type", "Reporting group",
         "Parent code", "Currency", "Active"],
        [16, 38, 16, 28, 14, 12, 10],
    )
    add_rows(ws, [
        ["1001", "Cash and bank balances", "asset", "Current assets", "", "INR", "Yes"],
        ["1101", "Trade receivables", "asset", "Current assets", "", "INR", "Yes"],
        ["1151", "Inventories", "asset", "Current assets", "", "INR", "Yes"],
        ["1201", "Property, plant and equipment", "asset", "Non-current assets", "", "INR", "Yes"],
        ["2001", "Share capital", "equity", "Equity", "", "INR", "Yes"],
        ["2051", "Retained earnings", "equity", "Equity", "", "INR", "Yes"],
        ["2101", "Long-term borrowings", "liability", "Non-current liabilities", "", "INR", "Yes"],
        ["2201", "Trade payables", "liability", "Current liabilities", "", "INR", "Yes"],
        ["2251", "Statutory dues payable", "liability", "Current liabilities", "", "INR", "Yes"],
        ["3001", "Revenue from operations", "revenue", "Revenue", "", "INR", "Yes"],
        ["3051", "Other income", "revenue", "Other income", "", "INR", "Yes"],
        ["3101", "Cost of materials consumed", "expense", "Expenses", "", "INR", "Yes"],
        ["3151", "Employee benefits expense", "expense", "Expenses", "", "INR", "Yes"],
        ["3201", "Depreciation and amortisation", "expense", "Expenses", "", "INR", "Yes"],
        ["3251", "Finance costs", "expense", "Expenses", "", "INR", "Yes"],
        ["3301", "Other expenses", "expense", "Expenses", "", "INR", "Yes"],
    ], input_columns={1, 2, 3, 4, 5, 6, 7})
    add_validation(ws, '"asset,liability,equity,revenue,expense"', "C2:C200",
                   "Account type")
    add_validation(ws, '"Yes,No"', "G2:G200", "Active?")
    ws.conditional_formatting.add(
        "A2:A200",
        FormulaRule(formula=['COUNTIF($A$2:$A$200,$A2)>1'],
                    fill=PatternFill("solid", fgColor="F8CBAD")),
    )

    # ------------------------------------------------------------ Journal
    ws = setup_sheet(
        wb.create_sheet(), "Journal",
        ["Entry ID", "Date", "Voucher", "Account code", "Debit", "Credit",
         "Narration", "Cost centre", "Party", "Reference"],
        [12, 13, 10, 14, 16, 16, 34, 14, 18, 16],
    )
    from datetime import date
    add_rows(ws, [
        ["JV-001", date(2026, 4, 1), "JV", "1001", 700000, None, "Capital introduced", "", "", "BANK-001"],
        ["JV-001", date(2026, 4, 1), "JV", "2001", None, 700000, "Capital introduced", "", "", "BANK-001"],
        ["JV-002", date(2026, 4, 5), "JV", "1201", 600000, None, "Equipment purchased", "", "", ""],
        ["JV-002", date(2026, 4, 5), "JV", "1001", None, 600000, "Equipment purchased", "", "", ""],
        ["JV-003", date(2026, 4, 20), "SI", "1101", 500000, None, "Services invoiced", "", "Customer A", "INV-101"],
        ["JV-003", date(2026, 4, 20), "SI", "3001", None, 500000, "Services invoiced", "", "Customer A", "INV-101"],
        ["JV-004", date(2026, 4, 25), "JV", "3301", 400000, None, "Operating costs accrued", "", "", ""],
        ["JV-004", date(2026, 4, 25), "JV", "2201", None, 400000, "Operating costs accrued", "", "", ""],
        ["JV-005", date(2026, 4, 28), "BR", "1001", 250000, None, "Customer receipt", "", "Customer A", "NEFT-881"],
        ["JV-005", date(2026, 4, 28), "BR", "1101", None, 250000, "Customer receipt", "", "Customer A", "NEFT-881"],
    ], input_columns={1, 2, 3, 4, 5, 6, 7, 8, 9, 10},
        money_columns={5, 6}, date_columns={2})
    ws["A13"] = "Totals"
    ws["A13"].font = Font(bold=True)
    ws["E13"] = "=SUM(E2:E12)"
    ws["F13"] = "=SUM(F2:F12)"
    ws["G13"] = '=IF(ROUND(E13-F13,2)=0,"✓ Balanced","✗ Difference: "&TEXT(E13-F13,"#,##0.00"))'
    for cell in ("E13", "F13", "G13"):
        ws[cell].fill = FORMULA_FILL
        ws[cell].font = Font(bold=True)
    ws["E13"].number_format = ws["F13"].number_format = MONEY
    ws.conditional_formatting.add(
        "G13", FormulaRule(formula=['ROUND($E$13-$F$13,2)<>0'],
                           fill=PatternFill("solid", fgColor="F8CBAD")))

    # ------------------------------------------------------ Trial balance
    ws = setup_sheet(
        wb.create_sheet(), "Trial_Balance",
        ["Account code", "Account name", "Reporting group", "Debit", "Credit"],
        [16, 40, 30, 18, 18],
    )
    add_rows(ws, [
        ["1001", "Cash and bank", "Current assets", 350000, None],
        ["1101", "Trade receivables", "Current assets", 250000, None],
        ["1201", "Equipment", "Non-current assets", 600000, None],
        ["2001", "Share capital", "Equity", None, 700000],
        ["2201", "Trade payables", "Current liabilities", None, 400000],
        ["3001", "Revenue", "Revenue", None, 500000],
        ["3301", "Operating expenses", "Expenses", 400000, None],
    ], input_columns={1, 2, 3, 4, 5}, money_columns={4, 5})
    ws["A10"] = "Totals"
    ws["A10"].font = Font(bold=True)
    ws["D10"], ws["E10"] = "=SUM(D2:D9)", "=SUM(E2:E9)"
    ws["A11"] = "Difference (must be 0)"
    ws["D11"] = "=D10-E10"
    for cell in ("D10", "E10", "D11"):
        ws[cell].fill = FORMULA_FILL
        ws[cell].font = Font(bold=True)
        ws[cell].number_format = MONEY
    ws.conditional_formatting.add(
        "D11", CellIsRule(operator="notEqual", formula=["0"],
                          fill=PatternFill("solid", fgColor="F8CBAD")))

    # ------------------------------------------------ Bank reconciliation
    ws = setup_sheet(
        wb.create_sheet(), "Bank_Reconciliation",
        ["Date", "Reference", "Description", "Books amount", "Bank amount",
         "Difference", "Status", "Ageing note"],
        [13, 16, 36, 16, 16, 16, 16, 24],
    )
    add_rows(ws, [
        [date(2026, 4, 3), "NEFT-100", "Customer receipt", 120000, 120000, "=D2-E2", "Matched", ""],
        [date(2026, 4, 9), "CHQ-1057", "Supplier payment", -60000, None, "=D3-E3", "Unmatched", "Cheque not presented"],
        [date(2026, 4, 15), "BANK-CHG", "Bank charges", None, -850, "=D4-E4", "Unmatched", "To be booked"],
    ], input_columns={1, 2, 3, 4, 5, 7, 8}, money_columns={4, 5, 6},
        date_columns={1})
    add_validation(ws, '"Matched,Unmatched,Investigate"', "G2:G200", "Status")
    ws["A6"] = "Unmatched total"
    ws["A6"].font = Font(bold=True)
    ws["F6"] = '=SUMIF(G2:G5,"Unmatched",F2:F5)'
    ws["F6"].fill = FORMULA_FILL
    ws["F6"].number_format = MONEY

    # --------------------------------------------------------- Ageing/ECL
    ws = setup_sheet(
        wb.create_sheet(), "Ageing_ECL",
        ["Party", "Reference", "Due date", "Amount", "Days overdue",
         "Bucket", "ECL rate", "Provision"],
        [26, 16, 13, 16, 14, 12, 11, 16],
    )
    rows = [
        ["Customer A", "INV-101", date(2026, 12, 20), 100000],
        ["Customer B", "INV-087", date(2026, 10, 15), 75000],
        ["Customer C", "INV-042", date(2025, 6, 30), 50000],
    ]
    full_rows = []
    for i, (party, ref, due, amount) in enumerate(rows, start=2):
        full_rows.append([
            party, ref, due, amount,
            f"=TODAY()-C{i}",
            f'=IF(E{i}<=0,"Not due",IF(E{i}<=30,"0-30",IF(E{i}<=60,"31-60",'
            f'IF(E{i}<=90,"61-90",IF(E{i}<=180,"91-180",'
            f'IF(E{i}<=365,"181-365","365+"))))))',
            f'=IF(F{i}="Not due",0.5%,IF(F{i}="0-30",1%,IF(F{i}="31-60",3%,'
            f'IF(F{i}="61-90",7%,IF(F{i}="91-180",15%,'
            f'IF(F{i}="181-365",35%,75%))))))',
            f"=ROUND(D{i}*G{i},2)",
        ])
    add_rows(ws, full_rows, input_columns={1, 2, 3, 4},
             money_columns={4, 8}, date_columns={3}, percent_columns={7})
    ws["A6"] = "Total provision (illustrative rates — replace with your loss-rate study)"
    ws["H6"] = "=SUM(H2:H5)"
    ws["H6"].fill = FORMULA_FILL
    ws["H6"].font = Font(bold=True)
    ws["H6"].number_format = MONEY

    # -------------------------------------------------------- Fixed assets
    ws = setup_sheet(
        wb.create_sheet(), "Fixed_Assets",
        ["Asset ID", "Asset name", "Purchase date", "Cost", "Residual value",
         "Useful life (yrs)", "Method", "WDV rate", "Annual depreciation",
         "Accumulated depreciation", "Net book value"],
        [12, 26, 14, 16, 16, 15, 10, 11, 19, 22, 17],
    )
    add_rows(ws, [
        ["FA-001", "Laptop", date(2026, 4, 10), 85000, 5000, 3, "SLM", None,
         '=IF(G2="SLM",(D2-E2)/F2,D2*H2)', 0, "=D2-J2"],
        ["FA-002", "Delivery vehicle", date(2026, 5, 1), 950000, 95000, 8,
         "WDV", 0.15, '=IF(G3="SLM",(D3-E3)/F3,D3*H3)', 0, "=D3-J3"],
    ], input_columns={1, 2, 3, 4, 5, 6, 7, 8, 10},
        money_columns={4, 5, 9, 10, 11}, date_columns={3},
        percent_columns={8})
    add_validation(ws, '"SLM,WDV"', "G2:G200", "Depreciation method")
    ws.conditional_formatting.add(
        "K2:K200", FormulaRule(formula=["$K2<$E2"],
                               fill=PatternFill("solid", fgColor="F8CBAD")))

    # ------------------------------------------------------------- GST ITC
    ws = setup_sheet(
        wb.create_sheet(), "GST_ITC",
        ["Supplier", "Supplier GSTIN", "Invoice number", "Invoice date",
         "Taxable value (books)", "Tax (books)", "Tax (GSTR-2B)",
         "Tax difference", "Status"],
        [28, 20, 16, 13, 20, 15, 15, 16, 22],
    )
    add_rows(ws, [
        ["Example Supplier Pvt Ltd", "27ABCDE1234F1Z5", "INV-1",
         date(2026, 11, 5), 100000, 18000, 18000, "=F2-G2",
         '=IF(G2="","Only in books — reversal risk",'
         'IF(ABS(H2)<=1,"Matched","Amount difference"))'],
        ["Another Supplier LLP", "27ABCDE1234F1Z5", "INV-2",
         date(2026, 11, 9), 50000, 9000, None, "=F3-G3",
         '=IF(G3="","Only in books — reversal risk",'
         'IF(ABS(H3)<=1,"Matched","Amount difference"))'],
    ], input_columns={1, 2, 3, 4, 5, 6, 7}, money_columns={5, 6, 7, 8},
        date_columns={4})
    ws.conditional_formatting.add(
        "I2:I200", FormulaRule(formula=['$I2<>"Matched"'],
                               fill=PatternFill("solid", fgColor="FCE4D6")))

    # ---------------------------------------------------- Budget vs actual
    ws = setup_sheet(
        wb.create_sheet(), "Budget_vs_Actual",
        ["Item", "Category", "Budget", "Actual", "Variance",
         "Variance %", "Favourable when", "Assessment"],
        [30, 16, 16, 16, 16, 12, 16, 16],
    )
    add_rows(ws, [
        ["Revenue", "Income", 1000000, 1080000, "=D2-C2",
         '=IF(C2=0,"",E2/C2)', "higher",
         '=IF(OR(AND(G2="higher",E2>=0),AND(G2="lower",E2<=0)),"Favourable","Adverse")'],
        ["Employee cost", "Expense", 400000, 415000, "=D3-C3",
         '=IF(C3=0,"",E3/C3)', "lower",
         '=IF(OR(AND(G3="higher",E3>=0),AND(G3="lower",E3<=0)),"Favourable","Adverse")'],
    ], input_columns={1, 2, 3, 4, 7}, money_columns={3, 4, 5},
        percent_columns={6})
    add_validation(ws, '"higher,lower"', "G2:G200", "Favourable when actual is")

    # ------------------------------------------------------------ Loan EMI
    ws = wb.create_sheet("Loan_EMI")
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 22
    loan_rows = [
        ("Principal", 100000, MONEY, True),
        ("Annual interest rate", 0.12, PERCENT, True),
        ("Term (months)", 12, '0', True),
        ("Monthly EMI", '=IF(B2=0,B1/B3,-PMT(B2/12,B3,B1))', MONEY, False),
        ("Total payment", "=B4*B3", MONEY, False),
        ("Total interest", "=B5-B1", MONEY, False),
    ]
    for row, (label, value, fmt, is_input) in enumerate(loan_rows, start=1):
        ws.cell(row=row, column=1, value=label).font = Font(bold=True)
        cell = ws.cell(row=row, column=2, value=value)
        cell.number_format = fmt
        cell.fill = INPUT_FILL if is_input else FORMULA_FILL

    # --------------------------------------------------------------- Ratios
    ws = setup_sheet(
        wb.create_sheet(), "Ratios",
        ["Input / ratio", "Amount / value"],
        [42, 22],
    )
    ratio_rows = [
        ("Revenue", 1000000), ("Cost of goods sold", 600000),
        ("Gross profit", 400000), ("Operating profit", 200000),
        ("Net profit", 150000), ("Current assets", 500000),
        ("Inventory", 200000), ("Current liabilities", 250000),
        ("Total assets", 1500000), ("Total equity", 900000),
        ("Total debt", 600000), ("Receivables", 250000),
        ("Payables", 150000),
        ("Current ratio", "=IF(B9=0,\"\",B7/B9)"),
        ("Quick ratio", "=IF(B9=0,\"\",(B7-B8)/B9)"),
        ("Debt-equity ratio", "=IF(B11=0,\"\",B12/B11)"),
        ("Gross margin", "=IF(B2=0,\"\",B4/B2)"),
        ("Net margin", "=IF(B2=0,\"\",B6/B2)"),
        ("Return on equity", "=IF(B11=0,\"\",B6/B11)"),
        ("Return on assets", "=IF(B10=0,\"\",B6/B10)"),
        ("Inventory turnover", "=IF(B8=0,\"\",B3/B8)"),
        ("Receivables turnover", "=IF(B13=0,\"\",B2/B13)"),
    ]
    for row, (label, value) in enumerate(ratio_rows, start=2):
        ws.cell(row=row, column=1, value=label)
        cell = ws.cell(row=row, column=2, value=value)
        is_input = row <= 14
        cell.fill = INPUT_FILL if is_input else FORMULA_FILL
        if is_input:
            cell.number_format = MONEY
        elif label.endswith("margin") or label.startswith("Return"):
            cell.number_format = PERCENT
        else:
            cell.number_format = '0.00'

    # ------------------------------------------------------- MIS dashboard
    ws = setup_sheet(
        wb.create_sheet(), "MIS_Dashboard",
        ["Month", "Revenue", "Expenses", "Profit", "Margin %",
         "Revenue growth %", "Cash & bank", "Receivables", "Payables"],
        [14, 16, 16, 16, 11, 17, 16, 16, 16],
    )
    mis_sample = [
        ("2026-04", 500000, 400000, 350000, 250000, 400000),
        ("2026-05", 560000, 430000, 410000, 270000, 390000),
        ("2026-06", 610000, 455000, 480000, 260000, 375000),
    ]
    mis_rows = []
    for i, (month, revenue, expenses, cash, recv, pay) in enumerate(
            mis_sample, start=2):
        growth = f'=IF(B{i-1}=0,"",(B{i}-B{i-1})/B{i-1})' if i > 2 else None
        mis_rows.append([
            month, revenue, expenses, f"=B{i}-C{i}",
            f'=IF(B{i}=0,"",D{i}/B{i})', growth, cash, recv, pay,
        ])
    add_rows(ws, mis_rows, input_columns={1, 2, 3, 7, 8, 9},
             money_columns={2, 3, 4, 7, 8, 9}, percent_columns={5, 6})
    ws["A6"] = "Total / latest"
    ws["A6"].font = Font(bold=True)
    for column in "BCD":
        ws[f"{column}6"] = f"=SUM({column}2:{column}4)"
        ws[f"{column}6"].fill = FORMULA_FILL
        ws[f"{column}6"].font = Font(bold=True)
        ws[f"{column}6"].number_format = MONEY
    ws["E6"] = '=IF(B6=0,"",D6/B6)'
    ws["E6"].fill = FORMULA_FILL
    ws["E6"].number_format = PERCENT
    ws["A8"] = "KPI"
    ws["B8"] = "Value"
    for cell in ("A8", "B8"):
        ws[cell].fill = HEADER_FILL
        ws[cell].font = HEADER_FONT
    kpi_rows = [
        ("Revenue (period)", "=B6", MONEY),
        ("Profit (period)", "=D6", MONEY),
        ("Profit margin", "=E6", PERCENT),
        ("Cash & bank (latest month)", "=G4", MONEY),
        ("Receivables (latest month)", "=H4", MONEY),
        ("Payables (latest month)", "=I4", MONEY),
        ("Current ratio (from Ratios sheet)", "=Ratios!B15", '0.00'),
        ("Debt-equity (from Ratios sheet)", "=Ratios!B17", '0.00'),
        ("Return on equity (from Ratios sheet)", "=Ratios!B20", PERCENT),
    ]
    for row, (label, formula, fmt) in enumerate(kpi_rows, start=9):
        ws.cell(row=row, column=1, value=label)
        cell = ws.cell(row=row, column=2, value=formula)
        cell.fill = FORMULA_FILL
        cell.font = Font(bold=True)
        cell.number_format = fmt
    ws.conditional_formatting.add(
        "D2:D4", CellIsRule(operator="lessThan", formula=["0"],
                            fill=PatternFill("solid", fgColor="F8CBAD")))
    try:
        from openpyxl.chart import BarChart, Reference
        chart = BarChart()
        chart.type = "col"
        chart.title = "Monthly revenue vs expenses"
        chart.y_axis.title = "Amount"
        chart.x_axis.title = "Month"
        data = Reference(ws, min_col=2, max_col=3, min_row=1, max_row=4)
        categories = Reference(ws, min_col=1, min_row=2, max_row=4)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(categories)
        chart.height, chart.width = 7.5, 14
        ws.add_chart(chart, "A19")
    except Exception:
        pass


    # --------------------------------------------------- Framework toggle
    ws = wb.create_sheet("Framework_Toggle")
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 46
    ws["A1"] = "Reporting framework (toggle)"
    ws["A1"].font = Font(bold=True, size=13, color=NAVY)
    ws["A2"] = "Selected framework"
    ws["B2"] = "Ind AS"
    ws["B2"].fill = INPUT_FILL
    ws["B2"].font = Font(bold=True)
    add_validation(ws, '"Ind AS,Indian GAAP"', "B2", "Framework toggle")
    ws["A3"] = "Schedule III division"
    ws["B3"] = '=IF(B2="Ind AS","Division II (Ind AS)","Division I (AS)")'
    ws["B3"].fill = FORMULA_FILL
    ws["A5"] = "Key conversion differences"
    ws["A5"].font = Font(bold=True, size=12, color=NAVY)
    differences = [
        ("Leases (Ind AS 116 vs AS 19)",
         "ROU asset + lease liability", "Operating leases off balance sheet"),
        ("Revenue (Ind AS 115 vs AS 9)",
         "Five-step performance-obligation model", "Risks-and-rewards transfer"),
        ("Financial instruments (Ind AS 109)",
         "ECL impairment, fair value", "Incurred loss, cost basis"),
        ("Deferred tax (Ind AS 12 vs AS 22)",
         "Balance-sheet temporary differences", "Timing differences"),
        ("Provisions (Ind AS 37 vs AS 29)",
         "Discounted where material", "Discounting prohibited"),
        ("Business combinations (Ind AS 103 vs AS 14)",
         "Fair value, goodwill impairment-tested", "Pooling/purchase, goodwill amortised"),
        ("Presentation (Ind AS 118 from 1 Apr 2027)",
         "Five P&L categories, operating profit subtotal", "Schedule III Division I format"),
    ]
    headers = ["Area", "Ind AS", "Indian GAAP"]
    for column, header in enumerate(headers, start=1):
        cell = ws.cell(row=6, column=column, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
    for row, values in enumerate(differences, start=7):
        for column, value in enumerate(values, start=1):
            ws.cell(row=row, column=column, value=value)
    ws["A15"] = ("Use the Python toggle for full conversion: "
                 "python -m open_ledger financial-statements chart.csv "
                 "journal.csv --framework ind-as "
                 "--adjustments conversion_adjustments.csv")
    ws.merge_cells("A15:C15")

    # ---------------------------------------------------------- All ratios
    ws = setup_sheet(
        wb.create_sheet(), "All_Ratios",
        ["Input / ratio", "Amount / value", "Category"],
        [44, 22, 18],
    )
    ratio_inputs = [
        ("Revenue", 1000000), ("COGS", 600000), ("Gross profit", 400000),
        ("Operating profit", 200000), ("EBIT", 190000), ("EBITDA", 230000),
        ("Net profit", 150000), ("Interest", 10000),
        ("Depreciation", 40000), ("Principal repayments", 50000),
        ("Current assets", 500000), ("Inventory", 200000),
        ("Receivables", 250000), ("Payables", 150000), ("Cash", 80000),
        ("Current liabilities", 250000), ("Total assets", 1500000),
        ("Fixed assets", 800000), ("Total equity", 900000),
        ("Total debt", 600000), ("Long-term debt", 350000),
        ("Total liabilities", 600000), ("Capital employed", 1250000),
        ("Operating cash flow", 210000), ("Capex", 90000),
        ("Dividends", 45000), ("Shares outstanding", 10000),
        ("Market price", 320), ("Credit sales", 1000000),
        ("Credit purchases", 620000), ("Lease payments", 60000),
    ]
    for row, (label, value) in enumerate(ratio_inputs, start=2):
        ws.cell(row=row, column=1, value=label)
        cell = ws.cell(row=row, column=2, value=value)
        cell.fill = INPUT_FILL
        cell.number_format = MONEY
        ws.cell(row=row, column=3, value="Input")
    # Input rows: B2 revenue ... B32 lease payments (see list order).
    ratio_formulas = [
        ("Current ratio [Schedule III]", "=B12/B17", "Liquidity", '0.00'),
        ("Quick ratio", "=(B12-B13)/B17", "Liquidity", '0.00'),
        ("Cash ratio", "=B16/B17", "Liquidity", '0.00'),
        ("Debt-equity ratio [Schedule III]", "=B21/B20", "Solvency", '0.00'),
        ("Debt ratio", "=B23/B18", "Solvency", '0.00'),
        ("Equity ratio", "=B20/B18", "Solvency", '0.00'),
        ("Financial leverage", "=B18/B20", "Solvency", '0.00'),
        ("Interest coverage", "=B6/B9", "Coverage", '0.00'),
        ("DSCR [Schedule III]", "=(B8+B10+B9)/(B9+B11)", "Coverage", '0.00'),
        ("Gross margin", "=B4/B2", "Profitability", PERCENT),
        ("Operating margin", "=B5/B2", "Profitability", PERCENT),
        ("EBITDA margin", "=B7/B2", "Profitability", PERCENT),
        ("Net profit ratio [Schedule III]", "=B8/B2", "Profitability", PERCENT),
        ("ROE [Schedule III]", "=B8/B20", "Profitability", PERCENT),
        ("ROA", "=B8/B18", "Profitability", PERCENT),
        ("ROCE [Schedule III]", "=B6/B24", "Profitability", PERCENT),
        ("Asset turnover", "=B2/B18", "Efficiency", '0.00'),
        ("Fixed asset turnover", "=B2/B19", "Efficiency", '0.00'),
        ("Net capital turnover [Schedule III]", "=B2/(B12-B17)",
         "Efficiency", '0.00'),
        ("Inventory turnover [Schedule III]", "=B3/B13", "Efficiency", '0.00'),
        ("Receivables turnover [Schedule III]", "=B30/B14",
         "Efficiency", '0.00'),
        ("Payables turnover [Schedule III]", "=B31/B15", "Efficiency", '0.00'),
        ("Days sales outstanding", "=365/B54", "Efficiency", '0.0'),
        ("Operating cash flow ratio", "=B25/B17", "Cash flow", '0.00'),
        ("Free cash flow", "=B25-B26", "Cash flow", MONEY),
        ("Dividend payout", "=B27/B8", "Market", PERCENT),
        ("EPS", "=B8/B28", "Market", '0.00'),
        ("Book value per share", "=B20/B28", "Market", '0.00'),
        ("P/E ratio", "=B29/B60", "Market", '0.00'),
        ("P/B ratio", "=B29/B61", "Market", '0.00'),
        ("Dividend yield", "=(B27/B28)/B29", "Market", PERCENT),
    ]
    start = 2 + len(ratio_inputs) + 1
    for offset, (label, formula, category, fmt) in enumerate(ratio_formulas):
        row = start + offset
        ws.cell(row=row, column=1, value=label)
        cell = ws.cell(row=row, column=2, value=formula)
        cell.fill = FORMULA_FILL
        cell.number_format = fmt
        ws.cell(row=row, column=3, value=category)


    for sheet in wb.worksheets[1:]:
        sheet.sheet_properties.tabColor = "548235"

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(f"Wrote {build()}")
