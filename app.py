"""Public Karachi forecast viewer. Runs without provider credentials."""
import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent
PKT = ZoneInfo("Asia/Karachi")
LABELS = {"temperature_c": "Temperature (°C)", "humidity_pct": "Humidity (%)",
          "rain_occurrence": "Rain chance (%)", "rain_mm": "Rainfall (mm/h)",
          "wind_mps": "Wind speed (m/s)", "wind_deg": "Direction (°)",
          "aqi": "PM₂.₅ AQI", "uv_index": "UV index"}
BLUE = "#0862df"
st.set_page_config(page_title="Karachi · AgentWeather", page_icon="🌤️", layout="wide")


def local(stamp):
    return datetime.fromisoformat(stamp).astimezone(PKT).strftime("%d %b %Y · %H:%M")


def icon(svg):
    image = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
    return '<img alt="" src="data:image/svg+xml;base64,' + base64.b64encode(image.encode()).decode() + '">'


def load(name):
    return json.loads((ROOT / name).read_text())


st.html("""<style>
.stMainBlockContainer{max-width:1170px;padding:3rem 1.6rem 4rem}
.stApp{background:white;color:#102448}
.stTabs [role=tablist]{gap:clamp(8px,4vw,50px)}
.stTabs [role=tab]{padding:10px 14px;height:48px}
.stTabs [aria-selected=true]{color:#075adb;background:#edf5ff;border-radius:9px 9px 0 0}
.stTabs [aria-selected=true] p{font-weight:650}
.stTabs [data-baseweb=tab-highlight]{background:#075adb}
.stTabs [role=tabpanel]{padding-top:12px}
.brand,.strip{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap}
.brand strong{font-size:26px;letter-spacing:-.9px;display:flex;gap:11px;align-items:center}
.brand span,.strip span{color:#405878;font-size:14px}
.sky{padding:24px 30px;background-size:100% 100%;border-radius:18px;background-color:#e2f3ff}
.sky strong{font-size:clamp(50px,6vw,80px);letter-spacing:-4px;line-height:1.2}
.sky p{margin:4px 0;font-size:17px}
.strip{border:1px solid #dbe5f0;border-radius:14px;padding:16px 0;row-gap:14px}
.strip>div{flex:auto;display:flex;align-items:center;justify-content:center;gap:12px;border-right:1px solid #dbe5f0}
.strip>div:last-child{border:0}.strip b{font-size:21px;display:block}
@media(max-width:680px){.stMainBlockContainer{padding:3.4rem 1rem}
.strip>div{min-width:33%;gap:6px}.strip b{font-size:15px}.strip img{width:21px}
.sky{padding:16px;background-size:cover;background-position:60% center}
.sky p{font-size:14px}.brand{gap:6px}.stTabs [role=tab]{padding:8px}}
</style>""")
try:
    data = load("latest.json")
    hours = pd.DataFrame.from_dict(data["hours"], orient="index").sort_index()
    issue = datetime.fromisoformat(data["issued_at"])
    hours.index = pd.to_datetime(hours.index, utc=True).tz_convert(PKT)
    if not hours.index.equals(pd.date_range(issue, periods=25, freq="h")[1:].tz_convert(PKT)):
        raise ValueError("Incomplete forecast")
    hours = hours[list(LABELS)].astype(float)
    if hours.isna().any().any():
        raise ValueError("Missing value")
    hours["rain_occurrence"] *= 100
except (OSError, KeyError, ValueError, TypeError):
    st.error("Karachi forecast unavailable. A complete 24-hour issue has yet to arrive.")
    st.stop()

logo = icon('''<svg width="46" height="38" viewBox="0 0 46 38">
<circle cx="15" cy="16" r="9" fill="#ffa20b"/><circle cx="15" cy="16" r="13" fill="none"
stroke="#ff9600" stroke-width="4" stroke-dasharray="3 5"/>
<path d="M17 36a8 8 0 0 1 0-16 11 11 0 0 1 21 1 7.5 7.5 0 0 1 0 15Z" fill="#1357bc" stroke="white" stroke-width="2"/>
</svg>''')
st.html(f"""<div class="brand"><strong>{logo}AgentWeather</strong><span>Forecast issued {local(data['issued_at'])} PKT</span></div>""")


@st.fragment(run_every="2m")
def freshness():
    # A JSON-only deployment can leave an already open session on the old issue.
    try:
        updated = load("latest.json")["issued_at"]
    except (OSError, KeyError, ValueError, TypeError):
        st.warning("Refresh unavailable. Showing the last loaded forecast.")
        return
    if updated != data["issued_at"]:
        st.rerun()
    age = (datetime.now(timezone.utc) - issue).total_seconds() / 3600
    if age >= 2 or age < 0:
        st.warning("Stale forecast · Check the issue time before using these predictions.")


