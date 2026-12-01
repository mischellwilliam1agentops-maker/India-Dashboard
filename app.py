"""India dashboard: Is the rupee under pressure, and is the RBI keeping inflation under control?

The app downloads the data itself. Results are kept for 24 hours, then downloaded
again automatically, so the dashboard refreshes once a day. The "Refresh now"
button forces a new download.
"""

import io
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(page_title="India rupee & inflation monitor", layout="wide")

FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
BIS = "https://stats.bis.org/api/v2/data/dataflow/BIS/{}/1.0/{}?format=csv&startPeriod=2014-01"

# name: (download link, source shown to the reader, page to check the source)
SERIES = {
    "INR per USD": (FRED.format("DEXINUS"), "Federal Reserve Board, H.10 release (via FRED)", "https://fred.stlouisfed.org/series/DEXINUS"),
    "CPI inflation": (BIS.format("WS_LONG_CPI", "M.IN.771"), "BIS, from MoSPI consumer price index", "https://data.bis.org/topics/CPI"),
    "RBI repo rate": (BIS.format("WS_CBPOL", "M.IN"), "BIS central bank policy rates (Reserve Bank of India)", "https://data.bis.org/topics/CBPOL"),
    "US policy rate": (BIS.format("WS_CBPOL", "M.US"), "BIS central bank policy rates (US Federal Reserve)", "https://data.bis.org/topics/CBPOL"),
    "FX reserves": (FRED.format("TRESEGINM052N"), "IMF International Financial Statistics (via FRED)", "https://fred.stlouisfed.org/series/TRESEGINM052N"),
    "Real GDP": (FRED.format("NGDPRNSAXDCINQ"), "IMF International Financial Statistics (via FRED)", "https://fred.stlouisfed.org/series/NGDPRNSAXDCINQ"),
}


def download(url):
    text = requests.get(url, timeout=60).text
    df = pd.read_csv(io.StringIO(text))
    if "TIME_PERIOD" in df.columns:  # BIS format
        dates, values = df["TIME_PERIOD"].astype(str), df["OBS_VALUE"]
    else:  # FRED format: first column = date, second = value
        dates, values = df.iloc[:, 0], df.iloc[:, 1]
    s = pd.Series(pd.to_numeric(values, errors="coerce").values, index=pd.to_datetime(dates))
    return s.dropna().sort_index()


@st.cache_data(ttl=24 * 60 * 60)  # keep for 24 hours, then download again
def load_all():
    data, status = {}, []
    for name, (url, _, _) in SERIES.items():
        try:
            data[name] = download(url)
            status.append((name, "OK", data[name].index[-1].date()))
        except Exception as e:
            status.append((name, f"Failed: {e}", None))
    return data, status, datetime.now(timezone.utc)


# ------------------------------------------------------------------ top of page
st.title("India: Is the rupee under pressure, and is the RBI keeping inflation under control?")

if st.button("Refresh now"):
    load_all.clear()
data, status, refreshed = load_all()

st.markdown(f"**Last data refresh:** {refreshed.astimezone(ZoneInfo('America/Chicago')):%d %b %Y, %I:%M %p} US Central "
            f"({refreshed:%Y-%m-%d %H:%M} UTC). Data refresh automatically every 24 hours.")
st.caption("The refresh time is when the app last downloaded the data. Each chart also shows its own "
           "latest observation date, which is the period the newest data point refers to.")

# derived series (transformations)
if "FX reserves" in data:
    data["FX reserves"] = data["FX reserves"] / 1000  # millions -> billions of USD
if "Real GDP" in data:
    data["GDP growth"] = (data["Real GDP"].pct_change(4, fill_method=None) * 100).dropna()  # vs same quarter last year


def period(d, freq):
    """Write the date the way the source publishes it: day, month or quarter."""
    if freq == "Daily":
        return f"{d:%d %b %Y}"
    if freq == "Quarterly":
        return f"Q{(d.month - 1) // 3 + 1} {d.year}"
    return f"{d:%b %Y}"


def show(name, title, units, freq, note, kind="line"):
    """Draw one chart from January 2015 with its caption."""
    st.subheader(title)
    if name not in data:
        st.warning("Data not available right now. Try 'Refresh now' later.")
        return
    s = data[name][data[name].index >= "2015-01-01"]
    df = pd.DataFrame({"date": s.index, "value": s.values})
    fig = (px.bar if kind == "bar" else px.line)(df, x="date", y="value", labels={"date": "", "value": units})
    fig.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0))
    if name == "CPI inflation":
        fig.add_hrect(y0=2, y1=6, fillcolor="lightblue", opacity=0.25, line_width=0)
        fig.add_hline(y=4, line_dash="dash", annotation_text="RBI target 4% (band 2-6%)")
    st.plotly_chart(fig, width="stretch")
    src = SERIES.get(name, SERIES["Real GDP"])
    st.caption(f"**Units:** {units} · **Frequency:** {freq} · **Latest observation:** {period(s.index[-1], freq)} = {s.iloc[-1]:,.4g}  \n"
               f"**Source:** [{src[1]}]({src[2]})  \n{note}")


# ------------------------------------------------------------------ charts
c1, c2 = st.columns(2)
with c1:
    show("INR per USD", "1. Rupee per US dollar", "INR per USD", "Daily",
         "**Quotation:** rupees per 1 US dollar, so a **rise means the rupee weakens**. No transformation.")
with c2:
    show("CPI inflation", "2. CPI inflation", "% year on year", "Monthly",
         "Year-on-year change in consumer prices. Dashed line: RBI's 4% target; shaded: 2-6% band.")

c1, c2 = st.columns(2)
with c1:
    show("RBI repo rate", "3. RBI repo rate", "% per year", "Monthly (end of month)",
         "The RBI's main policy rate. Compare with chart 4.")
with c2:
    show("US policy rate", "4. US Federal Reserve policy rate", "% per year", "Monthly (end of month)",
         "Midpoint of the Fed's federal funds target range. The gap with chart 3 is what investors earn for holding rupees.")

c1, c2 = st.columns(2)
with c1:
    show("FX reserves", "5. India's foreign exchange reserves (excluding gold)", "USD billions", "Monthly",
         "**Transformation:** source is in millions of USD; divided by 1,000.")
with c2:
    show("GDP growth", "6. Real GDP growth", "% vs same quarter last year", "Quarterly",
         "**Transformation:** real GDP is not seasonally adjusted, so growth compares each quarter with the same quarter a year earlier.",
         kind="bar")

# ------------------------------------------------------------------ refresh status and verification
st.divider()
st.subheader("Refresh status")
st.dataframe(pd.DataFrame(status, columns=["Series", "Status", "Latest observation"]), hide_index=True)

st.subheader("Verification against original sources")
checks = [
    ("CPI inflation", "2026-09-01", 5.54, "MoSPI press release, September 2026"),
    ("RBI repo rate", "2026-09-01", 5.25, "RBI policy resolution, August 2026"),
    ("US policy rate", "2026-10-01", 3.875, "Fed statement, 16 Sep 2026 (range 3.75-4.00%)"),
    ("INR per USD", "2026-11-20", 92.67, "Federal Reserve H.10 release"),
]
rows = []
for name, date, source_value, where in checks:
    s = data.get(name)
    shown = s.get(pd.Timestamp(date)) if s is not None else None
    match = "yes" if shown is not None and abs(shown - source_value) < 0.01 else "check"
    rows.append((name, date, source_value, shown, match, where))
st.dataframe(pd.DataFrame(rows, columns=["Series", "Date", "Value at source", "Value on dashboard", "Match?", "Original source"]),
             hide_index=True)
