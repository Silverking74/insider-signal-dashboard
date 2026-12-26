CREATE TABLE issuers (
  cik            VARCHAR(10) PRIMARY KEY,
  ticker         VARCHAR(16) NOT NULL,
  company_name   TEXT NOT NULL,
  sector         TEXT,
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE insiders (
  insider_cik    VARCHAR(10) PRIMARY KEY,
  full_name      TEXT NOT NULL,
  is_director    BOOLEAN NOT NULL DEFAULT FALSE,
  is_officer     BOOLEAN NOT NULL DEFAULT FALSE,
  officer_title  TEXT
);

CREATE TABLE insider_transactions (
  id                  BIGSERIAL PRIMARY KEY,
  accession_number    VARCHAR(25) NOT NULL,
  line_number         INT NOT NULL,
  cik                 VARCHAR(10) NOT NULL REFERENCES issuers(cik),
  insider_cik         VARCHAR(10) NOT NULL REFERENCES insiders(insider_cik),
  filing_date         DATE NOT NULL,
  transaction_date    DATE NOT NULL,
  transaction_code    CHAR(1) NOT NULL,
  shares              NUMERIC(18, 4) NOT NULL,
  price_per_share     NUMERIC(18, 6),
  total_value_usd     NUMERIC(20, 2),
  shares_after        NUMERIC(18, 4),
  is_10b5_1_plan      BOOLEAN NOT NULL DEFAULT FALSE,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (accession_number, line_number)
);

CREATE TABLE post_purchase_returns (
  transaction_id      BIGINT PRIMARY KEY REFERENCES insider_transactions(id) ON DELETE CASCADE,
  entry_price         NUMERIC(18, 6),
  benchmark_ticker    VARCHAR(12) NOT NULL DEFAULT 'SPY',
  ret_5d              NUMERIC(10, 6),
  ret_21d             NUMERIC(10, 6),
  ret_63d             NUMERIC(10, 6),
  ret_126d            NUMERIC(10, 6),
  excess_ret_21d      NUMERIC(10, 6),
  excess_ret_63d      NUMERIC(10, 6),
  computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tx_cik_date ON insider_transactions (cik, transaction_date DESC);
CREATE INDEX idx_tx_code_filing ON insider_transactions (transaction_code, filing_date DESC);