freshness()
forecast, activity, explorer, models = st.tabs([":material/calendar_month: Forecast",
    ":material/smart_toy: Agent activity", ":material/database: Data explorer", ":material/insights: Model insights"])

with forecast:
    st.title("Karachi, Pakistan", anchor=False)
    sky = base64.b64encode((ROOT / "karachi.png").read_bytes()).decode()
    first = hours.iloc[0]
    temp = hours.temperature_c
    st.html(f"""<div class="sky" style="background-image:linear-gradient(90deg,#e5f4ff 0%,#e5f4ffcc 20%,transparent 48%),url(data:image/png;base64,{sky})">
        <strong>{first.temperature_c:.1f}°C</strong><p>Forecast for {hours.index[0]:%d %b · %H:%M} PKT</p>
        <p>24h high <b>{temp.max():.1f}°</b>　 Low <b>{temp.min():.1f}°</b></p></div>""")
    items = [
        ("Humidity", f"{first.humidity_pct:.0f}%", "M12 2Q4 12 4 15a8 8 0 0 0 16 0Q20 12 12 2 M8 15q0 3 3 4", BLUE),
        ("Rain chance", f"{first.rain_occurrence:.1f}%", "M5 14a4 4 0 0 1 0-8a7 7 0 0 1 14 1a4 4 0 0 1 0 7Z M7 18l-2 4m8-4-2 4m8-4-2 4", BLUE),
        ("Wind", f"{first.wind_mps:.1f} m/s", "M1 8H12a3 3 0 1 0-3-3 M1 12H19a3 3 0 1 0-3-3 M3 16H13a3 3 0 1 1-3 3", BLUE),
        ("PM₂.₅ AQI", f"{first.aqi:.0f}", "M3 21Q7 14 16 9M6 17Q0 5 21 3Q21 23 6 17", "#138867"),
        ("UV index", f"{first.uv_index:.1f}", "M12 7a5 5 0 1 0 .01 0M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2", "#f18b00")]
    st.html('<div class="strip">' + ''.join(
        '<div>' + icon(f'<svg width="34" height="34" viewBox="0 0 24 24"><path fill="none" stroke="{color}" stroke-width="1.65" stroke-linecap="round" d="{path}"/></svg>') + f'<div><span>{label}</span><b>{value}</b></div></div>'
        for label, value, path, color in items) + '</div>')
    with st.container(border=True):
        a, b = st.columns([3, 1])
        a.subheader("Hourly forecast", anchor=False)
        metric = b.selectbox("Hourly metric", LABELS.keys(), format_func=LABELS.get, label_visibility="collapsed")
        unit = LABELS[metric]
        points = pd.DataFrame({"Hour": hours.index.strftime("%H:%M"), "Time": hours.index.strftime("%d %b %H:%M"),
                               "Forecast": hours[metric].values})
        low, high = points.Forecast.min(), points.Forecast.max()
        pad = max(.05, (high-low)*.2)
        chart = alt.Chart(points).encode(
            x=alt.X("Hour:O", sort=None, axis=alt.Axis(labelAngle=0, values=list(points.Hour[::3])), title="Hour ending · PKT"),
            y=alt.Y("Forecast:Q", scale=alt.Scale(domain=[max(0, low-pad), high+pad]), title=unit),
            tooltip=["Time:N", alt.Tooltip("Forecast:Q", title=unit, format=".3f")])
        area = chart.mark_area(color=BLUE, opacity=.10).encode(y2=alt.Y2(datum=max(0, low-pad)))
        line = chart.mark_line(color=BLUE, strokeWidth=3, point=alt.OverlayMarkDef(fill="white", stroke=BLUE, strokeWidth=2, size=38))
        st.altair_chart((area+line).properties(height=220).configure_view(stroke=None), width="stretch")
        with st.expander("All 24 hours and eight outputs"):
            st.dataframe(hours.rename(columns=LABELS).round(3), width="stretch")
    report = data["report"]
    with st.container(border=True):
        st.subheader(":material/article: Latest report", anchor=False)
        if report:
            st.caption(f"{local(report['issued_at'])} PKT · " + ("Groq lead" if report["source"] == "groq" else "Deterministic fallback"))
            st.write("**" + report["headline"] + "**")
            st.write(report["body"])
        else:
            st.info("No report available.")
    st.caption("Rain and UV predictions use archive proxy targets. Validation measures agreement with those estimates. These project forecasts are experimental.")

