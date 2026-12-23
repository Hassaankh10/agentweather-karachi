"""Public Karachi forecast viewer. Runs without provider credentials."""
import base64
import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from astral import Observer
from astral.sun import sun

ROOT = Path(__file__).parent
PKT = ZoneInfo("Asia/Karachi")
KARACHI = Observer(latitude=24.8607, longitude=67.0011)
LABELS = {"temperature_c": "Temperature (°C)", "humidity_pct": "Humidity (%)",
          "rain_occurrence": "Rain chance (%)", "rain_mm": "Rainfall (mm/h)",
          "wind_mps": "Wind speed (m/s)", "wind_deg": "Direction (°)",
          "aqi": "PM₂.₅ AQI", "uv_index": "UV index"}
METRIC_GLYPHS = dict(zip(LABELS.values(), (
    "device_thermostat", "humidity_percentage", "rainy", "water_drop",
    "air", "explore", "eco", "light_mode",
)))
BLUE = "#0066CC"
st.set_page_config(page_title="Karachi · AgentWeather", page_icon="🌤️", layout="wide")


def local(stamp):
    return datetime.fromisoformat(stamp).astimezone(PKT).strftime("%d %b %Y · %H:%M")


def icon(svg):
    image = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
    return '<img alt="" src="data:image/svg+xml;base64,' + base64.b64encode(image.encode()).decode() + '">'


def load(name):
    return json.loads((ROOT / name).read_text())


st.html(ROOT / "style.css")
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

PATHS = {
    "Humidity": "M12 2Q4 12 4 15a8 8 0 0 0 16 0Q20 12 12 2 M8 15q0 3 3 4",
    "Rain chance": "M5 14a4 4 0 0 1 0-8a7 7 0 0 1 14 1a4 4 0 0 1 0 7Z M7 18l-2 4m8-4-2 4m8-4-2 4",
    "Wind": "M2 8H12a3 3 0 1 0-3-3 M2 12H19a3 3 0 1 0-3-3 M3 16H13a3 3 0 1 1-3 3",
    "PM₂.₅ AQI": "M3 21Q7 14 16 9M6 17Q0 5 21 3Q21 23 6 17",
    "UV index": "M12 7a5 5 0 1 0 .01 0M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2",
    "Latest report": "M3 3h18v18H3zM7 8h10M7 12h10M7 16h6",
    "Predictions generated": "M14 2L4 14h7l-1 8 10-12h-7z",
    "Active alerts": "M5 15V9a7 7 0 1 1 14 0v6l2 2H3zM10 20q2 3 4 0",
    "Drift events": "M12 2L3 6v5q1 7 9 11 8-4 9-11V6zM8 12l3 3 5-6",
}


