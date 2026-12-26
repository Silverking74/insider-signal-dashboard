from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class SignalInput:
    distinct_buyers_30d: int
    total_buy_usd_30d: float
    has_c_suite: bool
    all_10b5_1: bool
    hist_win_rate_63d: float | None = None
    hist_avg_excess_63d: float | None = None


def compute_signal_score(x: SignalInput) -> float:
    cluster_pts = min(35.0, max(0, x.distinct_buyers_30d) * 10.0)
    size_pts = min(30.0, max(0.0, (math.log10(max(x.total_buy_usd_30d, 1.0)) - 4.0) * 10.0))
    role_pts = 15.0 if x.has_c_suite else 0.0

    hist_pts = 0.0
    if x.hist_win_rate_63d is not None and x.hist_avg_excess_63d is not None:
        hist_pts = max(
            -10.0,
            min(20.0, (x.hist_win_rate_63d - 0.5) * 30.0 + x.hist_avg_excess_63d * 100.0),
        )

    raw = cluster_pts + size_pts + role_pts + hist_pts
    if x.all_10b5_1:
        raw *= 0.75
    return round(max(0.0, min(100.0, raw)), 2)