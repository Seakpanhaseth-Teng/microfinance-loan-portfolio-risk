-- =====================================================================
-- Analysis queries (SQLite). Each block answers one business question.
-- Run everything and check it:  python src/run_checks.py --show
--
-- Definitions used throughout
--   Snapshot date        2026-09-30
--   Settled instalment   principal_paid >= principal_due (a part payment is not settled)
--   Days past due (DPD)  days since the oldest due instalment that is still unsettled
--   PAR30 / PAR90        outstanding principal of loans with DPD > 30 / > 90,
--                        divided by total outstanding principal (written-off loans excluded)
--   Default              the loan was more than 90 days past due at any time
--   Seasoned loan        disbursed by 2025-12-31, so it had 9+ months to show problems
-- =====================================================================

-- @setup ---------------------------------------------------------------
-- Fix the currency error found in Q1 once, then use this view everywhere.
-- Flows (amounts lent) are converted at the rate of the month of disbursement.
CREATE TEMP VIEW v_loans AS
WITH fixed AS (
    SELECT l.*, p.product_name, b.branch_name,
           CASE WHEN l.currency = 'USD' AND l.principal_amount > p.max_amount_usd
                THEN 'KHR' ELSE l.currency END AS true_currency
    FROM loans l
    JOIN products p ON p.product_id = l.product_id
    JOIN branches b ON b.branch_id  = l.branch_id
)
SELECT f.*,
       CASE WHEN f.true_currency = 'KHR' THEN f.principal_amount / x.khr_per_usd
            ELSE f.principal_amount END AS amount_usd
FROM fixed f
JOIN exchange_rates x
  ON x.month_end = date(f.disbursement_date, 'start of month', '+1 month', '-1 day');

-- Date each loan first became more than 90 days past due. Because older instalments
-- are settled first, this is the earliest instalment left unsettled for 91 days.
CREATE TEMP TABLE loan_default AS
SELECT loan_id, MIN(date(due_date, '+91 days')) AS default_date
FROM repayments
WHERE date(due_date, '+91 days') <= '2026-09-30'
  AND (paid_date IS NULL
       OR principal_paid < principal_due
       OR julianday(paid_date) - julianday(due_date) > 90)
GROUP BY loan_id;

-- Balance and DPD of every open loan at every month-end. This is the standard way to
-- answer "what did PAR look like back then?". It is a table, not a view, so that the
-- heavy join runs once instead of once per question.
CREATE TEMP TABLE portfolio_month AS
WITH position AS (
    SELECT x.month_end, x.khr_per_usd, l.loan_id, l.branch_id, l.branch_name,
           l.product_name, l.officer_id, l.true_currency,
           l.principal_amount
             - SUM(CASE WHEN r.paid_date <= x.month_end THEN r.principal_paid ELSE 0 END) AS balance,
           MIN(CASE WHEN r.due_date <= x.month_end
                     AND (r.paid_date IS NULL OR r.paid_date > x.month_end
                          OR r.principal_paid < r.principal_due)
                    THEN r.due_date END) AS oldest_unsettled
    FROM exchange_rates x
    JOIN v_loans l
      ON l.disbursement_date <= x.month_end
     AND (l.write_off_date IS NULL OR l.write_off_date > x.month_end)
    JOIN repayments r ON r.loan_id = l.loan_id
    GROUP BY x.month_end, l.loan_id
)
SELECT month_end, loan_id, branch_id, branch_name, product_name, officer_id,
       true_currency AS currency, balance,
       CASE WHEN true_currency = 'KHR' THEN balance / khr_per_usd ELSE balance END AS balance_usd,
       COALESCE(CAST(julianday(month_end) - julianday(oldest_unsettled) AS INTEGER), 0) AS dpd
FROM position
WHERE balance > 0.005;

-- @Q01 Data check: loans whose amount is impossible for their product ----
-- Why: product limits are in USD, so a "USD" loan far above the product maximum is
-- almost certainly a KHR loan with the wrong currency. A few such rows would swamp
-- every USD total. Dividing by the exchange rate gives amounts inside the limits,
-- which confirms the explanation.
SELECT l.loan_id, b.branch_name, p.product_name, l.currency, l.principal_amount,
       p.max_amount_usd,
       ROUND(l.principal_amount / x.khr_per_usd) AS usd_if_really_khr
