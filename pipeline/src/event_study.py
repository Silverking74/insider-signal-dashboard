from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import pandas as pd
import yfinance as yf

HORIZONS = (5, 21, 63, 126)


@dataclass(frozen=True)
class EventStudyResult:
    entry_price: float | None
    benchmark_ticker: str
    ret_5d: float | None
    ret_21d: float | None
    ret_63d: float | None
    ret_126d: float | None
    excess_ret_21d: float | None
    excess_ret_63d: float | None


def _fetch_close_series(ticker: str, start: date, end: date) -> pd.Series:
    df = yf.download(
        ticker,
        start=start.isoformat(),
        end=(end + timedelta(days=5)).isoformat(),
        auto_adjust=True,
        progress=False,
    )
    if df is None or df.empty:
        return pd.Series(dtype=float)
    close = df["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    series = close.dropna()
    series.index = pd.to_datetime(series.index).tz_localize(None)
    return series.sort_index()


def _forward_return(series: pd.Series, anchor: date, trading_days: int) -> tuple[float | None, float | None]:
    if series.empty:
        return None, None
    ts = pd.Timestamp(anchor)
    candidates = series.index[series.index >= ts]
    if len(candidates) == 0:
        return None, None
    entry_dt = candidates[0]
    entry_pos = series.index.get_loc(entry_dt)
    entry_price = float(series.iloc[entry_pos])
    target_pos = entry_pos + trading_days
    if target_pos >= len(series):
        return entry_price, None
    exit_price = float(series.iloc[target_pos])
    return entry_price, (exit_price / entry_price) - 1.0


def compute_post_purchase_returns(
    ticker: str,
    anchor_date: date,
    benchmark_ticker: str = "SPY",
) -> EventStudyResult:
    start = anchor_date - timedelta(days=7)
    end = anchor_date + timedelta(days=230)

    asset = _fetch_close_series(ticker, start, end)
    bench = _fetch_close_series(benchmark_ticker, start, end)

    entry_price, ret_5d = _forward_return(asset, anchor_date, 5)
    _, ret_21d = _forward_return(asset, anchor_date, 21)
    _, ret_63d = _forward_return(asset, anchor_date, 63)
    _, ret_126d = _forward_return(asset, anchor_date, 126)

    _, bench_21d = _forward_return(bench, anchor_date, 21)
    _, bench_63d = _forward_return(bench, anchor_date, 63)

    excess_21d = (
        (ret_21d - bench_21d)
        if ret_21d is not None and bench_21d is not None
        else None
    )
    excess_63d = (
        (ret_63d - bench_63d)
        if ret_63d is not None and bench_63d is not None
        else None
    )

    return EventStudyResult(
        entry_price=entry_price,
        benchmark_ticker=benchmark_ticker,
        ret_5d=ret_5d,
        ret_21d=ret_21d,
        ret_63d=ret_63d,
        ret_126d=ret_126d,
        excess_ret_21d=excess_21d,
        excess_ret_63d=excess_63d,
    )