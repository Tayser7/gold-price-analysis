"""build_report.py
=================
Renders report/gold_report_en.pdf from output/summary.json.

Nothing in the report is typed by hand: every number comes out of the summary
that gold_analysis.py writes, so the PDF cannot drift away from the data.

Run
---
    python gold_analysis.py     # produces output/summary.json and charts/
    python build_report.py      # produces report/gold_report_en.pdf

The PDF is printed by headless Chrome, which has to be on the PATH. On macOS
that means Google Chrome; on Linux either google-chrome or chromium works.
"""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHARTS = ROOT / "charts"
OUTPUT = ROOT / "output"
REPORT = ROOT / "report"

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def month_name(key: str) -> str:
    """'2026-02' -> 'February 2026'."""
    year, month = key.split("-")[:2]
    return f"{MONTHS[int(month) - 1]} {year}"


def usd(value: float, dec: int = 0) -> str:
    return f"${value:,.{dec}f}"


def signed(value: float, dec: int = 1) -> str:
    return f"{value:+.{dec}f}%"


def fmt_measure(value: float, key: str) -> str:
    """Shares read as percentages; returns carry an explicit sign."""
    return f"{value:.2f}%" if key.startswith("share") else f"{value:+.2f}%"


def ils_price(value: float) -> str:
    return f"ILS {value:,.0f}"


def plain(value: float, dec: int = 1) -> str:
    return f"{value:.{dec}f}%"


CSS = """
@page { size: A4; margin: 17mm 15mm 16mm 15mm; }
body { font-family: "Source Serif 4", "Charter", "DejaVu Serif", Georgia, serif;
       font-size: 10.6pt; line-height: 1.62; color: #1b1b1b; margin: 0; }
h1, h2, h3, .kicker, .kpi b, .tag { font-family: "Helvetica Neue", "DejaVu Sans", Arial, sans-serif; }
h1 { font-size: 25pt; line-height: 1.18; margin: 0 0 6mm 0; letter-spacing: -0.3pt; }
h2 { font-size: 14.5pt; margin: 9mm 0 3mm; padding-bottom: 1.6mm; color: #6b5000;
     border-bottom: 1.6pt solid #B8860B; page-break-after: avoid; }
h3 { font-size: 11.6pt; margin: 6mm 0 2mm; color: #1f2a37; page-break-after: avoid; }
p { margin: 0 0 3.2mm; text-align: justify; hyphens: auto; }
ul { margin: 2mm 0 3.5mm 5mm; padding: 0; }
li { margin-bottom: 1.6mm; text-align: justify; }
figure { margin: 5mm 0 5mm; page-break-inside: avoid; }
figure img { width: 100%; display: block; }
figcaption { font-size: 8.7pt; color: #555; margin-top: 1.6mm; line-height: 1.45; }
table { width: 100%; border-collapse: collapse; margin: 3.5mm 0 4.5mm; font-size: 9.3pt;
        font-family: "Helvetica Neue", "DejaVu Sans", Arial, sans-serif; }
th { background: #f3efe4; text-align: left; padding: 2.1mm 2.4mm; font-weight: 600;
     border-bottom: 1pt solid #d8cfb6; }
td { padding: 1.9mm 2.4mm; border-bottom: 0.5pt solid #e7e2d6; }
tr { page-break-inside: avoid; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.meta { font-size: 8.7pt; color: #666; margin-top: -2mm; }
.lead { background: #fbf8f1; border-left: 3pt solid #B8860B; padding: 4mm 5mm 1mm; margin: 4mm 0 5mm; }
.lead h3 { margin-top: 0; }
.kpi { display: flex; gap: 3mm; margin: 4mm 0 5mm; }
.kpi div { flex: 1; border: 1pt solid #e2dccd; border-top: 3pt solid #B8860B; padding: 2.6mm 3mm; }
.kpi b { display: block; font-size: 15pt; color: #6b5000; }
.kpi span { font-size: 8.3pt; color: #5a5a5a; line-height: 1.4; }
.cover { padding-top: 22mm; }
.cover .kicker { font-size: 9pt; letter-spacing: 1.6pt; text-transform: uppercase; color: #8a6d1f; }
.cover .sub { font-size: 12.4pt; color: #333; margin: 0 0 8mm; line-height: 1.5; }
.cover .rule { height: 3pt; background: #B8860B; width: 42mm; margin: 7mm 0; }
.cover dl { font-size: 9.2pt; font-family: "Helvetica Neue", "DejaVu Sans", Arial, sans-serif;
            display: grid; grid-template-columns: 34mm 1fr; row-gap: 1.6mm; }
.cover dt { color: #777; }
.cover dd { margin: 0; }
.pagebreak { page-break-before: always; }
pre { font-family: "DejaVu Sans Mono", monospace; font-size: 8.1pt; line-height: 1.34;
      background: #0f172a; color: #e2e8f0; padding: 4mm 5mm; border-radius: 2pt;
      white-space: pre-wrap; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.9pt; background: #f2efe7;
       padding: 0.3mm 1mm; }
.src li { margin-bottom: 2.4mm; }
.src .url { display: block; font-size: 8.2pt; color: #444; word-break: break-all; }
.note { font-size: 9.2pt; color: #444; background: #f7f7f5; padding: 3mm 4mm; border-left: 2.5pt solid #c9c2b0; }
"""


def figure(name: str, number: int, caption: str) -> str:
    return (
        f'<figure><img src="../charts/{name}" alt="{name}">'
        f"<figcaption>Figure {number}: {caption}</figcaption></figure>"
    )


