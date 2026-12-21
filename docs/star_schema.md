# Star schema for Power BI

Files are in `data/clean/`. Every table name below is a CSV file name.

```mermaid
erDiagram
    dim_date     ||--o{ fact_loans : "disbursement_date"
    dim_branch   ||--o{ fact_loans : branch_id
    dim_product  ||--o{ fact_loans : product_id
    dim_officer  ||--o{ fact_loans : officer_id
    dim_borrower ||--o{ fact_loans : borrower_id

    dim_date     ||--o{ fact_portfolio_month : "month_end"
    dim_branch   ||--o{ fact_portfolio_month : branch_id
    dim_product  ||--o{ fact_portfolio_month : product_id
    dim_officer  ||--o{ fact_portfolio_month : officer_id
    dim_borrower ||--o{ fact_portfolio_month : borrower_id

    dim_date     ||--o{ fact_repayments : "due_date"
    dim_branch   ||--o{ fact_repayments : branch_id
    dim_product  ||--o{ fact_repayments : product_id
    dim_officer  ||--o{ fact_repayments : officer_id
```

## Fact tables
| Table | One row per | Answers |
|---|---|---|
| `fact_loans` | Loan | How much did we lend, to whom, and did it default? |
| `fact_portfolio_month` | Open loan per month-end | What was the balance and PAR at any month-end? |
| `fact_repayments` | Instalment due up to the snapshot | How much of what was due did we collect, and when? |

`fact_portfolio_month` is a **snapshot** table. The same loan appears every month while it is open, so never add balances across months. The DAX measures handle this.

## Setup in Power BI Desktop
1. **Get data > Text/CSV** and load all 8 files. Check that date columns have type *Date* and IDs are *Whole number*.
2. In **Model view**, create the relationships above: one-to-many, single direction, from dimension to fact. Delete any relationship Power BI created between two fact tables, or between two dimensions.
3. Add one **inactive** relationship: `dim_date[date]` to `fact_loans[write_off_date]`. The write-off measure uses it.
4. Right-click `dim_date` > **Mark as date table** and choose `date`.
5. Sort `dim_date[month_name]` by `month_no`.
6. Hide the ID columns in the fact tables, except `loan_id`, so report builders use the dimensions.

## Design choices to explain in an interview
- **Amounts are already in USD.** Conversion happens once, before Power BI, so every visual uses the same rule.
- **Names and phone numbers are left out.** The dashboard does not need them, which is good data-protection practice.
- **The officer table has no branch column.** The branch comes from `dim_branch`, so there is only one filter path.