FROM loans l
JOIN products p ON p.product_id = l.product_id
JOIN branches b ON b.branch_id  = l.branch_id
JOIN exchange_rates x
  ON x.month_end = date(l.disbursement_date, 'start of month', '+1 month', '-1 day')
WHERE l.currency = 'USD' AND l.principal_amount > p.max_amount_usd
ORDER BY l.loan_id;

-- @Q02 Outstanding portfolio by branch and currency ----------------------
-- Why: never add KHR and USD together. Show each currency on its own, then one
-- USD-equivalent column converted at the snapshot rate (a stock uses the closing rate).
SELECT branch_name,
       COUNT(*)                                                        AS open_loans,
       ROUND(SUM(CASE WHEN currency = 'KHR' THEN balance ELSE 0 END))  AS balance_khr,
       ROUND(SUM(CASE WHEN currency = 'USD' THEN balance ELSE 0 END))  AS balance_usd,
       ROUND(SUM(balance_usd))                                         AS total_usd_equiv,
       ROUND(100.0 * SUM(balance_usd) / SUM(SUM(balance_usd)) OVER (), 1) AS pct_of_total
FROM portfolio_month
WHERE month_end = '2026-09-30'
GROUP BY branch_name
ORDER BY total_usd_equiv DESC;

-- @Q03 Disbursement by month --------------------------------------------
-- Why: count and value can move differently, so show both, plus the average loan size.
SELECT strftime('%Y-%m', disbursement_date) AS month,
       COUNT(*)                             AS loans,
       ROUND(SUM(amount_usd))               AS disbursed_usd,
       ROUND(AVG(amount_usd))               AS avg_loan_usd
FROM v_loans
GROUP BY month
ORDER BY month;

-- @Q04 Product mix by year ----------------------------------------------
-- Why: a share removes overall growth, so a shrinking product is visible even while
-- the business grows. Compare share of loans with share of value. 2026 covers 9 months.
SELECT strftime('%Y', disbursement_date) AS year, product_name,
       COUNT(*) AS loans,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER w, 1)               AS pct_of_loans,
       ROUND(SUM(amount_usd))                                          AS disbursed_usd,
       ROUND(100.0 * SUM(amount_usd) / SUM(SUM(amount_usd)) OVER w, 1) AS pct_of_value
FROM v_loans
GROUP BY year, product_name
WINDOW w AS (PARTITION BY strftime('%Y', disbursement_date))
ORDER BY year, product_name;

-- @Q05 Collection rate by due month -------------------------------------
-- Why: of the money due in a month, how much had arrived by the end of that month?
-- Instalments due after a loan was written off are excluded: nobody expects them.
WITH due AS (
    SELECT date(r.due_date, 'start of month', '+1 month', '-1 day') AS month_end,
           CASE WHEN l.true_currency = 'KHR' THEN 1.0 / x.khr_per_usd ELSE 1.0 END AS to_usd,
           r.principal_due + r.interest_due   AS amount_due,
           r.principal_paid + r.interest_paid AS amount_paid,
           r.paid_date
    FROM repayments r
    JOIN v_loans l ON l.loan_id = r.loan_id
    JOIN exchange_rates x
      ON x.month_end = date(r.due_date, 'start of month', '+1 month', '-1 day')
    WHERE r.due_date BETWEEN '2025-10-01' AND '2026-09-30'
      AND (l.write_off_date IS NULL OR r.due_date < l.write_off_date)
)
SELECT month_end,
       ROUND(SUM(amount_due * to_usd)) AS due_usd,
       ROUND(SUM(CASE WHEN paid_date <= month_end THEN amount_paid * to_usd ELSE 0 END)) AS collected_usd,
       ROUND(100.0 * SUM(CASE WHEN paid_date <= month_end THEN amount_paid * to_usd ELSE 0 END)
             / SUM(amount_due * to_usd), 1) AS collection_rate_pct
FROM due
GROUP BY month_end
ORDER BY month_end;

