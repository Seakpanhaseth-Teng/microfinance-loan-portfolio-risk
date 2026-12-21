# Microfinance Loan Portfolio Risk Analysis

**Where is the risk in a Cambodian microfinance loan portfolio, what is driving it, and what should management do?**

| | |
|---|---|
| **Domain** | Microfinance, credit risk |
| **Data** | 11,000 loans and 194,000 scheduled repayments in KHR and USD, 12 branches, January 2023 to September 2026 |
| **Tools** | SQL (SQLite, PostgreSQL), Python (pandas, matplotlib, SciPy), Power BI data model and DAX |
| **Deliverables** | SQL analysis, analysis notebook, management memo, star schema, DAX measures, dashboard specification |
| **Relevant roles** | Data Analyst, Credit Risk Analyst, MIS Reporting Analyst |

## Summary

Company-wide PAR30 (the share of the loan balance more than 30 days late) is **5.5%** and has barely moved in two years. That average hides a serious problem: **one branch, Kampong Cham, has reached 22.8%**. It holds 11% of the portfolio but 45% of all late balances. Without it, PAR30 would be 3.4%.

| Measure | Value at 30 September 2026 |
|---|---|
| Outstanding portfolio | USD 16.1M across 4,661 active loans |
| PAR30 / PAR90 | 5.5% / 4.0% |
| PAR30 without Kampong Cham | 3.4% |
| Written off since January 2023 | USD 1.3M |

## Key findings

1. **Kampong Cham's new individual and SME loans are failing.** PAR30 there rose from 5.4% to 22.8% in two years. Within nine months, 17% of individual loans and 24% of SME loans made there since 2025 defaulted, against 4% and 5% in other branches. Group and agriculture loans in the same branch are healthy, and four of its five officers show the same pattern, which points to the branch's lending process rather than one person or the local economy.
2. **Large loans carry the most risk.** Loans above USD 10,000 default at 13%, about twice the 6% of the next band down, and already make up 57% of the outstanding balance.
3. **Two loan officers stand out.** Officers in Siem Reap and Takeo default at about four times the rate of their branch colleagues (20% and 16%). Their branches look normal overall, so branch-level reports missed them. A third officer with a high rate was deliberately *not* flagged: the result rests on 3 defaults out of 16 loans, too few to conclude anything (checked with a binomial test).
4. **A holiday lending push produced weaker loans.** Loans made in August to October 2024, when volume jumped before Pchum Ben, defaulted about twice as often within 12 months (9% against 4%).
5. **A data error would have distorted every total.** Nine riel loans were entered as US dollars. Left uncorrected, they inflate the amount lent from USD 29.0M to USD 208.7M. They were caught by checking loan amounts against product limits before any analysis.
6. **Seasonality is real and explainable.** Agriculture repayments are late about 30% of the time in August to October and about 5% in December and January, following the harvest. Khmer New Year causes a small bump in late payments across all products.

## Recommendations

| Action | Owner | When |
|---|---|---|
| Require head-office approval for new individual and SME loans in Kampong Cham, and review its 2025 loan files | Head of Risk | Now |
| Add a second approval for every loan above USD 10,000 | Credit Committee | Within 30 days |
| Review a sample of files from the two officers before drawing conclusions | Internal Audit | Within 30 days |
| Include loan quality, not only volume, in holiday-season sales targets | Head of Sales | Before Khmer New Year |
| Report PAR by branch every month, with write-offs beside it | MIS Reporting | Next month-end |

The full one-page memo is in [docs/management_memo.md](docs/management_memo.md).

## Charts

![PAR30 by branch over time](docs/images/par30_by_branch.png)

![Default rate by loan size](docs/images/default_by_loan_size.png)

![Default rate by product](docs/images/default_by_product.png)

## Approach

1. **Checked the data before adding it up.** Compared every loan amount with its product's limits, which exposed the currency errors.
2. **Rebuilt history.** Calculated each loan's balance and days late at every month-end from the repayment records, so risk can be tracked over time, not only today.
3. **Compared fairly.** Measured default only on loans old enough to have defaulted ("seasoned" loans), and compared lending periods at the same age (vintage analysis).
4. **Looked for causes, with sample sizes.** Split risk by branch, product, loan size, officer, season and lending period, and tested whether small groups were really different.
5. **Designed the reporting layer.** A star schema with fact and dimension tables, DAX measures (PAR30, PAR90, vintage default and more) and a three-page Power BI dashboard specification.

## Repository structure

```
microfinance-loan-portfolio-risk/
├── data/
│   ├── raw/                   # source tables as exported: branches, officers, borrowers, loans, repayments
│   └── clean/                 # star-schema tables for Power BI (facts and dimensions)
├── docs/
│   ├── management_memo.md     # one-page memo for the CEO and Head of Risk
│   ├── star_schema.md         # data model (Mermaid diagram)
│   ├── DAX_MEASURES.md        # every DAX measure, written and explained
│   ├── DASHBOARD_SPEC.md      # Power BI pages, visuals, filters and story
│   ├── data_dictionary.md
│   └── images/
├── notebooks/analysis.ipynb   # full analysis with charts and commentary
├── sql/
│   ├── schema.sql             # SQLite schema
│   ├── postgres_schema.sql    # PostgreSQL version with constraints
│   └── analysis.sql           # business questions, each answered and explained
├── src/
│   ├── build_clean_data.py    # builds the Power BI tables
│   ├── sql_runner.py          # runs analysis.sql block by block
│   ├── run_checks.py          # 17 automated checks
│   └── scenario.py            # settings for the simulated data
└── generate_data.py
```

## Skills demonstrated

- **SQL:** CTEs, window functions, month-end snapshots, vintage (cohort) analysis, validation queries
- **Python:** pandas, time-series reconstruction, statistical testing (binomial test), clear charts with matplotlib
- **Data modelling:** star schema design, PostgreSQL DDL with constraints
- **BI:** DAX measures and a Power BI dashboard design
- **Communication:** a one-page management memo with owners and deadlines

## How to run

Requires Python 3.11 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows. On macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt

python generate_data.py          # rebuilds the data and the SQLite database (fixed seed: same result every time)
python src/build_clean_data.py  # rebuilds the Power BI tables in data/clean/
jupyter lab notebooks/analysis.ipynb
python src/run_checks.py         # automated checks of the results
```

## About the data

All data is synthetic, generated by `generate_data.py` with a fixed seed. It is designed to be realistic for Cambodia: romanized Khmer names, real provinces, riel and US dollars, +855 phone numbers. The business scenario behind it (trends, events and data problems) is set in `src/scenario.py`. No real people or organisations are included.

## Limitations

- The data is synthetic: it demonstrates the method, not facts about a real institution.
- There are no rescheduled loans, early settlements or recoveries after write-off.
- The data shows where and when loans fail, not why. File reviews and branch interviews should come before naming a cause.
