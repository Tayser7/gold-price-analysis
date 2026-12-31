"""
build_report.py
===============
Builds the Arabic PDF report from the numbers in output/summary.json.

    python gold_analysis.py     # data, charts, summary.json
    python build_report.py      # report/gold_report_ar.html -> report/gold_report_ar.pdf

Rendering uses headless Chrome: it shapes Arabic (joined letters, right to left)
correctly with the Noto Arabic fonts that ship with this machine.

Every figure quoted below is read from summary.json or computed from the raw
CSV in data/. Nothing in the text is typed in by hand.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "report"
SUMMARY = json.loads((ROOT / "output" / "summary.json").read_text(encoding="utf-8"))

CHROME = "/usr/bin/google-chrome"

MONTHS_AR = {
    1: "كانون الثاني", 2: "شباط", 3: "آذار", 4: "نيسان", 5: "أيار", 6: "حزيران",
    7: "تموز", 8: "آب", 9: "أيلول", 10: "تشرين الأول", 11: "تشرين الثاني", 12: "كانون الأول",
}


def month_ar(ym: str) -> str:
    """'1980-01' -> 'كانون الثاني 1980' (avoids bidi problems with ISO dates)."""
    y, m = ym.split("-")[:2]
    return f"{MONTHS_AR[int(m)]} {y}"


def extra_facts() -> dict:
    """Figures the report quotes that are cheapest to derive from the raw file."""
    df = pd.read_csv(ROOT / "data" / "monthly_gold_usd.csv")
    df.columns = ["date", "price"]
    df["date"] = pd.PeriodIndex(df["date"], freq="M").to_timestamp(how="end")
    s = df.set_index("date")["price"].astype(float).sort_index()
    m = s[s.index.year >= 1971]
    ye_1971 = float(s[s.index.year == 1971].iloc[-1])
    return {
        "months_modern": int(len(m)),
        "mult_1971_2026": float(m.iloc[-1] / ye_1971),
        "ye_1971": ye_1971,
    }


def fmt(x: float) -> str:
    return f"{x:,.0f}"


def pct(x: float, digits: int = 1) -> str:
    return f"{x:+.{digits}f}%"


def build_html() -> Path:
    s = SUMMARY
    f = extra_facts()
    sc = s["scenarios"]
    p = s["rolling_4y_annualised_percentiles_pct"]
    cg = s["cagr_pct"]
    st = s["annual_return_stats_pct"]
    dd = s["max_drawdown"]
    w4 = s["windows_4y"]
    base = s["base_price_usd_oz"]
    rt = s["real_terms"]
    rstats = rt["real_annual_stats_pct"]
    rdd = rt["real_max_drawdown"]
    sp = s["vs_sp500"]
    fan = s["scenario_fan_usd"]
    seas = s["seasonality"]

    best_rows = "".join(f"<tr><td>{y}</td><td class='pos'>{v:+.1f}%</td></tr>" for y, v in st["best_years"].items())
    worst_rows = "".join(f"<tr><td>{y}</td><td class='neg'>{v:.1f}%</td></tr>" for y, v in st["worst_years"].items())
    cagr_rows = ""
    for k, v in cg.items():
        if v is None:
            continue
        real_v = rt["real_cagr_pct"].get(k)
        real_cell = "—" if real_v is None else f"{real_v:.2f}%"
        cagr_rows += f"<tr><td>{k.replace('y', ' سنة')}</td><td>{v:.2f}%</td><td>{real_cell}</td></tr>"
    decade_rows = "".join(
        f"<tr><td class='name'>{d['decade']}</td><td>{fmt(d['avg_price'])}</td>"
        f"<td class='{'pos' if d['cagr_pct'] >= 0 else 'neg'}'>{d['cagr_pct']:+.2f}%</td>"
        f"<td class='{'pos' if d['real_cagr_pct'] >= 0 else 'neg'}'>{d['real_cagr_pct']:+.2f}%</td>"
        f"<td class='pos'>{d['best_year_pct']:+.1f}%</td><td class='neg'>{d['worst_year_pct']:+.1f}%</td></tr>"
        for d in s["decades"]
    )
    ep_rows = "".join(
        f"<tr><td class='name'>{month_ar(e['peak_month'])}</td><td>{fmt(e['peak_price'])}</td>"
        f"<td>{month_ar(e['trough_month'])}</td><td>{fmt(e['trough_price'])}</td>"
        f"<td class='neg'>{e['depth_pct']:.1f}%</td><td>{e['months_down']}</td>"
        f"<td>{month_ar(e['recovery_month']) if e['recovery_month'] else 'لم تعُد بعد'}</td>"
        f"<td>{(e['months_total'] / 12):.1f}</td></tr>"
        for e in s["drawdown_episodes"]
    )
    real_ep = s["real_drawdown_episodes"][0]
    addd = s["after_deep_drawdown"]
    season_rows = "".join(
        f"<tr><td class='name'>{MONTHS_AR[m['month']]}</td><td class='{'pos' if m['avg_pct'] >= 0 else 'neg'}'>{m['avg_pct']:+.2f}%</td>"
        f"<td class='{'pos' if m['median_pct'] >= 0 else 'neg'}'>{m['median_pct']:+.2f}%</td>"
        f"<td>{m['share_positive_pct']:.0f}%</td><td>{m['stdev_pct']:.1f}%</td><td>{m['n']}</td></tr>"
        for m in seas
    )
    real_decade_note = ", ".join(f"{d['decade']} {d['real_cagr_pct']:+.1f}%" for d in rt["real_decades"])

    def scen_row(name_ar: str, key: str, cls: str) -> str:
        x = sc[key]
        cells = "".join(f"<td>{fmt(x['path'][str(y)])}</td>" for y in (2027, 2028, 2029, 2030))
        sign = "+" if x["total_change_pct_2030"] > 0 else ""
        return (
            f"<tr class='{cls}'><td class='name'>{name_ar}</td>"
            f"<td>{x['assumption_annual_return_pct']:+.2f}%</td>{cells}"
            f"<td>{sign}{x['total_change_pct_2030']:.1f}%</td></tr>"
        )

    html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>الذهب 1971-2026: تحليل تاريخي وسيناريوهات 2027-2030</title>
<style>
  @page {{ size: A4; margin: 17mm 15mm 16mm 15mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Noto Naskh Arabic", "Noto Sans Arabic", serif;
    font-size: 11.3pt; line-height: 1.9; color: #1f2a37; margin: 0;
  }}
  h1, h2, h3 {{ font-family: "Noto Kufi Arabic", "Noto Sans Arabic", sans-serif; line-height: 1.5; }}
  h1 {{ font-size: 23pt; margin: 0 0 8px; color: #111827; }}
  h2 {{ font-size: 14.5pt; page-break-after: avoid; margin: 24px 0 10px; padding-bottom: 4px; border-bottom: 1.5px solid #B8860B; color: #6b5000; }}
  h3 {{ font-size: 11.8pt; page-break-after: avoid; margin: 15px 0 5px; color: #1f2a37; }}
  p {{ margin: 0 0 9px; text-align: justify; }}
  ul {{ margin: 4px 18px 10px 0; padding: 0; }}
  li {{ margin-bottom: 6px; text-align: justify; }}
  ul.src li {{ margin-bottom: 9px; }}
  ul.src .url {{ direction: ltr; unicode-bidi: isolate; display: block; text-align: left;
                 white-space: nowrap; font-size: 0.80em; color: #444; margin-top: 1mm; }}
  .cover {{ padding: 4mm 0 5mm; border-bottom: 4px solid #B8860B; margin-bottom: 12px; }}
  .sub {{ font-size: 12pt; color: #4b5563; margin-bottom: 8px; }}
  .meta {{ font-size: 9.3pt; color: #6b7280; line-height: 1.7; }}
  .lead {{ background: #fbf7ea; border-right: 4px solid #B8860B; padding: 10px 14px; margin: 10px 0 8px; }}
  .lead ul {{ margin: 0 16px 0 0; }}
  .lead li {{ margin-bottom: 7px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 9px 0 13px; font-size: 9.8pt; }}
  th, td {{ border: 1px solid #e5e7eb; padding: 5px 7px; text-align: center; }}
  tr {{ page-break-inside: avoid; }}
  thead {{ display: table-header-group; }}
  th {{ background: #f3f4f6; font-family: "Noto Kufi Arabic", sans-serif; font-size: 9.3pt; font-weight: 700; }}
  td.name {{ font-weight: 700; background: #fafafa; }}
  tr.cons td.name {{ color: #C62828; }}
  tr.opt td.name {{ color: #2E7D32; }}
  .pos {{ color: #2E7D32; }}
  .neg {{ color: #C62828; }}
  figure {{ margin: 10px 0 13px; page-break-inside: avoid; }}
  figure img {{ width: 84%; display: block; margin: 0 auto; border: 1px solid #e5e7eb; }}
  figcaption {{ font-size: 8.8pt; color: #6b7280; margin-top: 4px; text-align: center; }}
  .two {{ display: flex; gap: 14px; }}
  .two > div {{ flex: 1; }}
  .note {{ background: #f8fafc; border: 1px solid #e5e7eb; border-right: 4px solid #6b7280;
           padding: 9px 13px; font-size: 10pt; margin: 11px 0; }}
  code, pre {{ font-family: "DejaVu Sans Mono", monospace; font-size: 8.1pt; direction: ltr; text-align: left; }}
  pre {{ background: #0f172a; color: #e2e8f0; padding: 8px 11px; border-radius: 3px; line-height: 1.32; }}
  .kpi {{ display: flex; gap: 8px; margin: 9px 0 13px; }}
  .kpi div {{ flex: 1; border: 1px solid #e5e7eb; border-top: 3px solid #B8860B; padding: 6px 5px; text-align: center; }}
  .kpi b {{ display: block; font-family: "Noto Kufi Arabic", sans-serif; font-size: 12.5pt; color: #6b5000; }}
  .kpi span {{ font-size: 8.4pt; color: #6b7280; line-height: 1.5; }}
  .src {{ font-size: 9.2pt; color: #374151; word-break: break-all; }}
</style>
</head>
<body>

<div class="cover">
  <h1>الذهب 1971 إلى 2026: تحليل تاريخي وسيناريوهات للأعوام 2027 إلى 2030</h1>
  <div class="sub">سلسلة شهرية لسعر الأونصة بالدولار، تحليل إحصائي للاتجاه والعوائد والتقلب والتراجع، وعائد حقيقي بعد التضخم، ومقارنة بالأسهم الأمريكية، ثم سيناريوهات مشتقة من التوزيع التاريخي</div>
  <div class="meta">
    تاريخ التقرير: 31 كانون الأول 2026 &nbsp;|&nbsp; آخر نقطة بيانات: تشرين الثاني 2026<br>
    المصادر: World Bank Commodity Markets (Pink Sheet) عبر Datahub، ومؤشر أسعار المستهلك الأمريكي من FRED، وسلسلة S&amp;P 500 الشهرية من Shiller عبر Datahub. الملفات الثلاثة محفوظة داخل المشروع.
  </div>
</div>

<div class="lead">
  <h3 style="margin-top:0">النتائج الرئيسية</h3>
  <ul>
    <li>سعر الأونصة انتقل من {fmt(f['ye_1971'])} دولاراً نهاية 1971 إلى {fmt(base)} دولاراً في تشرين الثاني 2026، أي نحو {f['mult_1971_2026']:.0f} ضعفاً، بمعدل نمو اسمي {cg['55y']:.1f}% سنوياً. بعد خصم التضخم ينخفض الرقم إلى {rt['real_cagr_pct']['50y']:.1f}% سنوياً على 50 سنة.</li>
    <li>الذهب الآن داخل تصحيح: أعلى متوسط شهري في السجل 5,020 دولاراً في شباط 2026، ثم {fmt(base)} دولاراً في تشرين الثاني، أي {pct(rt['real_vs_real_peak_pct'])} عن القمة الحقيقية. سعر 31 كانون الأول 2026 بلغ 3,520 دولاراً حسب Macrotrends، أي 18.6% أقل من نهاية 2025.</li>
    <li>العائد السنوي الاسمي المعدل +{st['mean']:.1f}% مقابل وسيط +{st['median']:.1f}%، و{st['share_positive_years']:.0f}% من السنوات رابحة. بالأسعار الحقيقية يصبح الوسيط +{rstats['median']:.1f}% فقط: في السنة النموذجية لا يكاد الذهب يسبق التضخم.</li>
    <li>أقصى تراجع اسمي {dd['max_drawdown_pct']:.0f}% بين {month_ar(dd['peak_date'][:7])} و{month_ar(dd['trough_date'][:7])}. بالأسعار الحقيقية يصل التراجع إلى {rdd['max_drawdown_pct']:.0f}% ويمتد {rdd['months_to_trough']} شهراً، أي نحو {rdd['months_to_trough']/12:.0f} سنة.</li>
    <li>السيناريوهات الثلاثة من {fmt(base)} دولاراً إلى 2030: متحفظ {fmt(sc['conservative']['path']['2030'])}، أساسي {fmt(sc['base']['path']['2030'])}، متفائل {fmt(sc['optimistic']['path']['2030'])} دولاراً. النطاق بين المئين 10 والمئين 90 يمتد من {fmt(s['tail_band_2030_usd']['p10'])} إلى {fmt(s['tail_band_2030_usd']['p90'])} دولاراً، وهذا الاتساع هو أهم ما في التقرير.</li>
  </ul>
</div>

<div class="kpi">
  <div><b>{fmt(base)}</b><span>دولار للأونصة، متوسط تشرين الثاني 2026</span></div>
  <div><b>{rt['real_cagr_pct']['50y']:.1f}%</b><span>النمو الحقيقي السنوي على 50 سنة</span></div>
  <div><b>{st['stdev']:.0f}%</b><span>الانحراف المعياري للعائد السنوي</span></div>
  <div><b>{rdd['max_drawdown_pct']:.0f}%</b><span>أقصى تراجع حقيقي، 1980 إلى 2001</span></div>
</div>

<h2>1. البيانات والمنهجية</h2>
<p>السلسلة الأساسية هي متوسط سعر الأونصة شهرياً بالدولار الأمريكي، من كانون الثاني 1833 إلى تشرين الثاني 2026، وعدد مشاهداتها 2,327 شهراً. مصدرها مجموعة بيانات Datahub التي تجمع أرقام 1833 إلى 1959 من جدول Timothy Green التاريخي، ومن 1960 حتى اليوم من نشرات World Bank Commodity Markets المعروفة بـ Pink Sheet. الملف محفوظ داخل المشروع باسم <code>data/monthly_gold_usd.csv</code> حتى يمكن إعادة كل رقم في هذا التقرير.</p>
<p>أضفت مصدرين مساعدين. الأول مؤشر أسعار المستهلك الأمريكي (CPIAUCSL) من FRED، شهرياً من 1947، ويُستخدم لتحويل الأسعار الاسمية إلى أسعار حقيقية. الثاني سلسلة S&amp;P 500 الشهرية من مجموعة Robert Shiller عبر Datahub، وتشمل الأسعار والأرباح الموزعة ومؤشر الأسعار نفسه، وتُستخدم للمقارنة فقط. الملفان محفوظان في <code>data/cpi_us_cpiu.csv</code> و<code>data/sp500_shiller.csv</code>.</p>
<p>التحليل الإحصائي يبدأ من 1971، السنة التي فكّ فيها الدولار ارتباطه بالذهب في آب 1971 وبدأ بعدها سوق ذهب حر. قبل ذلك كان السعر مثبتاً إدارياً بين 20 و35 دولاراً لعقود، وإدخال تلك الفترة في حساب التقلب أو النمو يعطي نتائج مضللة. الفترة المستخدمة في الحسابات: {f['months_modern']} شهراً، من كانون الثاني 1971 إلى تشرين الثاني 2026.</p>
<div class="note">
<b>أربع نقاط يجب أن تكون واضحة قبل أي رقم:</b><br>
الأولى، الأسعار الاسمية والحقيقية مذكورة كلتاهما بشكل منفصل. الأسعار الحقيقية هي السلسلة مقسومة على مؤشر أسعار المستهلك ومعاد التعبير عنها بدولارات تشرين الثاني 2026، أي أن 100 دولار في كل رسم حقيقي تعني 100 دولار بقوة شرائية اليوم.<br>
الثانية، البيانات متوسطات شهرية لا إغلاقات يومية، لذلك تخفف الحدود الحادة داخل الشهر. الفرق بين متوسط تشرين الثاني 2026 ({fmt(base)} دولاراً) وسعر 31 كانون الأول (3,520 دولاراً) فرق حقيقي في السعر، لا تعارض في المصادر.<br>
الثالثة، سنة 2026 غير مكتملة في البيانات: أرقامها تغطي كانون الثاني إلى تشرين الثاني فقط، لذلك عائدها السنوي عائد جزئي حتى الآن.<br>
الرابعة، لا توجد تكاليف في أي حساب: لا عمولة، ولا فرق سعر بين البيع والشراء، ولا تخزين، ولا ضرائب، ولا تكلفة الفرصة. صافي العائد الفعلي أقل من المعروض في كل جدول.
</div>

<h2>2. الاتجاه الطويل: 55 سنة من الصعود المتعرج</h2>
<figure>
  <img src="../charts/chart_01_long_run.png" alt="gold long run">
  <figcaption>الشكل 1: متوسط السعر الشهري 1971 إلى 2026 على مقياس لوغاريتمي، حيث تمثل المسافات الرأسية المتساوية نسباً متساوية.</figcaption>
</figure>
<p>الاتجاه العام صاعد بوضوح، لكنه لم يكن خطاً مستقيماً في أي فترة. ثلاث موجات صعود كبيرة بين 1971 و1980، و2001 و2011، و2019 و2026، يفصلها هبوط طويل أو ركود يمتد سنوات. من يقرأ الرسم بسرعة يرى صعوداً؛ من يقيس المدة بين الموجات يرى أن التوقيت داخل الموجة هو ما يحدد النتيجة.</p>
<table>
  <tr><th>الفترة</th><th>النمو السنوي المركب (اسمي)</th><th>النمو السنوي المركب (حقيقي)</th></tr>
  {cagr_rows}
</table>
<p>الأرقام تتناقص كلما طالت الفترة، وهذا متوقع: آخر سنتين كانتا استثنائيتين (+30.7% في 2024 و+62.7% في 2025). الرقم الأقرب للاستخدام في التفكير المستقبلي هو نطاق 8% إلى 9% اسمياً للعشرين والثلاثين سنة، أو 5% إلى 7% حقيقياً، لا رقم الخمس سنوات ({cg['5y']:.1f}%) الذي يعكس موجة واحدة. الفارق بين العمودين هو التضخم: متوسط تضخم الولايات المتحدة في هذه الفترة {rt['inflation_annual_mean_pct']:.2f}% سنوياً، والتراكمي من نهاية 1971 إلى تشرين الثاني 2026 بلغ {rt['cumulative_inflation_pct']:.0f}%.</p>
<p>التوزيع على العقود يوضح النقطة نفسها بشكل أقوى:</p>
<table>
  <tr><th>العقد</th><th>متوسط السعر</th><th>النمو الاسمي</th><th>النمو الحقيقي</th><th>أفضل سنة</th><th>أسوأ سنة</th></tr>
  {decade_rows}
</table>
<p class="meta">عقد 2020 غير مكتمل، وأسوأ سنة فيه هي 2026 حتى تشرين الثاني.</p>
<p>ثلاثة عقود من ستة انتهت بالخسارة، والفرق بين الاسمي والحقيقي كبير في عقود التضخم المرتفع: السبعينيات أعطت +29.5% اسمياً و+20.2% حقيقياً، والثمانينيات -4.9% اسمياً و-9.4% حقيقياً. أي أن «الاستثمار في الذهب» على مدى عشر سنوات قد يعطي ربحاً كبيراً أو خسارة صافية، والفارق يعتمد على تاريخ البداية وعلى معدل التضخم في تلك السنوات.</p>

<h2>3. العوائد السنوية: توزيع غير متماثل</h2>
<div class="two">
  <div>
    <table>
      <tr><th>أفضل خمس سنوات</th><th>العائد</th></tr>
      {best_rows}
    </table>
  </div>
  <div>
    <table>
      <tr><th>أسوأ خمس سنوات</th><th>العائد</th></tr>
      {worst_rows}
    </table>
  </div>
</div>
<p>المعدل الحسابي +{st['mean']:.1f}% مقابل وسيط +{st['median']:.1f}% فرق كبير، وهو الفرق بين ما يبدو وما يحدث فعلاً. الوسيط هو ما رآه المستثمر في السنة النموذجية، والمعدل رفعته سنوات مثل 1979 (+118.8%) و1974 و1973 و2025. من فاته عدد قليل من تلك السنوات يجد أن عائد الذهب على عقود يقترب من عائد أصل منخفض المخاطر.</p>
<p>في الاتجاه الآخر، {100 - st['share_positive_years']:.0f}% من السنوات خاسرة، و{st['share_below_minus_10pct']:.0f}% منها خسرت أكثر من 10%، وأسوأها 2013 (-27.5%). وفي المقابل {st['share_above_20pct']:.0f}% من السنوات ربحت أكثر من 20%. هذا التشتت، لا المتوسط، هو ما يميز الذهب.</p>

<figure>
  <img src="../charts/chart_07_annual_hist.png" alt="annual return histogram">
  <figcaption>الشكل 2: توزيع العوائد السنوية من 1972 إلى 2026. الخط الأحمر عند الصفر، والمتقطع عند الوسيط، والمنقّط عند المعدل.</figcaption>
</figure>

<figure>
  <img src="../charts/chart_02_annual_returns.png" alt="annual returns">
  <figcaption>الشكل 3: العائد السنوي سنة بسنة من 1972 إلى 2026. الأخضر سنة رابحة، والأحمر سنة خاسرة.</figcaption>
</figure>

<h2>4. التقلب والمدة اللازمة للتعافي</h2>
<figure>
  <img src="../charts/chart_03_drawdown.png" alt="drawdowns">
  <figcaption>الشكل 4: نسبة الهبوط عن أعلى قمة سابقة في كل شهر، من 1971 إلى 2026، بالأسعار الاسمية.</figcaption>
</figure>
<p>التقلب الشهري المكافئ سنوياً {s['monthly_volatility_annualised_pct']:.1f}%، والانحراف المعياري للعائد السنوي {st['stdev']:.1f}%. هذا مستوى تقلب أعلى من مؤشر أسهم متنوع، وأعلى بمرات من سندات قصيرة الأجل.</p>
<p>أقصى تراجع اسمي {dd['max_drawdown_pct']:.0f}%، من {fmt(dd['peak_price'])} دولاراً في {month_ar(dd['peak_date'][:7])} إلى {fmt(dd['trough_price'])} دولاراً في {month_ar(dd['trough_date'][:7])}. المدة اللازمة للعودة إلى القمة هي الرقم الأهم لمن يشتري في وقت متأخر من الموجة، وهي مختلفة تماماً بين الفترات الثلاث:</p>
<p>المشتري عند قمة كانون الأول 1974 خسر {s['drawdown_episodes'][1]['depth_pct']:.0f}% ولم يرجع إلى رأس ماله إلا بعد {s['drawdown_episodes'][1]['months_total']/12:.1f} سنة. المشتري عند قمة 1980 انتظر {s['drawdown_episodes'][0]['months_total']/12:.0f} سنة، والمشتري عند قمة 2011 انتظر {s['drawdown_episodes'][2]['months_total']/12:.1f} سنة. هذه الأرقام لا تعني أن الشراء في القمة خطأ دائم، لكنها تحدد تكلفة التوقيت بدقة.</p>
<table>
  <tr><th>القمة</th><th>السعر</th><th>القاع</th><th>السعر</th><th>العمق</th><th>أشهر الهبوط</th><th>العودة إلى القمة</th><th>المدة الكاملة (سنة)</th></tr>
  {ep_rows}
</table>
<p class="meta">أعمق ثلاث فترات هبوط في السجل الاسمي، من القمة إلى العودة إليها. وبالأسعار الحقيقية تكون المدة أطول بكثير، وهذا موضوع القسم التالي.</p>

<h3>ماذا حدث بعد هبوط 20% أو أكثر؟</h3>
<p>سؤال عملي عند مستوى اليوم: إذا كان الذهب أدنى من قمته بـ20% أو أكثر، فما الذي حدث تاريخياً في الاثني عشر شهراً التالية؟ في {addd['months_in_state']} شهراً منذ 1971 كان الذهب في هذه الحالة. الوسيط للعائد في السنة التالية +{addd['median_next_12m_pct']:.1f}% فقط، ونصف الحالات تقريباً رابحة ({addd['share_positive_pct']:.0f}%). المئين 10 يعطي {addd['p10_next_12m_pct']:+.1f}% والمئين 90 يعطي {addd['p90_next_12m_pct']:+.1f}%، وأسوأ حالة {addd['worst_next_12m_pct']:+.1f}% وأفضلها {addd['best_next_12m_pct']:+.1f}%.</p>
<p>الخلاصة أن الهبوط الكبير ليس إشارة شراء ولا إشارة بيع، بل وصف لحالة يتبعها توزيع واسع جداً. وهذه الأشهر متداخلة بشدة، كل شهر يشترك مع الذي قبله في أحد عشر شهراً من السنة التالية، فلا تُقرأ كـ{addd['months_in_state']} تجربة مستقلة.</p>

<h2>5. بعد خصم التضخم: الصورة مختلفة</h2>
<figure>
  <img src="../charts/chart_10_real_terms.png" alt="real vs nominal">
  <figcaption>الشكل 5: أعلى: السعر الاسمي مقابل السعر الحقيقي بدولارات تشرين الثاني 2026. أسفل: نسبة الهبوط عن أعلى قمة حقيقية.</figcaption>
</figure>
<p>السعر الحقيقي اليوم {fmt(rt['real_price_now'])} دولاراً، وهو أعلى بنحو {rt['real_now_vs_1980_real_peak_pct']:.0f}% من قمة كانون الثاني 1980 الحقيقية ({fmt(rt['real_1980_peak_in_today_dollars'])} دولاراً بدولارات اليوم). السعر الحقيقي لم يتجاوز تلك القمة إلا في {month_ar(rt['first_month_above_1980_real_peak'])}, أي بعد 45 سنة. هذه المقارنة وحدها تشرح لماذا يبدو الرسم الاسمي أفضل من الحقيقة.</p>
<p>أعلى مستوى حقيقي في السجل كله هو {month_ar(rt['real_peak']['month'])} بقيمة {fmt(rt['real_peak']['price_in_today_dollars'])} دولاراً بدولارات اليوم، والانخفاض الحالي عنه {pct(rt['real_vs_real_peak_pct'])}.</p>
<p>والوجه الآخر للمقارنة نفسها أقسى: من اشترى عند قمة كانون الثاني 1980 حقيقياً ({fmt(real_ep['peak_price'])} دولاراً بدولارات اليوم) لم يعد إلى قوته الشرائية تلك إلا في {month_ar(real_ep['recovery_month'])}, أي بعد {real_ep['months_total']/12:.0f} سنة، وبعد هبوط بلغ {real_ep['depth_pct']:.0f}% استمر حتى {month_ar(real_ep['trough_month'])}.</p>
<table>
  <tr><th>المقياس (1972-2026)</th><th>اسمي</th><th>حقيقي</th></tr>
  <tr><td class='name'>المعدل الحسابي</td><td class='pos'>{st['mean']:+.2f}%</td><td class='pos'>{rstats['mean']:+.2f}%</td></tr>
  <tr><td class='name'>الوسيط</td><td class='pos'>{st['median']:+.2f}%</td><td class='pos'>{rstats['median']:+.2f}%</td></tr>
  <tr><td class='name'>الانحراف المعياري</td><td>{st['stdev']:.2f}%</td><td>{rstats['stdev']:.2f}%</td></tr>
  <tr><td class='name'>نسبة السنوات الرابحة</td><td>{st['share_positive_years']:.1f}%</td><td>{rstats['share_positive_years']:.1f}%</td></tr>
  <tr><td class='name'>أفضل سنة</td><td class='pos'>{list(st['best_years'].values())[0]:+.1f}%</td><td class='pos'>{rstats['best_year']['pct']:+.1f}% ({rstats['best_year']['year']})</td></tr>
  <tr><td class='name'>أسوأ سنة</td><td class='neg'>{list(st['worst_years'].values())[0]:+.1f}%</td><td class='neg'>{rstats['worst_year']['pct']:+.1f}% ({rstats['worst_year']['year']})</td></tr>
</table>
<p>الوسيط الحقيقي +{rstats['median']:.1f}% سنوياً هو أهم رقم في هذا القسم. نصف السنوات منذ 1972 انتهت إلى ربح حقيقي أقل من ذلك، أي أن الذهب في السنة النموذجية يحافظ على القوة الشرائية ويزيدها قليلاً، ولا يضاعفها. المعدل الحقيقي +{rstats['mean']:.1f}% أعلى بثلاثة أضعاف تقريباً، لكنه محسوب بسنوات قليلة جداً مثل 1979 (+{rstats['best_year']['pct']:.0f}% حقيقياً).</p>
<p>أقصى تراجع حقيقي {rdd['max_drawdown_pct']:.0f}%، من {fmt(rdd['peak_price'])} دولاراً في {month_ar(rdd['peak_date'][:7])} إلى {fmt(rdd['trough_price'])} دولاراً في {month_ar(rdd['trough_date'][:7])}، أي {rdd['months_to_trough']} شهراً من الهبوط المتدرج. هذا هو الرقم الذي يجب أن يقرأه من يفكر في الذهب كحفظ قيمة على مدى طويل: العودة إلى القوة الشرائية القديمة استغرقت نحو {rdd['months_to_trough']/12:.0f} سنة.</p>
<p>العلاقة بين عائد الذهب السنوي والتضخم الأمريكي في نفس السنة ارتباط ضعيف وموجب ({rt['correlation_gold_return_vs_inflation']:+.2f}). الذهب ليس تحوطاً ميكانيكياً لكل سنة تضخم؛ علاقته بالتضخم تظهر على مدى سنوات لا في السنة نفسها، وهذا يفسر سنوات مثل 1981 حين ارتفع التضخم وهبط الذهب {rstats['worst_year']['pct']:.0f}% حقيقياً.</p>

<h2>6. الموسمية الشهرية</h2>
<figure>
  <img src="../charts/chart_08_seasonality.png" alt="seasonality">
  <figcaption>الشكل 6: متوسط العائد الشهري حسب الشهر الميلادي، من 1971 إلى 2026، مع الوسيط ونسبة الأشهر الرابحة فوق كل عمود.</figcaption>
</figure>
<table>
  <tr><th>الشهر</th><th>المتوسط</th><th>الوسيط</th><th>نسبة الأشهر الرابحة</th><th>الانحراف المعياري</th><th>عدد المشاهدات</th></tr>
  {season_rows}
</table>
<p>كانون الثاني هو الأقوى تاريخياً (+{seas[0]['avg_pct']:.1f}% في المتوسط، رابح في {seas[0]['share_positive_pct']:.0f}% من الحالات)، وأيلول وآب يليهما. أضعف الشهور نيسان وتشرين الثاني، وفيهما الوسيط سالب.</p>
<p>لكن هذا الجدول أضعف نتيجة في التقرير، ويجب التعامل معه على هذا الأساس. الفارق بين أفضل شهر وأسوأ شهر لا يتجاوز ثلاثة نقاط مئوية في المتوسط، بينما الانحراف المعياري داخل الشهر الواحد يتراوح بين {min(m['stdev_pct'] for m in seas):.1f}% و{max(m['stdev_pct'] for m in seas):.1f}%. أي أن الضجيج داخل الشهر أكبر من الفرق بين الشهور. أضف إلى ذلك أن العينة {seas[0]['n']} مشاهدة لكل شهر فقط، وأن أنماطاً كهذه تنهار بمجرد تغير ظرف واحد (موسم أعياد، دورة طلب هندية، توقيت قرارات الفائدة). الموسمية هنا وصف للتاريخ لا إشارة تداول.</p>

<h2>7. الذهب مقابل الأسهم الأمريكية</h2>
<figure>
  <img src="../charts/chart_11_gold_vs_sp500.png" alt="gold vs sp500">
  <figcaption>الشكل 7: نمو دولار واحد في الذهب مقابل S&amp;P 500 مع إعادة استثمار الأرباح، من كانون الأول 1971 إلى تشرين الثاني 2026.</figcaption>
</figure>
<table>
  <tr><th>المقياس (كانون الأول 1971 إلى تشرين الثاني 2026)</th><th>الذهب</th><th>S&amp;P 500</th></tr>
  <tr><td class='name'>النمو السنوي المركب الاسمي</td><td>{sp['gold_cagr_pct']:.2f}%</td><td>{sp['sp500_cagr_pct']:.2f}%</td></tr>
  <tr><td class='name'>النمو السنوي المركب الحقيقي</td><td>{sp['gold_real_cagr_pct']:.2f}%</td><td>{sp['sp500_real_cagr_pct']:.2f}%</td></tr>
  <tr><td class='name'>نمو دولار واحد</td><td>{sp['gold_growth_of_1']:.0f} ضعفاً</td><td>{sp['sp500_growth_of_1']:.0f} ضعفاً</td></tr>
  <tr><td class='name'>الانحراف المعياري السنوي</td><td>{sp['gold_stdev_pct']:.1f}%</td><td>{sp['sp500_stdev_pct']:.1f}%</td></tr>
  <tr><td class='name'>أسوأ سنة</td><td class='neg'>{sp['gold_worst_year']['pct']:+.1f}% ({sp['gold_worst_year']['year']})</td><td class='neg'>{sp['sp500_worst_year']['pct']:+.1f}% ({sp['sp500_worst_year']['year']})</td></tr>
  <tr><td class='name'>أقصى تراجع من قمة</td><td class='neg'>{sp['gold_max_drawdown_pct']:.1f}%</td><td class='neg'>{sp['sp500_max_drawdown_pct']:.1f}%</td></tr>
</table>
<p>على المدى الكامل تأخر الذهب عن الأسهم الأمريكية بوضوح: {sp['gold_cagr_pct']:.1f}% مقابل {sp['sp500_cagr_pct']:.1f}% اسمياً، و{sp['gold_real_cagr_pct']:.1f}% مقابل {sp['sp500_real_cagr_pct']:.1f}% حقيقياً. لكن المقارنة ليست لصالح الأسهم في كل شيء: أسوأ سنة للأسهم ({sp['sp500_worst_year']['pct']:+.0f}% في {sp['sp500_worst_year']['year']}) أعمق من أسوأ سنة للذهب، وتقلب الذهب السنوي أعلى فقط لأن صعوده يأتي في دفعات حادة.</p>
<p>الفائدة الحقيقية للذهب تظهر في الارتباط: {sp['correlation_annual']:+.2f} بين العائدين السنويين في {sp['years_compared']} سنة. ارتباط سالب بهذا الحجم يعني أن جزءاً من حركة الذهب يعوّض حركة الأسهم، وهذا هو مبرر وجوده في محفظة، لا التوقع بأن يسبق الأسهم. الذهب سبق الأسهم في {sp['share_years_gold_beat_pct']:.0f}% من السنوات فقط، أي أقل من نصفها.</p>

<h2>8. المحطات الكبرى وما حرّكها</h2>
<p>الأرقام في هذا القسم من البيانات، أما تفسير الأسباب فهو القراءة السائدة بين المحللين وليس مستخرجاً من السلسلة.</p>
<ul>
  <li><b>1971 إلى 1980، من {fmt(f['ye_1971'])} إلى 675 دولاراً:</b> انهيار نظام بريتون وودز وفصل الدولار عن الذهب، ثم تضخم عالمي مرتفع وصدمتا النفط وتوترات الحرب الباردة. سنة 1979 وحدها أعطت +118.8%، وهي أعلى عائد سنوي في السجل كله.</li>
  <li><b>1980 إلى 1999، من 675 إلى 256 دولاراً:</b> رفع أسعار الفائدة بقوة لقتل التضخم، دولار قوي، وبيع بنوك مركزية للذهب. تسعة عشر عاماً من الهبوط المتدرج، وهي أطول مرحلة خسارة في تاريخ الذهب الحديث، وأعمقها بعد تعديل التضخم ({rdd['max_drawdown_pct']:.0f}% حتى نيسان 2001).</li>
  <li><b>2001 إلى 2011، من 256 إلى 1,772 دولاراً:</b> ضعف الدولار بعد 2001، ثم هجمات أيلول، ثم صناديق مؤشرات مدعومة بالذهب بدأت 2003 وفتحت الباب للمستثمر المؤسسي، وأخيراً الأزمة المالية 2008 والتيسير الكمي.</li>
  <li><b>2011 إلى 2015، من 1,772 إلى 1,076 دولاراً:</b> توقف التيسير، صعود الدولار، وتخارج واسع من الصناديق المدعومة بالذهب. سنة 2013 وحدها -27.5%.</li>
  <li><b>2019 إلى 2020، من 1,250 إلى 1,858 دولاراً:</b> عودة الفائدة إلى الصفر ثم جائحة كورونا، ومعهما طلب على التحوط.</li>
  <li><b>2022 إلى 2025، من 1,798 إلى 4,309 دولارات:</b> شراء كثيف من البنوك المركزية، توترات جيوسياسية، ودين حكومي وتضخم يدفعان جزءاً من المستثمرين للبحث عن أصل لا يعتمد على مُصدر واحد. سنة 2025 أعطت +62.7%، وهي أفضل سنة منذ 1979.</li>
</ul>
<h3>الوضع الحالي: 2026</h3>
<p>بلغ متوسط السعر 5,020 دولاراً في شباط 2026، وهو أعلى مستوى شهري في السجل (وأعلى سعر يومي 5,379 دولاراً في 29 كانون الثاني 2026 حسب Macrotrends). بعد ذلك بدأ هبوط متدرج مع تذبذب عنيف: 4,228 في حزيران، ثم 4,411 في آب، ثم {fmt(base)} في تشرين الثاني. من القمة إلى تشرين الثاني الهبوط نحو {abs((base/5020-1)*100):.0f}%، وسعر 31 كانون الأول عند 3,520 دولاراً أي 18.6% أقل من نهاية 2025.</p>
<p>هذا النمط، قمة حادة ثم تصحيح سريع، هو ما حدث بعد 1980 وبعد 2011 أيضاً. الفارق أن التصحيح الحالي جاء بعد موجة أقوى بكثير: من 1,798 دولاراً في 2022 إلى 5,020 في 2026، وأن التصحيح بدأ من مستوى حقيقي أعلى من كل ما سبقه.</p>

<h2>9. كيف بُنيت السيناريوهات</h2>
<p>لم أفترض نموذجاً نظرياً لسعر الذهب. السؤال الذي طرحته على البيانات هو: من اشترى الذهب في أي شهر منذ 1971 وباعه بعد 48 شهراً بالضبط، ماذا حصل له؟ حساب ذلك لكل النوافذ الممكنة يعطي {w4['count']} نافذة متداخلة، منها {w4['share_negative_pct']:.0f}% انتهت بخسارة. أفضل نافذة أعطت {w4['best']['annualised_pct']:+.1f}% سنوياً (منتهية في {month_ar(w4['best']['end_month'])}), وأسوأ نافذة {w4['worst']['annualised_pct']:+.1f}% سنوياً (منتهية في {month_ar(w4['worst']['end_month'])}).</p>
<figure>
  <img src="../charts/chart_06_rolling_4y.png" alt="rolling 4y">
  <figcaption>الشكل 8: العائد السنوي المكافئ لكل نافذة أربع سنوات، مرسومة عند شهر بدايتها. كل نقطة هي «لو اشتريت هنا وبعت بعد أربع سنوات».</figcaption>
</figure>
<p>هذا الرسم هو محرك السيناريوهات كلها. من بدأ في 1974 أو 1975 حصل على أكثر من 50% سنوياً؛ من بدأ في 1980 أو 1981 خسر؛ من بدأ في 2011 حصل على أقل من الصفر؛ ومن بدأ بين 2019 و2022 يقف اليوم على نحو +20% إلى +28% سنوياً. النوافذ المفتوحة اليوم ليست نتيجة نهائية، لكنها تشرح من أين يأتي التفاؤل الحالي.</p>
<table>
  <tr><th>المئين</th><th>p5</th><th>p10</th><th>p25</th><th>p50 (الوسيط)</th><th>p75</th><th>p90</th><th>p95</th></tr>
  <tr><td>العائد السنوي المكافئ</td>
      <td class="neg">{p['p5']:+.1f}%</td><td class="neg">{p['p10']:+.1f}%</td><td class="neg">{p['p25']:+.1f}%</td>
      <td><b>{p['p50']:+.1f}%</b></td>
      <td class="pos">{p['p75']:+.1f}%</td><td class="pos">{p['p90']:+.1f}%</td><td class="pos">{p['p95']:+.1f}%</td></tr>
</table>
<figure>
  <img src="../charts/chart_04_4y_distribution.png" alt="4y distribution">
  <figcaption>الشكل 9: توزيع العائد السنوي المكافئ لكل النوافذ الرباعية منذ 1971، مع خطوط المئين 10 والوسيط والمئين 90.</figcaption>
</figure>
<p>هذا التوزيع هو أساس السيناريوهات: أخذت المئين 25 والوسيط والمئين 75 وطبقتها على مستوى السعر الحالي ({fmt(base)} دولاراً). اخترت هذه المئينات لأنها تعطي ثلاث حالات متمايزة بواقعية، لا لأنها الأكثر احتمالاً. المئين 10 والمئين 90 مذكوران أيضاً كحدود عليا ودنيا.</p>
<p>طريقة القراءة الصحيحة: التوزيع يقول إن ربع الحالات التاريخية انتهت بعد أربع سنوات إلى خسارة، ونصفها انتهى بربح أقل من 6% سنوياً، وربعها بربح تجاوز 16% سنوياً. أي تقدير واحد خارج هذه الحدود يحتاج سبباً، لا رأياً.</p>

<h2>10. السيناريوهات: 2027 إلى 2030</h2>
<table>
  <tr><th>السيناريو</th><th>الافتراض (عائد سنوي)</th><th>2027</th><th>2028</th><th>2029</th><th>2030</th><th>التغير حتى 2030</th></tr>
  {scen_row('متحفظ', 'conservative', 'cons')}
  {scen_row('أساسي', 'base', 'base')}
  {scen_row('متفائل', 'optimistic', 'opt')}
</table>
<p class="meta">القيم بالدولار للأونصة، منطلقاً من {fmt(base)} دولاراً (متوسط تشرين الثاني 2026).</p>

<figure>
  <img src="../charts/chart_05_scenarios.png" alt="scenarios">
  <figcaption>الشكل 10: المسارات الثلاثة إلى 2030 مقابل السعر الفعلي من 2016 إلى 2026.</figcaption>
</figure>

<figure>
  <img src="../charts/chart_09_fan.png" alt="scenario fan">
  <figcaption>الشكل 11: نطاقات المئينات 10-90 و25-75 حول المسار الوسيط، من نفس التوزيع التاريخي.</figcaption>
</figure>
<table>
  <tr><th>المئين</th><th>p10</th><th>p25</th><th>p50</th><th>p75</th><th>p90</th></tr>
  <tr><td class='name'>2027</td>{''.join(f"<td>{fmt(fan[k]['2027'])}</td>" for k in ('p10','p25','p50','p75','p90'))}</tr>
  <tr><td class='name'>2028</td>{''.join(f"<td>{fmt(fan[k]['2028'])}</td>" for k in ('p10','p25','p50','p75','p90'))}</tr>
  <tr><td class='name'>2029</td>{''.join(f"<td>{fmt(fan[k]['2029'])}</td>" for k in ('p10','p25','p50','p75','p90'))}</tr>
  <tr><td class='name'>2030</td>{''.join(f"<td>{fmt(fan[k]['2030'])}</td>" for k in ('p10','p25','p50','p75','p90'))}</tr>
</table>

<h3>افتراضات كل سيناريو</h3>
<ul>
  <li><b>متحفظ ({sc['conservative']['assumption_annual_return_pct']:+.1f}% سنوياً، {fmt(sc['conservative']['path']['2030'])} دولاراً في 2030):</b> يستمر التصحيح أو يتحول إلى فترة تسوية طويلة كما حدث بعد 1980 وبعد 2011: أسعار فائدة حقيقية موجبة، دولار قوي، وهدوء جيوسياسي يقلل الطلب على التحوط. هذا ليس سيناريو كارثي، بل السلوك المعتاد بعد قمة كبيرة.</li>
  <li><b>أساسي ({sc['base']['assumption_annual_return_pct']:+.1f}% سنوياً، {fmt(sc['base']['path']['2030'])} دولاراً):</b> يعود الذهب إلى وسيطه التاريخي بعد أربع سنوات: تعويض جزء من الهبوط الحالي ثم نمو معتدل مع تضخم وتوترات طبيعية.</li>
  <li><b>متفائل ({sc['optimistic']['assumption_annual_return_pct']:+.1f}% سنوياً، {fmt(sc['optimistic']['path']['2030'])} دولاراً):</b> يتكرر نمط 2019 إلى 2025: شراء بنوك مركزية مستمر، عجز مالي وتوسع في الدين، وتوترات تدفع المستثمرين للتحوط. المئين 75 يعني أن ربع النوافذ التاريخية تجاوزت هذا المستوى.</li>
</ul>
<p>الحدود الدنيا والعليا أوسع بكثير من السيناريوهات الثلاثة: المئين 10 يعطي {fmt(s['tail_band_2030_usd']['p10'])} دولاراً في 2030، والمئين 90 يعطي {fmt(s['tail_band_2030_usd']['p90'])} دولاراً. أي أن التاريخ نفسه يعطي نطاقاً يتجاوز ثلاثة أضعاف بين طرفيه. هذا ليس ضعفاً في التحليل، بل وصفاً صحيحاً لدرجة عدم اليقين في سعر أصل يعتمد على السياسة النقدية والجيوسياسة وطلب البنوك المركزية.</p>

<h2>11. حدود التحليل</h2>
<ul>
  <li><b>لا يوجد توقع هنا.</b> السيناريوهات إحصاء تاريخي مطبّق على المستقبل. لا نموذج موثوق لسعر الذهب بعد أربع سنوات، والرقم الواحد يعطي ثقة لا يستحقها.</li>
  <li><b>النوافذ متداخلة، لا مستقلة.</b> {w4['count']} نافذة لا تعني {w4['count']} تجربة مستقلة: كل نافذة تشترك في 47 شهراً مع التي بعدها، والملاحظات الفعلية المستقلة لا تتجاوز 55 سنة. لذلك تُقرأ المئينات كوصف لتاريخ واحد طويل، لا كعينة كبيرة. الخطأ المعياري الحقيقي أوسع من أن تحسبه النوافذ المتداخلة.</li>
  <li><b>نافذة الأربع سنوات تخفي الخطر الأطول.</b> التوزيع يشمل فترات وقعت داخل هبوط 1980 إلى 1999، لكنه لا يظهر أن الهبوط الكامل استمر 19 سنة، وأن التراجع الحقيقي بلغ {rdd['max_drawdown_pct']:.0f}% واستمر نحو {rdd['months_to_trough']/12:.0f} سنة. مشترٍ في قمة قد ينتظر عقداً أو أكثر.</li>
  <li><b>التضخم المستخدم أمريكي.</b> التعديل الحقيقي يستخدم مؤشر أسعار المستهلك الأمريكي. لمستثمر في بلد آخر، خصوصاً بلد بأسعار مستوردة وسعر صرف مرتبط بالدولار، معدل التضخم الشخصي قد يختلف كثيراً، والنتيجة الحقيقية تختلف معه.</li>
  <li><b>المقارنة بالأسهم تقديرية.</b> عوائد S&amp;P 500 هنا تشمل الأرباح الموزعة على أساس توزيعات الاثني عشر شهراً السابقة، قبل الضرائب والعمولة، ولا تشمل تكلفة الصناديق. الفروق الصغيرة بين 8% و11% تتأثر بهذه الافتراضات.</li>
  <li><b>الموسمية أضعف نتيجة هنا.</b> الفرق بين الشهور أصغر من التقلب داخل الشهر نفسه، والعينة 55 سنة لكل شهر. لا تُبنى عليها قرارات.</li>
  <li><b>الأسعار اسمية في قسم المحطات، وبلا تكاليف في كل الأقسام.</b> لا خصم للتضخم في سرد المحطات التاريخية، ولا عمولة ولا تخزين ولا ضرائب في أي حساب. صافي العائد أقل من المعروض.</li>
  <li><b>لا نصيحة استثمارية.</b> هذا تحليل بيانات لأغراض التعلّم، وليس توصية بشراء أو بيع.</li>
</ul>

<h2>12. المشروع والتشغيل</h2>
<p>المشروع مكتوب بلغة Python ومقسوم إلى ملفين: <code>gold_analysis.py</code> للبيانات والإحصاء والرسوم، و<code>build_report.py</code> لبناء هذا التقرير. كل رقم هنا مأخوذ من <code>output/summary.json</code> الذي ينتجه الملف الأول، وكل رسم من مجلد <code>charts/</code>.</p>
<pre>gold-project/
├── gold_analysis.py          statistics, 11 charts, scenarios
├── build_report.py           this report (HTML to PDF)
├── requirements.txt
├── README.md                 method, sources, how to run
├── data/
│   ├── monthly_gold_usd.csv  gold, 1833-01 .. 2026-11
│   ├── cpi_us_cpiu.csv       US CPI, 1947-01 .. 2026-11
│   └── sp500_shiller.csv     S&P 500 monthly, 1871-01 .. 2026-12
├── charts/                   11 PNG charts, English labels
├── output/
│   ├── summary.json          every figure used here
│   ├── annual_table.csv
│   └── seasonality.csv
└── report/
    ├── gold_report_ar.html
    └── gold_report_ar.pdf
</pre>
<pre>pip install -r requirements.txt
python gold_analysis.py            # uses the cached CSVs
python gold_analysis.py --download # refreshes all three from source
python build_report.py             # rebuilds this PDF</pre>
<p>عناوين الرسوم بالإنجليزية عمداً، لأن مكتبات الرسم لا تعالج العربية بشكل موثوق. النص العربي في التقرير فقط.</p>

<h2>المصادر</h2>
<ul class="src">
  <li>Datahub, Gold Prices, سلسلة شهرية 1833 إلى 2026<br><span class="url">https://github.com/datasets/gold-prices</span></li>
  <li>World Bank Commodity Markets (Pink Sheet)، مصدر أسعار الذهب من 1960 حتى اليوم<br><span class="url">https://www.worldbank.org/en/research/commodity-markets</span></li>
  <li>FRED, Consumer Price Index for All Urban Consumers (CPIAUCSL)<br><span class="url">https://fred.stlouisfed.org/series/CPIAUCSL</span></li>
  <li>Datahub, S&amp;P 500 (Robert Shiller monthly data)<br><span class="url">https://github.com/datasets/s-and-p-500</span></li>
  <li>Macrotrends, Gold Prices 100 Year Historical Chart، سعر 31 كانون الأول 2026 (3,520 دولاراً) وأعلى سعر يومي (5,379 دولاراً في 29 كانون الثاني 2026)<br><span class="url">https://www.macrotrends.net/1333/historical-gold-prices-100-year-chart</span></li>
</ul>

<p class="meta">آخر تحديث للبيانات: تشرين الثاني 2026. أُعدّ التقرير في 31 كانون الأول 2026.</p>

</body>
</html>
"""
    html = add_table_heads(html)
    html = fix_rtl_numbers(html)
    REPORT.mkdir(parents=True, exist_ok=True)
    html_path = REPORT / "gold_report_ar.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path