-- @Q06 PAR30 and PAR90 by branch at the snapshot -------------------------
-- Why: PAR uses the whole outstanding balance of a late loan, not just the missed
-- instalments, because the whole balance is at risk.
SELECT branch_name,
       ROUND(SUM(balance_usd)) AS portfolio_usd,
       ROUND(100.0 * SUM(CASE WHEN dpd > 30 THEN balance_usd ELSE 0 END) / SUM(balance_usd), 2) AS par30_pct,
       ROUND(100.0 * SUM(CASE WHEN dpd > 90 THEN balance_usd ELSE 0 END) / SUM(balance_usd), 2) AS par90_pct
FROM portfolio_month
WHERE month_end = '2026-09-30'
GROUP BY branch_name
ORDER BY par30_pct DESC;

-- @Q07 PAR30 by branch at each quarter-end -------------------------------
-- Why: the level tells you who is bad today; the trend tells you who is getting worse.
-- MAX(CASE ...) pivots quarters into columns, which makes the trend easy to read.
WITH par AS (
    SELECT branch_name, month_end,
           100.0 * SUM(CASE WHEN dpd > 30 THEN balance_usd ELSE 0 END) / SUM(balance_usd) AS par30
    FROM portfolio_month
    GROUP BY branch_name, month_end
)
SELECT branch_name,
       ROUND(MAX(CASE WHEN month_end = '2024-09-30' THEN par30 END), 1) AS q3_2024,
       ROUND(MAX(CASE WHEN month_end = '2024-12-31' THEN par30 END), 1) AS q4_2024,
       ROUND(MAX(CASE WHEN month_end = '2025-03-31' THEN par30 END), 1) AS q1_2025,
       ROUND(MAX(CASE WHEN month_end = '2025-06-30' THEN par30 END), 1) AS q2_2025,
       ROUND(MAX(CASE WHEN month_end = '2025-09-30' THEN par30 END), 1) AS q3_2025,
       ROUND(MAX(CASE WHEN month_end = '2025-12-31' THEN par30 END), 1) AS q4_2025,
       ROUND(MAX(CASE WHEN month_end = '2026-03-31' THEN par30 END), 1) AS q1_2026,
       ROUND(MAX(CASE WHEN month_end = '2026-06-30' THEN par30 END), 1) AS q2_2026,
       ROUND(MAX(CASE WHEN month_end = '2026-09-30' THEN par30 END), 1) AS q3_2026
FROM par
GROUP BY branch_name
ORDER BY q3_2026 DESC;

-- @Q08 Default rate by product ------------------------------------------
-- Why: only seasoned loans count. A loan made last month cannot be 90 days late yet,
-- so including it would make fast-growing products look safer than they are.
SELECT l.product_name,
       COUNT(*)              AS seasoned_loans,
       COUNT(d.loan_id)      AS defaults,
       ROUND(100.0 * COUNT(d.loan_id) / COUNT(*), 1) AS default_rate_pct
FROM v_loans l
LEFT JOIN loan_default d ON d.loan_id = l.loan_id
WHERE l.disbursement_date <= '2025-12-31'
GROUP BY l.product_name
ORDER BY default_rate_pct DESC;

-- @Q09 Default rate by loan size ----------------------------------------
-- Why: bands must be in USD-equivalent or a KHR loan would always look "large".
-- The number in front of each label makes the bands sort in size order.
SELECT CASE WHEN l.amount_usd <=   500 THEN '1. up to 500'
            WHEN l.amount_usd <=  2000 THEN '2. 501-2,000'
            WHEN l.amount_usd <=  5000 THEN '3. 2,001-5,000'
            WHEN l.amount_usd <= 10000 THEN '4. 5,001-10,000'
            ELSE                            '5. over 10,000' END AS size_band_usd,
       COUNT(*)         AS seasoned_loans,
       COUNT(d.loan_id) AS defaults,
       ROUND(100.0 * COUNT(d.loan_id) / COUNT(*), 1) AS default_rate_pct
FROM v_loans l
LEFT JOIN loan_default d ON d.loan_id = l.loan_id
WHERE l.disbursement_date <= '2025-12-31'
GROUP BY size_band_usd
ORDER BY size_band_usd;

-- @Q10 Default rate by officer ------------------------------------------
-- Why: show the number of loans beside the rate. A high rate on a handful of loans
-- is weak evidence, so small samples are flagged rather than hidden.
SELECT o.officer_id, o.officer_name, l.branch_name, o.hire_date,
       COUNT(*)         AS seasoned_loans,
       COUNT(d.loan_id) AS defaults,
       ROUND(100.0 * COUNT(d.loan_id) / COUNT(*), 1) AS default_rate_pct,
       CASE WHEN COUNT(*) < 50 THEN 'small sample' ELSE '' END AS note
