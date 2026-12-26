from __future__ import annotations

import time
import httpx

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"


class EdgarClient:
    def __init__(self, user_agent: str, min_interval_sec: float = 0.15) -> None:
        if not user_agent or "@" not in user_agent:
            raise ValueError(
                "SEC_USER_AGENT must include an app name and contact email, "
                "e.g. 'InsiderSignalDashboard/1.0 (you@example.com)'"
            )
        self._min_interval_sec = min_interval_sec
        self._last_request_ts = 0.0
        self._client = httpx.Client(
            headers={
                "User-Agent": user_agent,
                "Accept-Encoding": "gzip, deflate",
            },
            timeout=30.0,
        )

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self._min_interval_sec:
            time.sleep(self._min_interval_sec - elapsed)
        self._last_request_ts = time.monotonic()

    def get_text(self, url: str) -> str:
        self._throttle()
        resp = self._client.get(url)
        resp.raise_for_status()
        return resp.text

    def get_submissions(self, cik: str) -> dict:
        cik_10 = cik.lstrip("0").zfill(10)
        url = SUBMISSIONS_URL.format(cik=cik_10)
        self._throttle()
        resp = self._client.get(url)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def build_doc_url(cik: str, accession_number: str, primary_doc: str) -> str:
        cik_num = str(int(cik))
        acc_no_hyphens = accession_number.replace("-", "")
        doc_name = primary_doc.split("/")[-1]
        return f"{ARCHIVES_BASE}/{cik_num}/{acc_no_hyphens}/{doc_name}"

    def close(self) -> None:
        self._client.close()