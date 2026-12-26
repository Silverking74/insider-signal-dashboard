from src.signal_scorer import SignalInput, compute_signal_score


def test_cluster_buy_scores_higher_than_10b5_1_only() -> None:
    organic = compute_signal_score(
        SignalInput(
            distinct_buyers_30d=3,
            total_buy_usd_30d=500_000.0,
            has_c_suite=True,
            all_10b5_1=False,
            hist_win_rate_63d=0.65,
            hist_avg_excess_63d=0.05,
        )
    )
    scheduled = compute_signal_score(
        SignalInput(
            distinct_buyers_30d=3,
            total_buy_usd_30d=500_000.0,
            has_c_suite=True,
            all_10b5_1=True,
            hist_win_rate_63d=0.65,
            hist_avg_excess_63d=0.05,
        )
    )
    assert 0.0 <= scheduled < organic <= 100.0


def test_score_is_clamped_to_bounds() -> None:
    low = compute_signal_score(
        SignalInput(
            distinct_buyers_30d=0,
            total_buy_usd_30d=0.0,
            has_c_suite=False,
            all_10b5_1=True,
            hist_win_rate_63d=0.1,
            hist_avg_excess_63d=-0.5,
        )
    )
    assert low == 0.0