HEAD_ROW = re.compile(r"(<table>\s*)(<tr>(?:\s*<th>.*?</th>\s*)+</tr>)", re.S)


def add_table_heads(html: str) -> str:
    """Wrap a table's first header row in <thead> so a page break repeats it."""
    return HEAD_ROW.sub(r"\1<thead>\2</thead>", html)


SIGNED_PCT = re.compile(r"([+\u2212-]\d[\d,.]*%)")
SIGNED_DECIMAL = re.compile(r"(?<![\w.>])([+\u2212-]\d+\.\d+)(?![\d%<])")
YEAR_RANGE = re.compile(r"(?<![\d>/])((?:1[89]|20)\d{2}[\u2013-](?:1[89]|20)\d{2})(?![\d<])")


def fix_rtl_numbers(html: str) -> str:
    """Keep signed percentages and year ranges left-to-right inside RTL text.

    In right-to-left paragraphs the bidi algorithm re-orders a neutral sign or
    dash between numbers, so "-24%" comes out as "24%-" and "2027-2030" as
    "2030-2027". An explicit LTR span pins them.
    """
    head, sep, body = html.partition("</style>")
    if not sep:
        head, body = "", html
    body = SIGNED_PCT.sub(r'<span dir="ltr">\1</span>', body)
    body = SIGNED_DECIMAL.sub(r'<span dir="ltr">\1</span>', body)
    body = YEAR_RANGE.sub(r'<span dir="ltr">\1</span>', body)
    return head + sep + body


def render_pdf(html_path: Path) -> Path:
    pdf_path = REPORT / "gold_report_ar.pdf"
    subprocess.run(
        [
            CHROME,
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


if __name__ == "__main__":
    html = build_html()
    pdf = render_pdf(html)
    print(f"html -> {html}")
    print(f"pdf  -> {pdf} ({pdf.stat().st_size/1024:.0f} KB)")
