"""Unit tests for the calculations the report depends on.

Run with:  python -m pytest tests -q
"""

import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import gold_analysis as ga  # noqa: E402


def monthly(values, start="2020-01-31"):
    """Build a month-end series from a list of prices."""
    idx = pd.date_range(start, periods=len(values), freq="ME")
    return pd.Series([float(v) for v in values], index=idx)


def test_cagr_matches_a_known_doubling():
    # 100 -> 121 over exactly two years is 10% a year.
    m = monthly([100, 105, 110, 115, 118, 121, 123, 125, 127, 129, 131, 133, 135,
                 137, 139, 141, 143, 145, 147, 149, 151, 153, 155, 157, 121])
    as_of = m.index[-1]
    assert ga.cagr(m, 2, as_of) == pytest.approx(10.0, abs=0.15)


def test_cagr_needs_two_points():
    m = monthly([100])
    assert ga.cagr(m, 5, m.index[-1]) is None


def test_deflate_keeps_the_last_month_and_scales_the_rest():
    m = monthly([100, 200])
    cpi = pd.Series([100.0, 200.0], index=m.index)
    real = ga.deflate(m, cpi)
    # Prices doubled and the price index doubled, so the real series is flat:
    # everything is expressed in the purchasing power of the last month.
    assert real.iloc[-1] == pytest.approx(200.0)
    assert real.iloc[0] == pytest.approx(200.0)


def test_deflate_forward_fills_missing_cpi_months():
    m = monthly([100, 100, 100])
    cpi = pd.Series([100.0, 200.0], index=[m.index[0], m.index[-1]])
    real = ga.deflate(m, cpi)
    # The middle month carries the first month's index forward, so it is not
    # deflated at all, while the last month is deflated to itself.
    assert real.iloc[1] == pytest.approx(200.0)
    assert real.iloc[2] == pytest.approx(100.0)


def test_max_drawdown_finds_peak_trough_and_depth():
    m = monthly([100, 120, 60, 90])
    dd = ga.max_drawdown(m)
    assert dd["max_drawdown_pct"] == pytest.approx(-50.0)
    assert dd["peak_price"] == 120
    assert dd["trough_price"] == 60
    assert dd["peak_date"].startswith("2020-02")
    assert dd["trough_date"].startswith("2020-03")


def test_max_drawdown_of_a_monotonic_rise_is_zero():
    assert ga.max_drawdown(monthly([1, 2, 3, 4]))["max_drawdown_pct"] == pytest.approx(0.0)


def test_rolling_4y_annualises_a_doubling():
    # 49 monthly points, so the first window covers exactly 48 months.
    values = [100.0] + [100.0] * 47 + [200.0]
    roll = ga.rolling_4y_returns(monthly(values, start="1971-01-31")).dropna()
    assert roll.iloc[0] == pytest.approx((2 ** 0.25 - 1) * 100, abs=0.01)
    # The last 48 months have no forward value, so they drop out.
    assert len(roll) == 1


def test_complete_years_ignores_the_running_year():
    values = list(range(12)) + list(range(12)) + [1, 2, 3]
    years = ga.complete_years(monthly(values, start="2020-01-31"), start=1970)
    assert years == [2020, 2021]


def test_after_deep_drawdown_reports_a_distribution():
    # 24 flat months then a 25% fall: every later month is in the state, and
    # only the ones with twelve months of history ahead of them count.
    values = [100.0] * 24 + [75.0] * 24
    out = ga.after_deep_drawdown(monthly(values, start="1971-01-31"), threshold=-20)
    assert out["months_in_state"] == 12
    assert out["median_next_12m_pct"] == pytest.approx(0.0)


def test_gold_in_ils_multiplies_by_the_exchange_rate():
    gold = monthly([100, 200])
    fx = pd.Series([4.0, 5.0], index=gold.index)
    df = ga.gold_in_ils(gold, fx)
    assert list(df["ils"]) == [400.0, 1000.0]


def test_ils_summary_reports_the_window_and_the_cagr():
    gold = monthly([100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 121],
                   start="2000-01-31")
    fx = pd.Series([4.0] * len(gold), index=gold.index)
    out = ga.ils_summary(gold, fx)
    assert out["window"]["first_month"] == "2000-01"
    assert out["gold_ils_first"] == 400
    assert out["gold_ils_last"] == 484
    # The rate never moves, so the shekel and dollar returns are identical.
    assert out["gold_ils_cagr_pct"] == out["gold_usd_cagr_pct"]
