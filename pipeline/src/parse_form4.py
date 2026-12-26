from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class ParsedTransaction:
    line_number: int
    issuer_cik: str
    ticker: str
    company_name: str
    insider_cik: str
    insider_name: str
    is_director: bool
    is_officer: bool
    officer_title: str | None
    transaction_date: str
    transaction_code: str
    shares: Decimal
    price_per_share: Decimal | None
    total_value_usd: Decimal | None
    shares_after: Decimal | None
    is_10b5_1_plan: bool


def _text(parent: ET.Element | None, path: str) -> str | None:
    if parent is None:
        return None
    el = parent.find(path)
    if el is None or el.text is None:
        return None
    val = el.text.strip()
    return val if val else None


def _decimal(parent: ET.Element | None, path: str) -> Decimal | None:
    raw = _text(parent, path)
    if raw is None:
        return None
    try:
        return Decimal(raw)
    except Exception:
        return None


def _bool(parent: ET.Element | None, path: str) -> bool:
    raw = (_text(parent, path) or "").lower()
    return raw in {"1", "true", "yes"}


def parse_form4_xml(xml_text: str, *, only_purchases: bool = True) -> list[ParsedTransaction]:
    root = ET.fromstring(xml_text)

    issuer_cik = (_text(root, "issuer/issuerCik") or "").lstrip("0").zfill(10)
    ticker = (_text(root, "issuer/issuerTradingSymbol") or "").upper()
    company_name = _text(root, "issuer/issuerName") or ""

    owner = root.find("reportingOwner")
    insider_cik = (_text(owner, "reportingOwnerId/rptOwnerCik") or "").lstrip("0").zfill(10)
    insider_name = _text(owner, "reportingOwnerId/rptOwnerName") or ""
    is_director = _bool(owner, "reportingOwnerRelationship/isDirector")
    is_officer = _bool(owner, "reportingOwnerRelationship/isOfficer")
    officer_title = _text(owner, "reportingOwnerRelationship/officerTitle")

    footnote_texts = {
        (fn.attrib.get("id") or "").strip(): (fn.text or "").strip()
        for fn in root.findall(".//footnotes/footnote")
    }
    footnote_10b5 = {
        fid
        for fid, text in footnote_texts.items()
        if "10b5-1" in text.lower() or "10b5" in text.lower()
    }

    footnotes_blob = " ".join(footnote_texts.values()).lower()
    global_10b5 = "10b5-1" in footnotes_blob or "10b5" in footnotes_blob

    rows: list[ParsedTransaction] = []
    table = root.find("nonDerivativeTable")
    if table is None:
        return rows

    for idx, tx in enumerate(table.findall("nonDerivativeTransaction"), start=1):
        tx_date = _text(tx, "transactionDate/value") or ""
        tx_code = (_text(tx, "transactionCoding/transactionCode") or "").upper()
        if only_purchases and tx_code != "P":
            continue

        shares = _decimal(tx, "transactionAmounts/transactionShares/value")
        if shares is None:
            continue
        price = _decimal(tx, "transactionAmounts/transactionPricePerShare/value")
        shares_after = _decimal(tx, "postTransactionAmounts/sharesOwnedFollowingTransaction/value")
        total_val = (shares * price).quantize(Decimal("0.01")) if price is not None else None

        tx_fn_ids = {
            (el.attrib.get("id") or "").strip()
            for el in tx.findall(".//footnoteId")
        }
        is_10b5 = global_10b5 or bool(tx_fn_ids & footnote_10b5)

        rows.append(
            ParsedTransaction(
                line_number=idx,
                issuer_cik=issuer_cik,
                ticker=ticker,
                company_name=company_name,
                insider_cik=insider_cik,
                insider_name=insider_name,
                is_director=is_director,
                is_officer=is_officer,
                officer_title=officer_title,
                transaction_date=tx_date,
                transaction_code=tx_code,
                shares=shares,
                price_per_share=price,
                total_value_usd=total_val,
                shares_after=shares_after,
                is_10b5_1_plan=is_10b5,
            )
        )

    return rows