with activity:
    st.header("Agent activity", anchor=False)
    st.write(f"Forecast completed · 192 predictions · {len(data['alerts'])} alerts · {len(data['events'])} drift events")
    for event in data["alerts"]:
        name = event["hazard"].replace("_", " ").title()
        with st.expander(f"{name} · {event['severity']} · {local(event['first_target_at'])} – {local(event['last_target_at'])} PKT"):
            st.write(f"Peak {event['peak_value']:.1f} {event['unit']} · Threshold {event['threshold']}")
            for group, advice in event["advice"].items():
                st.write(f"**{group.replace('_', ' ').title()}** · {advice}")
    st.subheader("Report calls and failures")
    calls = pd.DataFrame(data["activity"])
    calls["time"] = calls.time.map(local)
    st.dataframe(calls.rename(columns={"time":"Issue (PKT)", "groq":"Groq status"}), hide_index=True)
    st.caption("Skipped means no new report was due. Unconfigured or failed calls use the deterministic fallback.")
    st.subheader("Agent failures · last 48 hours")
    if "failures" not in data:
        st.caption("Failure history unavailable for this issue.")
    elif data["failures"]:
        errors = pd.DataFrame(data["failures"])
        errors["time"] = errors.time.map(local)
        st.dataframe(errors.rename(columns={"time": "Issue (PKT)", "stage": "Stage"}), hide_index=True)
    else:
        st.caption("No failures recorded through this issue.")
    st.subheader("Drift monitoring")
    for event in data["events"]:
        st.warning(f"{event['metric']} · {event['type']} drift · {event['action']} · {local(event['time'])} PKT")
    st.caption("Checks need at least 24 samples. A missing score means insufficient comparable data.")
    st.dataframe(pd.DataFrame(data["checks"]), hide_index=True, height=602)

history = load("history.json")
with explorer:
    st.header("Karachi · 2023–2024")
    st.write("17,520 training examples · 24-hour lead · validation from 1 September 2024")
    field = st.selectbox("Historical target", LABELS.keys(), format_func=LABELS.get)
    entry = history[field]
    st.caption("Target source · " + entry["shap"]["target_source"])
    if field in ("rain_mm", "rain_occurrence", "uv_index"):
        st.info("Archive proxy target. Scores measure agreement with modeled estimates. Only 13 wet validation hours were available.")
    monthly = pd.DataFrame.from_dict(entry["monthly"], orient="index", columns=["Target hours", "Monthly mean"])
    monthly = monthly.reindex(pd.period_range("2023-01", "2024-12", freq="M").astype(str))
    monthly["Target hours"] = monthly["Target hours"].fillna(0).astype(int)
    if field == "rain_occurrence":
        monthly["Monthly mean"] *= 100
    if field == "wind_deg":
        monthly = monthly.drop(columns="Monthly mean")
    st.subheader("Monthly target coverage")
    st.bar_chart(monthly["Target hours"], color=BLUE)
    st.dataframe(monthly, height=300)
    st.caption("Months use Karachi target time. Empty hours have no usable label. Direction is circular, so its arithmetic mean is omitted.")
with models:
    st.header("Model insights")
    output = st.selectbox("Model output", LABELS.keys(), format_func=LABELS.get)
    result = history[output]
    x = result["shap"]
    family, version = data["models"][output]
    st.write(f"Forecast model · {family} v{version}　 |　 Validation pairs · {result['pairs']:,}")
    st.caption("September–December 2024 validation · Rain probability uses Brier score for selection. Other outputs use MAE. Rain and UV use archive proxies. Rain probability errors use a 0–1 scale.")
    st.dataframe(pd.DataFrame(result["scores"]).T.round(5))
    st.subheader("SHAP contributions · validation example")
    st.write(f"{x['model_family']} v1 · {local(x['target_time'])} PKT · Prediction {x['prediction']:.4g}")
    st.caption(f"Origin {local(x['origin'])} PKT · {x['target_source']} · Up to 12 strongest features by absolute component contribution. Positive values increase the explained output.")
    for i, component in enumerate(x["output_components"]):
        st.write(f"**{component}** · Base {x['base_values'][i]:.4g} · Explained value {x['explained_values'][i]:.4g}")
        frame = pd.DataFrame([{"Feature": f["feature"], "SHAP": f["shap_values"][i]} for f in x["attributions"]])
        st.altair_chart(alt.Chart(frame).mark_bar().encode(
            y=alt.Y("Feature:N", sort="-x", title=None), x="SHAP:Q",
            color=alt.condition(alt.datum.SHAP >= 0, alt.value(BLUE), alt.value("#d66827")),
            tooltip=["Feature", "SHAP"]), width="stretch")
st.caption("Weather · OpenWeather and NOAA  /  PM₂.₅ NowCast · [PAQI via Hawanama](https://hawanama.org) and OpenAQ  /  "
           "Hourly rainfall labels and UV estimates adapted from [Open-Meteo](https://open-meteo.com/) "
           "and Copernicus ERA5 under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).")
