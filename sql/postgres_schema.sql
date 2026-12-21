-- PostgreSQL version of the same schema.
--   createdb microfinance
--   psql -d microfinance -f sql/postgres_schema.sql
-- Then load the CSVs from the project folder with the \copy lines at the bottom.

CREATE TABLE branches (
    branch_id     INTEGER PRIMARY KEY,
    branch_name   VARCHAR(60) NOT NULL UNIQUE,
    province      VARCHAR(40) NOT NULL,
    region        VARCHAR(30) NOT NULL,
    open_date     DATE NOT NULL
);

CREATE TABLE products (
    product_id      INTEGER PRIMARY KEY,
    product_name    VARCHAR(30) NOT NULL UNIQUE,
    min_amount_usd  NUMERIC(12,2) NOT NULL,
    max_amount_usd  NUMERIC(12,2) NOT NULL,
    min_term_months SMALLINT NOT NULL,
    max_term_months SMALLINT NOT NULL
);

CREATE TABLE loan_officers (
    officer_id    INTEGER PRIMARY KEY,
    officer_name  VARCHAR(80) NOT NULL,
    gender        CHAR(1) NOT NULL CHECK (gender IN ('F','M')),
    branch_id     INTEGER NOT NULL REFERENCES branches(branch_id),
    hire_date     DATE NOT NULL
);

CREATE TABLE borrowers (
    borrower_id        INTEGER PRIMARY KEY,
    full_name          VARCHAR(80) NOT NULL,
    gender             CHAR(1) NOT NULL CHECK (gender IN ('F','M')),
    date_of_birth      DATE NOT NULL,
    province           VARCHAR(40) NOT NULL,
    phone              VARCHAR(20) NOT NULL,
    occupation         VARCHAR(40) NOT NULL,
    monthly_income_usd NUMERIC(12,2),
    registered_date    DATE NOT NULL
);

CREATE TABLE loans (
    loan_id              INTEGER PRIMARY KEY,
    borrower_id          INTEGER NOT NULL REFERENCES borrowers(borrower_id),
    product_id           INTEGER NOT NULL REFERENCES products(product_id),
    branch_id            INTEGER NOT NULL REFERENCES branches(branch_id),
    officer_id           INTEGER NOT NULL REFERENCES loan_officers(officer_id),
    loan_cycle           SMALLINT NOT NULL,
    currency             CHAR(3) NOT NULL CHECK (currency IN ('KHR','USD')),
    principal_amount     NUMERIC(16,2) NOT NULL,
    annual_interest_rate NUMERIC(6,4) NOT NULL,
    term_months          SMALLINT NOT NULL,
    disbursement_date    DATE NOT NULL,
    maturity_date        DATE NOT NULL,
    status               VARCHAR(15) NOT NULL CHECK (status IN ('Active','Closed','Written off')),
    write_off_date       DATE
);

CREATE TABLE repayments (
    repayment_id   INTEGER PRIMARY KEY,
    loan_id        INTEGER NOT NULL REFERENCES loans(loan_id),
    installment_no SMALLINT NOT NULL,
    due_date       DATE NOT NULL,
    principal_due  NUMERIC(16,2) NOT NULL,
    interest_due   NUMERIC(16,2) NOT NULL,
    paid_date      DATE,
    principal_paid NUMERIC(16,2) NOT NULL DEFAULT 0,
    interest_paid  NUMERIC(16,2) NOT NULL DEFAULT 0,
    UNIQUE (loan_id, installment_no)
);

CREATE TABLE exchange_rates (
    month_end   DATE PRIMARY KEY,
    khr_per_usd NUMERIC(10,2) NOT NULL
);

CREATE INDEX ix_loans_branch     ON loans(branch_id);
CREATE INDEX ix_loans_officer    ON loans(officer_id);
CREATE INDEX ix_loans_disbursed  ON loans(disbursement_date);
CREATE INDEX ix_repayments_due   ON repayments(due_date);

-- Run these inside psql (remove the leading dashes). Parent tables come first.
-- \copy branches       FROM 'data/raw/branches.csv'       WITH (FORMAT csv, HEADER true)
-- \copy products       FROM 'data/raw/products.csv'       WITH (FORMAT csv, HEADER true)
-- \copy loan_officers  FROM 'data/raw/loan_officers.csv'  WITH (FORMAT csv, HEADER true)
-- \copy borrowers      FROM 'data/raw/borrowers.csv'      WITH (FORMAT csv, HEADER true)
-- \copy loans          FROM 'data/raw/loans.csv'          WITH (FORMAT csv, HEADER true)
-- \copy repayments     FROM 'data/raw/repayments.csv'     WITH (FORMAT csv, HEADER true)
-- \copy exchange_rates FROM 'data/raw/exchange_rates.csv' WITH (FORMAT csv, HEADER true)
