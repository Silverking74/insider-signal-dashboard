CREATE OR REPLACE VIEW v_cluster_buying_signals AS
WITH open_buys AS (
  SELECT
    t.id,
    t.cik,
    i.ticker,
    i.company_name,
    t.insider_cik,
    ins.officer_title,
    t.transaction_date,
    t.filing_date,
    t.total_value_usd,
    t.is_10b5_1_plan,
    p.ret_21d,
    p.excess_ret_63d
  FROM insider_transactions t
  JOIN issuers i ON i.cik = t.cik
  JOIN insiders ins ON ins.insider_cik = t.insider_cik
  LEFT JOIN post_purchase_returns p ON p.transaction_id = t.id
  WHERE t.transaction_code = 'P'
    AND t.total_value_usd >= 25000
)
SELECT
  cik,
  ticker,
  company_name,
  MAX(transaction_date) AS latest_buy_date,
  COUNT(DISTINCT insider_cik) AS distinct_buyers_30d,
  SUM(total_value_usd) AS total_buy_usd_30d,
  BOOL_OR(officer_title ~* '(CEO|CFO|COO|PRESIDENT|CHIEF)') AS has_c_suite,
  AVG(excess_ret_63d) AS hist_avg_excess_63d
FROM open_buys
WHERE transaction_date >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY cik, ticker, company_name
HAVING COUNT(DISTINCT insider_cik) >= 2;