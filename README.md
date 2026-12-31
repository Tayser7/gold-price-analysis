# Gold, 1971-2026: history, and a 2027-2030 range

Monthly gold prices in US dollars per troy ounce from January 1833 to November 2026, with the code
behind an analysis of long-run returns, drawdowns, seasonality and a four-year range for 2027-2030.

The historical part is measurement. The forward part is a range built from that measurement. There is
no forecast in here and the code does not try to build one: the useful question about 2030 is not a
single number but how wide the plausible range is and what each end of it implies.

Every figure in the report is computed by `gold_analysis.py` from the three CSVs in `data/` and written
to `output/summary.json`. Nothing in the PDF is typed by hand.

![Gold price, 1971-2026, log scale](charts/chart_01_long_run.png)

## Data

| Series | Source | Coverage | Used for |
| --- | --- | --- | --- |
| Gold, USD/oz, monthly average | [Datahub gold-prices](https://github.com/datasets/gold-prices) | 1833-01 to 2026-11, 2,327 months | the analysis |
| US CPI-U, all items (`CPIAUCSL`) | [FRED](https://fred.stlouisfed.org/series/CPIAUCSL) | 1947-01 to 2026-11 | deflating to November 2026 dollars |
| S&P 500, monthly, Shiller | [Datahub s-and-p-500](https://github.com/datasets/s-and-p-500) | 1871-01 to 2026-12 | the comparison in the report |

The Datahub gold file is itself assembled from two sources: Timothy Green's historical table for
1833-1959, and the World Bank *Commodity Markets* (Pink Sheet) from 1960 onward. The two halves have
different characters. Pre-1960 figures are historian-reconstructed reference prices; post-1960 figures are
surveyed market prices. That discontinuity is one reason the statistics start in 1971.

Two numbers in the report come from outside these files: the 31 December 2026 spot price of $3,520 and
the intraday high of $5,379 on 29 January 2026, both from
[Macrotrends](https://www.macrotrends.net/1333/historical-gold-prices-100-year-chart), because the monthly
series stops at November.

## Method

**Start at 1971.** August 1971 is when the dollar stopped being convertible into gold and a free market
took over. Before that the price was administered, sitting between roughly $20 and $35 for decades.
Feeding those years into a volatility or growth calculation describes a fixed-price regime, not a market,
so every statistic begins in January 1971.

**Annual returns** are December-to-December changes in the monthly average price. Averages damp the
intra-month extremes, so a year here can differ by a point or two from close-to-close figures quoted
elsewhere. Annual statistics use complete calendar years only, 1972 to 2025;
2026 covers 11 months and is reported separately as a year-to-date figure
(-11.3% nominal, -14.3% real) so a partial year cannot tilt the mean
or the standard deviation.

**Real terms** divide the nominal series by CPI-U and restate everything in November 2026
dollars. Real CAGR uses the deflated series. For gold the two answers differ more than for most assets:
the nominal record reads as a steady climb, while the real record is flat for two decades at a time.

**Drawdowns** are measured against the running peak of the monthly series, and an episode runs from the
peak to the month the price first regains it, so it captures depth and the wait together. Three episodes
are 40% or deeper nominally. The real-terms series has one much larger: peak January 1980,
trough April 2001 at -83%, and the 1980 buyer back to even
only in February 2025, 541 months later.

**The four-year window is the unit the projection rests on.** For every start month from January 1971 to
November 2022, take the annualised return over the following 48 months. That gives 623
overlapping windows, and their percentiles become the scenario assumptions:

| Percentile | Annualised return | Implied price in 2030 |
| --- | --- | --- |
| p5 | -8.2% | $2,718 |
| p10 | -6.8% | $2,879 |
| p25 | -1.1% | $3,652 |
| p50 | +6.0% | $4,825 |
| p75 | +16.4% | $7,004 |
| p90 | +23.2% | $8,817 |
| p95 | +31.1% | $11,272 |

The three scenarios apply p25, p50 and p75 to the November 2026 price of $3,821:
conservative -1.12%/yr, base
+6.00%/yr, optimistic
+16.36%/yr. The fan chart uses p10-p90 and p25-p75 as
bands around the median.

The windows overlap heavily, which is worth stating plainly: 623 windows are not
623 independent four-year periods, they are one history described from many starting points.
Consecutive windows share 47 of their 48 months. That is fine for showing the spread of outcomes a buyer
could have met, and it is not a sample you can put a confidence interval around.

**Seasonality** is the average and median return by calendar month, with the share of positive months and
the dispersion inside each month. With about 55 observations per month the differences between months are
small next to the noise, and the report says so instead of dressing them up as a trading rule.

**The S&P 500 comparison** uses Shiller's monthly series with dividends reinvested, real returns computed
from the CPI column in the same file, and the same complete years on both sides so the volatility figures
describe an identical window.

**After a 20% drop.** For every month where gold sat 20% or more below its running peak
(401 months), what did the next twelve months return? Median
+0.6%, 52% positive, p10
-13.7%, p90 +24.3%. Buying weakness has not been a
reliable one-year trade.

## What the numbers say

- Nominal CAGR of 8.5% since 1971, 9.4% over 20 years and 8.0% over 30;
  in real terms 6.7% and 5.3%. The five-year
  figure of 16.0% is one wave, not a long-run rate.
- Average year +11.5%, median year +5.1%: a handful of huge years carry the
  average. In real terms the median year is +3.1%, barely above inflation.
- Worst nominal drawdown -62% (1980-01 to 1999-07, back
  to the peak in 2006-05, 26.3 years in total). In real terms
  -83%, and the 1980 buyer waited until 2025-02.
- Today's price is -26% below the February 2026 peak in
  real terms and +31% above the 1980 real peak.
- Against the S&P 500 over the same window: 8.5% vs 11.1%
  nominal, 4.4% vs 6.9% real, annual volatility
  26.2% vs 16.8%. Gold beat the index in
  44% of 54 years; the correlation between the two
  is -0.17, which is the reason to hold both rather than one.
- The 1970s returned 32.1% a year nominal and 22.7% real; the 1980s
  returned -4.9% nominal and -9.4% real. Ten years of holding gold has
  produced both a large gain and a net loss.
- Scenarios for 2030: $3,652 conservative,
  $4,825 base, $7,004 optimistic, with the
  p10-p90 band at $2,879-$8,817.

![Gold nominal against inflation-adjusted price](charts/chart_10_real_terms.png)

## Charts

Eleven figures, generated by `gold_analysis.py` into `charts/`, English labels, sized for print.

| File | What it shows |
| --- | --- |
| `chart_01_long_run.png` | monthly price 1971-2026, log scale |
| `chart_02_annual_returns.png` | calendar-year returns, nominal |
| `chart_03_drawdown.png` | percentage below the previous nominal peak |
| `chart_04_4y_distribution.png` | histogram of annualised 4-year returns |
| `chart_05_scenarios.png` | the three scenario paths against recent history |
| `chart_06_rolling_4y.png` | annualised 4-year return by start month, with p10/p50/p90 |
| `chart_07_annual_hist.png` | distribution of annual returns |
| `chart_08_seasonality.png` | average and median return by month |
| `chart_09_fan.png` | scenario fan, p10-p90 and p25-p75 |
| `chart_10_real_terms.png` | nominal vs real price, plus the real drawdown |
| `chart_11_gold_vs_sp500.png` | growth of $1 in gold and in the S&P 500 |

![Scenario fan, 2027-2030](charts/chart_09_fan.png)

## Outputs

- `output/summary.json`: every computed figure, keyed by name. The report reads nothing else.
- `output/annual_table.csv`: one row per year, average price, nominal return, real return.
- `output/seasonality.csv`: the monthly table.
- `report/gold_report_en.pdf`: the report, 16 pages, built from `build_report.py`.

## Running it

```bash
pip install -r requirements.txt
python gold_analysis.py              # uses the CSVs already in data/
python gold_analysis.py --download   # refreshes all three from source first
python build_report.py               # writes report/gold_report_en.html and .pdf
python -m pytest tests -q            # runs the unit tests
```

`build_report.py` renders the HTML to PDF through headless Chrome
(`--headless=new --print-to-pdf`), so a Chrome or Chromium binary has to be on the path; the script looks
for `google-chrome`, `chromium` or `chrome` with `shutil.which`. Charts use matplotlib's default fonts.

The tests cover the calculations the report leans on: `cagr`, `deflate`, `max_drawdown`,
`rolling_4y_returns`, `complete_years` and `after_deep_drawdown`.

## Limitations

- Monthly averages, not daily closes. Deep intra-month moves are damped.
- CPI deflation uses US consumer prices. For a reader whose spending is in another currency and another
  inflation basket, the real series is an approximation.
- No costs anywhere: no spread, no storage, no taxes, no opportunity cost. Net returns are lower than
  every figure here.
- 2026 is partial, and the last two years were extreme, which inflates any short-window statistic.
- The 2027-2030 range describes the spread of past four-year outcomes. It is not a probability statement
  about the future, and the future can land outside the historical range. The last two years already did.
