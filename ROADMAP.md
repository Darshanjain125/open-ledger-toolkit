# Roadmap — from toolkit to full accounting suite

Goal: any person or small finance team can maintain complete books with this
repository and, at period end, produce full financial statements, a cash-flow
statement, KPIs, and a monthly MIS with dashboards — without an ERP licence.

## Done
- [x] Double-entry core: chart of accounts, validated journals, ledger, trial balance, P&L, balance sheet (v1.0.0)
- [x] Operations: reconciliations, ageing/ECL, depreciation, inventory, GST ITC vs. GSTR-2B, TDS, payroll estimate, prepaid schedules (v1.0.0)
- [x] Finance & consolidation: EMI, NPV/IRR, ratios, break-even, FX, cash-flow builder, eliminations, NCI, goodwill (v1.0.0)
- [x] Excel workbook with live formulas, validation, conditional formatting (v1.1.0)
- [x] Reporting pack: monthly MIS, cash-flow summary, KPI pack, self-contained HTML dashboard, Excel MIS dashboard sheet with chart (v1.2.0)
- [x] Schedule III statements with comparatives + bank-statement importers with auto-matching (v1.3.0)
- [x] Ind AS registry + GAAP/Ind AS toggle + 48 ratios (v1.4.0)
- [x] Subledgers, OCR invoice capture, revenue invoices, local web UI, user manual (v1.5.0)

## Next — statements & MIS depth
- [x] Schedule III Division I / II / III statement formats (v1.3.0); notes-to-accounts scaffolding still to come
- [x] Comparative statements (current vs. previous period, variance ₹ and %) (v1.3.0)
- [ ] Opening balances and period close/open (lock a month, carry forward)
- [ ] Cost-centre / branch / segment P&L and MIS
- [ ] Budget vs. actual MIS merged into the monthly dashboard
- [ ] PDF reporting pack export

## Next — subledgers & data in
- [x] Sales/purchase invoice registers feeding receivables/payables ageing (v1.5.0)
- [x] Bank-statement importers (HDFC/ICICI/SBI/Axis/Kotak/generic CSV layouts) with auto-matching (v1.3.0)
- [ ] Payroll register (monthly, employee-wise) feeding journals
- [ ] Fixed-asset register import and depreciation journal generation
- [ ] GST return workings (GSTR-1/3B summaries from registers), TDS challan tracking

## Later — platform
- [ ] Multi-company / multi-currency books with revaluation journals
- [ ] Audit trail: who changed what, entry approval workflow
- [x] Local web UI over the same library, LAN-controllable with token (v1.5.0)
- [ ] Importers for Tally / common ERP exports
- [ ] Forecast & scenario MIS (rolling 12-month)

Contributions welcome — see CONTRIBUTING.md. Never include real company or
client data in examples; use invented figures.