def symbol(name, color=BLUE):
    return icon(f'<svg width="21" height="21" viewBox="0 0 24 24"><path fill="none" stroke="{color}" '
                f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="{PATHS[name]}"/></svg>')


def badge(label, tone="quiet"):
    return f'<span class="aw-badge {escape(tone)}">{escape(label)}</span>'


def heading(title, subtitle="", tag="", large=False):
    size = 1 if large else 2
    st.html(f'<div class="aw-between"><div><h{size} class="aw-title {"large" if large else ""}">'
            f'{escape(title)}</h{size}><div class="aw-muted">{escape(subtitle)}</div></div>{tag}</div>')


def card(name, value, note="", tag="", tone=""):
    color = {"warning": "#b45309", "severe": "#ba1a1a", "normal": "#1a7f37"}.get(tone, BLUE)
    return (f'<article class="aw-stat {escape(tone)}"><div class="aw-between">{name}{symbol(name, color)}</div>'
            f'<div class="aw-value">{value}{tag}</div><div class="aw-muted">{escape(note)}</div></article>')


def table(frame, label, selected=None, mobile_hint=""):
    """Scrollable tables with text labels for every color-coded state."""
    def cell(key, value):
        if pd.isna(value):
            return "—"
        if key in ("Groq status", "Status"):
            tone = {"skipped": "quiet", "insufficient_samples_or_reference": "quiet",
                    "above_threshold": "warning", "normal": "normal", "success": "success",
                    "not_configured": "not_configured"}.get(value, "failed")
            text = "Insufficient data" if value == "insufficient_samples_or_reference" else value.replace("_", " ")
            return badge(text, tone)
        return escape(str(value))

    headers = "".join(f'<th scope="col">{escape(str(k))}</th>' for k in frame.columns)
    body = []
    for row in frame.itertuples(index=False, name=None):
        chosen = selected is not None and row[0] == selected
        cells = [cell(k, v) for k, v in zip(frame.columns, row)]
        if chosen:
            cells[0] += badge("Selected", "normal")
        body.append('<tr class="' + ("chosen" if chosen else "") + '"><td>' + "</td><td>".join(cells) + "</td></tr>")
    hint = f'<p class="aw-table-hint">{escape(mobile_hint)}</p>' if mobile_hint else ""
    st.html(f'{hint}<div class="aw-scroll" tabindex="0" role="region" aria-label="{escape(label)}">'
            f'<table><thead><tr>{headers}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def plot(chart, height=220):
    styled = (chart.properties(height=height, background="transparent")
              .configure_view(stroke=None)
              .configure_axis(domain=False, ticks=False, gridColor="#e6e8f1", labelColor="#414753",
                              labelFontSize=11, labelPadding=9, title=None))
    st.altair_chart(styled, width="stretch", theme=None)


logo = icon('''<svg width="25" height="25" viewBox="0 0 24 24">
<g fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round"><circle cx="9" cy="9" r="4"/>
<path d="M9 1v1M1 9h1M3.4 3.4l1 1m10-1-1 1M3 15l1-1"/></g>
<path fill="#dfe8ff" stroke="#0066cc" d="M8 21a4 4 0 1 1 0-8 6 6 0 0 1 12 0 4 4 0 0 1-1 8Z"/></svg>''')


@lru_cache(maxsize=4)
def solar_times(day):
    return sun(KARACHI, date=day, tzinfo=PKT)


def phase_at(when):
    local_time = when.astimezone(PKT)
    solar = solar_times(local_time.date())
    if solar["dawn"] <= local_time < solar["sunrise"]:
        return "dawn"
    if solar["sunrise"] <= local_time < solar["sunset"]:
        return "day"
    if solar["sunset"] <= local_time < solar["dusk"]:
        return "dusk"
    return "night"


@st.fragment(run_every="2m")
def freshness(phase, previewing):
    # JSON-only deployments must also update sessions that are already open.
    try:
        updated = load("latest.json")["issued_at"]
    except (OSError, KeyError, ValueError, TypeError):
        updated = None
    if updated and updated != data["issued_at"]:
        st.rerun()
    stale = not 0 <= (datetime.now(timezone.utc) - issue).total_seconds() < 7200
    stamp = issue.astimezone(PKT)
    if not previewing and phase_at(datetime.now(PKT)) != phase:
        st.rerun()
    st.html(f'<div class="aw-head" data-phase="{phase}"><div class="aw-brand"><div class="aw-logo">{logo}</div>'
            f'<div>AgentWeather<small>Karachi, Pakistan</small></div></div>'
            f'<div class="aw-stamp {"old" if stale or not updated else ""}">Issued {stamp:%d %b · %H:%M} PKT</div></div>')
    if not updated:
        st.warning("Refresh unavailable. Showing the last loaded forecast.")
    if stale:
        st.warning("Stale forecast · Check the issue time before using these predictions.")


previewing = st.session_state.get("preview_enabled", False)
preview_hour = max(0, min(len(hours) - 1, st.session_state.get("aw_hour_timeline", {}).get("hour", 0) or 0))
target = hours.index[preview_hour if previewing else 0]
scene_time = target if previewing else datetime.now(PKT)
phase = phase_at(scene_time)
solar = solar_times(scene_time.date())
sunrise, sunset = (solar[event] + timedelta(seconds=30) for event in ("sunrise", "sunset"))
freshness(phase, previewing)
PAGES = (("partly_cloudy_day", "Forecast"), ("smart_toy", "Agent activity"),
         ("database", "Data explorer"), ("monitoring", "Model insights"))
tab_labels = [f":material/{icon}: {name}" for icon, name in PAGES]
navigation = st.components.v2.component(
    "agentweather_refraction", html='<span hidden></span>', js=(ROOT / "refraction.js").read_text(),
)(
    key="aw_refraction",
    data={
        "pages": [{"icon": icon, "name": name} for icon, name in PAGES],
        "metrics": METRIC_GLYPHS,
        "hour_scenes": [phase_at(hour) for hour in hours.index],
    },
    on_navigate_change=lambda: None,
)
if isinstance(navigation.navigate, int) and 0 <= navigation.navigate < len(tab_labels):
    st.session_state.aw_page = tab_labels[navigation.navigate]
forecast, activity, explorer, models = st.tabs(tab_labels, key="aw_page", on_change="rerun")


# Keep the drag in the browser; send only the committed hour to Streamlit.
hour_timeline = st.components.v2.component(
    "agentweather_hour_timeline",
    html='''<div class="timeline">
        <div class="timeline-top"><label for="hour">Forecast hour (PKT)</label>
            <output for="hour" class="selected-hour"></output></div>
        <input id="hour" type="range" min="0" max="23" step="1"
            aria-describedby="timeline-help">
        <div class="timeline-scale" aria-hidden="true"></div>
        <small id="timeline-help">Drag or use arrow keys · Release to update the forecast</small>
    </div>''',
    css='''
        .timeline { box-sizing:border-box; padding:12px 14px 10px; border-radius:19px;
            background:#f5f8fddd; border:1px solid #dce4f1; color:#26374e;
            font:inherit; --progress:0%; --accent:#0066cc; --track:#ced9e8 }
        .timeline-top { display:flex; align-items:baseline; justify-content:space-between;
            gap:8px; font-size:13px; font-weight:600; flex-wrap:wrap }
        .selected-hour { color:#004e9f; font-variant-numeric:tabular-nums; }
        input { appearance:none; -webkit-appearance:none; display:block; width:100%; margin:3px 0 0;
            height:36px; background:transparent; cursor:ew-resize; touch-action:pan-y }
        input::-webkit-slider-runnable-track { height:8px; border-radius:999px;
            background:linear-gradient(90deg,var(--accent) var(--progress),var(--track) var(--progress)) }
        input::-moz-range-track { height:8px; border-radius:999px;
            background:linear-gradient(90deg,var(--accent) var(--progress),var(--track) var(--progress)) }
        input::-webkit-slider-thumb { appearance:none; -webkit-appearance:none;
            width:22px; height:22px; margin-top:-7px; border-radius:50%; background:white;
            border:2px solid var(--accent); box-shadow:0 2px 6px #004e9f38 }
        input::-moz-range-thumb { width:18px; height:18px; border-radius:50%; background:white;
            border:2px solid var(--accent); box-shadow:0 2px 6px #004e9f38 }
        input:focus-visible { outline:2px solid var(--accent); outline-offset:1px; border-radius:12px }
        input:disabled { cursor:default; opacity:.55 }
        .timeline-scale { position:relative; margin:0 11px; height:27px; }
        .tick { position:absolute; width:1px; height:5px; background:#8292aa; }
        .tick.major { height:9px; background:#526780 }
        .tick-label { position:absolute; top:12px; transform:translateX(-50%);
            font-size:10px; font-variant-numeric:tabular-nums; color:#526780; white-space:nowrap }
        .tick-label.first { transform:none }
        .tick-label.last { transform:translateX(-100%) }
        #timeline-help { display:block; color:#526780; font-size:11px; margin-top:5px }
        @media (max-width:400px) { .timeline { padding-inline:10px } .tick-label { font-size:9px } }
        @media (prefers-contrast:more) { .timeline { background:white; border-color:#737884; --track:#b5c0cf } }
    ''',
    js='''export default function ({parentElement, data, setStateValue}) {
        const root = parentElement.querySelector('.timeline');
        const slider = root.querySelector('input');
        const output = root.querySelector('output');
        const scale = root.querySelector('.timeline-scale');
        const doc = root.ownerDocument;
        const view = doc.defaultView;
        const last = data.hours.length - 1;
        slider.max = last;
        slider.value = data.selected;
        slider.disabled = !data.enabled;
        scale.replaceChildren();
        data.hours.forEach((hour, i) => {
            const major = i === 0 || i === last || i % 6 === 0;
            const left = (i / last * 100) + '%';
            const tick = doc.createElement('span');
            tick.className = 'tick' + (major ? ' major' : '');
            tick.style.left = left;
            scale.append(tick);
            if (major) {
                const label = doc.createElement('span');
                label.className = 'tick-label' + (i === 0 ? ' first' : i === last ? ' last' : '');
                label.style.left = left;
                label.textContent = hour.time;
                scale.append(label);
            }
        });
        let frame = 0;
        let committed = data.selected;
        function paint() {
            frame = 0;
            const i = Number(slider.value);
            const hour = data.hours[i];
            root.style.setProperty('--progress', (i / last * 100) + '%');
            output.textContent = hour.label + ' · ' + hour.temperature;
            slider.setAttribute('aria-valuetext', hour.label + ' PKT');
            if (!data.enabled) return;
            const head = doc.querySelector('.aw-head');
            const hero = doc.querySelector('.aw-hero');
            if (head && head.dataset.phase !== hour.scene) head.dataset.phase = hour.scene;
            if (hero && hero.dataset.scene !== hour.scene) hero.dataset.scene = hour.scene;
        }
        function input() { if (!frame) frame = view.requestAnimationFrame(paint); }
        function change() {
            const i = Number(slider.value);
            if (i !== committed) { committed = i; setStateValue('hour', i); }
        }
        slider.addEventListener('input', input);
        slider.addEventListener('change', change);
        paint();
        return () => {
            view.cancelAnimationFrame(frame);
            slider.removeEventListener('input', input);
            slider.removeEventListener('change', change);
        };
    }''',
)


with forecast:
    first = hours.loc[target]
    temp = hours.temperature_c
    aqi = round(first.aqi)
    air = next((e for e in data["alerts"] if e["hazard"] == "air_quality"
                and datetime.fromisoformat(e["first_target_at"]) <= target <= datetime.fromisoformat(e["last_target_at"])), None)
    severity = air["severity"] if air else "normal"
    air_tag = badge(f"Air quality {severity} · PM₂.₅ AQI {aqi}", severity)
    forecast_label = "Preview" if previewing else "Forecast"
    rain = "Rain likely" if first.rain_occurrence >= 70 else "Low rain chance" if first.rain_occurrence < 25 else "Possible rain"
    st.html(f"""<div class="aw-between"><div><h1 class="aw-title large">Karachi, Pakistan</h1>
        <div class="aw-muted">24-hour autonomous forecast · {forecast_label} for {target:%H:%M} PKT</div></div>{air_tag}</div>
        <article class="aw-panel aw-hero" data-scene="{phase}"><div class="aw-hero-copy"><small>{forecast_label} for {target:%d %b · %H:%M} PKT</small>
        <div class="aw-value">{first.temperature_c:.1f}°C<span>{rain}</span></div>
        <div class="aw-muted">Sunrise {sunrise:%H:%M} · Sunset {sunset:%H:%M} PKT</div>
        <div class="aw-muted">24h high <strong>{temp.max():.1f}°</strong>　·　Low <strong>{temp.min():.1f}°</strong></div></div>
        <div class="aw-art" aria-hidden="true">
            <img data-art="day" src="app/static/karachi.jpg" alt="" loading="eager">
            <img data-art="twilight" src="app/static/karachi-twilight.jpg" alt="" loading="eager">
            <img data-art="night" src="app/static/karachi-night.jpg" alt="" loading="eager">
        </div></article>""")
    with st.expander("Preview all 24 hours", icon=":material/schedule:"):
        with st.container(key="aw_hour_preview"):
            enabled = st.toggle("Preview a forecast hour", key="preview_enabled",
                                help="Switch off to return to Karachi’s current time of day.")
            hour_timeline(
                key="aw_hour_timeline", default={"hour": 0}, on_hour_change=lambda: None,
                data={"enabled": enabled, "selected": preview_hour, "hours": [
                    {"time": hour.strftime("%H:%M"), "label": hour.strftime("%d %b · %H:%M"),
                     "temperature": f"{row.temperature_c:.1f}°C", "scene": phase_at(hour)}
                    for hour, row in hours.iterrows()
                ]},
            )
    direction = "N NE E SE S SW W NW".split()[int((first.wind_deg + 22.5) // 45) % 8]
    cards = [
        card("Humidity", f"{first.humidity_pct:.0f}%", f"24h range {hours.humidity_pct.min():.0f}–{hours.humidity_pct.max():.0f}%"),
        card("Rain chance", f"{first.rain_occurrence:.1f}%", f"{first.rain_mm:.2f} mm forecast"),
        card("Wind", f"{first.wind_mps:.1f} m/s", f"From {direction} · {first.wind_deg:.0f}°"),
        card("PM₂.₅ AQI", aqi, "US EPA NowCast", badge(severity.title(), severity), severity),
        card("UV index", f"{first.uv_index:.1f}", f"24h peak {hours.uv_index.max():.1f}"),
    ]
    st.html('<div class="aw-grid">' + ''.join(cards) + '</div>')
    with st.container(key="awcard_hourly"):
        a, b = st.columns([3, 1], vertical_alignment="center")
        with a:
            heading("Hourly forecast", "24-hour trajectory · Hour ending PKT")
        metric = b.selectbox("Hourly metric", LABELS.keys(), format_func=LABELS.get, label_visibility="collapsed")
        unit = LABELS[metric]
        points = pd.DataFrame({"Hour": hours.index.strftime("%H:%M"), "Time": hours.index.strftime("%d %b %H:%M"),
                               "Forecast": hours[metric].values})
        low, high = points.Forecast.min(), points.Forecast.max()
        pad = max(.05, (high-low)*.2)
        bottom = low - pad if metric == "temperature_c" else max(0, low-pad)
        chart = alt.Chart(points).encode(
            x=alt.X("Hour:O", sort=None, axis=alt.Axis(labelAngle=0, values=list(points.Hour[::3]), labelOverlap=True)),
            y=alt.Y("Forecast:Q", scale=alt.Scale(domain=[bottom, high+pad], nice=False), axis=alt.Axis(tickCount=5)),
            tooltip=["Time:N", alt.Tooltip("Forecast:Q", title=unit, format=".3f")])
        fill = alt.Gradient(gradient="linear", x1=0, x2=0, y1=0, y2=1,
                            stops=[alt.GradientStop(color="#cce5ff", offset=0), alt.GradientStop(color="#ffffff00", offset=1)])
        area = chart.mark_area(color=fill).encode(y2=alt.Y2(datum=bottom))
        line = chart.mark_line(color=BLUE, strokeWidth=3, point=alt.OverlayMarkDef(fill="white", stroke=BLUE, strokeWidth=2, size=48))
        plot(area+line, 205)
        with st.expander("All 24 hours and eight outputs", icon=":material/table_rows:"):
            hourly = hours.rename(columns=LABELS).round(3)
            hourly.insert(0, "Hour ending (PKT)", hours.index.strftime("%d %b · %H:%M"))
            table(hourly, "Hourly forecast")
    report = data["report"]
    if report:
        source = "Groq lead" if report["source"] == "groq" else "Deterministic fallback"
        report_issue = datetime.fromisoformat(report["issued_at"])
        earlier = report_issue < issue
        title = "Report from an earlier forecast" if earlier else "Latest report"
        coverage = f"{local(report['first_target_at'])} – {local(report['last_target_at'])} PKT"
        st.html(f"""<article class="aw-panel aw-report"><div class="aw-between">
            <h2 class="aw-title">{symbol("Latest report")}{title}</h2>
            <span class="aw-muted">{source} · Issued {local(report['issued_at'])} PKT</span></div>
            <div class="aw-muted">Forecast hours covered · {coverage}</div>
            <h3>{escape(report['headline'])}</h3><div class="aw-copy">{escape(report['body'])}</div></article>""")
    else:
        st.info("No report available.")
    st.caption("Experimental forecasts. Rain and UV validation measures agreement with archive proxies.")

with activity:
    alerts, events = data["alerts"], data["events"]
    failures = data.get("failures")
    calls = pd.DataFrame(data["activity"])
    recorded = pd.DatetimeIndex(pd.to_datetime(calls.time, utc=True)).unique()
    missing = pd.date_range(recorded.min(), issue, freq="h").difference(recorded)
    failure_status = badge("Failure history unavailable") if failures is None else badge(
        f"{len(failures)} recorded failures · Last 48 hours", "severe" if failures else "normal")
    coverage_status = badge(f"Missing issue hours · {len(missing)}", "warning") if len(missing) else ""
    status = f'<div class="aw-status">{failure_status}{coverage_status}</div>'
    count = len(hours) * len(LABELS)
    heading("Agent activity", f"Forecast completed · {count} predictions · {len(alerts)} alerts · {len(events)} drift events",
            status, large=True)
    st.html('<div class="aw-grid stats">' +
            card("Predictions generated", count, "24 hours × 8 outputs") +
            card("Active alerts", len(alerts), "Across the forecast window", tone="warning" if alerts else "normal") +
            card("Drift events", len(events), "Data and model checks", tone="warning" if events else "normal") + '</div>')
    windows = []
    for event in alerts:
        name = escape(event["hazard"].replace("_", " ").title())
        tone = escape(event["severity"])
        advice = "\n".join(f"<strong>{escape(group.replace('_', ' ').title())}</strong> · {escape(text)}"
                           for group, text in event["advice"].items())
        windows.append(f"""<details class="aw-window {tone}" {'open' if tone == 'severe' else ''}>
            <summary class="aw-summary">{badge(tone.title(), tone)} {name}
            <time>{local(event['first_target_at'])} – {local(event['last_target_at'])} PKT</time></summary>
            <div class="aw-copy">Peak {event['peak_value']:.1f} {escape(event['unit'])} · Threshold {escape(str(event['threshold']))}
            {advice}</div></details>""")
    heading("Active alert windows", "Expand an alert for thresholds and guidance." if alerts else "No active alerts.")
    if windows:
        st.html("".join(windows))
    heading("Report calls and failures", "Skipped means no new report was due. Failed or unconfigured calls use the deterministic fallback.")
    if len(missing):
        st.caption(f"{len(missing)} hours missing from the displayed history. Latest missing issue · "
                   f"{local(missing.max().isoformat())} PKT. "
                   "The failure count only covers recorded agent errors.")
    calls["time"] = calls.time.map(local)
    calls["latency_ms"] = calls.latency_ms.astype("Int64")
    table(calls.rename(columns={"time": "Issue (PKT)", "alerts": "Alerts", "events": "Events",
                                "groq": "Groq status", "latency_ms": "Latency (ms)"}), "Report calls")
    if failures:
        heading("Agent failures · last 48 hours")
        errors = pd.DataFrame(failures)
        errors["time"] = errors.time.map(local)
        table(errors.rename(columns={"time": "Issue (PKT)", "stage": "Stage"}), "Agent failures")
    a, b = st.columns([2, 1], vertical_alignment="center")
    with a:
        heading("Drift monitoring", "Checks need at least 24 samples. A missing score means insufficient comparable data.")
    scope = b.segmented_control("Drift type", ["All", "Data", "Model"], default="All", label_visibility="collapsed")
    for event in events:
        st.warning(f"{event['metric']} · {event['type']} drift · {event['action']} · {local(event['time'])} PKT")
    checks = pd.DataFrame(data["checks"])
    if scope and scope != "All":
        checks = checks[checks["type"] == scope.lower()]
    table(checks.round(4).rename(columns=str.title), "Drift checks")

history = load("history.json")
with explorer:
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    with a:
        heading("Karachi · 2023–2024", "17,520 training examples · 24-hour lead · Validation from 1 September 2024", large=True)
    field = b.selectbox("Historical target", LABELS.keys(), format_func=LABELS.get)
    entry = history[field]
    if field in ("rain_mm", "rain_occurrence", "uv_index"):
        rain_note = " Only 13 wet validation hours were available." if field != "uv_index" else ""
        st.info("Archive proxy target. Scores measure agreement with modeled estimates." + rain_note)
    monthly = pd.DataFrame.from_dict(entry["monthly"], orient="index", columns=["Target hours", "Monthly mean"])
    monthly = monthly.reindex(pd.period_range("2023-01", "2024-12", freq="M").astype(str))
    monthly["Target hours"] = monthly["Target hours"].fillna(0).astype(int)
    if field == "rain_occurrence":
        monthly["Monthly mean"] *= 100
    if field == "wind_deg":
        monthly = monthly.drop(columns="Monthly mean")
    monthly = monthly.rename_axis("Month").reset_index().round(3)
    mean_label = f"Mean {LABELS[field]}"
    tooltips = ["Month:O", "Target hours:Q"]
    if "Monthly mean" in monthly:
        tooltips.append(alt.Tooltip("Monthly mean:Q", title=mean_label))
    with st.container(key="awcard_history"):
        heading("Monthly target coverage", "Target source · " + entry["shap"]["target_source"], badge("Jan 2023 – Dec 2024"))
        axis = alt.Axis(values=list(monthly.Month[::4]), labelAngle=0, labelOverlap="greedy",
                        labelExpr="timeFormat(timeParse(datum.label, '%Y-%m'), '%b %y')")
        plot(alt.Chart(monthly).mark_bar(color=BLUE, cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(
            x=alt.X("Month:O", axis=axis), y="Target hours:Q", tooltip=tooltips))
    table(monthly.rename(columns={"Monthly mean": mean_label}), "Historical target coverage")
    st.caption("Months use Karachi target time. Empty hours have no usable label. Direction is circular, so its arithmetic mean is omitted.")

with models:
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    output = b.selectbox("Model output", LABELS.keys(), format_func=LABELS.get)
    result = history[output]
    x = result["shap"]
    family, version = data["models"][output]
    with a:
        heading("Model insights", f"Forecast model · {family} v{version} · {result['pairs']:,} validation pairs", large=True)
    heading("Model comparison", "September–December 2024 validation · Selected model for the original v1 snapshot")
    scores = pd.DataFrame(result["scores"]).T.round(5).rename(columns=str.upper)
    table(scores.rename_axis("Model").reset_index(), "Validation scores", x["model_family"],
          mobile_hint="Swipe or scroll sideways to see every score.")
    st.caption("Rain probability uses Brier score for selection. Other outputs use MAE. Rain and UV use archive proxies. Rain probability errors use a 0–1 scale.")
    with st.container(key="awcard_shap"):
        heading("SHAP contributions · validation example", f"{x['model_family']} v1 · {local(x['target_time'])} PKT",
                badge(f"Prediction {x['prediction']:.4g}"))
        st.caption(f"Origin {local(x['origin'])} PKT · {x['target_source']} · Up to 12 strongest features by absolute component contribution. Positive values increase the explained output.")
        for i, component in enumerate(x["output_components"]):
            st.write(f"**{component}** · Base {x['base_values'][i]:.4g} → Explained value {x['explained_values'][i]:.4g}")
            frame = pd.DataFrame([{"Feature": f["feature"], "SHAP": f["shap_values"][i]} for f in x["attributions"]])
            plot(alt.Chart(frame).mark_bar(cornerRadius=3).encode(
                y=alt.Y("Feature:N", sort="-x"), x="SHAP:Q",
                color=alt.condition(alt.datum.SHAP >= 0, alt.value(BLUE), alt.value("#d66827")),
                tooltip=["Feature", "SHAP"]), 310)

st.caption("Weather · OpenWeather and NOAA  /  PM₂.₅ NowCast · [PAQI via Hawanama](https://hawanama.org) and OpenAQ  /  "
           "Hourly rainfall labels and UV estimates adapted from [Open-Meteo](https://open-meteo.com/) "
           "and Copernicus ERA5 under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).")
