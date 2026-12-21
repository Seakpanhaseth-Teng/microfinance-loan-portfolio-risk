# Data dictionary

Snapshot date: **30 September 2026**. Nothing after this date is known. All people, phone numbers and loans are synthetic.

Database: `data/microfinance.db` (SQLite). The same tables are in `data/raw/` as CSV files.

```mermaid
erDiagram
    branches ||--o{ loan_officers : employs
    branches ||--o{ loans : issues
    loan_officers ||--o{ loans : manages
    borrowers ||--o{ loans : takes
    products ||--o{ loans : defines
    loans ||--|{ repayments : schedules
```

`exchange_rates` has no foreign key. Join it on the month-end of the date you are converting.

## branches: one row per branch
| Column | Meaning |
|---|---|
| branch_id | Primary key |
| branch_name | Branch name |
| province, region | Location |
| open_date | Date the branch opened |

## products: one row per product
| Column | Meaning |
|---|---|
| product_id | Primary key |
| product_name | Group, Individual, Agriculture or SME |
| min_amount_usd, max_amount_usd | Policy limits **in USD**. KHR loans must be inside the equivalent amount |
| min_term_months, max_term_months | Policy limits on the term |

## loan_officers: one row per officer
| Column | Meaning |
|---|---|
| officer_id | Primary key |
| officer_name, gender | Officer details |
| branch_id | The officer's branch |
| hire_date | Start date |

## borrowers: one row per client
| Column | Meaning |
|---|---|
| borrower_id | Primary key |
| full_name, gender, date_of_birth | Client details (surname first) |
| province | Province of the branch where the client registered |
| phone | Format `+855 12 345 xxx`. The last three digits are masked, so no real phone number can appear |
| occupation | Main occupation |
| monthly_income_usd | Self-declared. Missing for some clients |
| registered_date | Date the client registered |

## loans: one row per loan
| Column | Meaning |
|---|---|
| loan_id | Primary key |
| borrower_id, product_id, branch_id, officer_id | Foreign keys |
| loan_cycle | 1 = the client's first loan, 2 = the second, and so on |
| currency | KHR or USD, as typed into the system |
| principal_amount | Amount lent, **in the loan's own currency** |
| annual_interest_rate | 0.18 = 18% a year, charged on the declining balance |
| term_months | Number of monthly instalments |
| disbursement_date, maturity_date | Date paid out and date of the last instalment |
| status | Active, Closed (fully repaid) or Written off, as of the snapshot |
| write_off_date | Date written off: 365 days after the oldest unsettled instalment |

## repayments: one row per scheduled instalment
| Column | Meaning |
|---|---|
| repayment_id | Primary key |
| loan_id, installment_no | The loan and the position in its schedule |
| due_date | Scheduled date |
| principal_due, interest_due | Scheduled amounts, in the loan's currency |
| paid_date | Date of payment. **Empty means nothing was received by the snapshot**, which is normal for future instalments |
| principal_paid, interest_paid | Amounts received |

## exchange_rates: one row per month
| Column | Meaning |
|---|---|
| month_end | Last day of the month |
| khr_per_usd | KHR for 1 USD |

## Rules worth knowing
- **Part payments exist.** If `principal_paid < principal_due`, the instalment is not settled, even with a `paid_date`.
- **Payments clear the oldest instalment first.** Interest is paid before principal.
- **Which exchange rate?** Use the rate of the disbursement month for amounts lent, and the closing rate of the reporting date for balances.

## Simplifications
Real MFI data would also have rescheduled loans, early settlement, fees, seasonal repayment schedules for agriculture loans, recoveries after write-off, and several payments for one instalment. They are left out to keep the project manageable. Mention this if an interviewer asks about limitations.