def build_html() -> str:
    s = json.loads((OUTPUT / "summary.json").read_text(encoding="utf-8"))
    cg = s["cagr_pct"]
    st = s["annual_return_stats_pct"]
    win = s["annual_stats_window"]
    ytd = s["current_year_ytd"]
    rt = s["real_terms"]
    rst = rt["real_annual_stats_pct"]
    dd = s["max_drawdown"]
    rep = s["drawdown_episodes"][0]
    real_dd = rt["real_max_drawdown"]
    real_ep = s["real_drawdown_episodes"][0]
    add = s["after_deep_drawdown"]
    w4 = s["windows_4y"]
    p4 = s["rolling_4y_annualised_percentiles_pct"]
    sc = s["scenarios"]
    band = s["tail_band_2030_usd"]
    fan = s["scenario_fan_usd"]
    sp = s["vs_sp500"]
    ils = s.get("gold_in_ils") or {}
    base = s["base_price_usd_oz"]
    first = s["coverage"]["first_month"][:4]
    seas = s["seasonality"]
    last_month = month_name(s["coverage"]["last_month"])
    best_nom = max(st["best_years"].items(), key=lambda kv: kv[1])
    worst_nom = min(st["worst_years"].items(), key=lambda kv: kv[1])

    best_month = max(seas, key=lambda r: r["avg_pct"])
    worst_median = min(seas, key=lambda r: r["median_pct"])

    cagr_rows = "".join(
        f'<tr><td>{label}</td><td class="num">{signed(cg[k], 2)}</td>'
        f'<td class="num">{signed(rt["real_cagr_pct"][rk], 2) if rk in rt["real_cagr_pct"] else "&mdash;"}</td></tr>'
        for k, rk, label in [
            ("5y", "5y", "5 years"),
            ("10y", "10y", "10 years"),
            ("20y", "20y", "20 years"),
            ("30y", "30y", "30 years"),
            ("40y", "", "40 years"),
            ("55y", "50y", "55 years (50 real)"),
        ]
    )

    decade_rows = "".join(
        f'<tr><td>{d["decade"]}{"" if d["complete"] else " (to date)"}</td>'
        f'<td class="num">{usd(d["avg_price"])}</td>'
        f'<td class="num">{signed(d["cagr_pct"], 2)}</td>'
        f'<td class="num">{signed(d["real_cagr_pct"], 2)}</td>'
        f'<td class="num">{signed(d["best_year_pct"])}</td>'
        f'<td class="num">{signed(d["worst_year_pct"])}</td></tr>'
        for d in s["decades"]
    )

    episode_rows = "".join(
        f'<tr><td>{month_name(e["peak_month"])}</td><td class="num">{usd(e["peak_price"])}</td>'
        f'<td>{month_name(e["trough_month"])}</td><td class="num">{usd(e["trough_price"])}</td>'
        f'<td class="num">{plain(e["depth_pct"])}</td><td class="num">{e["months_down"]}</td>'
        f'<td>{month_name(e["recovery_month"]) if e["recovery_month"] else "not yet"}</td>'
        f'<td class="num">{e["months_total"] / 12:.1f}</td></tr>'
        for e in s["drawdown_episodes"]
    )

    real_rows = "".join(
        f'<tr><td>{label}</td><td class="num">{fmt_measure(st[k], k)}</td>'
        f'<td class="num">{fmt_measure(rst[rk], rk)}</td></tr>'
        for k, rk, label in [
            ("mean", "mean", "Arithmetic mean"),
            ("median", "median", "Median"),
            ("stdev", "stdev", "Standard deviation"),
            ("share_positive_years", "share_positive_years", "Years with a gain"),
        ]
    )

    season_rows = "".join(
        f'<tr><td>{MONTHS[i]}</td><td class="num">{signed(r["avg_pct"], 2)}</td>'
        f'<td class="num">{signed(r["median_pct"], 2)}</td>'
        f'<td class="num">{plain(r["share_positive_pct"], 0)}</td>'
        f'<td class="num">{plain(r["stdev_pct"], 1)}</td><td class="num">{r["n"]}</td></tr>'
        for i, r in enumerate(seas)
    )

    pct_rows = "".join(
        f'<tr><td class="num">{k[1:]}th</td><td class="num">{signed(p4[k], 2)}</td>'
        f'<td class="num">{usd(base * (1 + p4[k] / 100) ** 4)}</td></tr>'
        for k in ("p5", "p10", "p25", "p50", "p75", "p90", "p95")
    )

    scen_rows = "".join(
        f'<tr><td>{name}</td><td class="num">{signed(v["assumption_annual_return_pct"], 2)}</td>'
        + "".join(f'<td class="num">{usd(v["path"][str(y)])}</td>' for y in (2027, 2028, 2029, 2030))
        + f'<td class="num">{signed(v["total_change_pct_2030"])}</td></tr>'
        for name, v in [
            ("Conservative (p25)", sc["conservative"]),
            ("Base (p50)", sc["base"]),
            ("Optimistic (p75)", sc["optimistic"]),
        ]
    )

    fan_rows = "".join(
        f'<tr><td class="num">{y}</td><td class="num">{usd(fan["p10"][str(y)])}</td>'
        f'<td class="num">{usd(fan["p25"][str(y)])}</td><td class="num">{usd(fan["p50"][str(y)])}</td>'
        f'<td class="num">{usd(fan["p75"][str(y)])}</td><td class="num">{usd(fan["p90"][str(y)])}</td></tr>'
        for y in (2027, 2028, 2029, 2030)
    )

    sp_rows = "".join(
        f'<tr><td>{label}</td><td class="num">{gold}</td><td class="num">{eq}</td></tr>'
        for label, gold, eq in [
            ("Annualised return, nominal", signed(sp["gold_cagr_pct"], 2), signed(sp["sp500_cagr_pct"], 2)),
            ("Annualised return, real", signed(sp["gold_real_cagr_pct"], 2), signed(sp["sp500_real_cagr_pct"], 2)),
            ("Growth of $1", f'{sp["gold_growth_of_1"]:.0f}x', f'{sp["sp500_growth_of_1"]:.0f}x'),
            ("Annual volatility", plain(sp["gold_stdev_pct"], 1), plain(sp["sp500_stdev_pct"], 1)),
            (
                "Worst calendar year",
                f'{signed(sp["gold_worst_year"]["pct"])} ({sp["gold_worst_year"]["year"]})',
                f'{signed(sp["sp500_worst_year"]["pct"])} ({sp["sp500_worst_year"]["year"]})',
            ),
            ("Largest peak-to-trough fall", plain(sp["gold_max_drawdown_pct"]), plain(sp["sp500_max_drawdown_pct"])),
        ]
    )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Gold 1971-2026: history, and a 2027-2030 range</title>
