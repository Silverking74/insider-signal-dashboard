from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import os
import psycopg

from edgar_client import EdgarClient
from event_study import compute_post_purchase_returns
from parse_form4 import parse_form4_xml

DEFAULT_WATCHLIST_CIKS = [
    "0000320193",  # Apple
    "0000789019",  # Microsoft
    "0001045810",  # NVIDIA
    "0001652044",  # Alphabet
    "0001318605",  # Tesla
]


def _extract_recent_form4_docs(submissions: dict, cutoff_date: date) -> list[tuple[str, str, str]]:
    recent = submissions.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    filing_dates = recent.get("filingDate", [])
    accessions = recent.get("accessionNumber", [])
    primary_docs = recent.get("primaryDocument", [])

    out: list[tuple[str, str, str]] = []
    for form, fdate_str, acc, doc in zip(forms, filing_dates, accessions, primary_docs):
        if form != "4":
            continue
        try:
            fdate = datetime.strptime(fdate_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        if fdate >= cutoff_date:
            out.append((fdate_str, acc, doc))
    return out


def _xml_doc_candidate(cik: str, accession_number: str, primary_doc: str) -> str:
    # SEC EDGAR sometimes prefixes XSLT stylesheets like "xslF345X05/form4.xml"
    clean_doc = primary_doc.split("/")[-1]
    return EdgarClient.build_doc_url(cik, accession_number, clean_doc)


def upsert_transactions(conn: psycopg.Connection, filing_date: str, accession: str, rows) -> list[tuple[int, str, date]]:
    inserted_ids: list[tuple[int, str, date]] = []
    with conn.cursor() as cur:
        for r in rows:
            if not r.issuer_cik or not r.insider_cik or not r.transaction_date:
                continue
            cur.execute(
                """
                INSERT INTO issuers (cik, ticker, company_name)
                VALUES (%s, %s, %s)
                ON CONFLICT (cik) DO UPDATE SET
                  ticker = EXCLUDED.ticker,
                  company_name = EXCLUDED.company_name,
                  updated_at = NOW()
                """,
                (r.issuer_cik, r.ticker or "UNKNOWN", r.company_name or "Unknown Issuer"),
            )
            cur.execute(
                """
                INSERT INTO insiders (insider_cik, full_name, is_director, is_officer, officer_title)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (insider_cik) DO UPDATE SET
                  full_name = EXCLUDED.full_name,
                  is_director = EXCLUDED.is_director,
                  is_officer = EXCLUDED.is_officer,
                  officer_title = COALESCE(EXCLUDED.officer_title, insiders.officer_title)
                """,
                (r.insider_cik, r.insider_name or "Unknown Insider", r.is_director, r.is_officer, r.officer_title),
            )
            cur.execute(
                """
                INSERT INTO insider_transactions (
                  accession_number, line_number, cik, insider_cik,
                  filing_date, transaction_date, transaction_code,
                  shares, price_per_share, total_value_usd,
                  shares_after, is_10b5_1_plan
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (accession_number, line_number) DO NOTHING
                RETURNING id
                """,
                (
                    accession,
                    r.line_number,
                    r.issuer_cik,
                    r.insider_cik,
                    filing_date,
                    r.transaction_date,
                    r.transaction_code,
                    r.shares,
                    r.price_per_share,
                    r.total_value_usd,
                    r.shares_after,
                    r.is_10b5_1_plan,
                ),
            )
            row = cur.fetchone()
            if row:
                tx_date = datetime.strptime(r.transaction_date, "%Y-%m-%d").date()
                inserted_ids.append((int(row[0]), r.ticker, tx_date))
    return inserted_ids


def run_pipeline(lookback_days: int = 14, compute_returns: bool = False) -> None:
    db_url = os.environ["DATABASE_URL"]
    user_agent = os.environ["SEC_USER_AGENT"]
    cutoff = date.today() - timedelta(days=lookback_days)

    client = EdgarClient(user_agent=user_agent)
    try:
        with psycopg.connect(db_url, autocommit=False) as conn:
            pending_returns: list[tuple[int, str, date]] = []
            for cik in DEFAULT_WATCHLIST_CIKS:
                subs = client.get_submissions(cik)
                filings = _extract_recent_form4_docs(subs, cutoff)
                for fdate, acc, doc in filings:
                    url = _xml_doc_candidate(cik, acc, doc)
                    try:
                        xml_text = client.get_text(url)
                        rows = parse_form4_xml(xml_text, only_purchases=True)
                    except Exception as exc:
                        print(f"WARN skip {acc}: {exc}")
                        continue
                    if not rows:
                        continue
                    inserted = upsert_transactions(conn, fdate, acc, rows)
                    pending_returns.extend(inserted)
                conn.commit()

            if compute_returns:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT t.id, i.ticker, t.filing_date
                        FROM insider_transactions t
                        JOIN issuers i ON i.cik = t.cik
                        LEFT JOIN post_purchase_returns p ON p.transaction_id = t.id
                        WHERE t.transaction_code = 'P' AND p.transaction_id IS NULL
                        LIMIT 200
                        """
                    )
                    targets = cur.fetchall()
                for tx_id, ticker, anchor in targets:
                    if not ticker:
                        continue
                    res = compute_post_purchase_returns(ticker, anchor)
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO post_purchase_returns (
                              transaction_id, entry_price, benchmark_ticker,
                              ret_5d, ret_21d, ret_63d, ret_126d,
                              excess_ret_21d, excess_ret_63d
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (transaction_id) DO NOTHING
                            """,
                            (
                                tx_id,
                                res.entry_price,
                                res.benchmark_ticker,
                                res.ret_5d,
                                res.ret_21d,
                                res.ret_63d,
                                res.ret_126d,
                                res.excess_ret_21d,
                                res.excess_ret_63d,
                            ),
                        )
                conn.commit()
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest SEC Form 4 insider purchases")
    parser.add_argument("--lookback-days", type=int, default=14)
    parser.add_argument("--compute-returns", action="store_true")
    args = parser.parse_args()
    run_pipeline(lookback_days=args.lookback_days, compute_returns=args.compute_returns)


if __name__ == "__main__":
    main()