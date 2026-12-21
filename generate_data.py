"""Generate the synthetic microfinance data set.

Writes one CSV per table to data/raw/ and loads them into data/microfinance.db.
The random seed is fixed, so every run produces the same data.

    python generate_data.py

The business scenario (trends, events and risk drivers) is set in src/scenario.py.
"""
import calendar
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "microfinance.db"
sys.path.insert(0, str(ROOT / "src"))
import scenario as pp  # noqa: E402

SEED = 20260930
SNAPSHOT = date(2026, 9, 30)
START = (2023, 1)
N_LOANS = 11_000
WRITE_OFF_DAYS = 365
rng = np.random.default_rng(SEED)

# ---------------------------------------------------------------- reference lists
BRANCHES = [  # name, province, region, open date, relative size
    ("Sen Sok", "Phnom Penh", "Phnom Penh", "2012-03-05", 1.5),
    ("Chbar Ampov", "Phnom Penh", "Phnom Penh", "2015-06-15", 1.2),
    ("Ta Khmau", "Kandal", "Plains", "2013-09-02", 1.1),
    ("Siem Reap", "Siem Reap", "Tonle Sap", "2012-11-12", 1.2),
    ("Battambang", "Battambang", "Tonle Sap", "2012-07-02", 1.3),
    ("Kampong Cham", "Kampong Cham", "Plains", "2013-02-18", 1.2),
    ("Takeo", "Takeo", "Plains", "2014-05-05", 1.0),
    ("Sihanoukville", "Preah Sihanouk", "Coast", "2017-01-09", 0.8),
    ("Kampong Thom", "Kampong Thom", "Tonle Sap", "2016-04-25", 0.8),
    ("Kampot", "Kampot", "Coast", "2025-06-02", 0.8),
    ("Prey Veng", "Prey Veng", "Plains", "2016-08-08", 0.9),
    ("Serei Saophoan", "Banteay Meanchey", "Tonle Sap", "2015-10-19", 0.9),
]
PRODUCTS = {  # name: min USD, max USD, possible terms, share lent in KHR, annual rates
    "Group": (200, 1_500, [6, 8, 10, 12], 0.75, [0.18]),
    "Individual": (500, 15_000, [12, 18, 24, 30, 36], 0.35, [0.168, 0.174, 0.18]),
    "Agriculture": (300, 6_000, [6, 9, 12], 0.65, [0.168, 0.18]),
    "SME": (5_000, 50_000, [24, 36, 48], 0.08, [0.12, 0.132, 0.15]),
}
MEDIAN_USD = {"Group": 550, "Individual": 2_800, "Agriculture": 1_300, "SME": 12_500}
SPREAD = {"Group": 0.45, "Individual": 0.75, "Agriculture": 0.60, "SME": 0.55}
OCCUPATIONS = {  # occupation: typical monthly income in USD
    "Group": {"Market vendor": 260, "Garment worker": 270, "Farmer": 200, "Street food seller": 240},
    "Individual": {"Shop owner": 480, "Tuk-tuk driver": 320, "Teacher": 400, "Construction worker": 310,
                   "Office staff": 520},
    "Agriculture": {"Rice farmer": 220, "Cassava farmer": 230, "Vegetable farmer": 240, "Livestock farmer": 290},
    "SME": {"Business owner": 1_600, "Wholesaler": 1_900, "Guesthouse owner": 1_500, "Workshop owner": 1_300},
}
SURNAMES = ("Sok Chan Chea Heng Kim Lim Ly Mao Meas Nhem Nov Ouk Pech Pen Phan Phorn Prak Ros Sam San "
            "Sao Seng Sin Som Sun Suon Tep Thach Touch Uy Var Yim Yos Keo Kong Chhim Chhun Hak Hem Khiev").split()
FEMALE = ("Sreymom Sreypov Sreyneang Sreyleak Bopha Chanthy Kunthea Maly Phalla Rachana Socheata Sophea "
          "Sotheary Theary Chenda Davy Kanha Leakhena Monika Nary Pisey Ratha Sokha Thida Vanna").split()