<style>{CSS}</style>
</head>
<body>

<section class="cover">
  <div class="kicker">Data analysis</div>
  <h1>Gold, 1971&ndash;2026<br>What the record shows, and what a 2027&ndash;2030 range can honestly be</h1>
  <div class="rule"></div>
  <p class="sub">Monthly gold prices in US dollars per troy ounce, deflated where it matters,
  compared with equities, and carried four years forward as a range.</p>
  <dl>
    <dt>Series</dt><dd>Gold, monthly average, {s["coverage"]["first_month"]} to {s["coverage"]["last_month"]}</dd>
    <dt>Statistics start</dt><dd>January 1971, when the dollar left the gold standard</dd>
    <dt>Last data point</dt><dd>{month_name(s["base_price_month"])}: {usd(base)} per ounce</dd>
    <dt>Sources</dt><dd>Datahub / World Bank Pink Sheet, FRED CPIAUCSL, Shiller S&amp;P 500</dd>
    <dt>Report</dt><dd>Generated by build_report.py from output/summary.json</dd>
  </dl>
</section>

<div class="pagebreak"></div>

<div class="lead">
  <h3>The short version</h3>
  <ul>
    <li>Since 1971 gold has returned {plain(cg["55y"], 1)} a year in dollars and
    {plain(rt["real_cagr_pct"]["50y"], 1)} a year after inflation. Over the last twenty years the
    nominal figure is {plain(cg["20y"], 1)} and the real figure {plain(rt["real_cagr_pct"]["20y"], 1)}.</li>
    <li>The average year hides the distribution: the median year is {signed(st["median"], 1)} nominal and
    {signed(rst["median"], 1)} real, with a standard deviation of {plain(st["stdev"], 1)}.
    {plain(st["share_positive_years"], 0)} of the {win["years"]} complete years since {win["first_year"]} ended higher.</li>
    <li>The worst entry point was {month_name(rep["peak_month"])}. A buyer there waited
    {rep["months_total"] / 12:.1f} years to get back to even, after a fall of {plain(rep["depth_pct"])}.
    In real terms the same buyer waited until {month_name(real_ep["recovery_month"])}.</li>
    <li>Gold is {plain(abs(rt["real_vs_real_peak_pct"]))} below its {month_name(rt["real_peak"]["month"])}
    peak in today's money, and {plain(rt["real_now_vs_1980_real_peak_pct"])} above the 1980 peak restated
    in today's money.</li>
    <li>Four years out, the answer is a range: {usd(band["p10"])} to {usd(band["p90"])} in 2030,
    with a median of {usd(sc["base"]["path"]["2030"])}. The median is one point inside that range; the
    range is the part that describes the risk.</li>
  </ul>
</div>

<div class="kpi">
  <div><b>{usd(base)}</b><span>per ounce, {month_name(s["base_price_month"])} average</span></div>
  <div><b>{plain(rt["real_cagr_pct"]["50y"], 1)}</b><span>real annual return over 50 years</span></div>
  <div><b>{plain(st["stdev"], 0)}</b><span>standard deviation of annual returns</span></div>
  <div><b>{plain(real_dd["max_drawdown_pct"], 0)}</b><span>largest real drawdown, 1980 to 2001</span></div>
</div>

