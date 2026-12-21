"""Settings and rules that create the business scenario in the data.

generate_data.py imports this file so that the generator itself gives nothing away.
"""
from datetime import date

# Baseline chance that a loan is ever more than 90 days overdue, by product.
BASE_DEFAULT = {"Group": 0.022, "Individual": 0.042, "Agriculture": 0.045, "SME": 0.055}

# Loans worth more than this (USD) were approved without extra checks.
LARGE_LOAN_USD = 10_000
LARGE_LOAN_FACTOR = 2.0

# One branch deteriorates, but only in two products and only from 2025 onwards.
RISING_BRANCH = "Kampong Cham"
RISING_PRODUCTS = ("Individual", "SME")


def branch_factor(branch, product, year, month):
    if branch != RISING_BRANCH or product not in RISING_PRODUCTS or year < 2025:
        return 1.0
    months_in = (year - 2025) * 12 + month          # 1 = January 2025
    return min(4.0 + 0.35 * months_in, 9.0)


# Two officers with weak underwriting. Their branches look normal overall.
OFFICER_FACTOR = {18: 4.5, 33: 4.0}                 # Siem Reap, Takeo

# A new officer with very few loans and some early bad luck: a small-sample trap.
SMALL_SAMPLE_OFFICER = 57                           # Serei Saophoan
SMALL_SAMPLE_HIRE_DATE = "2025-03-03"
SMALL_SAMPLE_WEIGHT = 0.35
SMALL_SAMPLE_FORCED_DEFAULTS = 3

# Pchum Ben 2024 lending push: more volume, weaker checks, in every branch.
PUSH_MONTHS = {(2024, 8), (2024, 9), (2024, 10)}
PUSH_VOLUME = 1.35
PUSH_DEFAULT_FACTOR = 2.4

# Share of new loans by product: (January 2023, September 2026). Group lending shrinks.
PRODUCT_SHARE = {
    "Group": (0.46, 0.20),
    "Individual": (0.29, 0.43),
    "Agriculture": (0.19, 0.20),
    "SME": (0.06, 0.17),
}

# Disbursement seasonality, January to December.
SEASON_GENERAL = [0.90, 0.95, 1.45, 1.10, 0.85, 0.85, 0.90, 1.00, 1.45, 1.15, 0.95, 1.00]
SEASON_AGRI = [0.50, 0.55, 0.80, 1.20, 2.10, 2.00, 1.20, 0.75, 0.70, 0.60, 0.80, 0.80]

# Chance that a healthy borrower pays an instalment late, by due month.
LATE_GENERAL = [0.10, 0.10, 0.10, 0.17, 0.11, 0.10, 0.10, 0.10, 0.12, 0.12, 0.10, 0.10]
LATE_AGRI = [0.05, 0.06, 0.10, 0.15, 0.17, 0.21, 0.30, 0.36, 0.38, 0.32, 0.13, 0.05]

# Branch that opened recently, so its young portfolio has had little time to go bad.
NEW_BRANCH = "Kampot"                               # opens 2025-06-02, see BRANCHES in generate_data.py

# KHR loans typed into the system with the currency set to USD.
MISKEYED_LOANS = 9


# ---------------------------------------------------------------- used by generate_data.py
def hire_date(officer_id, default):
    return date.fromisoformat(SMALL_SAMPLE_HIRE_DATE) if officer_id == SMALL_SAMPLE_OFFICER else default


def officer_weight(officer_id):
    return SMALL_SAMPLE_WEIGHT if officer_id == SMALL_SAMPLE_OFFICER else 1.0


def lending_weight(product, year, month, i, n_months):
    """Relative number of loans for a product in month i of n_months."""
    start, end = PRODUCT_SHARE[product]
    season = SEASON_AGRI if product == "Agriculture" else SEASON_GENERAL
    weight = (start + (end - start) * (i / (n_months - 1))) * season[month - 1] * 1.008 ** i
    return weight * PUSH_VOLUME if (year, month) in PUSH_MONTHS else weight


def late_chance(product, month):
    return (LATE_AGRI if product == "Agriculture" else LATE_GENERAL)[month - 1]


def default_probability(branch, product, officer_id, amount_usd, d):
    p = BASE_DEFAULT[product]
    p *= branch_factor(branch, product, d.year, d.month)
    p *= OFFICER_FACTOR.get(officer_id, 1.0)
    if amount_usd > LARGE_LOAN_USD:
        p *= LARGE_LOAN_FACTOR
    if (d.year, d.month) in PUSH_MONTHS:
        p *= PUSH_DEFAULT_FACTOR
    return min(p, 0.60)


_forced_left = SMALL_SAMPLE_FORCED_DEFAULTS


def loan_defaults(draw, branch, product, officer_id, amount_usd, d):
    """Decide from a random draw (0 to 1) whether a loan defaults."""
    global _forced_left
    if officer_id != SMALL_SAMPLE_OFFICER:
        return draw < default_probability(branch, product, officer_id, amount_usd, d)
    forced = _forced_left > 0 and d <= date(2025, 12, 31)
    _forced_left -= forced
    return forced


def finish_loans(loans, rng):
    """Plant the currency typing errors."""
    candidates = loans.index[(loans.currency == "KHR") & (loans.status == "Active")
                             & (loans.disbursement_date >= date(2025, 10, 1))]
    loans.loc[rng.choice(candidates, size=MISKEYED_LOANS, replace=False), "currency"] = "USD"
    return loans
