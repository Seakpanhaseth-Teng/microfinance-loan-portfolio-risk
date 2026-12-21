"""Automated checks: the SQL queries against the database and the scenario patterns.

    python src/run_checks.py          # run the checks
    python src/run_checks.py --show   # also print every answer

PAR and defaults are also recalculated in pandas straight from the raw CSV files. Two
independent methods giving the same number is much stronger evidence than one.
"""
import sys

import pandas as pd

import scenario as pp
from sql_runner import PROJECT, connect, run_all, titles

failures = 0


def check(name, ok, detail=""):
    global failures
    failures += not ok
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def independent_par_and_defaults():
    raw = PROJECT / "data" / "raw"
    loans = pd.read_csv(raw / "loans.csv", parse_dates=["write_off_date"])
    products = pd.read_csv(raw / "products.csv").set_index("product_id")
    rp = pd.read_csv(raw / "repayments.csv", parse_dates=["due_date", "paid_date"])
    rate = pd.read_csv(raw / "exchange_rates.csv").khr_per_usd.iloc[-1]
    snapshot = pd.Timestamp("2026-09-30")

    in_khr = (loans.currency == "KHR") | (loans.principal_amount > loans.product_id.map(products.max_amount_usd))
    open_rows = rp[rp.principal_paid < rp.principal_due]
    balance = loans.principal_amount - loans.loan_id.map(rp.groupby("loan_id").principal_paid.sum())
    balance_usd = balance.where(~in_khr, balance / rate)
    oldest = loans.loan_id.map(open_rows[open_rows.due_date <= snapshot].groupby("loan_id").due_date.min())
    dpd = (snapshot - oldest).dt.days.fillna(0)
    live = loans.write_off_date.isna() & (balance > 0.005)

    settled_by = rp.paid_date.where(rp.principal_paid >= rp.principal_due, snapshot)
    defaulted = rp[(settled_by - rp.due_date).dt.days > 90].loan_id.nunique()
    total = balance_usd[live].sum()
    return total, 100 * balance_usd[live & (dpd > 30)].sum() / total, 100 * balance_usd[live & (dpd > 90)].sum() / total, defaulted


def main():
    con = connect()
    r = run_all(con)
    if "--show" in sys.argv:
        pd.set_option("display.width", 200, "display.max_columns", 30, "display.max_rows", 100)
        for key, title in titles().items():
            print(f"\n=== {key} {title}\n{r[key].to_string(index=False)}")
        print()

    print("Integrity")
    total, par30, par90, defaulted = independent_par_and_defaults()
    sql_total, sql30, sql90 = con.execute("""
        SELECT SUM(balance_usd), 100.0 * SUM((dpd > 30) * balance_usd) / SUM(balance_usd),
               100.0 * SUM((dpd > 90) * balance_usd) / SUM(balance_usd)
        FROM portfolio_month WHERE month_end = '2026-09-30'""").fetchone()
    sql_defaulted = con.execute("SELECT COUNT(*) FROM loan_default").fetchone()[0]
    check("Portfolio: SQL equals pandas", abs(total - sql_total) < 1, f"USD {sql_total:,.0f}")
    check("PAR30 and PAR90: SQL equals pandas", abs(par30 - sql30) < 1e-6 and abs(par90 - sql90) < 1e-6,
          f"{sql30:.2f}% and {sql90:.2f}%")
    check("Defaulted loans: SQL equals pandas", defaulted == sql_defaulted, f"{sql_defaulted}")
    bad = con.execute("""SELECT COUNT(*) FROM (SELECT l.loan_id FROM loans l JOIN repayments r USING (loan_id)
        GROUP BY l.loan_id HAVING ABS(SUM(r.principal_due) - l.principal_amount) > 0.01)""").fetchone()[0]
    check("Every schedule adds up to the loan amount", bad == 0)
    early = con.execute("""SELECT COUNT(*) FROM loans l JOIN loan_officers o USING (officer_id)
        WHERE o.hire_date > l.disbursement_date OR o.branch_id <> l.branch_id""").fetchone()[0]
    check("No loan before its officer was hired, or in another branch", early == 0)
    check("Monthly disbursements add up", abs(r["Q03"].disbursed_usd.sum() - r["Q13"].running_total_usd.iloc[-1]) < 50)

    print("\nScenario patterns")
    check("Q01 finds every mistyped loan", len(r["Q01"]) == pp.MISKEYED_LOANS, f"{len(r['Q01'])} loans")
    mix = r["Q04"].pivot(index="year", columns="product_name", values="pct_of_loans")
    check("Q04 group lending shrinks, SME grows", mix.Group.iloc[-1] < 0.6 * mix.Group.iloc[0]
          and mix.SME.iloc[-1] > 1.5 * mix.SME.iloc[0], f"group {mix.Group.iloc[0]}% to {mix.Group.iloc[-1]}% of loans")
    q7 = r["Q07"].set_index("branch_name")
    rise = (q7.q3_2026 - q7.q3_2024).sort_values(ascending=False)
    check("Q07 worst trend is the scenario branch", rise.index[0] == pp.RISING_BRANCH, f"+{rise.iloc[0]:.1f} points")
    q8 = r["Q08"].set_index("product_name").default_rate_pct
    check("Q08 SME highest, group lowest", q8.idxmax() == "SME" and q8.idxmin() == "Group")
    q9 = r["Q09"].default_rate_pct
    check("Q09 largest loans default most", q9.idxmax() == 4 and q9.iloc[4] > 1.5 * q9.iloc[3])
    q10 = r["Q10"].set_index("officer_id")
    check("Q10 small-sample trap is near the top", pp.SMALL_SAMPLE_OFFICER in q10.index[:3]
          and q10.loc[pp.SMALL_SAMPLE_OFFICER, "seasoned_loans"] < 50)
    check("Q11 flags exactly the scenario officers", set(r["Q11"].officer_id) == set(pp.OFFICER_FACTOR))
    q12 = r["Q12"].set_index("due_month").agriculture_late_pct
    check("Q12 agriculture late before harvest, on time after",
          q12[["07", "08", "09", "10"]].mean() > 3 * q12[["12", "01", "02"]].mean())
    q13 = r["Q13"].assign(m=r["Q13"].month.str[5:])
    average = q13.groupby("m").disbursed_usd.mean()
    check("Q13 peaks in March and September", set(average.nlargest(2).index) == {"03", "09"})
    q14 = r["Q14"].set_index("vintage").mob_12
    check("Q14 worst cohorts are the lending push", set(q14.nlargest(2).index) == {"2024-Q3", "2024-Q4"})
    q15 = r["Q15a"].set_index(["product_name", "disbursed"])
    ratio = q15.branch_default_pct / q15.other_branches_pct
    check("Q15 increase is only in the scenario products", all((ratio[p, "2025"] > 2.5) == (p in pp.RISING_PRODUCTS)
                                                               for p in q8.index))
    print(f"\n{'All checks passed.' if not failures else f'{failures} check(s) failed.'}")
    sys.exit(failures > 0)


if __name__ == "__main__":
    main()