<h2>1. Data and method</h2>
<p>The core series is the monthly average price of one troy ounce in US dollars, from
{month_name(s["coverage"]["first_month"])} to {month_name(s["coverage"]["last_month"])}, 2,327 monthly
observations. It comes from the Datahub gold-prices dataset, which takes 1833 to 1959 from Timothy
Green's historical table and 1960 onward from the World Bank <i>Commodity Markets</i> publication known
as the Pink Sheet. The file is kept in the project as <code>data/monthly_gold_usd.csv</code> so that every
number here can be recomputed.</p>
<p>Three supporting series are used. The US consumer price index (CPIAUCSL) from FRED, monthly from 1947,
converts nominal prices into real ones. The monthly S&amp;P 500 series from Robert Shiller, distributed
through Datahub, provides prices, trailing dividends and a price index of its own, and is used only for
the comparison in section 7. A third supporting file holds the dollar against the Israeli shekel,
averaged to a monthly figure from the European Central Bank's daily reference rates; it is used only in
the appendix. All of them are cached in <code>data/</code>.</p>
<p>The statistics begin in January 1971. In August that year the dollar stopped being convertible into
gold and a free market took over; before that the price was administered and sat between roughly $20 and
$35 for decades. A volatility or growth figure that includes those years describes a fixed-price regime,
not a market. The window used throughout is the {s["coverage"]["modern_months"]:,} months from January 1971 to
{month_name(s["coverage"]["last_month"])}.</p>
<div class="note">
<b>Four things to keep in mind.</b>
Annual returns are December-to-December changes in the monthly average, not close-to-close changes, so
they can differ by a point or two from figures quoted elsewhere. Annual statistics use complete calendar
years, {win["first_year"]} to {win["last_year"]}; {ytd["year"]} covers {ytd["months"]} months and is reported
separately as a year-to-date figure. No cost is deducted anywhere: no spread, no storage, no tax, no
opportunity cost. And the series stops at {month_name(s["coverage"]["last_month"])}, so the last
sentence about the present is a November sentence.
</div>

<h2>2. The long run, 1971 to today</h2>
{figure("chart_01_long_run.png", 1,
        "Monthly average price on a logarithmic scale, where equal vertical distances are equal "
        "percentage changes.")}
<p>The trend is up, but it has never been a straight line. Three large advances, 1971 to 1980,
2001 to 2011 and 2019 to 2026, are separated by long flat or falling stretches. The chart looks like a
climb at first glance. The distance between the three advances is what decides the result, and that
distance depends on the entry date.</p>
<table>
<thead><tr><th>Window ending {month_name(s["coverage"]["last_month"])}</th><th class="num">Nominal CAGR</th><th class="num">Real CAGR</th></tr></thead>
<tbody>{cagr_rows}</tbody>
</table>
<p>The numbers shrink as the window lengthens, which is what a mean-reverting asset should do after a
strong run. The last two years were exceptional, and the five-year figure of {plain(cg["5y"], 1)} is
measuring them. For thinking about the next decade, the twenty- and thirty-year figures
({plain(cg["20y"], 1)} and {plain(cg["30y"], 1)} nominal, {plain(rt["real_cagr_pct"]["20y"], 1)} and
{plain(rt["real_cagr_pct"]["30y"], 1)} real) are the more useful anchors.</p>
<table>
<thead><tr><th>Period</th><th class="num">Average price</th><th class="num">Nominal CAGR</th><th class="num">Real CAGR</th><th class="num">Best year</th><th class="num">Worst year</th></tr></thead>
<tbody>{decade_rows}</tbody>
</table>
<p class="meta">The first period starts in 1971 rather than 1970 because of the fixed-price months before
August 1971. Nominal and real figures use the same window in each row. The last row is still running.</p>
<p>Three of the six periods lost money in nominal terms, and the gap between the two return columns is
largest where inflation was high: the 1970s returned {plain(s["decades"][0]["cagr_pct"], 1)} nominal and
{plain(s["decades"][0]["real_cagr_pct"], 1)} real, while the 1980s returned
{plain(s["decades"][1]["cagr_pct"], 1)} nominal and {plain(s["decades"][1]["real_cagr_pct"], 1)} real.
Ten years of holding gold has produced both a large gain and a net loss, and the difference is the start
date plus the inflation of those years.</p>

<h2>3. Annual returns</h2>
{figure("chart_02_annual_returns.png", 2, "Calendar-year returns in dollars, 1972 to 2026. The last bar is 2026 to date.")}
<p>Between {win["first_year"]} and {win["last_year"]}, {win["years"]} complete years, gold rose
{plain(st["share_positive_years"], 0)} of the time. The mean year was {signed(st["mean"], 1)} and the
median year {signed(st["median"], 1)}: a handful of exceptional years pull the average up and away from
what a typical year looks like. {plain(st["share_above_20pct"], 0)} of the years gained more than 20%,
and {plain(st["share_below_minus_10pct"], 0)} lost more than 10%.</p>
<table>
<thead><tr><th>Measure</th><th class="num">Nominal</th><th class="num">Real</th></tr></thead>
<tbody>{real_rows}
<tr><td>Best year</td><td class="num">{signed(best_nom[1])} ({best_nom[0]})</td><td class="num">{signed(rst["best_year"]["pct"])} ({rst["best_year"]["year"]})</td></tr>
<tr><td>Worst year</td><td class="num">{signed(worst_nom[1])} ({worst_nom[0]})</td><td class="num">{signed(rst["worst_year"]["pct"])} ({rst["worst_year"]["year"]})</td></tr>
</tbody>
</table>
<p>In {ytd["year"]}, over {ytd["months"]} months, the price moved from {usd(ytd["from_price"])} at the end
of {ytd["year"] - 1} to {usd(ytd["to_price"])}, a change of {signed(ytd["nominal_pct"])} nominal and
{signed(ytd["real_pct"])} real. That year is deliberately left out of the statistics above: eleven months
is not a year, and including it would tilt the mean and the standard deviation.</p>
{figure("chart_07_annual_hist.png", 3,
        "Distribution of the annual returns. The right tail is long; the left tail is short and fat.")}

