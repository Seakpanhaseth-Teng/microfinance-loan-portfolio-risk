# Dashboard specification: branch risk dashboard

| | |
|---|---|
| **Main user** | Branch manager, in a weekly meeting with loan officers |
| **Second user** | Head of risk, comparing branches |
| **Decision it supports** | Which loans, officers and products need action this week? |
| **Refresh** | Monthly, after month-end closing |
| **Measures** | [DAX_MEASURES.md](DAX_MEASURES.md) |

## Rules for every page
- **Filters in one row at the top:** year-month, branch, product. Year-month is single select, with the latest month that has data as the default.
- **Page 2 has no year-month filter.** There, dates mean *disbursement* dates, so picking September 2026 would leave only loans too new to default. Use a disbursement year filter instead.
- **Title each chart with the question it answers.** Once you know the answer, change the title to the finding.
- **One highlight colour**, with grey for comparison. Keep green, amber and red for status only, always next to a text label.
- **No pie charts, gauges or double axes.**
- **Show the number of loans** wherever you show a default rate.

## Page 1: Portfolio health
*Question: how big is my portfolio, and is risk going up or down?*

| Visual | Fields | Notes |
|---|---|---|
| 5 cards | Portfolio USD, Open Loans, PAR30 %, PAR90 %, Collection Rate % | Small text under each: MoM % or PAR30 Change (pp) |
| Line chart | Axis: `dim_date[year_month]`. Values: PAR30 %, PAR30 % All Branches | Turn off interaction with the year-month filter, so the trend stays visible |
| Bar chart | Axis: `branch_name`. Value: PAR30 %. Sorted high to low | Conditional colour from PAR30 Status |
| Stacked bar | Axis: `branch_name`. Legend: `par_bucket`. Value: Portfolio USD | Light to dark shades of one colour |

**Story:** start with size, then whether risk is above the company line, then which branches explain it.

## Page 2: What is driving risk?
*Question: is it the product, the loan size, the officer or the lending period?*

| Visual | Fields | Notes |
|---|---|---|
| Bar chart | `product_name` by Default Rate % | Tooltip: Seasoned Loans |
| Bar chart | `size_band` by Default Rate % | Sorted by band, not by value |
| Scatter chart | Details: `officer_name`. X: Seasoned Loans. Y: Default Rate % | Add a constant line at the company average. Few loans on the left means weak evidence |
| Matrix | Rows: `vintage`. Columns: `product_name`. Value: Default Rate % by 9 Months | Background shading, one colour |
| Line chart | Axis: `month_name`. Legend: `product_name`. Value: Late Payment % | Look for a calendar pattern |

**Story:** test one explanation at a time. Click a branch on page 1, drill through to this page, and see which charts change shape.

## Page 3: Action list
*Question: who do we call first?*

| Visual | Fields | Notes |
|---|---|---|
| 3 cards | PAR30 USD, Open Loans filtered to `dpd` > 30, Written Off USD | Turn off the year-month filter for Written Off USD to show the total to date |
| Table: officers | Officer, Seasoned Loans, Default Rate %, Default Rate % Branch Peers | Sorted by default rate. Turn off the year-month filter for this table |
| Table: loans | `loan_id`, officer, product, `par_bucket`, `dpd`, Portfolio USD | Filter: `dpd` > 30. Set `dpd` to *Maximum*. Sorted by balance. Drill-through target |
| Bar chart | `par_bucket` by Open Loans | Shows how many loans can still be saved early |

**Story:** turn the analysis into a list of names for the next team meeting.

**Important:** the loan table must show one month only. Keep the year-month filter on single select, or old months will appear.

## Security
Create a role that filters `dim_branch[branch_name]` so each manager sees only their own branch (**Modeling > Manage roles**). `PAR30 % All Branches` would then show only the manager's own branch. To keep the benchmark, load a small separate table of company-level PAR by month.

## Before you call it finished
- [ ] Portfolio USD and PAR30 % match your SQL answers for Q02 and Q06
- [ ] Every visual works with one branch selected and with all branches
- [ ] Titles state findings, not field names
- [ ] Screenshots of all 3 pages are saved in `docs/images/` and linked in the README