FROM v_loans l
JOIN loan_officers o ON o.officer_id = l.officer_id
LEFT JOIN loan_default d ON d.loan_id = l.loan_id
WHERE l.disbursement_date <= '2025-12-31'
GROUP BY o.officer_id
ORDER BY default_rate_pct DESC
LIMIT 15;

-- @Q11 Officers far above their own branch colleagues --------------------
-- Why: comparing with colleagues in the same branch separates a weak officer from a
-- weak branch. The officer is removed from the peer rate, so a very bad officer does
-- not raise the benchmark they are compared with.
-- Requiring 50+ loans and 10+ defaults stops one or two unlucky loans raising a flag.
WITH officer AS (
    SELECT l.branch_name, l.officer_id, COUNT(*) AS loans, COUNT(d.loan_id) AS defaults
    FROM v_loans l
    LEFT JOIN loan_default d ON d.loan_id = l.loan_id
    WHERE l.disbursement_date <= '2025-12-31'
    GROUP BY l.branch_name, l.officer_id
),
compared AS (
    SELECT *,
           100.0 * defaults / loans AS rate,
           100.0 * (SUM(defaults) OVER w - defaults) / (SUM(loans) OVER w - loans) AS peer_rate
    FROM officer
    WINDOW w AS (PARTITION BY branch_name)
)
SELECT c.officer_id, o.officer_name, c.branch_name, c.loans, c.defaults,
       ROUND(c.rate, 1)               AS default_rate_pct,
       ROUND(c.peer_rate, 1)          AS branch_peers_pct,
       ROUND(c.rate / c.peer_rate, 1) AS times_peers
FROM compared c
JOIN loan_officers o ON o.officer_id = c.officer_id
WHERE c.loans >= 50 AND c.rate >= 2 * c.peer_rate AND c.defaults >= 10
ORDER BY times_peers DESC;

-- @Q12 Late payment by calendar month -----------------------------------
-- Why: "late" = settled more than 3 days after the due date. Only instalments that were
-- eventually settled are counted. Otherwise each defaulted loan would add a run of
-- missed instalments and hide the seasonal timing.
SELECT strftime('%m', r.due_date) AS due_month,
       ROUND(100.0 * AVG(CASE WHEN l.product_name = 'Agriculture'
             THEN julianday(r.paid_date) - julianday(r.due_date) > 3 END), 1) AS agriculture_late_pct,
       ROUND(100.0 * AVG(CASE WHEN l.product_name <> 'Agriculture'
             THEN julianday(r.paid_date) - julianday(r.due_date) > 3 END), 1) AS other_late_pct
FROM repayments r
JOIN v_loans l ON l.loan_id = r.loan_id
WHERE r.paid_date IS NOT NULL
  AND r.principal_paid >= r.principal_due
  AND r.due_date <= '2026-08-31'      -- gives every instalment a month to be settled
GROUP BY due_month
ORDER BY due_month;

-- @Q13 Running total and month-over-month change -------------------------
-- Why: LAG() reads the previous row and SUM() OVER (PARTITION BY year) restarts the
-- running total each January. NULLIF avoids dividing by zero.
WITH monthly AS (
    SELECT strftime('%Y-%m', disbursement_date) AS month, SUM(amount_usd) AS usd
    FROM v_loans
    GROUP BY month
)
SELECT month,
       ROUND(usd) AS disbursed_usd,
       ROUND(SUM(usd) OVER (PARTITION BY substr(month, 1, 4) ORDER BY month)) AS ytd_usd,
       ROUND(SUM(usd) OVER (ORDER BY month))                                  AS running_total_usd,
       ROUND(100.0 * (usd - LAG(usd) OVER (ORDER BY month))
             / NULLIF(LAG(usd) OVER (ORDER BY month), 0), 1)                  AS mom_pct,
       ROUND(100.0 * (usd - LAG(usd, 12) OVER (ORDER BY month))
             / NULLIF(LAG(usd, 12) OVER (ORDER BY month), 0), 1)              AS yoy_pct
FROM monthly
ORDER BY month;