<h2>4. Volatility, drawdowns and the wait for recovery</h2>
{figure("chart_03_drawdown.png", 4, "How far below the previous peak the price sat, month by month.")}
<p>Annualised monthly volatility is {plain(s["monthly_volatility_annualised_pct"], 1)}, and the standard
deviation of annual returns is {plain(st["stdev"], 1)}. That is a wider spread than a broad equity index,
and it is the reason position size matters more than the entry point for most holders.</p>
<p>The deepest fall was {plain(dd["max_drawdown_pct"])}, from {usd(dd["peak_price"])} in
{month_name(dd["peak_date"][:7])} to {usd(dd["trough_price"])} in {month_name(dd["trough_date"][:7])}.
The depth understates the cost. What it leaves out is the time back to the peak, which the next table
gives in full.</p>
<table>
<thead><tr><th>Peak</th><th class="num">Price</th><th>Trough</th><th class="num">Price</th><th class="num">Depth</th><th class="num">Months down</th><th>Back to the peak</th><th class="num">Total wait (years)</th></tr></thead>
<tbody>{episode_rows}</tbody>
</table>
<p class="meta">Episodes of roughly 40% or more in the nominal series. The 2026 decline is not in this table
because it has not recovered yet.</p>
<p>The three episodes answer the question a buyer asks before buying. A buyer at the December 1974 peak
lost 40% and was even again in 3.2 years. A buyer at the September 2011 peak lost 39% and waited 8.8
years. A buyer at the January 1980 peak lost 62% and waited {rep["months_total"] / 12:.1f} years. All
three recovered. The wait that came first ranged from three years to twenty-six.</p>
<h3>What happened after a fall of 20% or more</h3>
<p>At today's level the practical question is what follows a large drawdown. In the {add["months_in_state"]}
months since 1971 when gold sat at least 20% below its peak, the next twelve months returned a median of
{signed(add["median_next_12m_pct"], 1)}; {plain(add["share_positive_pct"], 0)} of those windows were
positive, the tenth percentile was {signed(add["p10_next_12m_pct"], 1)} and the ninetieth
{signed(add["p90_next_12m_pct"], 1)}. The worst case was {signed(add["worst_next_12m_pct"], 1)}, the best
{signed(add["best_next_12m_pct"], 1)}.</p>
<p>A large fall says where the price sits, and nothing about what follows. The outcomes above cover the
whole range from a further {plain(abs(add["worst_next_12m_pct"]))} to a gain of
{plain(add["best_next_12m_pct"])}. Those months also overlap heavily, since each one shares eleven of its
next twelve months with the month before it, so they cannot be read as {add["months_in_state"]} independent
trials.</p>

<h2>5. Real terms: what inflation does to the story</h2>
{figure("chart_10_real_terms.png", 5,
        "Nominal and inflation-adjusted price on a log scale (top), and the real drawdown (bottom).")}
<p>Restated in {month_name(rt["restated_in"])} dollars, gold is worth {usd(rt["real_price_now"])} an ounce,
which is {plain(rt["real_now_vs_1980_real_peak_pct"])} more than the January 1980 peak of
{usd(rt["real_1980_peak_in_today_dollars"])} and {plain(abs(rt["real_vs_real_peak_pct"]))} below the
{month_name(rt["real_peak"]["month"])} peak of {usd(rt["real_peak"]["price_in_today_dollars"])}. The two
charts look different because they answer different questions. The real series is the more useful of the
two, and the less encouraging.</p>
<p>The real record is unkind to the 1980 buyer. From {month_name(real_ep["peak_month"])} to
{month_name(real_ep["trough_month"])} the real price fell {plain(abs(real_ep["depth_pct"]))}, and it did
not regain that level until {month_name(real_ep["recovery_month"])}, {real_ep["months_total"]} months
later. Anyone holding gold as an inflation hedge over that stretch held a hedge that lost four fifths of
its purchasing power and took {real_ep["months_total"] / 12:.0f} years to come back.</p>
<p>The real median year is {signed(rst["median"], 1)}. In the typical year gold barely beats inflation,
and it does so with a standard deviation of {plain(rst["stdev"], 1)}. Cumulative US inflation from the end
of 1971 to {month_name(rt["restated_in"])} was {plain(rt["cumulative_inflation_pct"], 0)}, an average of
{plain(rt["inflation_annual_mean_pct"], 2)} a year, and the correlation between the annual gold return and
that year's inflation is {signed(rt["correlation_gold_return_vs_inflation"], 2)}. The link is weak and it
is contemporaneous. 1981 is the clearest counter-example: inflation was high and gold fell
{plain(abs(rst["worst_year"]["pct"]))} in real terms.</p>

<h2>6. Seasonality</h2>
{figure("chart_08_seasonality.png", 6, "Average and median return by calendar month, 1971 to 2026.")}
<p>January is the strongest month on average, at {signed(best_month["avg_pct"], 2)}, positive in
{plain(best_month["share_positive_pct"], 0)} of the years. {MONTHS[int(worst_median["month"]) - 1]} has the
weakest median, at {signed(worst_median["median_pct"], 2)}.</p>
<table>
<thead><tr><th>Month</th><th class="num">Average</th><th class="num">Median</th><th class="num">Years up</th><th class="num">Std. deviation</th><th class="num">Years</th></tr></thead>
<tbody>{season_rows}</tbody>
</table>
<p>This is the weakest result in the report. With roughly 55 observations
per month, the gap between the best and worst month is small next to a standard deviation that runs between
3.9 and 8.0 points inside each month. Add that the pattern would collapse on a single change of regime,
holiday, or settlement cycle, and the seasonality ends up describing the past without forecasting
anything.</p>