MALE = ("Bunthoeun Chamroeun Dara Kosal Makara Narith Phirun Piseth Pheakdey Rithy Sambath Samnang Sarath "
        "Sopheak Sovann Sothea Veasna Vibol Vichea Virak Visal Vuthy Borey Ratanak Sokha").split()
PHONE_PREFIXES = "10 11 12 15 16 17 69 70 77 78 81 85 86 87 89 92 93 95 96 98".split()
HOLIDAYS = {date(y, 4, d) for y in range(2023, 2027) for d in (14, 15, 16)} | {
    date(2023, 10, 13), date(2023, 10, 14), date(2023, 10, 15),
    date(2024, 10, 1), date(2024, 10, 2), date(2024, 10, 3),
    date(2025, 9, 21), date(2025, 9, 22), date(2025, 9, 23),
}


# ---------------------------------------------------------------- helpers
def pick(options, p=None):
    return options[int(rng.choice(len(options), p=p))]


def person():
    gender = "F" if rng.random() < 0.6 else "M"
    return f"{pick(SURNAMES)} {pick(FEMALE if gender == 'F' else MALE)}", gender


def add_months(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def month_end(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def business_day(y, m):
    while True:
        d = date(y, m, int(rng.integers(1, calendar.monthrange(y, m)[1] + 1)))
        if d.weekday() < 5 and d not in HOLIDAYS:
            return d


MONTHS = []
y, m = START
while (y, m) <= (SNAPSHOT.year, SNAPSHOT.month):
    MONTHS.append((y, m))
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)


# ---------------------------------------------------------------- dimension tables
def make_branches():
    return pd.DataFrame([(i, *b[:4]) for i, b in enumerate(BRANCHES, 1)],
                        columns=["branch_id", "branch_name", "province", "region", "open_date"])


def make_products():
    return pd.DataFrame([(i, n, p[0], p[1], min(p[2]), max(p[2])) for i, (n, p) in enumerate(PRODUCTS.items(), 1)],
                        columns=["product_id", "product_name", "min_amount_usd", "max_amount_usd",
                                 "min_term_months", "max_term_months"])


def make_officers():
    rows = []
    for b, branch in enumerate(BRANCHES, 1):
        opened = date.fromisoformat(branch[3])
        for k in range(5):
            oid = (b - 1) * 5 + k + 1
            name, gender = person()
            earliest = max(opened, date(2016, 1, 4))
            latest = max(date(2022, 11, 30), earliest + timedelta(days=45))
            hired = earliest + timedelta(days=int(rng.integers(0, (latest - earliest).days)))
            hired = pp.hire_date(oid, hired)
            rows.append((oid, name, gender, b, hired))
    return pd.DataFrame(rows, columns=["officer_id", "officer_name", "gender", "branch_id", "hire_date"])


def make_exchange_rates():
    rate, rows = 4_110.0, []
    for y, m in MONTHS:
        rate += 0.25 * (4_075 - rate) + rng.normal(0, 14)
        rows.append((month_end(y, m), round(float(np.clip(rate, 3_990, 4_150)))))
    return pd.DataFrame(rows, columns=["month_end", "khr_per_usd"])


# ---------------------------------------------------------------- loans and repayments
def draw_months_and_products():
    names, weights, cells = list(PRODUCTS), [], []
    for i, (y, m) in enumerate(MONTHS):
        for n in names:
            cells.append((y, m, n))
            weights.append(pp.lending_weight(n, y, m, i, len(MONTHS)))
    p = np.array(weights) / sum(weights)
    return [cells[i] for i in rng.choice(len(cells), size=N_LOANS, p=p)]


def simulate_payments(product, due_dates, defaults):
    """Return (paid dates, partial share of the first missed instalment or None)."""
    n = len(due_dates)
    stop = delay_at = None
    delay = 0
    if defaults:
        k = min(int(rng.gamma(1.6, 3.5)), n - 1)     # most failures come early
        if rng.random() < 0.12:                     # serious arrears, later recovered
            delay_at, delay = k, int(rng.integers(95, 181))
        else:
            stop = k
    elif rng.random() < 0.07:                       # temporary trouble, then catches up
        delay_at, delay = int(rng.integers(0, n)), int(rng.integers(31, 81))

    paid, prev = [None] * n, date.min
    for i, due in enumerate(due_dates):
        if stop is not None and i >= stop:
            break
        if i == delay_at:
            d = due + timedelta(days=delay)
        elif rng.random() < pp.late_chance(product, due.month):
            d = due + timedelta(days=1 + min(int(rng.geometric(0.12)), 28))
        elif rng.random() < 0.35:
            d = due - timedelta(days=int(rng.integers(1, 5)))
        else:
            d = due
        prev = paid[i] = max(prev, d)               # older instalments are settled first
    partial = None
    if stop is not None and rng.random() < 0.35:
        paid[stop] = max(prev, due_dates[stop] + timedelta(days=int(rng.integers(0, 21))))
        partial = float(rng.uniform(0.2, 0.8))
    return paid, partial


def make_loans(branches, officers, rates):
    fx = {(d.year, d.month): r for d, r in zip(rates.month_end, rates.khr_per_usd)}
    product_ids = {n: i for i, n in enumerate(PRODUCTS, 1)}
    size = np.array([b[4] for b in BRANCHES])
    opened = [date.fromisoformat(b[3]) for b in BRANCHES]
    draws = sorted(((business_day(y, m), n) for y, m, n in draw_months_and_products()), key=lambda x: x[0])

    borrowers, loans, repayments = [], [], []
    returning = {(b, n): [] for b in range(1, len(BRANCHES) + 1) for n in PRODUCTS}   # can borrow again
    teams = {b: (t.officer_id.to_numpy(), t.hire_date.to_list(),
                 np.array([pp.officer_weight(o) for o in t.officer_id]))
             for b, t in officers.groupby("branch_id")}

    for loan_id, (d, product) in enumerate(draws, 1):
        lo, hi, terms, khr_share, interest = PRODUCTS[product]
        w = size * np.array([o + timedelta(days=45) <= d for o in opened])
        b = int(rng.choice(len(BRANCHES), p=w / w.sum())) + 1
        ids, hired, ow = teams[b]
        ow = ow * np.array([h <= d for h in hired])
        officer_id = int(rng.choice(ids, p=ow / ow.sum()))

        # Borrower: a returning client of the same product, or a new one.
        pool = [x for x in returning[b, product] if x["free"] < d]
        if pool and rng.random() < 0.45:
            client = pick(pool)
            returning[b, product].remove(client)
            client["cycle"] += 1
        else:
            name, gender = person()
            jobs = OCCUPATIONS[product]
            job = pick(list(jobs))
            age = int(np.clip(rng.normal(39, 10), 19, 64))
            income = round(jobs[job] * rng.lognormal(0, 0.3) / 10) * 10
            phone = f"+855 {pick(PHONE_PREFIXES)} {rng.integers(200, 999)} {rng.integers(0, 1000):03d}"
            phone = phone[:-3] + "xxx"              # masked: a random full number could be someone's real phone
            client = {"id": len(borrowers) + 1, "cycle": 1}
            borrowers.append((client["id"], name, gender, d - timedelta(days=age * 365 + int(rng.integers(0, 365))),
                              BRANCHES[b - 1][1], phone, job, None if rng.random() < 0.04 else income,
                              d - timedelta(days=int(rng.integers(1, 21)))))

        # Terms. Returning borrowers qualify for slightly larger loans.
        median = MEDIAN_USD[product] * (1 + 0.08 * min(client["cycle"] - 1, 4))
        usd = float(np.clip(median * rng.lognormal(0, SPREAD[product]), lo * 1.05, hi * 0.97))
        currency = "KHR" if rng.random() < khr_share else "USD"
        if currency == "KHR":
            principal = round(usd * fx[d.year, d.month] / 100_000) * 100_000
            usd, decimals = principal / fx[d.year, d.month], -2
        else:
            principal = round(usd / 50) * 50
            usd, decimals = principal, 2
        term, rate = int(pick(terms)), float(pick(interest))
        due = [add_months(d, i) for i in range(1, term + 1)]

        defaults = pp.loan_defaults(rng.random(), BRANCHES[b - 1][0], product, officer_id, usd, d)
        paid, partial = simulate_payments(product, due, defaults)

        # Equal principal instalments, with interest on the declining balance.
        balance, fully_paid, first_unpaid = principal, True, None
        each = round(principal / term, decimals)
        for i in range(term):
            pr = round(balance, 2) if i == term - 1 else each
            it = round(balance * rate / 12, decimals)
            balance -= pr
            when = paid[i] if paid[i] and paid[i] <= SNAPSHOT else None
            pr_paid = it_paid = 0.0
            if when and partial is not None and (i == term - 1 or paid[i + 1] is None):
                cash = round((pr + it) * partial, decimals)
                it_paid = min(cash, it)             # interest is settled before principal
                pr_paid = round(cash - it_paid, 2)
            elif when:
                pr_paid, it_paid = pr, it
            if pr_paid < pr:
                fully_paid = False
                first_unpaid = first_unpaid or due[i]
            repayments.append((len(repayments) + 1, loan_id, i + 1, due[i], pr, it, when, pr_paid, it_paid))

        status, write_off = "Active", None
        if fully_paid:
            status = "Closed"
        elif first_unpaid + timedelta(days=WRITE_OFF_DAYS) <= SNAPSHOT:
            status, write_off = "Written off", first_unpaid + timedelta(days=WRITE_OFF_DAYS)
        loans.append((loan_id, client["id"], product_ids[product], b, officer_id, client["cycle"], currency,
                      principal, rate, term, d, due[-1], status, write_off))
        if not defaults:
            client["free"] = max(paid[-1], due[-1])
            returning[b, product].append(client)

    borrowers = pd.DataFrame(borrowers, columns=[
        "borrower_id", "full_name", "gender", "date_of_birth", "province", "phone", "occupation",
        "monthly_income_usd", "registered_date"])
    loans = pd.DataFrame(loans, columns=[
        "loan_id", "borrower_id", "product_id", "branch_id", "officer_id", "loan_cycle", "currency",
        "principal_amount", "annual_interest_rate", "term_months", "disbursement_date", "maturity_date",
        "status", "write_off_date"])
    repayments = pd.DataFrame(repayments, columns=[
        "repayment_id", "loan_id", "installment_no", "due_date", "principal_due", "interest_due",
        "paid_date", "principal_paid", "interest_paid"])
    return borrowers, loans, repayments


# ---------------------------------------------------------------- output
def main():
    branches, products = make_branches(), make_products()
    officers, rates = make_officers(), make_exchange_rates()
    borrowers, loans, repayments = make_loans(branches, officers, rates)
    loans = pp.finish_loans(loans, rng)
    tables = {"branches": branches, "products": products, "loan_officers": officers, "borrowers": borrowers,
              "loans": loans, "repayments": repayments, "exchange_rates": rates}

    RAW.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    con.executescript((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
    for name, df in tables.items():
        df.to_csv(RAW / f"{name}.csv", index=False)
        # Load from the CSV so the database and the files always match.
        pd.read_csv(RAW / f"{name}.csv", low_memory=False).to_sql(name, con, if_exists="append", index=False)
        print(f"{name:<15}{len(df):>9,} rows")
    problems = con.execute("PRAGMA foreign_key_check").fetchall()
    con.commit()
    con.close()
    if problems:
        raise SystemExit(f"Foreign key problems: {problems[:5]}")
    print(f"\nSnapshot date: {SNAPSHOT}\nDatabase: {DB.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