-- @Q14 Vintage analysis --------------------------------------------------
-- Why: comparing cohorts at the same age is the only fair comparison. A cell stays NULL
-- until the youngest loan in the cohort (disbursed on the last day of the quarter) has
-- reached that age, so immature cohorts do not look artificially good.
WITH cohort AS (
    SELECT l.loan_id, l.disbursement_date, d.default_date,
           strftime('%Y', l.disbursement_date) || '-Q'
             || ((CAST(strftime('%m', l.disbursement_date) AS INTEGER) + 2) / 3) AS vintage,
           date(l.disbursement_date, 'start of month',
                '+' || (3 - (CAST(strftime('%m', l.disbursement_date) AS INTEGER) - 1) % 3) || ' months',
                '-1 day') AS quarter_end
    FROM v_loans l
    LEFT JOIN loan_default d ON d.loan_id = l.loan_id
)
SELECT vintage, COUNT(*) AS loans,
       CASE WHEN date(quarter_end, '+6 months')  <= '2026-09-30' THEN
            ROUND(100.0 * AVG(COALESCE(default_date <= date(disbursement_date, '+6 months'), 0)), 1)  END AS mob_6,
       CASE WHEN date(quarter_end, '+9 months')  <= '2026-09-30' THEN
            ROUND(100.0 * AVG(COALESCE(default_date <= date(disbursement_date, '+9 months'), 0)), 1)  END AS mob_9,
       CASE WHEN date(quarter_end, '+12 months') <= '2026-09-30' THEN
            ROUND(100.0 * AVG(COALESCE(default_date <= date(disbursement_date, '+12 months'), 0)), 1) END AS mob_12,
       CASE WHEN date(quarter_end, '+18 months') <= '2026-09-30' THEN
            ROUND(100.0 * AVG(COALESCE(default_date <= date(disbursement_date, '+18 months'), 0)), 1) END AS mob_18
FROM cohort
GROUP BY vintage, quarter_end
ORDER BY vintage;

-- @Q15a Why is the worst branch getting worse? Split by product and period -
-- Why: compare the branch with all other branches inside each product and period. If only
-- some cells differ, the cause is in those cells. Default by 9 months on book gives
-- older and newer loans the same time to fail.
SELECT l.product_name,
       CASE WHEN l.disbursement_date < '2025-01-01' THEN '2023-2024' ELSE '2025' END AS disbursed,
       SUM(l.branch_name = 'Kampong Cham') AS branch_loans,
       ROUND(100.0 * AVG(CASE WHEN l.branch_name = 'Kampong Cham'
             THEN COALESCE(d.default_date <= date(l.disbursement_date, '+9 months'), 0) END), 1) AS branch_default_pct,
       ROUND(100.0 * AVG(CASE WHEN l.branch_name <> 'Kampong Cham'
             THEN COALESCE(d.default_date <= date(l.disbursement_date, '+9 months'), 0) END), 1) AS other_branches_pct
FROM v_loans l
LEFT JOIN loan_default d ON d.loan_id = l.loan_id
WHERE l.disbursement_date <= '2025-12-31'
GROUP BY l.product_name, disbursed
ORDER BY l.product_name, disbursed;

-- @Q15b Is it one officer, or the whole branch? ---------------------------
-- Why: if every officer shows the increase, look for a branch-level cause.
SELECT l.officer_id,
       SUM(l.disbursement_date <  '2025-01-01') AS loans_2023_24,
       ROUND(100.0 * AVG(CASE WHEN l.disbursement_date < '2025-01-01'
             THEN COALESCE(d.default_date <= date(l.disbursement_date, '+9 months'), 0) END), 1) AS default_pct_2023_24,
       SUM(l.disbursement_date >= '2025-01-01') AS loans_2025,
       ROUND(100.0 * AVG(CASE WHEN l.disbursement_date >= '2025-01-01'
             THEN COALESCE(d.default_date <= date(l.disbursement_date, '+9 months'), 0) END), 1) AS default_pct_2025
FROM v_loans l
LEFT JOIN loan_default d ON d.loan_id = l.loan_id
WHERE l.branch_name = 'Kampong Cham'
  AND l.product_name IN ('Individual', 'SME')
  AND l.disbursement_date <= '2025-12-31'
GROUP BY l.officer_id
ORDER BY l.officer_id;