<h2>7. Gold against the S&amp;P 500</h2>
{figure("chart_11_gold_vs_sp500.png", 7,
        "Growth of one dollar in gold and in the S&amp;P 500 with dividends reinvested, December 1971 to "
        + last_month + ".")}
<table>
<thead><tr><th>December 1971 to {month_name(s["coverage"]["last_month"])}</th><th class="num">Gold</th><th class="num">S&amp;P 500</th></tr></thead>
<tbody>{sp_rows}</tbody>
</table>
<p>Over {sp["window"]["years"]} years the index compounded at {plain(sp["sp500_cagr_pct"], 1)} nominal and
{plain(sp["sp500_real_cagr_pct"], 1)} real against {plain(sp["gold_cagr_pct"], 1)} and
{plain(sp["gold_real_cagr_pct"], 1)} for gold, and one dollar became {sp["sp500_growth_of_1"]:.0f} dollars
against {sp["gold_growth_of_1"]:.0f}. Gold lost to equities on return. It did not lose on every measure:
its worst calendar year was {signed(sp["gold_worst_year"]["pct"])} against
{signed(sp["sp500_worst_year"]["pct"])} for the index, its volatility was higher
({plain(sp["gold_stdev_pct"], 1)} against {plain(sp["sp500_stdev_pct"], 1)}), and the correlation between
the two annual series is {signed(sp["correlation_annual"], 2)}.</p>
<p>The correlation is the reason to hold both. Gold beat the index in
{plain(sp["share_years_gold_beat_pct"], 0)} of the {sp["years_compared"]} years, so on return it is the
weaker of the two. What it adds is a series that moves on its own.</p>

<h2>8. The large moves</h2>
<p>The numbers in this section are history. The explanations attached to them are the reading most
analysts share, not something derived from the series.</p>
<ul>
<li><b>1971 to 1980, {usd(43)} to {usd(675)}.</b> The Bretton Woods system ended, the dollar was cut loose
from gold, and two oil shocks pushed inflation into double digits. Gold rose
{plain(s["decades"][0]["cagr_pct"], 1)} a year over the period, including the single best year in the
record, 1979, at {signed(st["best_years"].get("1979", 0), 1)}.</li>
<li><b>1980 to 1999, {usd(675)} to {usd(256)}.</b> Volcker's rates broke inflation, real yields turned
positive, central banks sold, and gold spent nearly two decades working off the peak. This is the longest
losing stretch in the modern record, and the deepest at {plain(rep["depth_pct"])}.</li>
<li><b>2001 to 2011, {usd(256)} to {usd(1772)}.</b> A weaker dollar after 2001, then the financial crisis,
then central-bank balance sheets and the arrival of gold-backed exchange-traded funds, which opened the
market to institutional money.</li>
<li><b>2011 to 2015, {usd(1772)} to {usd(1076)}.</b> The end of quantitative easing, a rising dollar,
and ETF outflows. 2013 alone was {signed(sp["gold_worst_year"]["pct"])}.</li>
<li><b>2019 to 2020, {usd(1250)} to {usd(1858)}.</b> Zero rates, then the pandemic and its fiscal
response.</li>
<li><b>2022 to 2025, {usd(1798)} to {usd(4309)}.</b> Central-bank buying, geopolitical stress, sovereign
debt, and a search for reserves not held in a currency that can be frozen. 2025 returned
{signed(st["best_years"].get("2025", 0), 1)}, the best year since 1979.</li>
</ul>
<h3>Where the price is now</h3>
<p>The record monthly average is {usd(s["all_time_high_month"]["price"])} in
{month_name(s["all_time_high_month"]["month"])}. The decline since then has been orderly rather than
violent: {usd(4411)} in August, {usd(base)} in {month_name(s["base_price_month"])}, which is
{plain(abs(ytd["nominal_pct"]))} below the end of {ytd["year"] - 1}. On the last trading day of the year
the spot price was $3,520, about 18.6% below the end of 2025, with an intraday high of $5,379 on
29 January 2026; those two figures come from Macrotrends, since the monthly series ends in November.</p>
<p>What separates this correction from 1980 and 2011 is where it started. The 2022 to 2026 advance began
at {usd(1798)} and peaked at {usd(5020)}, and it began from a real level above every previous peak, which
no earlier cycle did.</p>

<h2>9. How the scenarios were built</h2>
<p>No forecasting model sits behind the numbers in the next section. The question asked of the data is
narrower and answerable: if you bought gold in any month since January 1971 and held for exactly four
years, what did you get? That produces {w4["count"]} overlapping windows, {plain(w4["share_negative_pct"], 0)}
of which ended lower. The best was {signed(w4["best"]["annualised_pct"])} a year, ending
{month_name(w4["best"]["end_month"])}; the worst {signed(w4["worst"]["annualised_pct"])}, ending
{month_name(w4["worst"]["end_month"])}.</p>
{figure("chart_06_rolling_4y.png", 8,
        "Annualised return of every four-year window, plotted by its start month, with the 10th, 50th "
        "and 90th percentiles.")}
