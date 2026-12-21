# DAX measures

Create an empty table called `_Measures` (**Home > Enter data**) and add these to it, in this order. Later measures use earlier ones. The model must match [star_schema.md](star_schema.md).

## 1. Portfolio

```dax
Report Month End =
CALCULATE (
    MAX ( fact_portfolio_month[month_end] ),
    ALLEXCEPT ( fact_portfolio_month, dim_date )
)
```
The latest month-end inside the selected dates. `ALLEXCEPT` ignores every filter except the date. Without it, a closed loan would report its own last month instead of the report month. Format as *Date*.

```dax
Portfolio USD =
VAR ReportDate = [Report Month End]
RETURN
    CALCULATE (
        SUM ( fact_portfolio_month[balance_usd] ),
        fact_portfolio_month[month_end] = ReportDate
    )
```
Outstanding principal at one date. A balance is *semi-additive*: you can add it across branches, but not across months.

```dax
Open Loans =
VAR ReportDate = [Report Month End]
RETURN
    CALCULATE (
        DISTINCTCOUNT ( fact_portfolio_month[loan_id] ),
        fact_portfolio_month[month_end] = ReportDate
    )
```

```dax
Portfolio Previous Month USD =
VAR PreviousDate = EOMONTH ( [Report Month End], -1 )
RETURN
    CALCULATE (
        SUM ( fact_portfolio_month[balance_usd] ),
        REMOVEFILTERS ( dim_date ),
        fact_portfolio_month[month_end] = PreviousDate
    )
```
`REMOVEFILTERS ( dim_date )` is needed because the user's month selection would otherwise hide the previous month.

```dax
Portfolio MoM % =
DIVIDE ( [Portfolio USD] - [Portfolio Previous Month USD], [Portfolio Previous Month USD] )
```
`DIVIDE` returns blank instead of an error when the previous month is empty.

```dax
% of Total Portfolio =
DIVIDE ( [Portfolio USD], CALCULATE ( [Portfolio USD], ALLSELECTED ( dim_branch ) ) )
```
Each branch's share of the branches shown in the visual.

## 2. Portfolio at risk

```dax
PAR30 USD =
CALCULATE ( [Portfolio USD], fact_portfolio_month[dpd] > 30 )
```

```dax
PAR90 USD =
CALCULATE ( [Portfolio USD], fact_portfolio_month[dpd] > 90 )
```

```dax
PAR30 % = DIVIDE ( [PAR30 USD], [Portfolio USD] )
```

```dax
PAR90 % = DIVIDE ( [PAR90 USD], [Portfolio USD] )
```
The whole balance of a late loan counts as at risk, not just the missed instalments.

```dax
PAR30 % Previous Quarter =
VAR PreviousDate = EOMONTH ( [Report Month End], -3 )
VAR AtRisk =
    CALCULATE (
        SUM ( fact_portfolio_month[balance_usd] ),
        REMOVEFILTERS ( dim_date ),
        fact_portfolio_month[month_end] = PreviousDate,
        fact_portfolio_month[dpd] > 30
    )
VAR Total =
    CALCULATE (
        SUM ( fact_portfolio_month[balance_usd] ),
        REMOVEFILTERS ( dim_date ),
        fact_portfolio_month[month_end] = PreviousDate
    )
RETURN
    DIVIDE ( AtRisk, Total )
```

```dax
PAR30 Change (pp) = ( [PAR30 %] - [PAR30 % Previous Quarter] ) * 100
```
The change in **percentage points**. From 5% to 7% is +2 points, not +2%.

```dax
PAR30 % All Branches =
CALCULATE ( [PAR30 %], REMOVEFILTERS ( dim_branch ) )
```
The benchmark line for a branch manager.

```dax
PAR30 Status =
SWITCH (
    TRUE (),
    ISBLANK ( [PAR30 %] ), BLANK (),
    [PAR30 %] > 0.10, "Red",
    [PAR30 %] > 0.05, "Amber",
    "Green"
)
```
The 5% and 10% limits are assumptions for this project. A real MFI sets them in its risk policy.

