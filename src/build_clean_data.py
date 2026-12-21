"""Build the Power BI-ready star schema in data/clean/ from the raw database.

    python src/build_clean_data.py

It reuses the views in analysis.sql, so the dashboard and the SQL answers always agree.
Borrower names and phone numbers are left out on purpose: a risk dashboard does not need them.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_runner import PROJECT, connect  # noqa: E402

SNAPSHOT = pd.Timestamp("2026-09-30")
CLEAN = PROJECT / "data" / "clean"


def main():
    con = connect()

    def read(sql, dates=()):
        return pd.read_sql(sql, con, parse_dates=list(dates))

    fx = read("SELECT * FROM exchange_rates", ["month_end"]).set_index("month_end").khr_per_usd
    tables = {}

    # ---- dimensions
    days = pd.DataFrame({"date": pd.date_range("2023-01-01", "2026-12-31")})
    d = days["date"].dt
    tables["dim_date"] = days.assign(
        year=d.year, quarter="Q" + d.quarter.astype(str), month_no=d.month, month_name=d.strftime("%b"),
        year_month=d.strftime("%Y-%m"), year_month_no=d.year * 100 + d.month)
    tables["dim_branch"] = read("SELECT branch_id, branch_name, province, region, open_date FROM branches")
    tables["dim_product"] = read("SELECT * FROM products")
    tables["dim_officer"] = read("SELECT officer_id, officer_name, gender, hire_date FROM loan_officers")
    people = read("SELECT * FROM borrowers", ["date_of_birth"])
    age = (SNAPSHOT - people.date_of_birth).dt.days // 365.25
    people["age_band"] = pd.cut(age, [0, 24, 34, 44, 54, 120], labels=["18-24", "25-34", "35-44", "45-54", "55+"])
    tables["dim_borrower"] = people[["borrower_id", "gender", "age_band", "province", "occupation",
                                     "monthly_income_usd"]]

    # ---- fact: one row per loan
    loans = read("""SELECT l.*, d.default_date FROM v_loans l LEFT JOIN loan_default d ON d.loan_id = l.loan_id""",
                 ["disbursement_date", "maturity_date", "write_off_date", "default_date"])
    paid = read("SELECT loan_id, SUM(principal_paid) AS principal_paid FROM repayments GROUP BY loan_id")
    loans = loans.merge(paid, on="loan_id")
    bands = ["1. up to 500", "2. 501-2,000", "3. 2,001-5,000", "4. 5,001-10,000", "5. over 10,000"]
    loans["size_band"] = pd.cut(loans.amount_usd, [0, 500, 2_000, 5_000, 10_000, float("inf")], labels=bands)
    loans["vintage"] = loans.disbursement_date.dt.year.astype(str) + "-Q" + loans.disbursement_date.dt.quarter.astype(str)
    loans["is_seasoned"] = (loans.disbursement_date <= "2025-12-31").astype(int)
    loans["is_default"] = loans.default_date.notna().astype(int)
    loans["months_to_default"] = ((loans.default_date - loans.disbursement_date).dt.days / 30.4375).round(1)
    share_unpaid = 1 - loans.principal_paid / loans.principal_amount
    loans["written_off_usd"] = (loans.amount_usd * share_unpaid).where(loans.status == "Written off", 0).round(2)
    loans["amount_usd"] = loans.amount_usd.round(2)
    tables["fact_loans"] = loans.rename(columns={"currency": "currency_as_entered", "true_currency": "currency"})[[
        "loan_id", "borrower_id", "branch_id", "product_id", "officer_id", "disbursement_date", "maturity_date",
        "write_off_date", "currency", "principal_amount", "amount_usd", "size_band", "annual_interest_rate",
        "term_months", "loan_cycle", "status", "vintage", "is_seasoned", "is_default", "months_to_default",
        "written_off_usd"]]

    # ---- fact: one row per open loan per month-end
    pm = read("SELECT month_end, loan_id, branch_id, officer_id, currency, balance_usd, dpd FROM portfolio_month")
    pm = pm.merge(loans[["loan_id", "product_id", "borrower_id"]], on="loan_id")
    pm["par_bucket"] = pd.cut(pm.dpd, [-1, 0, 30, 90, 10_000],
                              labels=["1. current", "2. 1-30 days", "3. 31-90 days", "4. over 90 days"])
    pm["balance_usd"] = pm.balance_usd.round(2)
    tables["fact_portfolio_month"] = pm[["month_end", "loan_id", "borrower_id", "branch_id", "product_id",
                                         "officer_id", "currency", "balance_usd", "dpd", "par_bucket"]]

    # ---- fact: one row per instalment due up to the snapshot
    rp = read("""SELECT r.*, l.branch_id, l.product_id, l.officer_id, l.true_currency
                 FROM repayments r JOIN v_loans l ON l.loan_id = r.loan_id
                 WHERE r.due_date <= '2026-09-30'
                   AND (l.write_off_date IS NULL OR r.due_date < l.write_off_date)""", ["due_date", "paid_date"])
    month_end = rp.due_date + pd.offsets.MonthEnd(0)
    rate = month_end.map(fx).where(rp.true_currency == "KHR", 1.0)
    rp["due_usd"] = ((rp.principal_due + rp.interest_due) / rate).round(2)
    in_month = rp.paid_date <= month_end
    rp["collected_in_month_usd"] = ((rp.principal_paid + rp.interest_paid) / rate).where(in_month, 0).round(2)
    settled = rp.paid_date.notna() & (rp.principal_paid >= rp.principal_due)
    rp["is_settled"] = settled.astype(int)
    rp["days_late"] = (rp.paid_date - rp.due_date).dt.days.where(settled).astype("Int64")
    tables["fact_repayments"] = rp[["repayment_id", "loan_id", "branch_id", "product_id", "officer_id", "due_date",
                                    "paid_date", "due_usd", "collected_in_month_usd", "is_settled", "days_late"]]

    CLEAN.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(CLEAN / f"{name}.csv", index=False, date_format="%Y-%m-%d")
        print(f"{name:<22}{len(df):>9,} rows")


if __name__ == "__main__":
    main()