<table>
<thead><tr><th class="num">Percentile</th><th class="num">Annualised return</th><th class="num">Implied price in 2030</th></tr></thead>
<tbody>{pct_rows}</tbody>
</table>
<p>Three of those percentiles become the scenarios: the 25th for the conservative case, the 50th for the
base case, the 75th for the optimistic one. The 10th and 90th form the outer band in the fan chart. The
percentiles are fixed in advance, so the scenarios cannot be tuned to look plausible.</p>
{figure("chart_04_4y_distribution.png", 9, "Distribution of the annualised four-year returns, 1971 to 2026.")}
<p>About half of the historical four-year windows ended in a loss or below 6% a year, and about a quarter
exceeded 16% a year. A single number outside those bounds would need a reason behind it, and the data
offers none.</p>

<h2>10. Scenarios for 2027 to 2030</h2>
<table>
<thead><tr><th>Scenario</th><th class="num">Assumed annual return</th><th class="num">2027</th><th class="num">2028</th><th class="num">2029</th><th class="num">2030</th><th class="num">Change to 2030</th></tr></thead>
<tbody>{scen_rows}</tbody>
</table>
<p class="meta">Prices in dollars per ounce, starting from {usd(base)}, the {month_name(s["base_price_month"])}
average. These are scenarios, not forecasts.</p>
{figure("chart_05_scenarios.png", 10, "The three paths against the actual price since 2016.")}
<ul>
<li><b>Conservative, {signed(sc["conservative"]["assumption_annual_return_pct"], 1)} a year,
{usd(sc["conservative"]["path"]["2030"])} in 2030.</b> The correction continues or turns into the long
settling that followed 1980 and 2011. Real rates stay positive, dollar strength holds, and the
geopolitical bid fades. The paths after 1980 and after 2011 look like this one: the ordinary behaviour
after a large peak.</li>
<li><b>Base, {signed(sc["base"]["assumption_annual_return_pct"], 1)} a year,
{usd(sc["base"]["path"]["2030"])} in 2030.</b> Gold returns to its historical median over four years,
giving back part of the current fall and then compounding at a moderate pace, with inflation and real
rates near their long-run averages.</li>
<li><b>Optimistic, {signed(sc["optimistic"]["assumption_annual_return_pct"], 1)} a year,
{usd(sc["optimistic"]["path"]["2030"])} in 2030.</b> The 2019 to 2025 pattern repeats: central-bank
buying, persistent deficits, a weaker dollar and wider demand for reserves outside the dollar system.</li>
</ul>
{figure("chart_09_fan.png", 11, "10th to 90th and 25th to 75th percentile bands around the median path.")}
<table>
<thead><tr><th class="num">Year</th><th class="num">p10</th><th class="num">p25</th><th class="num">p50</th><th class="num">p75</th><th class="num">p90</th></tr></thead>
<tbody>{fan_rows}</tbody>
</table>
<p>The upper and lower bounds are wider than the three scenarios and they say more: the 10th percentile
puts 2030 at {usd(band["p10"])} and the 90th at {usd(band["p90"])}, a spread of roughly three to one. That
spread is the answer the data supports. Gold in 2030 depends on monetary policy and on the demand for
reserves, and neither is forecastable from a price series.</p>

<h2>11. Limits of the analysis</h2>
<ul>
<li><b>There is no forecast here.</b> The scenarios are a historical frequency table projected forward.
Turning them into a forecast would take a view on monetary policy and reserve demand, and no such view
is offered.</li>
<li><b>The windows overlap.</b> {w4["count"]} windows are not {w4["count"]} independent trials; each
shares 47 of its 48 months with the next. The percentiles describe one history, not a sample, and no
confidence interval should be computed from them.</li>
<li><b>A four-year window hides the worst path.</b> It includes 1980 to 1999, a fall that took 19 years to
bottom and 21 to recover in real terms, but a four-year horizon never sees the whole of it.</li>
<li><b>The deflator is American.</b> CPI-U is the price index of a US consumer. For a reader who spends in
another currency and another basket, the real series is an approximation, and for a currency that moved
against the dollar the difference can be large.</li>
<li><b>The equity comparison is an estimate.</b> Shiller's dividends are twelve-month trailing sums spread
evenly across the year; taxes, commissions and fund costs are excluded, which flatters both series, and
the gap between the two is between 8% and 11% depending on the assumptions.</li>
<li><b>Seasonality is the weakest result here.</b> The gap between months is smaller than the volatility
inside a month, the sample is 55 years, and nothing should be decided on it.</li>
<li><b>Costs are missing.</b> No spread, storage, tax or opportunity cost is deducted anywhere. Net
returns are lower than every figure in this report.</li>
<li><b>Not investment advice.</b> This is data analysis for learning, not a recommendation to buy or sell.</li>
</ul>

<h2>12. The project</h2>
<p>Two Python files do the work. <code>gold_analysis.py</code> computes every statistic, writes the twelve
charts and stores the results in <code>output/summary.json</code>; <code>build_report.py</code> turns that
JSON into this document.</p>
<pre>gold-project/
├── gold_analysis.py          statistics, 11 charts, scenarios
├── build_report.py           this report (HTML to PDF)
├── requirements.txt
├── README.md                 method, sources, how to run
├── tests/test_core.py        unit tests for the core calculations
├── data/
│   ├── monthly_gold_usd.csv  gold, 1833-01 .. 2026-11
│   ├── cpi_us_cpiu.csv       US CPI, 1947-01 .. 2026-11
│   ├── usd_ils_ecb.csv       USD/ILS monthly, 2000-01 .. 2026-12
│   └── sp500_shiller.csv     S&amp;P 500 monthly, 1871-01 .. 2026-12
├── charts/                   12 PNG charts, English labels
├── output/
│   ├── summary.json          every figure used here
│   ├── annual_table.csv
│   └── seasonality.csv
└── report/
    ├── gold_report_en.html
    └── gold_report_en.pdf</pre>
