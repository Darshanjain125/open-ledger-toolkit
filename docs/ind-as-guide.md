# Ind AS guide — coverage, toggle, and ratios

Every notified Ind AS is registered in `open_ledger/standards.py`
(`python -m open_ledger standards`). Support levels: **calculator**
(measurement workings in code), **presentation** (statement format),
**consolidation** (group workings), **checklist** (structured
recognition/disclosure checklist so nothing is silently ignored).

| Ind AS | Title | Indian GAAP | System support | Key difference |
|---|---|---|---|---|
| 1 | Presentation of Financial Statements | AS 1 / Schedule III Div I | presentation | Replaced by Ind AS 118 for periods beginning on or after 1 Apr 2027 (MCA G.S.R. 1068(E), 16 Dec 2026). |
| 2 | Inventories | AS 2 | calculator | Lower of cost and NRV; FIFO/weighted average (LIFO prohibited in both). |
| 7 | Statement of Cash Flows | AS 3 | calculator | Ind AS allows interest/dividends classification choices for non-financial entities; AS 3 is more prescriptive. |
| 8 | Accounting Policies, Changes in Accounting Estimates and Errors | AS 5 | checklist | Retrospective restatement of prior-period errors under Ind AS. |
| 10 | Events after the Reporting Period | AS 4 | checklist | Proposed dividends are not a liability at period end under Ind AS. |
| 12 | Income Taxes | AS 22 | calculator | Balance-sheet approach on temporary differences vs AS 22 timing differences (P&L approach). |
| 16 | Property, Plant and Equipment | AS 10 | calculator | Component accounting and revaluation model; major inspection costs capitalised. |
| 19 | Employee Benefits | AS 15 | checklist | Remeasurements of defined-benefit plans go to OCI under Ind AS, P&L under AS 15. |
| 20 | Accounting for Government Grants | AS 12 | checklist | Grants related to assets: deferred income or deduction from asset; below-market loans at fair value under Ind AS. |
| 21 | The Effects of Changes in Foreign Exchange Rates | AS 11 | calculator | Functional currency concept; AS 11 has no equivalent distinction. |
| 23 | Borrowing Costs | AS 16 | calculator | Qualifying asset definition broadly aligned; Ind AS suspends capitalisation during extended interruptions. |
| 24 | Related Party Disclosures | AS 18 | checklist | Wider related-party definition under Ind AS (incl. KMP relatives, post-employment plans). |
| 27 | Separate Financial Statements | AS 13 (part) | checklist | Investments in subsidiaries at cost or fair value (Ind AS 109). |
| 28 | Investments in Associates and Joint Ventures | AS 23 | consolidation | Equity method also for joint ventures under Ind AS 28/111. |
| 29 | Financial Reporting in Hyperinflationary Economies | — | checklist | No Indian GAAP equivalent; rarely applicable in India. |
| 32 | Financial Instruments: Presentation | — | checklist | Debt vs equity classification by substance; compound instruments split under Ind AS. |
| 33 | Earnings per Share | AS 20 | calculator | Basic and diluted EPS broadly aligned; Ind AS adds OCI per share. |
| 34 | Interim Financial Reporting | AS 25 | checklist | Year-to-date measurement; same policies as annual statements. |
| 36 | Impairment of Assets | AS 28 | calculator | Recoverable amount is higher of fair value less costs of disposal and value in use; CGU concept in both. |
| 37 | Provisions, Contingent Liabilities and Contingent Assets | AS 29 | calculator | Discounting of long-term provisions required under Ind AS where material; AS 29 prohibits discounting. |
| 38 | Intangible Assets | AS 26 | calculator | Indefinite-life intangibles not amortised under Ind AS; AS 26 presumes a finite life. |
| 40 | Investment Property | AS 13 (part) | checklist | Cost model with fair-value disclosure under Ind AS 40. |
| 41 | Agriculture | — | checklist | Biological assets at fair value less costs to sell; no AS equivalent. |
| 101 | First-time Adoption of Indian Accounting Standards | — | checklist | Opening Ind AS balance sheet with optional exemptions. |
| 102 | Share-based Payment | Guidance Note | calculator | Fair value of equity instruments at grant date expensed over vesting; intrinsic value not permitted. |
| 103 | Business Combinations | AS 14 | consolidation | Acquisition method, fair value of consideration and net assets, goodwill not amortised (tested for impairment). |
| 105 | Non-current Assets Held for Sale and Discontinued Operations | AS 24 | checklist | Measured at lower of carrying amount and fair value less costs to sell. |
| 106 | Exploration for and Evaluation of Mineral Resources | — | checklist | Industry-specific; no AS equivalent. |
| 107 | Financial Instruments: Disclosures | — | checklist | Risk, liquidity, and fair-value hierarchy disclosures. |
| 108 | Operating Segments | AS 17 | checklist | Management approach (CODM) vs AS 17 risks-and-rewards approach. |
| 109 | Financial Instruments | AS 13 / AS 30 (not notified) | calculator | Classification by business model + SPPI, expected-credit-loss impairment, hedge accounting. |
| 110 | Consolidated Financial Statements | AS 21 | consolidation | Control model (power, variable returns, ability to affect returns) vs AS 21 voting-power approach. |
| 111 | Joint Arrangements | AS 27 | consolidation | Joint operations vs joint ventures by rights/obligations; proportionate consolidation eliminated. |
| 112 | Disclosure of Interests in Other Entities | — | checklist | Judgements, NCI, and structured-entity disclosures. |
| 113 | Fair Value Measurement | — | checklist | Exit price, highest and best use, Level 1/2/3 hierarchy. |
| 114 | Regulatory Deferral Accounts | — | checklist | First-time adopters in rate-regulated activities only. |
| 115 | Revenue from Contracts with Customers | AS 9 | calculator | Five-step model, performance obligations, variable consideration, contract assets/liabilities. |
| 116 | Leases | AS 19 | calculator | Single lessee model: right-of-use asset and lease liability for almost all leases; AS 19 keeps operating leases off balance sheet. |
| 117 | Insurance Contracts | — | checklist | Insurance-specific measurement; no AS equivalent. |
| 118 | Presentation and Disclosure in Financial Statements | — | presentation | Notified 16 Dec 2026 (G.S.R. 1068(E)); replaces Ind AS 1 for periods beginning on or after 1 Apr 2027. Five P&L categories (operating, investing, financing, income taxes, discontinued operations) and defined subtotals incl. operating profit. |

