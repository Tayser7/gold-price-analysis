"""
gold_analysis.py
================
Gold in USD: 1971-2026 in review, and scenario paths to 2030.

Data
----
1. Gold, monthly average USD per troy ounce, 1833 -> present.
   Source: Datahub "Gold Prices" (https://github.com/datasets/gold-prices),
   which takes 1833-1959 from Timothy Green's table and 1960 onwards from the
   World Bank Commodity Markets "Pink Sheet".
   Cached: data/monthly_gold_usd.csv (Date = YYYY-MM, Price = USD/oz).

2. US consumer price index, monthly, series CPIAUCSL (1982-84 = 100).
   Source: FRED, Federal Reserve Bank of St. Louis.
   Cached: data/cpi_us_cpiu.csv.

3. US dollar against the Israeli shekel, monthly average, derived from the
   European Central Bank's daily reference rates: ILS per EUR divided by
   USD per EUR.
   Source: ECB Data Portal, series EXR.D.ILS.EUR.SP00.A and EXR.D.USD.EUR.SP00.A.
   Cached: data/usd_ils_ecb.csv. Covers 2000-01 onwards, which is where the
   euro reference rates begin.

4. S&P 500, monthly, with trailing dividends and the same CPI.
   Source: Robert Shiller's monthly dataset, mirrored by Datahub
   (https://github.com/datasets/s-and-p-500).
   Cached: data/sp500_shiller.csv.

What this script produces
-------------------------
- Annual and monthly statistics for the nominal series: year-end prices,
  yearly returns, long-run CAGR over several windows, volatility, drawdowns.
- The same series deflated by US CPI, so real returns can be compared with
  nominal ones.
- The distribution of every overlapping 4-year window since 1971. That
  distribution, not a model, is what the 2027-2030 scenarios are built from.
- Seasonality by calendar month, and a comparison against the S&P 500.
- Twelve charts with English labels (matplotlib does not shape Arabic) and
  output/summary.json, which every figure in the report is read from.

Run
---
    pip install -r requirements.txt
    python gold_analysis.py              # uses the cached CSVs
    python gold_analysis.py --download   # refreshes all three from source

Nothing here is a forecast. Gold four years out is not predictable; the
scenarios describe the spread of past outcomes, applied to today's price.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
GOLD_CSV = DATA / "monthly_gold_usd.csv"
CPI_CSV = DATA / "cpi_us_cpiu.csv"
SP500_CSV = DATA / "sp500_shiller.csv"
ILS_CSV = DATA / "usd_ils_ecb.csv"
CHARTS = ROOT / "charts"
OUTPUT = ROOT / "output"

GOLD_URL = "https://raw.githubusercontent.com/datasets/gold-prices/master/data/monthly.csv"
CPI_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL"
SP500_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500/master/data/data.csv"
ECB_ILS_URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.ILS.EUR.SP00.A?format=csvdata"
ECB_USD_URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?format=csvdata"

# The dollar left gold in August 1971. Before that the price was fixed by
# policy, so the whole modern market starts there.
MODERN_START = 1971
SCENARIO_YEARS = [2027, 2028, 2029, 2030]
BAND_KEYS = ("p10", "p25", "p50", "p75", "p90")

plt.rcParams.update(
    {
        "figure.dpi": 160,
        "savefig.dpi": 160,
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.grid": True,
        "grid.alpha": 0.25,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)
GOLD = "#B8860B"
DARK = "#1f2a37"
POS = "#2E7D32"
NEG = "#C62828"
BLUE = "#1f4e79"


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def download_data() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    for url, dest in ((GOLD_URL, GOLD_CSV), (CPI_URL, CPI_CSV), (SP500_URL, SP500_CSV)):
        with urllib.request.urlopen(url, timeout=90) as resp:
            dest.write_bytes(resp.read())
        print(f"downloaded -> {dest.name}")
    _download_usd_ils()


def _month_end(ts: pd.Series) -> pd.Series:
    """Any date inside a month -> that month's last day, at midnight."""
    return pd.to_datetime(ts).dt.to_period("M").dt.to_timestamp(how="end").dt.normalize()


def load_gold() -> pd.Series:
    df = pd.read_csv(GOLD_CSV)
    df.columns = ["date", "price"]
    df["date"] = _month_end(df["date"])
    return df.set_index("date")["price"].astype(float).sort_index().dropna()


def load_cpi() -> pd.Series:
    df = pd.read_csv(CPI_CSV)
    df.columns = ["date", "cpi"]
    df["date"] = _month_end(df["date"])
    return df.set_index("date")["cpi"].astype(float).sort_index().dropna()


def load_sp500() -> pd.DataFrame:
    df = pd.read_csv(SP500_CSV)
    df = df[["Date", "SP500", "Dividend", "Consumer Price Index"]].copy()
    df.columns = ["date", "price", "dividend", "cpi"]
    df["date"] = _month_end(df["date"])
    df = df.set_index("date").astype(float).sort_index()
    df["dividend"] = df["dividend"].ffill()
    # Monthly total return: price change plus one month of the trailing
    # 12-month dividend. Shiller's dividend column is a 12-month sum.
    prev = df["price"].shift(1)
    df["tr"] = (df["price"] + df["dividend"] / 12) / prev - 1
    df["growth"] = (1 + df["tr"].fillna(0)).cumprod()
    return df.dropna(subset=["price"])