```dax
PAR30 Rank =
IF (
    HASONEVALUE ( dim_branch[branch_name] ),
    RANKX ( ALLSELECTED ( dim_branch[branch_name] ), [PAR30 %],, DESC, DENSE )
)
```
Rank 1 is the riskiest branch. `HASONEVALUE` keeps the total row empty.

## 3. Lending

```dax
Disbursed USD = SUM ( fact_loans[amount_usd] )
```

```dax
Loans Disbursed = COUNTROWS ( fact_loans )
```

```dax
Average Loan USD = DIVIDE ( [Disbursed USD], [Loans Disbursed] )
```

```dax
Disbursed Previous Month USD =
CALCULATE ( [Disbursed USD], DATEADD ( dim_date[date], -1, MONTH ) )
```
Use in a visual with months on the axis. Lending is a flow, so `DATEADD` works normally here.

```dax
Disbursed MoM % =
DIVIDE ( [Disbursed USD] - [Disbursed Previous Month USD], [Disbursed Previous Month USD] )
```

```dax
Disbursed YTD USD = TOTALYTD ( [Disbursed USD], dim_date[date] )
```

```dax
Disbursed Rolling 3M Avg USD =
DIVIDE (
    CALCULATE (
        [Disbursed USD],
        DATESINPERIOD ( dim_date[date], MAX ( dim_date[date] ), -3, MONTH )
    ),
    3
)
```
Smooths seasonal peaks. The first two months are too low because there are fewer than three months of data.

## 4. Loan quality

```dax
Seasoned Loans = CALCULATE ( COUNTROWS ( fact_loans ), fact_loans[is_seasoned] = 1 )
```

```dax
Defaults = CALCULATE ( COUNTROWS ( fact_loans ), fact_loans[is_seasoned] = 1, fact_loans[is_default] = 1 )
```

```dax
Default Rate % = DIVIDE ( [Defaults], [Seasoned Loans] )
```
Only loans disbursed by 31 December 2025, so every loan has had time to default.

```dax
Default Rate % Branch Peers =
VAR OfficerLoans = [Seasoned Loans]
VAR OfficerDefaults = [Defaults]
VAR BranchLoans = CALCULATE ( [Seasoned Loans], REMOVEFILTERS ( dim_officer ), VALUES ( dim_branch ) )
VAR BranchDefaults = CALCULATE ( [Defaults], REMOVEFILTERS ( dim_officer ), VALUES ( dim_branch ) )
RETURN
    IF (
        NOT ISBLANK ( OfficerLoans ),
        DIVIDE ( BranchDefaults - OfficerDefaults, BranchLoans - OfficerLoans )
    )
```
The rate of the *other* officers in the branch. Use it in a table that has both `branch_name` and `officer_name`. The `IF` hides officers who have no loans in that branch.

```dax
Default Rate % by 9 Months =
DIVIDE (
    CALCULATE ( [Defaults], fact_loans[months_to_default] <= 9, NOT ISBLANK ( fact_loans[months_to_default] ) ),
    [Seasoned Loans]
)
```
Compares old and new cohorts at the same age. In DAX a blank counts as 0 in `<= 9`, so blanks are removed explicitly.

```dax
Written Off USD =
CALCULATE (
    SUM ( fact_loans[written_off_usd] ),
    USERELATIONSHIP ( dim_date[date], fact_loans[write_off_date] )
)
```
Uses the inactive relationship, so write-offs appear in the month they were written off, not the month the loan was made.

## 5. Collection

```dax
Due USD = SUM ( fact_repayments[due_usd] )
```

```dax
Collected in Month USD = SUM ( fact_repayments[collected_in_month_usd] )
```

```dax
Collection Rate % = DIVIDE ( [Collected in Month USD], [Due USD] )
```

```dax
Late Payment % =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_repayments ), fact_repayments[is_settled] = 1, fact_repayments[days_late] > 3 ),
    CALCULATE ( COUNTROWS ( fact_repayments ), fact_repayments[is_settled] = 1 )
)
```
The share of settled instalments that were paid more than 3 days late.

## Check your numbers
Compare your totals with the SQL answers before designing anything. With no filters, `Portfolio USD` should be about **16.06 million** and `Loans Disbursed` exactly **11,000**.
