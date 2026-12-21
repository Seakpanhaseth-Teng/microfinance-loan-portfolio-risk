-- SQLite schema for the microfinance loan portfolio.
-- Dates are stored as ISO text (YYYY-MM-DD), so they sort and compare correctly.
PRAGMA foreign_keys = ON;

CREATE TABLE branches (
    branch_id     INTEGER PRIMARY KEY,
    branch_name   TEXT NOT NULL UNIQUE,
    province      TEXT NOT NULL,
    region        TEXT NOT NULL,
    open_date     TEXT NOT NULL
);

CREATE TABLE products (
    product_id      INTEGER PRIMARY KEY,
    product_name    TEXT NOT NULL UNIQUE,
    min_amount_usd  REAL NOT NULL,   -- limits are set in USD; KHR loans use the equivalent
    max_amount_usd  REAL NOT NULL,
    min_term_months INTEGER NOT NULL,
    max_term_months INTEGER NOT NULL
);

CREATE TABLE loan_officers (
    officer_id    INTEGER PRIMARY KEY,
    officer_name  TEXT NOT NULL,
    gender        TEXT NOT NULL CHECK (gender IN ('F','M')),
    branch_id     INTEGER NOT NULL REFERENCES branches(branch_id),
    hire_date     TEXT NOT NULL
);

CREATE TABLE borrowers (
    borrower_id        INTEGER PRIMARY KEY,
    full_name          TEXT NOT NULL,
    gender             TEXT NOT NULL CHECK (gender IN ('F','M')),
    date_of_birth      TEXT NOT NULL,
    province           TEXT NOT NULL,
    phone              TEXT NOT NULL,
    occupation         TEXT NOT NULL,
    monthly_income_usd REAL,          -- self-declared, sometimes missing
    registered_date    TEXT NOT NULL
);

CREATE TABLE loans (
    loan_id              INTEGER PRIMARY KEY,
    borrower_id          INTEGER NOT NULL REFERENCES borrowers(borrower_id),
    product_id           INTEGER NOT NULL REFERENCES products(product_id),
    branch_id            INTEGER NOT NULL REFERENCES branches(branch_id),
    officer_id           INTEGER NOT NULL REFERENCES loan_officers(officer_id),
    loan_cycle           INTEGER NOT NULL,   -- 1 = borrower's first loan
    currency             TEXT NOT NULL CHECK (currency IN ('KHR','USD')),
    principal_amount     REAL NOT NULL,      -- in the loan's own currency
    annual_interest_rate REAL NOT NULL,      -- 0.18 = 18% a year
    term_months          INTEGER NOT NULL,
    disbursement_date    TEXT NOT NULL,
    maturity_date        TEXT NOT NULL,
    status               TEXT NOT NULL CHECK (status IN ('Active','Closed','Written off')),
    write_off_date       TEXT
);

-- One row per scheduled instalment: what was due next to what was paid.
CREATE TABLE repayments (
    repayment_id   INTEGER PRIMARY KEY,
    loan_id        INTEGER NOT NULL REFERENCES loans(loan_id),
    installment_no INTEGER NOT NULL,
    due_date       TEXT NOT NULL,
    principal_due  REAL NOT NULL,
    interest_due   REAL NOT NULL,
    paid_date      TEXT,                     -- NULL = nothing received by the snapshot date
    principal_paid REAL NOT NULL DEFAULT 0,
    interest_paid  REAL NOT NULL DEFAULT 0,
    UNIQUE (loan_id, installment_no)
);

CREATE TABLE exchange_rates (
    month_end   TEXT PRIMARY KEY,
    khr_per_usd REAL NOT NULL
);

CREATE INDEX ix_loans_branch     ON loans(branch_id);
CREATE INDEX ix_loans_officer    ON loans(officer_id);
CREATE INDEX ix_loans_disbursed  ON loans(disbursement_date);
CREATE INDEX ix_repayments_due   ON repayments(due_date);