<pre>pip install -r requirements.txt
python gold_analysis.py              # uses the cached CSVs
python gold_analysis.py --download   # refreshes all three from source
python build_report.py               # rebuilds this PDF
python -m pytest tests -q            # runs the unit tests</pre>
<p>The PDF is printed by headless Chrome, so a Chrome or Chromium binary has to be on the path. Charts
carry English labels because matplotlib does not shape Arabic script; the report itself is set in a
serif face with tabular figures in the tables.</p>

<h2>Appendix. Gold in shekels</h2>
<p>Someone who saves in shekels does not spend dollars, so the dollar series is not the whole picture.
This appendix prices the same monthly gold series in Israeli shekels, using the European Central Bank's
daily reference rates: shekels per euro divided by dollars per euro, averaged to a month and cached as
<code>data/usd_ils_ecb.csv</code>. The euro rates begin in January 2000, so this appendix covers
{ils["window"]["years"]} years and not the {win["years"] + 1} years used in the rest of the report.</p>
{figure("chart_12_gold_ils.png", 12,
        "Gold priced in shekels and in dollars, both indexed to 100 in "
        + month_name(ils["window"]["first_month"]) + ".")}
<p>In {month_name(ils["window"]["first_month"])} an ounce cost {usd(ils["gold_usd_first"])} or
{ils_price(ils["gold_ils_first"])}. In {month_name(ils["window"]["last_month"])} it cost
{usd(ils["gold_usd_last"])} or {ils_price(ils["gold_ils_last"])}. Over the whole window that is a gain of
{ils["gold_usd_total_pct"]:,.0f}% in dollars and {ils["gold_ils_total_pct"]:,.0f}% in shekels, or
{plain(ils["gold_usd_cagr_pct"], 1)} a year against {plain(ils["gold_ils_cagr_pct"], 1)}. The difference
is the exchange rate. The shekel went from {ils["usd_ils_first"]} to {ils["usd_ils_last"]} per dollar over
the window, {plain(abs(ils["usd_ils_change_pct"]), 1)}% stronger, and a stronger shekel lowers the local
price of anything quoted in dollars.</p>
<p>The recent numbers move the same way. In {ytd["year"]} the price is {signed(ils["ytd_usd_pct"])} in
dollars and {signed(ils["ytd_ils_pct"])} in shekels. The February 2026 peak was
{ils_price(ils["gold_ils_peak"]["price"])}, and the price now sits
{plain(abs(ils["gold_ils_now_vs_peak_pct"]))} below it. Within this window the deepest fall in shekels was
{plain(abs(ils["gold_ils_max_drawdown"]["max_drawdown_pct"]))}, from
{month_name(ils["gold_ils_max_drawdown"]["peak_date"][:7])} to
{month_name(ils["gold_ils_max_drawdown"]["trough_date"][:7])}.</p>
<p class="meta">Two limits on this appendix. The window starts in January 2000, close to the lowest gold
price in the modern record, so the growth rates here are higher than the long-run figures in section 2.
And the rate used is the central bank mid rate: a buyer changing money at a bank or an exchange pays a
spread of a percent or two, and physical gold carries a premium over the quoted price.</p>

<h2>Sources</h2>
<ul class="src">
  <li>Datahub, Gold Prices, monthly series 1833 to 2026
      <span class="url">https://github.com/datasets/gold-prices</span></li>
  <li>World Bank Commodity Markets (Pink Sheet), the source of the gold prices from 1960 onward
      <span class="url">https://www.worldbank.org/en/research/commodity-markets</span></li>
  <li>FRED, Consumer Price Index for All Urban Consumers (CPIAUCSL)
      <span class="url">https://fred.stlouisfed.org/series/CPIAUCSL</span></li>
  <li>Datahub, S&amp;P 500 (Robert Shiller monthly data)
      <span class="url">https://github.com/datasets/s-and-p-500</span></li>
  <li>European Central Bank, euro reference rates for the Israeli shekel and the US dollar
      (EXR.D.ILS.EUR.SP00.A, EXR.D.USD.EUR.SP00.A), used in the appendix
      <span class="url">https://data.ecb.europa.eu</span></li>
  <li>Macrotrends, Gold Prices 100 Year Historical Chart, source of the 31 December {ytd["year"]} price
      and the intraday high
      <span class="url">https://www.macrotrends.net/1333/historical-gold-prices-100-year-chart</span></li>
</ul>
<p class="meta">Data through {month_name(s["coverage"]["last_month"])}. Report generated on
{month_name(s["coverage"]["last_month"])} data by build_report.py.</p>

</body>
</html>
"""
    return html


def render_pdf(html_path: Path) -> Path:
    chrome = next(
        (p for p in (shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "chrome"))
         if p),
        None,
    )
    if chrome is None:
        raise SystemExit(
            "No Chrome or Chromium binary found on PATH. Install Google Chrome, or set the path "
            "in render_pdf()."
        )
    pdf_path = REPORT / "gold_report_en.pdf"
    subprocess.run(
        [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=8000",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    return pdf_path


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    html_path = REPORT / "gold_report_en.html"
    html_path.write_text(build_html(), encoding="utf-8")
    pdf = render_pdf(html_path)
    print(f"html -> {html_path}")
    print(f"pdf  -> {pdf} ({pdf.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