## Ind AS 118

Notified by MCA on 16 December 2026 (G.S.R. 1068(E)), Ind AS 118
*Presentation and Disclosure in Financial Statements* replaces
Ind AS 1 for annual periods beginning on or after 1 April 2027.
Income and expenses are classified into operating, investing,
financing, income-tax, and discontinued-operations categories with
defined subtotals including operating profit. The registry and
statement layer are ready for the transition; Schedule III format
changes are expected to follow.

## The framework toggle

Maintain one set of books; convert with balanced adjustments:

```bash
python -m open_ledger financial-statements chart.csv journal.csv \
    --framework ind-as --adjustments conversion_adjustments.csv
```

Adjustments (description, standard, account, debit, credit) are
applied to a copy of the books; you get statements under the target
framework plus a profit and equity reconciliation bridge by
standard. Typical conversion items: Ind AS 116 lease
capitalisation, Ind AS 109 ECL, Ind AS 12 deferred tax on
temporary differences, Ind AS 37 provision discounting, Ind AS 102
share-based payment at fair value, Ind AS 115 contract balances.
The Excel workbook has a matching Framework_Toggle sheet.

## Ratios

`python -m open_ledger ratios ratio_inputs.csv` computes 48 ratios
across liquidity, solvency, coverage, profitability, efficiency,
cash flow, and market categories, with Schedule III mandated
ratios flagged. The workbook's All_Ratios sheet mirrors them with
live formulas.