def _download_usd_ils() -> None:
    """Fetch both ECB legs and cache the monthly average of ILS per USD."""
    import csv as _csv
    import io
    import statistics
    import tempfile

    def _series(url: str) -> dict[str, float]:
        with urllib.request.urlopen(url, timeout=90) as resp:
            text = resp.read().decode("utf-8")
        out = {}
        for row in _csv.DictReader(io.StringIO(text)):
            value = row.get("OBS_VALUE", "")
            if value in ("", "-"):
                continue
            out[row["TIME_PERIOD"]] = float(value)
        return out

    ils = _series(ECB_ILS_URL)
    usd = _series(ECB_USD_URL)
    by_month: dict[str, list[float]] = {}
    for day in sorted(set(ils) & set(usd)):
        by_month.setdefault(day[:7], []).append(ils[day] / usd[day])

    with open(ILS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = _csv.writer(f)
        writer.writerow(["month", "usd_ils", "observations"])
        for month in sorted(by_month):
            values = by_month[month]
            if len(values) >= 5:  # skip months with too few trading days
                writer.writerow([month, round(statistics.fmean(values), 4), len(values)])
    print(f"downloaded -> {ILS_CSV.name}")


def load_usd_ils() -> pd.Series:
    """Israeli shekels per US dollar, monthly average."""
    df = pd.read_csv(ILS_CSV)
    df["date"] = _month_end(df["month"] + "-01")
    return df.set_index("date")["usd_ils"].astype(float).sort_index().dropna()


def gold_in_ils(monthly: pd.Series, fx: pd.Series) -> pd.DataFrame:
    """Gold priced in shekels: the dollar price times shekels per dollar."""
    df = pd.concat([monthly.rename("usd"), fx.rename("usd_ils")], axis=1, join="inner").dropna()
    df["ils"] = df["usd"] * df["usd_ils"]
    return df


def ils_summary(monthly: pd.Series, fx: pd.Series) -> dict:
    df = gold_in_ils(monthly, fx)
    first, last = df.index[0], df.index[-1]
    years = (last - first).days / 365.25

    def _cagr(series: pd.Series) -> float:
        return ((series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1) * 100

    prev_year = df[df.index.year == last.year - 1]
    if len(prev_year):
        ytd_usd = (df["usd"].iloc[-1] / prev_year["usd"].iloc[-1] - 1) * 100
        ytd_ils = (df["ils"].iloc[-1] / prev_year["ils"].iloc[-1] - 1) * 100
    else:
        ytd_usd = ytd_ils = float("nan")
    peak_month = df["ils"].idxmax()

    return {
        "window": {
            "first_month": first.strftime("%Y-%m"),
            "last_month": last.strftime("%Y-%m"),
            "years": round(years, 1),
        },
        "usd_ils_first": round(float(df["usd_ils"].iloc[0]), 3),
        "usd_ils_last": round(float(df["usd_ils"].iloc[-1]), 3),
        "usd_ils_change_pct": round(float((df["usd_ils"].iloc[-1] / df["usd_ils"].iloc[0] - 1) * 100), 1),
        "gold_usd_first": round(float(df["usd"].iloc[0])),
        "gold_usd_last": round(float(df["usd"].iloc[-1])),
        "gold_ils_first": round(float(df["ils"].iloc[0])),
        "gold_ils_last": round(float(df["ils"].iloc[-1])),
        "gold_usd_cagr_pct": round(_cagr(df["usd"]), 2),
        "gold_ils_cagr_pct": round(_cagr(df["ils"]), 2),
        "gold_usd_total_pct": round(float((df["usd"].iloc[-1] / df["usd"].iloc[0] - 1) * 100), 1),
        "gold_ils_total_pct": round(float((df["ils"].iloc[-1] / df["ils"].iloc[0] - 1) * 100), 1),
        "gold_ils_peak": {"month": peak_month.strftime("%Y-%m"), "price": round(float(df["ils"].max()))},
        "gold_ils_now_vs_peak_pct": round(float((df["ils"].iloc[-1] / df["ils"].max() - 1) * 100), 1),
        "gold_ils_max_drawdown": max_drawdown(df["ils"]),
        "ytd_usd_pct": None if ytd_usd != ytd_usd else round(float(ytd_usd), 1),
        "ytd_ils_pct": None if ytd_ils != ytd_ils else round(float(ytd_ils), 1),
    }


def deflate(series: pd.Series, cpi: pd.Series) -> pd.Series:
    """Restate a nominal series in the purchasing power of its last month."""
    aligned = cpi.reindex(series.index).ffill()
    return series * (aligned.iloc[-1] / aligned)


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def annual_table(monthly: pd.Series) -> pd.DataFrame:
    """Yearly average price, year-end price and yearly return."""
    avg = monthly.groupby(monthly.index.year).mean()
    last = monthly.groupby(monthly.index.year).last()
    tbl = pd.DataFrame({"avg_price": avg, "year_end_price": last})
    tbl["return_pct"] = tbl["year_end_price"].pct_change() * 100
    return tbl


def cagr(monthly: pd.Series, years: int, as_of: pd.Timestamp) -> float | None:
    """Compound annual growth rate over the trailing `years` years."""
    start = as_of - pd.DateOffset(years=years)
    window = monthly[(monthly.index >= start) & (monthly.index <= as_of)]
    if len(window) < 2:
        return None
    return ((window.iloc[-1] / window.iloc[0]) ** (1 / years) - 1) * 100


def max_drawdown(monthly: pd.Series) -> dict:
    peak = monthly.cummax()
    dd = monthly / peak - 1
    trough_date = dd.idxmin()
    peak_date = monthly.loc[:trough_date].idxmax()
    return {
        "max_drawdown_pct": round(float(dd.min() * 100), 2),
        "peak_date": str(peak_date.date()),
        "peak_price": float(monthly.loc[peak_date]),
        "trough_date": str(trough_date.date()),
        "trough_price": float(monthly.loc[trough_date]),
        "months_to_trough": int(((trough_date.year - peak_date.year) * 12) + trough_date.month - peak_date.month),
    }


def drawdown_episodes(series: pd.Series, top: int = 3) -> list[dict]:
    """Every peak-to-recovery stretch underwater, deepest first.

    An episode opens when the price falls below its running peak and closes when
    it trades back above that peak (or stays open if it never does).
    """
    episodes: list[dict] = []
    peak_date, peak = series.index[0], float(series.iloc[0])
    trough_date, trough = None, None

    for date, price in series.items():
        price = float(price)
        if price >= peak:
            if trough is not None:
                episodes.append(_episode(peak_date, peak, trough_date, trough, date))
                trough = None
            peak_date, peak = date, price
        elif trough is None or price < trough:
            trough_date, trough = date, price

    if trough is not None:
        episodes.append(_episode(peak_date, peak, trough_date, trough, None))

    episodes.sort(key=lambda e: e["depth_pct"])
    return episodes[:top]


def _episode(peak_date, peak, trough_date, trough, recovery_date) -> dict:
    months = lambda a, b: (b.year - a.year) * 12 + b.month - a.month
    return {
        "peak_month": peak_date.strftime("%Y-%m"),
        "peak_price": round(peak, 0),
        "trough_month": trough_date.strftime("%Y-%m"),
        "trough_price": round(trough, 0),
        "depth_pct": round((trough / peak - 1) * 100, 1),
        "months_down": int(months(peak_date, trough_date)),
        "recovery_month": recovery_date.strftime("%Y-%m") if recovery_date is not None else None,
        "months_total": int(months(peak_date, recovery_date)) if recovery_date is not None else None,
    }


def decade_returns(monthly: pd.Series, real: pd.Series | None = None) -> pd.DataFrame:
    """CAGR and extremes per calendar decade, nominal and real on the same window.

    The first decade starts at MODERN_START, not 1970: the fixed-price months
    before August 1971 belong to a different regime. Both series are cut with
    the same date bounds so the nominal and real figures describe the same
    months, and the CAGR is divided by the actual length of that window.
    """
    rows = []
    last = monthly.index[-1]
    for start in range(1970, 2030, 10):
        lo = max(start, MODERN_START)
        lo_ts = pd.Timestamp(f"{lo}-01-01")
        hi_ts = min(pd.Timestamp(f"{start + 9}-12-31"), last)
        w = monthly[(monthly.index >= lo_ts) & (monthly.index <= hi_ts)]
        if len(w) < 24:
            continue
        yrs = (w.index[-1] - w.index[0]).days / 365.25
        year_ends = w.groupby(w.index.year).last().pct_change()
        row = {
            "decade": f"{lo}-{int(w.index[-1].year)}",
            "complete": bool(w.index[-1].year == start + 9),
            "months": int(len(w)),
            "avg_price": round(float(w.mean()), 1),
            "cagr_pct": round(((w.iloc[-1] / w.iloc[0]) ** (1 / yrs) - 1) * 100, 2),
            "best_year_pct": round(float(year_ends.max() * 100), 1),
            "worst_year_pct": round(float(year_ends.min() * 100), 1),
        }
        if real is not None:
            rw = real[(real.index >= lo_ts) & (real.index <= hi_ts)]
            row["real_cagr_pct"] = round(((rw.iloc[-1] / rw.iloc[0]) ** (1 / yrs) - 1) * 100, 2)
        rows.append(row)
    return pd.DataFrame(rows)


def recovery_years(monthly: pd.Series, peak_window: tuple[str, str]) -> dict:
    """How long a buyer at the peak month waited to get back to even."""
    peak = monthly.loc[peak_window[0]:peak_window[1]].idxmax()
    price = float(monthly.loc[peak])
    after = monthly[(monthly.index > peak) & (monthly >= price)]
    return {
        "peak_month": peak.strftime("%Y-%m"),
        "peak_price": price,
        "back_above_peak_month": after.index[0].strftime("%Y-%m") if len(after) else None,
        "years_to_recover": round((after.index[0] - peak).days / 365.25, 1) if len(after) else None,
    }


def rolling_4y_returns(monthly: pd.Series) -> pd.Series:
    """Annualised return of every overlapping 48-month window, by start month."""
    m = monthly[monthly.index.year >= MODERN_START]
    return ((m.shift(-48) / m) ** (1 / 4) - 1) * 100


def complete_years(monthly: pd.Series, start: int = MODERN_START) -> list[int]:
    """Years with all twelve months present, excluding the year still running."""
    counts = monthly.groupby(monthly.index.year).count()
    last_year = int(monthly.index[-1].year)
    return [int(y) for y, n in counts.items() if n == 12 and start <= y < last_year]


def annual_returns(monthly: pd.Series) -> pd.Series:
    """Year-end to year-end returns, modern era, in percent."""
    ye = monthly.groupby(monthly.index.year).last()
    return (ye.pct_change() * 100).dropna()


def after_deep_drawdown(monthly: pd.Series, threshold: float = -20.0) -> dict:
    """What happened in the 12 months after gold sat `threshold`% below its peak.

    Every month in that state counts, so the months overlap heavily; this is a
    description of history, not an independent sample.
    """
    m = monthly[monthly.index.year >= MODERN_START]
    dd = (m / m.cummax() - 1) * 100
    fwd = (m.shift(-12) / m - 1) * 100
    mask = (dd <= threshold) & fwd.notna()
    f = fwd[mask]
    return {
        "threshold_pct": threshold,
        "months_in_state": int(f.shape[0]),
        "median_next_12m_pct": round(float(f.median()), 1),
        "mean_next_12m_pct": round(float(f.mean()), 1),
        "share_positive_pct": round(float((f > 0).mean() * 100), 1),
        "p10_next_12m_pct": round(float(f.quantile(0.10)), 1),
        "p90_next_12m_pct": round(float(f.quantile(0.90)), 1),
        "worst_next_12m_pct": round(float(f.min()), 1),
        "best_next_12m_pct": round(float(f.max()), 1),
    }


def seasonality(monthly: pd.Series) -> pd.DataFrame:
    """Average, median and hit rate of the monthly return in each calendar month."""
    m = monthly[monthly.index.year >= MODERN_START]
    rets = m.pct_change().dropna() * 100
    rows = []
    for month in range(1, 13):
        r = rets[rets.index.month == month]
        rows.append(
            {
                "month": month,
                "n": int(r.shape[0]),
                "avg_pct": round(float(r.mean()), 2),
                "median_pct": round(float(r.median()), 2),
                "share_positive_pct": round(float((r > 0).mean() * 100), 1),
                "stdev_pct": round(float(r.std()), 2),
            }
        )
    return pd.DataFrame(rows)


def sp500_stats(sp: pd.DataFrame, gold: pd.Series, cpi: pd.Series) -> dict:
    """Gold against the S&P 500 total return over the same window."""
    end = gold.index[-1]
    start = pd.Timestamp("1971-12-31")
    g = gold[(gold.index >= start) & (gold.index <= end)]
    s = sp[(sp.index >= start) & (sp.index <= end)]

    yrs = (end - g.index[0]).days / 365.25
    g_cagr = ((g.iloc[-1] / g.iloc[0]) ** (1 / yrs) - 1) * 100
    s_cagr = ((s["growth"].iloc[-1] / s["growth"].iloc[0]) ** (1 / yrs) - 1) * 100

    # Real versions use each series' own CPI so the comparison stays honest.
    g_real = deflate(g, cpi)
    s_real_growth = deflate(s["growth"], s["cpi"])
    g_real_cagr = ((g_real.iloc[-1] / g_real.iloc[0]) ** (1 / yrs) - 1) * 100
    s_real_cagr = ((s_real_growth.iloc[-1] / s_real_growth.iloc[0]) ** (1 / yrs) - 1) * 100

    g_ann = annual_returns(g)
    s_ann = (s["growth"].groupby(s.index.year).last().pct_change() * 100).dropna()
    common = g_ann.index.intersection(s_ann.index)
    common = [y for y in common if y < end.year]  # drop the partial year
    g_c = g_ann.loc[common]
    s_c = s_ann.loc[common]

    return {
        "window": {"start": str(g.index[0].date()), "end": str(end.date()), "years": round(yrs, 1)},
        "gold_cagr_pct": round(g_cagr, 2),
        "sp500_cagr_pct": round(s_cagr, 2),
        "gold_real_cagr_pct": round(g_real_cagr, 2),
        "sp500_real_cagr_pct": round(s_real_cagr, 2),
        "gold_growth_of_1": round(float(g.iloc[-1] / g.iloc[0]), 1),
        "sp500_growth_of_1": round(float(s["growth"].iloc[-1] / s["growth"].iloc[0]), 1),
        # Same complete years on both sides, so the volatility figures and the
        # worst-year comparison describe an identical window.
        "gold_stdev_pct": round(float(g_c.std()), 2),
        "sp500_stdev_pct": round(float(s_c.std()), 2),
        "gold_worst_year": {"year": int(g_c.idxmin()), "pct": round(float(g_c.min()), 1)},
        "sp500_worst_year": {"year": int(s_c.idxmin()), "pct": round(float(s_c.min()), 1)},
        "gold_max_drawdown_pct": max_drawdown(g)["max_drawdown_pct"],
        "sp500_max_drawdown_pct": max_drawdown(s["growth"])["max_drawdown_pct"],
        "correlation_annual": round(float(np.corrcoef(g_c, s_c)[0, 1]), 2),
        "years_compared": len(common),
        "share_years_gold_beat_pct": round(float((g_c > s_c).mean() * 100), 1),
    }


def build_summary(
    monthly: pd.Series, cpi: pd.Series, sp: pd.DataFrame, fx: pd.Series | None = None
) -> dict:
    as_of = monthly.index[-1]
    modern = monthly[monthly.index.year >= MODERN_START]
    real = deflate(modern, cpi)

    annual = annual_table(monthly)
    # Annual statistics use complete calendar years only (1972-2025 here).
    # The running year is reported separately as a year-to-date figure so a
    # partial twelve months cannot pull the mean or the standard deviation.
    years_done = complete_years(monthly)
    first_return_year = years_done[0] + 1
    stat_years = [y for y in years_done if y >= first_return_year]
    ann_modern = annual[annual.index >= MODERN_START]
    rets = ann_modern["return_pct"].loc[stat_years].dropna()

    real_annual = annual_table(real)
    real_rets = real_annual["return_pct"].loc[stat_years].dropna()

    ytd_year = int(as_of.year)
    ytd_pct = (float(monthly.iloc[-1]) / float(annual.loc[ytd_year - 1, "year_end_price"]) - 1) * 100
    ytd_real_pct = (
        float(real.iloc[-1]) / float(real_annual.loc[ytd_year - 1, "year_end_price"]) - 1
    ) * 100

    monthly_ret = modern.pct_change().dropna()
    vol_ann = float(monthly_ret.std() * np.sqrt(12) * 100)

    roll = rolling_4y_returns(monthly).dropna()
    pct = {f"p{int(q * 100)}": float(roll.quantile(q)) for q in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)}

    base_price = float(monthly.iloc[-1])
    scenarios = {}
    for name, key in (("conservative", "p25"), ("base", "p50"), ("optimistic", "p75")):
        rate = pct[key] / 100
        path = {str(y): round(base_price * (1 + rate) ** (y - 2026), 0) for y in SCENARIO_YEARS}
        scenarios[name] = {
            "assumption_annual_return_pct": round(pct[key], 2),
            "historical_basis": f"{key} of rolling 4-year annualised returns, 1971-{as_of.year}",
            "path": path,
            "total_change_pct_2030": round((list(path.values())[-1] / base_price - 1) * 100, 1),
        }

    fan = {}
    for key in BAND_KEYS:
        rate = pct[key] / 100
        fan[key] = {str(y): round(base_price * (1 + rate) ** (y - 2026), 0) for y in SCENARIO_YEARS}

    band = {key: round(base_price * (1 + pct[key] / 100) ** 4, 0) for key in ("p5", "p10", "p90", "p95")}

    real_peak_month = real.idxmax()
    real_1980 = float(real.loc["1980-01"].iloc[0])
    above_1980 = real[(real.index > pd.Timestamp("1980-01-31")) & (real >= real_1980)]
    cpi_now = float(cpi.reindex(monthly.index).ffill().iloc[-1])
    cpi_1971 = float(cpi.reindex(monthly.index).ffill().loc[: pd.Timestamp("1971-12-31")].iloc[-1])
    cpi_annual = cpi.groupby(cpi.index.year).mean().pct_change() * 100

    sp_stats = sp500_stats(sp, monthly, cpi)

    # Seasonality and the inflation link.
    seas = seasonality(monthly)
    inflation_by_year = cpi_annual.dropna()
    gold_ann_all = annual_returns(monthly)
    common_years = [y for y in gold_ann_all.index.intersection(inflation_by_year.index) if y < as_of.year]
    corr_inflation = float(np.corrcoef(gold_ann_all.loc[common_years], inflation_by_year.loc[common_years])[0, 1])

    return {
        "source": "Datahub Gold Prices (Timothy Green 1833-1959; World Bank Pink Sheet 1960-present)",
        "source_url": GOLD_URL,
        "cpi_source": "FRED CPIAUCSL (US city average, all items, 1982-84 = 100)",
        "cpi_source_url": CPI_URL,
        "sp500_source": "Robert Shiller monthly dataset via Datahub (price, dividends, CPI)",
        "sp500_source_url": SP500_URL,
        "coverage": {
            "first_month": str(monthly.index[0].date()),
            "last_month": str(monthly.index[-1].date()),
            "modern_months": int(len(modern)),
        },
        "base_price_usd_oz": base_price,
        "base_price_month": str(monthly.index[-1].strftime("%Y-%m")),
        "cagr_pct": {
            f"{y}y": (None if (v := cagr(monthly, y, as_of)) is None else round(v, 2))
            for y in (5, 10, 20, 30, 40, 55)
        },
        "cagr_since_1971_pct": round(cagr(monthly, as_of.year - MODERN_START, as_of) or 0.0, 2),
        "annual_stats_window": {
            "first_year": int(rets.index.min()),
            "last_year": int(rets.index.max()),
            "years": int(rets.shape[0]),
        },
        "current_year_ytd": {
            "year": ytd_year,
            "months": int(monthly[monthly.index.year == ytd_year].shape[0]),
            "nominal_pct": round(ytd_pct, 1),
            "real_pct": round(ytd_real_pct, 1),
            "from_price": float(annual.loc[ytd_year - 1, "year_end_price"]),
            "to_price": float(monthly.iloc[-1]),
        },
        "annual_return_stats_pct": {
            "mean": round(float(rets.mean()), 2),
            "median": round(float(rets.median()), 2),
            "stdev": round(float(rets.std()), 2),
            "share_positive_years": round(float((rets > 0).mean() * 100), 1),
            "share_above_20pct": round(float((rets > 20).mean() * 100), 1),
            "share_below_minus_10pct": round(float((rets < -10).mean() * 100), 1),
            "best_years": {str(int(i)): round(float(v), 1) for i, v in rets.nlargest(5).items()},
            "worst_years": {str(int(i)): round(float(v), 1) for i, v in rets.nsmallest(5).items()},
        },
        "monthly_volatility_annualised_pct": round(vol_ann, 2),
        "max_drawdown": max_drawdown(modern),
        "all_time_high_month": {
            "month": str(monthly.idxmax().strftime("%Y-%m")),
            "price": float(monthly.max()),
        },
        "rolling_4y_annualised_percentiles_pct": {k: round(v, 2) for k, v in pct.items()},
        "scenarios": scenarios,
        "scenario_fan_usd": fan,
        "tail_band_2030_usd": band,
        "decades": decade_returns(monthly, real).to_dict(orient="records"),
        "drawdown_episodes": drawdown_episodes(modern),
        "real_drawdown_episodes": drawdown_episodes(real),
        "recoveries": [
            recovery_years(monthly, ("1980-01", "1980-12")),
            recovery_years(monthly, ("2011-01", "2011-12")),
        ],
        "windows_4y": {
            "count": int(roll.shape[0]),
            "share_negative_pct": round(float((roll < 0).mean() * 100), 1),
            "worst": {
                "annualised_pct": round(float(roll.min()), 1),
                "end_month": str(roll.idxmin().strftime("%Y-%m")),
            },
            "best": {
                "annualised_pct": round(float(roll.max()), 1),
                "end_month": str(roll.idxmax().strftime("%Y-%m")),
            },
        },
        "real_terms": {
            "deflator": "US CPI-U, series CPIAUCSL",
            "restated_in": str(as_of.strftime("%Y-%m")),
            "real_price_now": round(float(real.iloc[-1]), 0),
            "real_peak": {
                "month": str(real_peak_month.strftime("%Y-%m")),
                "price_in_today_dollars": round(float(real.max()), 0),
            },
            "real_vs_real_peak_pct": round(float((real.iloc[-1] / real.max() - 1) * 100), 1),
            "real_cagr_pct": {
                f"{y}y": round(
                    ((real.loc[:as_of].iloc[-1] / real.loc[: as_of - pd.DateOffset(years=y)].iloc[-1])
                     ** (1 / y) - 1) * 100,
                    2,
                )
                for y in (10, 20, 30, 50)
            },
            "real_annual_stats_pct": {
                "mean": round(float(real_rets.mean()), 2),
                "median": round(float(real_rets.median()), 2),
                "stdev": round(float(real_rets.std()), 2),
                "share_positive_years": round(float((real_rets > 0).mean() * 100), 1),
                "best_year": {"year": int(real_rets.idxmax()), "pct": round(float(real_rets.max()), 1)},
                "worst_year": {"year": int(real_rets.idxmin()), "pct": round(float(real_rets.min()), 1)},
            },
            "real_1980_peak_in_today_dollars": round(real_1980, 0),
            "first_month_above_1980_real_peak": str(above_1980.index[0].strftime("%Y-%m")) if len(above_1980) else None,
            "real_now_vs_1980_real_peak_pct": round(float((real.iloc[-1] / real_1980 - 1) * 100), 1),
            "real_max_drawdown": max_drawdown(real),
            "cumulative_inflation_pct": round((cpi_now / cpi_1971 - 1) * 100, 1),
            "inflation_annual_mean_pct": round(float(cpi_annual.dropna().mean()), 2),
            "correlation_gold_return_vs_inflation": round(corr_inflation, 2),
            "real_decades": [
                {"decade": d["decade"], "real_cagr_pct": d["real_cagr_pct"]}
                for d in decade_returns(monthly, real).to_dict(orient="records")
            ],
        },
        "after_deep_drawdown": after_deep_drawdown(monthly),
        "seasonality": seas.to_dict(orient="records"),
        "vs_sp500": sp_stats,
        "gold_in_ils": ils_summary(monthly, fx) if fx is not None else {},
        "years_table": {
            str(int(y)): {
                "avg": round(float(r.avg_price), 1),
                "year_end": round(float(r.year_end_price), 1),
                "return_pct": (None if pd.isna(r.return_pct) else round(float(r.return_pct), 1)),
                "real_year_end": (
                    round(float(real_annual.loc[y, "year_end_price"]), 1) if y in real_annual.index else None
                ),
                "real_return_pct": (
                    None if y not in real_annual.index or pd.isna(real_annual.loc[y, "return_pct"])
                    else round(float(real_annual.loc[y, "return_pct"]), 1)
                ),
            }
            for y, r in annual.iterrows()
        },
    }


# --------------------------------------------------------------------------- #
# Charts (English labels on purpose: matplotlib does not shape Arabic)
# --------------------------------------------------------------------------- #
def month_name_short(ts: pd.Timestamp) -> str:
    return ts.strftime("%B %Y")


def _usd(x, _=None):
    return f"${x:,.0f}"


def chart_long_run(monthly: pd.Series) -> Path:
    m = monthly[monthly.index.year >= MODERN_START]
    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    ax.plot(m.index, m.values, color=GOLD, lw=1.6)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(_usd))
    ax.set_title("Gold price, monthly average, USD per troy ounce (1971-2026, log scale)")
    peak_1980 = m.loc["1980-01":"1980-12"].idxmax()
    peak_2011 = m.loc["2011-01":"2011-12"].idxmax()
    ax.annotate(f"{peak_1980.strftime('%b %Y')} peak\n${m.loc[peak_1980]:,.0f}",
                xy=(peak_1980, m.loc[peak_1980]), xytext=(-8, -55),
                textcoords="offset points", fontsize=8.5, ha="center",
                arrowprops=dict(arrowstyle="->", lw=0.8, color=DARK))
    ax.annotate(f"{peak_2011.strftime('%b %Y')} peak\n${m.loc[peak_2011]:,.0f}",
                xy=(peak_2011, m.loc[peak_2011]), xytext=(-30, 28),
                textcoords="offset points", fontsize=8.5, ha="center",
                arrowprops=dict(arrowstyle="->", lw=0.8, color=DARK))
    top = m.idxmax()
    ax.annotate(f"{top.strftime('%b %Y')} all-time high\n${m.loc[top]:,.0f}",
                xy=(top, m.loc[top]), xytext=(-95, -40), textcoords="offset points",
                fontsize=8.5, ha="center", arrowprops=dict(arrowstyle="->", lw=0.8, color=DARK))
    ax.set_ylabel("USD / oz (log scale)")
    fig.tight_layout()
    out = CHARTS / "chart_01_long_run.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_annual_returns(annual: pd.DataFrame) -> Path:
    a = annual[annual.index >= MODERN_START]["return_pct"].dropna()
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    colors = [POS if v >= 0 else NEG for v in a.values]
    ax.bar(a.index, a.values, color=colors, width=0.75)
    ax.axhline(0, color=DARK, lw=0.8)
    ax.set_title("Gold: yearly return, % (1972-2026, nominal USD)")
    ax.set_ylabel("% change")
    ax.set_ylim(a.min() * 1.35, a.max() * 1.12)
    for year in (a.idxmax(), a.idxmin()):
        v = a.loc[year]
        ax.annotate(f"{v:+.0f}%", xy=(year, v), xytext=(0, 6 if v > 0 else -14),
                    textcoords="offset points", ha="center", fontsize=8.5, color=DARK)
    ax.set_xlim(a.index.min() - 1, a.index.max() + 1)
    fig.tight_layout()
    out = CHARTS / "chart_02_annual_returns.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_drawdown(monthly: pd.Series) -> Path:
    m = monthly[monthly.index.year >= MODERN_START]
    dd = (m / m.cummax() - 1) * 100
    fig, ax = plt.subplots(figsize=(9.2, 3.8))
    ax.fill_between(dd.index, dd.values, 0, color=NEG, alpha=0.35)
    ax.plot(dd.index, dd.values, color=NEG, lw=1.0)
    ax.set_title("Gold: drawdown from the previous peak, % (1971-2026, nominal)")
    ax.set_ylabel("% below peak")
    trough = dd.idxmin()
    ax.annotate(f"trough {trough.strftime('%b %Y')}\n{dd.min():.0f}%",
                xy=(trough, dd.min()), xytext=(12, 14), textcoords="offset points",
                fontsize=8.5, color=DARK, arrowprops=dict(arrowstyle="->", lw=0.8, color=DARK))
    ax.set_ylim(dd.min() * 1.18, 6)
    fig.tight_layout()
    out = CHARTS / "chart_03_drawdown.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_hist_4y(monthly: pd.Series, summary: dict) -> Path:
    roll = rolling_4y_returns(monthly).dropna()
    pct = summary["rolling_4y_annualised_percentiles_pct"]
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    ax.hist(roll, bins=40, color=GOLD, alpha=0.85, edgecolor="white")
    for key, color, label in (("p10", NEG, "p10"), ("p50", DARK, "median"), ("p90", POS, "p90")):
        ax.axvline(pct[key], color=color, lw=1.6, ls="--", label=f"{label} = {pct[key]:.1f}%")
    ax.set_title("Distribution of rolling 4-year annualised returns, 1971-2026")
    ax.set_xlabel("annualised return over 4 years, %")
    ax.set_ylabel("number of windows")
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    out = CHARTS / "chart_04_4y_distribution.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_scenarios(monthly: pd.Series, summary: dict) -> Path:
    m = monthly[monthly.index.year >= 2016]
    base = summary["base_price_usd_oz"]
    anchor = m.index[-1]
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    ax.plot(m.index, m.values, color=GOLD, lw=2.0, label="actual (monthly average)")

    styles = {
        "optimistic": (POS, "-"),
        "base": (DARK, "--"),
        "conservative": (NEG, "-."),
    }
    for name, (color, ls) in styles.items():
        s = summary["scenarios"][name]
        xs = [anchor] + [pd.Timestamp(f"{y}-12-31") for y in SCENARIO_YEARS]
        ys = [base] + [s["path"][str(y)] for y in SCENARIO_YEARS]
        ax.plot(xs, ys, color=color, ls=ls, lw=1.9,
                label=f"{name} ({s['assumption_annual_return_pct']:+.1f}%/yr)")
        ax.annotate(f"${ys[-1]:,.0f}", xy=(xs[-1], ys[-1]), xytext=(6, 0),
                    textcoords="offset points", fontsize=8.5, color=color, va="center")

    ax.axvline(anchor, color="#999", lw=0.8, ls=":")
    ax.yaxis.set_major_formatter(FuncFormatter(_usd))
    ax.set_title("Three scenarios for gold, 2027-2030 (scenarios, not forecasts)")
    ax.set_ylabel("USD / oz")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_xlim(m.index[0], pd.Timestamp("2031-06-30"))
    fig.tight_layout()
    out = CHARTS / "chart_05_scenarios.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_rolling_4y(monthly: pd.Series, summary: dict) -> Path:
    """The engine behind the scenarios: every 4-year window, by start date."""
    roll = rolling_4y_returns(monthly).dropna()
    pct = summary["rolling_4y_annualised_percentiles_pct"]
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    ax.axhspan(roll.min() - 2, 0, color=NEG, alpha=0.07)
    ax.plot(roll.index, roll.values, color=BLUE, lw=1.2)
    ax.axhline(0, color=DARK, lw=0.9)
    for key, color, ls in (("p10", NEG, ":"), ("p50", DARK, "--"), ("p90", POS, ":")):
        ax.axhline(pct[key], color=color, lw=1.2, ls=ls, label=f"{key} = {pct[key]:+.1f}%")
    ax.set_title("Annualised return of every 4-year window, plotted by its start month (1971-2022)")
    ax.set_ylabel("% per year")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:+.0f}%"))
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="lower left")
    fig.tight_layout()
    out = CHARTS / "chart_06_rolling_4y.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_annual_hist(monthly: pd.Series, summary: dict) -> Path:
    a = annual_returns(monthly)
    # Free-market years only, and no running year: a partial twelve months
    # does not belong in a distribution of annual returns.
    complete = set(complete_years(monthly))
    a = a[[(y in complete) and y > MODERN_START for y in a.index]]
    st = summary["annual_return_stats_pct"]
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    bins = np.arange(-40, 125, 10)
    ax.hist(a.values, bins=bins, color=GOLD, alpha=0.85, edgecolor="white")
    ax.axvline(st["median"], color=DARK, lw=1.6, ls="--", label=f"median {st['median']:+.1f}%")
    ax.axvline(st["mean"], color=BLUE, lw=1.6, ls="-.", label=f"mean {st['mean']:+.1f}%")
    ax.axvline(0, color=NEG, lw=1.0)
    ax.set_title(f"Gold: distribution of yearly returns, {int(a.index.min())}-{int(a.index.max())} ({len(a)} years)")
    ax.set_xlabel("yearly return, %")
    ax.set_ylabel("number of years")
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    out = CHARTS / "chart_07_annual_hist.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_seasonality(monthly: pd.Series) -> Path:
    seas = seasonality(monthly)
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    fig, ax = plt.subplots(figsize=(9.2, 3.9))
    colors = [POS if v >= 0 else NEG for v in seas["avg_pct"]]
    ax.bar(names, seas["avg_pct"], color=colors, alpha=0.85, width=0.65, label="average monthly return")
    ax.plot(names, seas["median_pct"], color=DARK, marker="o", ms=4, lw=1.2, label="median")
    ax.axhline(0, color=DARK, lw=0.9)
    for i, row in seas.iterrows():
        ax.annotate(f"{row['share_positive_pct']:.0f}%", xy=(i, max(row["avg_pct"], row["median_pct"])),
                    xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7.8, color="#6b7280")
    ax.set_title("Gold: seasonality, average return by calendar month (1971-2026, % per month)")
    ax.set_ylabel("% per month")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.set_ylim(min(seas["avg_pct"].min(), seas["median_pct"].min()) * 1.5,
                max(seas["avg_pct"].max(), seas["median_pct"].max()) * 1.7)
    fig.tight_layout()
    out = CHARTS / "chart_08_seasonality.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_fan(summary: dict, monthly: pd.Series) -> Path:
    """p10 to p90 paths, so the spread is visible and not just three lines."""
    base = summary["base_price_usd_oz"]
    fan = summary["scenario_fan_usd"]
    anchor = pd.Timestamp(f"{summary['base_price_month']}-01") + pd.offsets.MonthEnd(0)
    years = [2026] + SCENARIO_YEARS
    xs = [anchor] + [pd.Timestamp(f"{y}-12-31") for y in SCENARIO_YEARS]

    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    series = {k: [base] + [fan[k][str(y)] for y in SCENARIO_YEARS] for k in BAND_KEYS}
    ax.fill_between(xs, series["p10"], series["p90"], color=GOLD, alpha=0.16, label="p10-p90")
    ax.fill_between(xs, series["p25"], series["p75"], color=GOLD, alpha=0.34, label="p25-p75")
    ax.plot(xs, series["p50"], color=DARK, lw=2.0, label="median")
    for key, color in (("p90", POS), ("p10", NEG)):
        ax.annotate(f"${series[key][-1]:,.0f}", xy=(xs[-1], series[key][-1]), xytext=(6, 0),
                    textcoords="offset points", fontsize=8.5, color=color, va="center")
    ax.annotate(f"${series['p50'][-1]:,.0f}", xy=(xs[-1], series["p50"][-1]), xytext=(6, 0),
                textcoords="offset points", fontsize=9, color=DARK, va="center", fontweight="bold")
    ax.yaxis.set_major_formatter(FuncFormatter(_usd))
    ax.set_title("Scenario fan for 2027-2030, from the rolling 4-year distribution")
    ax.set_ylabel("USD / oz")
    ax.set_xlim(anchor - pd.Timedelta(days=60), pd.Timestamp("2031-01-20"))
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    out = CHARTS / "chart_09_fan.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_real_vs_nominal(monthly: pd.Series, cpi: pd.Series) -> Path:
    m = monthly[monthly.index.year >= MODERN_START]
    real = deflate(m, cpi)
    fig, axes = plt.subplots(2, 1, figsize=(9.2, 5.7), sharex=True,
                             gridspec_kw={"height_ratios": [2.1, 1]})
    ax = axes[0]
    ax.plot(m.index, m.values, color=GOLD, lw=1.5, label="nominal")
    ax.plot(real.index, real.values, color=BLUE, lw=1.5, label="real (Nov 2026 dollars)")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(_usd))
    ax.set_title("Gold: nominal price against the inflation-adjusted price (log scale)")
    ax.legend(frameon=False, fontsize=9)
    rp = real.idxmax()
    ax.annotate(f"real peak {rp.strftime('%b %Y')}\n${real.max():,.0f} in today's money",
                xy=(rp, real.max()), xytext=(18, -30), textcoords="offset points", fontsize=8.5,
                color=BLUE, arrowprops=dict(arrowstyle="->", lw=0.8, color=BLUE))
    ax.set_ylabel("USD / oz")

    dd = (real / real.cummax() - 1) * 100
    ax2 = axes[1]
    ax2.fill_between(dd.index, dd.values, 0, color=BLUE, alpha=0.28)
    ax2.plot(dd.index, dd.values, color=BLUE, lw=0.9)
    ax2.set_title("Real drawdown from the previous real peak, %", fontsize=10.5)
    ax2.set_ylabel("% below peak")
    fig.tight_layout()
    out = CHARTS / "chart_10_real_terms.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_vs_sp500(monthly: pd.Series, sp: pd.DataFrame) -> Path:
    end = monthly.index[-1]
    start = pd.Timestamp("1971-12-31")
    g = monthly[(monthly.index >= start) & (monthly.index <= end)]
    s = sp[(sp.index >= start) & (sp.index <= end)]
    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    ax.plot(g.index, g / g.iloc[0], color=GOLD, lw=1.7, label="gold")
    ax.plot(s.index, s["growth"] / s["growth"].iloc[0], color=BLUE, lw=1.7,
            label="S&P 500, dividends reinvested")
    ax.set_yscale("log")
    ax.set_title("Growth of $1, December 1971 to November 2026 (log scale)")
    ax.set_ylabel("value of $1 invested")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.annotate(f"{g.iloc[-1] / g.iloc[0]:,.0f}x", xy=(g.index[-1], g.iloc[-1] / g.iloc[0]),
                xytext=(6, 0), textcoords="offset points", color=GOLD, fontsize=9, va="center")
    ax.annotate(f"{s['growth'].iloc[-1] / s['growth'].iloc[0]:,.0f}x",
                xy=(s.index[-1], s["growth"].iloc[-1] / s["growth"].iloc[0]),
                xytext=(6, 0), textcoords="offset points", color=BLUE, fontsize=9, va="center")
    ax.set_xlim(start, pd.Timestamp("2028-06-30"))
    fig.tight_layout()
    out = CHARTS / "chart_11_gold_vs_sp500.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def chart_gold_ils(gold_ils: pd.DataFrame, summary: dict) -> Path:
    fig, ax = plt.subplots(figsize=(9.2, 4.4))
    base_ils = gold_ils["ils"].iloc[0]
    base_usd = gold_ils["usd"].iloc[0]
    ax.plot(gold_ils.index, gold_ils["ils"] / base_ils * 100, color=GOLD, lw=1.7,
            label="gold in shekels")
    ax.plot(gold_ils.index, gold_ils["usd"] / base_usd * 100, color=DARK, lw=1.2, ls="--",
            label="gold in dollars")
    ax.set_title("Gold in shekels against gold in dollars, both set to 100 in "
                 f"{month_name_short(gold_ils.index[0])}")
    ax.set_ylabel("index, first month = 100")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    end_ils = gold_ils["ils"].iloc[-1] / base_ils * 100
    end_usd = gold_ils["usd"].iloc[-1] / base_usd * 100
    ax.annotate(f"shekels: {end_ils:,.0f}", xy=(gold_ils.index[-1], end_ils), xytext=(8, -2),
                textcoords="offset points", fontsize=9, color=GOLD, va="center")
    ax.annotate(f"dollars: {end_usd:,.0f}", xy=(gold_ils.index[-1], end_usd), xytext=(8, 2),
                textcoords="offset points", fontsize=9, color=DARK, va="center")
    ax.set_xlim(gold_ils.index[0], gold_ils.index[-1] + pd.Timedelta(days=900))
    ax.margins(y=0.08)
    path = CHARTS / "chart_12_gold_ils.png"
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description="Gold price history analysis and 2027-2030 scenarios")
    ap.add_argument("--download", action="store_true", help="refresh the cached CSVs from their sources")
    args = ap.parse_args()

    CHARTS.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    needed = (GOLD_CSV, CPI_CSV, SP500_CSV, ILS_CSV)
    if args.download or not all(p.exists() for p in needed):
        download_data()

    monthly = load_gold()
    cpi = load_cpi()
    sp = load_sp500()
    fx = load_usd_ils() if ILS_CSV.exists() else None
    annual = annual_table(monthly)
    summary = build_summary(monthly, cpi, sp, fx)

    chart_long_run(monthly)
    chart_annual_returns(annual)
    chart_drawdown(monthly)
    chart_hist_4y(monthly, summary)
    chart_scenarios(monthly, summary)
    chart_rolling_4y(monthly, summary)
    chart_annual_hist(monthly, summary)
    chart_seasonality(monthly)
    chart_fan(summary, monthly)
    chart_real_vs_nominal(monthly, cpi)
    chart_vs_sp500(monthly, sp)
    if fx is not None:
        chart_gold_ils(gold_in_ils(monthly, fx), summary)

    annual.to_csv(OUTPUT / "annual_table.csv", float_format="%.2f")
    pd.DataFrame(summary["seasonality"]).to_csv(OUTPUT / "seasonality.csv", index=False)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"data: {summary['coverage']['first_month']} -> {summary['coverage']['last_month']}")
    print(f"last monthly average: ${summary['base_price_usd_oz']:,.0f}")
    print("CAGR nominal:", summary["cagr_pct"])
    print("CAGR real:", summary["real_terms"]["real_cagr_pct"])
    print("annual stats:", summary["annual_return_stats_pct"])
    print("real peak:", summary["real_terms"]["real_peak"], "now vs peak:", summary["real_terms"]["real_vs_real_peak_pct"])
    print("4y percentiles:", summary["rolling_4y_annualised_percentiles_pct"])
    for k, v in summary["scenarios"].items():
        print(k, v["assumption_annual_return_pct"], v["path"], v["total_change_pct_2030"])
    print("vs sp500:", summary["vs_sp500"])
    if summary.get("gold_in_ils"):
        ils = summary["gold_in_ils"]
        print("gold in ILS:", ils["window"], ils["gold_ils_cagr_pct"], "vs USD", ils["gold_usd_cagr_pct"])
    print("charts ->", CHARTS)


if __name__ == "__main__":
    main()
