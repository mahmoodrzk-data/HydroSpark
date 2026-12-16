"""
streamlit_app.py - Interactive web dashboard for HydroSight.

Run from the project root:
    streamlit run streamlit_app.py

The dashboard is a thin presentation layer: every number it shows comes from
the same ``src`` backend used by the CLI (database, validators, analytics,
reports), so both interfaces always agree.

Pages (sidebar navigation)
--------------------------
1. Overview            - KPI cards, station map, river health and WQI trend
2. Water Quality       - parameter trends, distributions, statistics, outliers
3. Pollution Incidents - frequency charts, hotspots and a filterable log
4. Alerts              - NWQS threshold breaches for monitoring teams
5. Data Management     - Create / Read / Update / Delete forms for all tables
6. Reports             - executive summary preview and one-click downloads
"""

import os
from datetime import date
from pathlib import Path
from typing import Any, Callable, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import analytics, database, reports, seed_data
from src.config import (
    APP_NAME,
    APP_TAGLINE,
    DEFAULT_DB_PATH,
    EXPORT_DIR,
    INCIDENT_CATEGORIES,
    INCIDENT_STATUSES,
    MALAYSIAN_STATES,
    PARAMETERS,
    POLLUTION_SOURCES,
    SEVERITY_LEVELS,
    STATION_TYPES,
    THRESHOLDS,
)
from src.validators import HydroSightError

# The HYDROSIGHT_DB environment variable lets tests point the app at a temporary database.
DB_PATH: Path = Path(os.environ.get("HYDROSIGHT_DB", str(DEFAULT_DB_PATH)))

# Fixed colour per river (categorical palette, assigned in a fixed order so a
# river keeps its colour on every chart and after every filter).
RIVER_COLORS: dict[str, str] = {
    "Sungai Selangor": "#257de0",
    "Sungai Kinta": "#f47230",
    "Sungai Penchala": "#00b894",
    "Sungai Way": "#6a4ce2",
}
FALLBACK_COLORS: list[str] = ["#f2a600", "#ee7fac", "#008a17", "#ec4647"]

# Up to 8 stations can be compared one by one (8 categorical slots, fixed order).
STATION_COLORS: list[str] = ["#257de0", "#f47230", "#00b894", "#f2a600",
                             "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]

# Status colours (reserved for health / alert states, never for series).
CLASS_COLORS: dict[str, str] = {
    "Class I": "#0aac23", "Class II": "#0aac23", "Class III": "#fbb315",
    "Class IV": "#f18a59", "Class V": "#dc3c3d",
}
ALERT_COLORS: dict[str, str] = {"NORMAL": "#0aac23", "WARNING": "#fbb315", "CRITICAL": "#dc3c3d"}
SEVERITY_COLORS: dict[str, str] = {"Low": "#0aac23", "Medium": "#fbb315", "High": "#f18a59",
                                   "Critical": "#dc3c3d"}

DATE_COLUMN = {"sample_date": st.column_config.DateColumn("sample_date", format="YYYY-MM-DD")}

PARAM_LABELS: dict[str, str] = {"wqi": "Water Quality Index"} | {
    key: f"{spec['label']}" + (f" ({spec['unit']})" if spec["unit"] else "") for key, spec in PARAMETERS.items()
}


# ==========================================================================
# Data loading helpers
# ==========================================================================
def river_color_map(names: list[str]) -> dict[str, str]:
    """
    Return a stable colour for every river name.

    Args:
        names: River names that appear in a chart.

    Returns:
        Mapping of river name -> hex colour.
    """
    colors = dict(RIVER_COLORS)
    extra = [name for name in sorted(set(names)) if name not in colors]
    for index, name in enumerate(extra):
        colors[name] = FALLBACK_COLORS[index % len(FALLBACK_COLORS)]
    return colors


def load_data() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Load enriched readings and incidents from the database.

    Returns:
        A tuple (enriched_readings, incidents). Both are empty on error.
    """
    try:
        readings = analytics.enrich_readings(database.get_readings(DB_PATH))
        incidents = database.get_incidents(DB_PATH)
        return readings, incidents
    except HydroSightError as error:
        st.error(f"Could not load data: {error}")
        return [], []


def readings_frame(readings: list[dict[str, Any]]) -> pd.DataFrame:
    """
    Convert enriched readings to a DataFrame with a real date column.

    Args:
        readings: Enriched readings.

    Returns:
        A DataFrame (empty if there are no readings).
    """
    frame = pd.DataFrame(readings)
    if frame.empty:
        return frame
    frame["sample_date"] = pd.to_datetime(frame["sample_date"])
    return frame.drop(columns=["breaches"], errors="ignore")


def style_figure(figure: go.Figure, height: int = 380) -> go.Figure:
    """
    Apply a consistent, quiet chart style (thin grid, readable fonts, hover).

    Args:
        figure: A Plotly figure.
        height: Chart height in pixels.

    Returns:
        The styled figure.
    """
    figure.update_layout(
        height=height, margin={"l": 10, "r": 10, "t": 50, "b": 10},
        legend={"orientation": "h", "yanchor": "top", "y": -0.18, "x": 0, "title": None},
        hovermode="closest", font={"size": 13},
    )
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(gridcolor="rgba(128,128,128,0.2)")
    return figure


def show_flash() -> None:
    """
    Show (once) a success message stored before the last page rerun.

    Returns:
        None.
    """
    message = st.session_state.pop("flash", None)
    if message:
        st.success(message)
    return None


def run_action(action: Callable[[], Any], success_message: str) -> bool:
    """
    Run a database action, show errors nicely and refresh the page on success.

    Args:
        action: A function with no arguments that performs the change.
        success_message: Message shown after the page refreshes.

    Returns:
        False if the action failed (on success the page reruns immediately).
    """
    try:
        action()
    except HydroSightError as error:
        st.error(f"❌ {error}")
        return False
    st.session_state["flash"] = f"✅ {success_message}"
    st.rerun()
    return True


# ==========================================================================
# Page 1: Overview
# ==========================================================================
def page_overview(readings: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> None:
    """
    Render KPI cards, station map, river health bars and monthly WQI trend.

    Args:
        readings: Enriched readings.
        incidents: Incident records.

    Returns:
        None.
    """
    st.title("🌊 River Health Overview")
    st.caption("DOE Malaysia Water Quality Index (WQI) across monitored rivers. "
               "Class I-II = clean, III = acceptable, IV-V = polluted.")
    if not readings:
        st.info("No readings yet. Add data in **Data Management**.")
        return None
    kpis = analytics.dashboard_kpis(readings, incidents)
    cols = st.columns(5)
    cols[0].metric("Average WQI", f"{kpis['mean_wqi']}", kpis["overall_class"], delta_color="off", delta_arrow="off")
    cols[1].metric("WQI trend", kpis["overall_trend"], f"{kpis['trend_slope']:+.2f} pts/month")
    cols[2].metric("Stations", kpis["stations_monitored"], f"{kpis['total_readings']} samples", delta_color="off", delta_arrow="off")
    cols[3].metric("🔴 Critical samples", kpis["critical_alerts"], f"{kpis['warning_alerts']} warnings",
                   delta_color="off", delta_arrow="off")
    cols[4].metric("Incidents", kpis["total_incidents"], f"{kpis['open_incidents']} open", delta_color="off", delta_arrow="off")

    rankings = analytics.station_rankings(readings)
    stations = {s["station_code"]: s for s in database.get_stations(DB_PATH)}
    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("Monitoring stations")
        map_rows = [{**row, "lat": stations[row["station_code"]]["latitude"],
                     "lon": stations[row["station_code"]]["longitude"]}
                    for row in rankings if row["station_code"] in stations]
        if map_rows:
            map_frame = pd.DataFrame(map_rows)
            figure = px.scatter_map(
                map_frame, lat="lat", lon="lon", color="wqi_class", size="samples", size_max=16,
                hover_name="station_name",
                hover_data={"river_name": True, "mean_wqi": True, "wqi_class": True, "alerts": True,
                            "lat": False, "lon": False, "samples": False},
                color_discrete_map=CLASS_COLORS, zoom=6.3, center={"lat": 3.9, "lon": 101.35},
                map_style="carto-positron", labels={"wqi_class": "Mean WQI class"},
            )
            st.plotly_chart(style_figure(figure, 430), width="stretch")
    with right:
        st.subheader("Mean WQI by river")
        river_rows = analytics.river_summary(readings, incidents)
        river_frame = pd.DataFrame(river_rows)
        figure = px.bar(river_frame, x="mean_wqi", y="river_name", orientation="h", color="river_name",
                        color_discrete_map=river_color_map(list(river_frame["river_name"])),
                        text="wqi_class", error_x="std_wqi",
                        labels={"mean_wqi": "Mean WQI (± 1 std dev)", "river_name": ""},
                        hover_data={"median_wqi": True, "samples": True, "incidents": True})
        figure.update_traces(textposition="inside", insidetextanchor="start")
        figure.add_vline(x=51.9, line_dash="dot", line_color="#666666",
                         annotation_text="Class III / IV boundary", annotation_position="top")
        figure.update_layout(showlegend=False, yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(style_figure(figure, 430), width="stretch")

    st.subheader("Monthly average WQI per river")
    monthly = pd.DataFrame(analytics.monthly_averages(readings, "wqi", group_by="river_name"))
    figure = px.line(monthly, x="month", y="mean", color="group", markers=True,
                     color_discrete_map=river_color_map(list(monthly["group"])),
                     labels={"month": "Month", "mean": "Mean WQI", "group": "River"})
    figure.update_traces(line={"width": 2}, marker={"size": 8})
    figure.add_hrect(y0=0, y1=51.9, fillcolor="#dc3c3d", opacity=0.06, line_width=0,
                     annotation_text="Class IV-V (polluted)", annotation_position="bottom left")
    figure.update_layout(hovermode="x unified")
    st.plotly_chart(style_figure(figure), width="stretch")

    st.subheader("Station ranking")
    st.dataframe(pd.DataFrame(rankings)[["rank", "station_code", "station_name", "river_name", "mean_wqi",
                                         "latest_wqi", "wqi_class", "status", "samples", "alerts"]],
                 hide_index=True, width="stretch")
    return None


# ==========================================================================
# Page 2: Water quality analytics
# ==========================================================================
def page_water_quality(readings: list[dict[str, Any]]) -> None:
    """
    Render parameter trends, distributions, statistics, trend fits and outliers
    for a user-selected subset of readings.

    Args:
        readings: Enriched readings.

    Returns:
        None.
    """
    st.title("🧪 Water Quality Analytics")
    if not readings:
        st.info("No readings yet.")
        return None
    rivers = sorted({r["river_name"] for r in readings})
    dates = sorted(r["sample_date"] for r in readings)
    c1, c2, c3, c4 = st.columns([1.4, 1.4, 1.2, 1.2])
    chosen_rivers = c1.multiselect("Rivers", rivers, default=rivers)
    station_options = sorted({r["station_code"] for r in readings if r["river_name"] in chosen_rivers})
    chosen_stations = c2.multiselect("Stations", station_options, default=station_options)
    parameter = c3.selectbox("Parameter", list(PARAM_LABELS.keys()), format_func=lambda k: PARAM_LABELS[k])
    period = c4.date_input("Date range", (date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])))
    start, end = (period[0], period[1]) if isinstance(period, tuple) and len(period) == 2 else (None, None)

    subset = [r for r in analytics.filter_readings(
        readings, start_date=start.isoformat() if start else None, end_date=end.isoformat() if end else None)
        if r["river_name"] in chosen_rivers and r["station_code"] in chosen_stations]
    if not subset:
        st.warning("No readings match these filters.")
        return None
    frame = readings_frame(subset)
    label = PARAM_LABELS[parameter]

    stats = analytics.summary_statistics(r[parameter] for r in subset)
    cols = st.columns(5)
    for col, key, name in zip(cols, ("mean", "median", "std_dev", "min", "max"),
                              ("Mean", "Median", "Std deviation", "Minimum", "Maximum")):
        col.metric(name, f"{stats[key]:.2f}")

    trend = analytics.trend_analysis(subset, parameter)
    st.markdown(f"**Trend ({len(subset)} samples):** {trend['direction']} — "
                f"{trend['slope_per_month']:+.3f} per month (R² = {trend['r_squared']:.2f}, linear regression)")

    view = st.radio("Trend view", ["Monthly mean per river", "Individual stations"], horizontal=True)
    if view == "Individual stations" and frame["station_code"].nunique() <= len(STATION_COLORS):
        codes = sorted(frame["station_code"].unique())
        figure = px.line(frame.sort_values("sample_date"), x="sample_date", y=parameter, color="station_code",
                         markers=True, category_orders={"station_code": codes},
                         color_discrete_sequence=STATION_COLORS,
                         hover_data={"river_name": True, "wqi_class": True, "alert_level": True},
                         labels={"sample_date": "Sample date", parameter: label, "station_code": "Station"},
                         title=f"{label} over time per station")
    else:
        if view == "Individual stations":
            st.info(f"Select at most {len(STATION_COLORS)} stations to compare them individually. "
                    "Showing the monthly mean per river instead.")
        monthly = pd.DataFrame(analytics.monthly_averages(subset, parameter, group_by="river_name"))
        figure = px.line(monthly, x="month", y="mean", color="group", markers=True,
                         color_discrete_map=river_color_map(list(monthly["group"])),
                         labels={"month": "Month", "mean": label, "group": "River"},
                         title=f"Monthly mean {label} per river")
        figure.update_layout(hovermode="x unified")
    figure.update_traces(line={"width": 2}, marker={"size": 8})
    _add_threshold_lines(figure, parameter)
    st.plotly_chart(style_figure(figure, 440), width="stretch")

    left, right = st.columns(2)
    with left:
        figure = px.box(frame, x="station_code", y=parameter, color="river_name", points="all",
                        color_discrete_map=river_color_map(list(frame["river_name"])),
                        labels={"station_code": "Station", parameter: label, "river_name": "River"},
                        title=f"Distribution of {label} per station")
        st.plotly_chart(style_figure(figure), width="stretch")
    with right:
        class_counts = frame["wqi_class"].value_counts().reindex(
            ["Class I", "Class II", "Class III", "Class IV", "Class V"], fill_value=0).reset_index()
        class_counts.columns = ["wqi_class", "samples"]
        figure = px.bar(class_counts, x="wqi_class", y="samples", color="wqi_class",
                        color_discrete_map=CLASS_COLORS, text="samples",
                        labels={"wqi_class": "DOE class", "samples": "Samples"},
                        title="Samples per DOE water quality class")
        figure.update_layout(showlegend=False)
        st.plotly_chart(style_figure(figure), width="stretch")

    tab_stats, tab_trend, tab_outliers, tab_data = st.tabs(
        ["📊 Statistics", "📈 Trend per station", "⚠️ Outliers (z-score)", "🗂️ Data"])
    with tab_stats:
        summary = analytics.parameter_summary(subset)
        st.dataframe(pd.DataFrame([{"parameter": PARAM_LABELS[k], **v} for k, v in summary.items()]),
                     hide_index=True, width="stretch")
    with tab_trend:
        st.dataframe(pd.DataFrame(analytics.station_trends(subset, parameter))[
            ["station_code", "station_name", "river_name", "direction", "slope_per_month",
             "r_squared", "n_samples", "first_date", "last_date"]], hide_index=True, width="stretch")
    with tab_outliers:
        if parameter == "wqi":
            st.info("Choose a measured parameter (not WQI) to run z-score outlier detection.")
        else:
            z_limit = st.slider("z-score limit", 1.5, 4.0, 2.5, 0.1)
            outliers = analytics.detect_outliers_zscore(subset, parameter, z_limit)
            st.write(f"{len(outliers)} value(s) more than {z_limit} standard deviations from the mean.")
            if outliers:
                st.dataframe(pd.DataFrame(outliers), hide_index=True, width="stretch")
    with tab_data:
        st.dataframe(frame[["reading_id", "sample_date", "river_name", "station_code", *PARAMETERS.keys(),
                            "wqi", "wqi_class", "alert_level"]], hide_index=True, width="stretch",
                     column_config=DATE_COLUMN)
    return None


def _add_threshold_lines(figure: go.Figure, parameter: str) -> go.Figure:
    """
    Draw the warning / critical limits of a parameter as dashed lines.

    Args:
        figure: The Plotly figure to annotate.
        parameter: Parameter key (thresholds exist for most parameters).

    Returns:
        The annotated figure.
    """
    if parameter == "wqi":
        figure.add_hline(y=51.9, line_dash="dot", line_color="#dc3c3d", annotation_text="Class IV below")
        return figure
    rule = THRESHOLDS.get(parameter)
    if not rule:
        return figure
    for level, color in (("warning", "#d28e05"), ("critical", "#dc3c3d")):
        limits = rule[level] if isinstance(rule[level], tuple) else (rule[level],)
        for value in limits:
            figure.add_hline(y=float(value), line_dash="dash", line_color=color, line_width=1,
                             annotation_text=f"{level} {value}", annotation_position="top right")
    return figure


# ==========================================================================
# Page 3: Pollution incidents
# ==========================================================================
def page_incidents(incidents: list[dict[str, Any]]) -> None:
    """
    Render incident frequency charts, peak pollution sites and the incident log.

    Args:
        incidents: Incident records.

    Returns:
        None.
    """
    st.title("🚨 Pollution Incidents")
    if not incidents:
        st.info("No incidents recorded.")
        return None
    c1, c2, c3 = st.columns(3)
    rivers = c1.multiselect("Rivers", sorted({i["river_name"] for i in incidents}))
    categories = c2.multiselect("Categories", list(INCIDENT_CATEGORIES))
    statuses = c3.multiselect("Status", list(INCIDENT_STATUSES))
    subset = [i for i in incidents
              if (not rivers or i["river_name"] in rivers)
              and (not categories or i["category"] in categories)
              and (not statuses or i["status"] in statuses)]
    if not subset:
        st.warning("No incidents match these filters.")
        return None
    cols = st.columns(4)
    cols[0].metric("Incidents", len(subset))
    cols[1].metric("Critical", sum(1 for i in subset if i["severity"] == "Critical"))
    cols[2].metric("Open cases", sum(1 for i in subset if i["status"] != "Resolved"))
    top = analytics.incident_frequency(subset, "category")[0]
    cols[3].metric("Most common", top["value"], f"{top['percent']}%", delta_color="off", delta_arrow="off")

    frame = pd.DataFrame(subset)
    left, right = st.columns(2)
    with left:
        counts = frame.groupby(["category", "severity"]).size().reset_index(name="count")
        figure = px.bar(counts, y="category", x="count", color="severity", orientation="h",
                        color_discrete_map=SEVERITY_COLORS,
                        category_orders={"severity": list(SEVERITY_LEVELS)},
                        labels={"category": "", "count": "Incidents", "severity": "Severity"},
                        title="Incidents by category and severity")
        figure.update_layout(yaxis={"categoryorder": "total ascending"}, bargap=0.3)
        figure.update_traces(marker_line_width=2, marker_line_color="white")
        st.plotly_chart(style_figure(figure), width="stretch")
    with right:
        source = pd.DataFrame(analytics.incident_frequency(subset, "source"))
        figure = px.bar(source, x="count", y="value", orientation="h", text="count",
                        color_discrete_sequence=["#257de0"],
                        labels={"value": "", "count": "Incidents"}, title="Incidents by pollution source")
        figure.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(style_figure(figure), width="stretch")

    monthly = pd.DataFrame(analytics.incident_frequency(subset, "month"))
    figure = px.bar(monthly, x="value", y="count", color_discrete_sequence=["#257de0"],
                    labels={"value": "Month", "count": "Incidents"}, title="Incident frequency per month")
    st.plotly_chart(style_figure(figure, 300), width="stretch")

    st.subheader("Peak pollution sites (severity-weighted score)")
    st.caption("Score = Low×1 + Medium×2 + High×3 + Critical×5")
    st.dataframe(pd.DataFrame(analytics.peak_pollution_sites(subset, 10))[
        ["rank", "station_code", "station_name", "river_name", "incidents", "critical", "open_cases", "score"]],
        hide_index=True, width="stretch")
    st.subheader("Incident log")
    st.dataframe(frame[["incident_id", "incident_date", "river_name", "station_code", "category", "source",
                        "severity", "status", "description", "reported_by"]], hide_index=True, width="stretch")
    return None


# ==========================================================================
# Page 4: Alerts
# ==========================================================================
def page_alerts(readings: list[dict[str, Any]]) -> None:
    """
    Render threshold breaches based on National Water Quality Standards.

    Args:
        readings: Enriched readings.

    Returns:
        None.
    """
    st.title("⚠️ Threshold Alerts")
    st.caption("WARNING = worse than NWQS Class III limit · CRITICAL = worse than Class IV limit")
    level = st.radio("Show", ["CRITICAL only", "WARNING and CRITICAL"], horizontal=True)
    alerts = analytics.detect_anomalies(readings, "CRITICAL" if level == "CRITICAL only" else "WARNING")
    if not alerts:
        st.success("No threshold breaches. 🎉")
        return None
    frame = pd.DataFrame(alerts)
    cols = st.columns(3)
    cols[0].metric("Breaches", len(alerts))
    cols[1].metric("Stations affected", frame["station_code"].nunique())
    cols[2].metric("Most breached", frame["label"].value_counts().idxmax())
    for alert in alerts[:5]:
        icon = "🔴" if alert["level"] == "CRITICAL" else "🟠"
        st.markdown(f"{icon} **{alert['level']}** · {alert['sample_date']} · {alert['station_code']} "
                    f"({alert['river_name']}) — {alert['label']} = **{alert['value']}** (limit {alert['limit']})")
    counts = frame.groupby(["station_code", "level"]).size().reset_index(name="count")
    figure = px.bar(counts, x="station_code", y="count", color="level", color_discrete_map=ALERT_COLORS,
                    labels={"station_code": "Station", "count": "Breaches", "level": "Level"},
                    title="Breaches per station")
    figure.update_traces(marker_line_width=2, marker_line_color="white")
    st.plotly_chart(style_figure(figure, 340), width="stretch")
    st.dataframe(frame[["sample_date", "river_name", "station_code", "station_name", "label", "value",
                        "level", "limit"]], hide_index=True, width="stretch")
    return None


# ==========================================================================
# Page 5: Data management (CRUD)
# ==========================================================================
def page_data_management() -> None:
    """
    Render Create / Read / Update / Delete forms for every table.

    Returns:
        None.
    """
    st.title("🗂️ Data Management")
    show_flash()
    tab_readings, tab_incidents, tab_stations, tab_rivers = st.tabs(
        ["Water quality readings", "Pollution incidents", "Monitoring stations", "Rivers"])
    with tab_readings:
        manage_readings()
    with tab_incidents:
        manage_incidents()
    with tab_stations:
        manage_stations()
    with tab_rivers:
        manage_rivers()
    return None


def station_selector(label: str, key: str, current_id: Optional[int] = None) -> Optional[int]:
    """
    Dropdown of monitoring stations.

    Args:
        label: Widget label.
        key: Unique Streamlit widget key.
        current_id: Pre-selected station ID.

    Returns:
        The selected station_id, or None if no stations exist.
    """
    stations = database.get_stations(DB_PATH)
    if not stations:
        st.warning("Add a monitoring station first.")
        return None
    ids = [s["station_id"] for s in stations]
    names = {s["station_id"]: f"{s['station_code']} - {s['name']}" for s in stations}
    index = ids.index(current_id) if current_id in ids else 0
    return st.selectbox(label, ids, index=index, format_func=lambda i: names[i], key=key)


def reading_inputs(prefix: str, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Draw input widgets for every reading field.

    Args:
        prefix: Unique key prefix for the widgets.
        current: Existing reading (for updates) or None.

    Returns:
        Dictionary of the values entered.
    """
    c = current or {}
    data: dict[str, Any] = {"station_id": station_selector("Station", f"{prefix}_station", c.get("station_id"))}
    default_date = date.fromisoformat(c["sample_date"]) if c.get("sample_date") else date.today()
    data["sample_date"] = st.date_input("Sample date", default_date, key=f"{prefix}_date").isoformat()
    defaults = {"ph": 7.0, "dissolved_oxygen": 6.5, "bod": 2.0, "cod": 15.0, "ammoniacal_nitrogen": 0.3,
                "suspended_solids": 40.0, "turbidity": 25.0, "temperature": 28.0}
    cols = st.columns(4)
    for index, (key, spec) in enumerate(PARAMETERS.items()):
        data[key] = cols[index % 4].number_input(
            PARAM_LABELS[key], min_value=float(spec["min"]), max_value=float(spec["max"]),
            value=float(c.get(key, defaults[key])), step=0.1, format="%.2f", key=f"{prefix}_{key}")
    data["notes"] = st.text_input("Notes", c.get("notes", ""), max_chars=200, key=f"{prefix}_notes")
    return data


def manage_readings() -> None:
    """
    CRUD interface for water quality readings.

    Returns:
        None.
    """
    rows = analytics.enrich_readings(database.get_readings(DB_PATH))
    st.caption(f"{len(rows)} readings · newest first")
    if rows:
        st.dataframe(readings_frame(rows).sort_values("reading_id", ascending=False)[
            ["reading_id", "sample_date", "station_code", *PARAMETERS.keys(), "wqi", "wqi_class", "alert_level"]],
            hide_index=True, width="stretch", height=260, column_config=DATE_COLUMN)
    with st.expander("➕ Add a new reading", expanded=False):
        with st.form("add_reading", clear_on_submit=False):
            data = reading_inputs("new_reading")
            if st.form_submit_button("Save reading", type="primary"):
                preview = analytics.calculate_wqi(data)
                run_action(lambda: database.create_reading(DB_PATH, data),
                           f"Reading saved. WQI = {preview} ({analytics.classify_wqi(preview)}).")
    with st.expander("✏️ Update or delete a reading"):
        if not rows:
            st.info("No readings yet.")
            return None
        ids = sorted((r["reading_id"] for r in rows), reverse=True)
        reading_id = st.selectbox("Reading ID", ids, key="edit_reading_id")
        current = database.get_reading(DB_PATH, int(reading_id))
        with st.form(f"edit_reading_{reading_id}"):
            data = reading_inputs(f"edit_reading_{reading_id}", current)
            save, delete = st.columns(2)
            if save.form_submit_button("Update reading", type="primary"):
                run_action(lambda: database.update_reading(DB_PATH, int(reading_id), data),
                           f"Reading {reading_id} updated.")
            confirm = st.checkbox("I confirm I want to delete this reading", key=f"confirm_del_r_{reading_id}")
            if delete.form_submit_button("Delete reading"):
                if confirm:
                    run_action(lambda: database.delete_reading(DB_PATH, int(reading_id)),
                               f"Reading {reading_id} deleted.")
                else:
                    st.warning("Tick the confirmation box to delete.")
    return None


def incident_inputs(prefix: str, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Draw input widgets for every incident field.

    Args:
        prefix: Unique key prefix for the widgets.
        current: Existing incident (for updates) or None.

    Returns:
        Dictionary of the values entered.
    """
    c = current or {}

    def pick(label: str, options: tuple[str, ...], field: str, default: str) -> str:
        """Select box pre-set to the current value; returns the chosen option."""
        value = c.get(field, default)
        return st.selectbox(label, options, index=options.index(value) if value in options else 0,
                            key=f"{prefix}_{field}")

    data: dict[str, Any] = {"station_id": station_selector("Nearest station", f"{prefix}_station",
                                                           c.get("station_id"))}
    default_date = date.fromisoformat(c["incident_date"]) if c.get("incident_date") else date.today()
    cols = st.columns(3)
    with cols[0]:
        data["incident_date"] = st.date_input("Incident date", default_date, key=f"{prefix}_date").isoformat()
        data["category"] = pick("Category", INCIDENT_CATEGORIES, "category", INCIDENT_CATEGORIES[0])
    with cols[1]:
        data["source"] = pick("Pollution source", POLLUTION_SOURCES, "source", POLLUTION_SOURCES[0])
        data["severity"] = pick("Severity", SEVERITY_LEVELS, "severity", "Medium")
    with cols[2]:
        data["status"] = pick("Status", INCIDENT_STATUSES, "status", "Reported")
        data["reported_by"] = st.text_input("Reported by", c.get("reported_by", ""), max_chars=80,
                                            key=f"{prefix}_reporter")
    data["description"] = st.text_area("Description", c.get("description", ""), max_chars=300,
                                       key=f"{prefix}_desc")
    return data


def manage_incidents() -> None:
    """
    CRUD interface for pollution incidents.

    Returns:
        None.
    """
    rows = database.get_incidents(DB_PATH)
    st.caption(f"{len(rows)} incidents · newest first")
    if rows:
        st.dataframe(pd.DataFrame(rows)[["incident_id", "incident_date", "station_code", "category", "source",
                                         "severity", "status", "reported_by"]],
                     hide_index=True, width="stretch", height=260)
    with st.expander("➕ Report a new incident"):
        with st.form("add_incident"):
            data = incident_inputs("new_incident")
            if st.form_submit_button("Save incident", type="primary"):
                run_action(lambda: database.create_incident(DB_PATH, data), "Incident logged.")
    with st.expander("✏️ Update or delete an incident"):
        if not rows:
            st.info("No incidents yet.")
            return None
        incident_id = st.selectbox("Incident ID", [r["incident_id"] for r in rows], key="edit_incident_id")
        current = database.get_incident(DB_PATH, int(incident_id))
        with st.form(f"edit_incident_{incident_id}"):
            data = incident_inputs(f"edit_incident_{incident_id}", current)
            save, delete = st.columns(2)
            if save.form_submit_button("Update incident", type="primary"):
                run_action(lambda: database.update_incident(DB_PATH, int(incident_id), data),
                           f"Incident {incident_id} updated.")
            confirm = st.checkbox("I confirm I want to delete this incident", key=f"confirm_del_i_{incident_id}")
            if delete.form_submit_button("Delete incident"):
                if confirm:
                    run_action(lambda: database.delete_incident(DB_PATH, int(incident_id)),
                               f"Incident {incident_id} deleted.")
                else:
                    st.warning("Tick the confirmation box to delete.")
    return None


def station_inputs(prefix: str, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Draw input widgets for every station field.

    Args:
        prefix: Unique key prefix for the widgets.
        current: Existing station (for updates) or None.

    Returns:
        Dictionary of the values entered.
    """
    c = current or {}
    rivers = database.get_rivers(DB_PATH)
    river_ids = [r["river_id"] for r in rivers]
    river_names = {r["river_id"]: r["name"] for r in rivers}
    cols = st.columns(3)
    data: dict[str, Any] = {
        "river_id": cols[0].selectbox("River", river_ids, format_func=lambda i: river_names[i],
                                      index=river_ids.index(c["river_id"]) if c.get("river_id") in river_ids else 0,
                                      key=f"{prefix}_river"),
        "station_code": cols[1].text_input("Station code (e.g. SW-03)", c.get("station_code", ""),
                                           key=f"{prefix}_code"),
        "station_type": cols[2].selectbox("Station type", STATION_TYPES,
                                          index=STATION_TYPES.index(c["station_type"])
                                          if c.get("station_type") in STATION_TYPES else 0,
                                          key=f"{prefix}_type"),
    }
    data["name"] = st.text_input("Station name", c.get("name", ""), key=f"{prefix}_name")
    cols = st.columns(3)
    data["latitude"] = cols[0].number_input("Latitude", 0.8, 7.5, float(c.get("latitude", 3.1)),
                                            format="%.4f", key=f"{prefix}_lat")
    data["longitude"] = cols[1].number_input("Longitude", 99.5, 119.5, float(c.get("longitude", 101.6)),
                                             format="%.4f", key=f"{prefix}_lon")
    data["land_use"] = cols[2].text_input("Land use", c.get("land_use", ""), key=f"{prefix}_land")
    return data


def manage_stations() -> None:
    """
    CRUD interface for monitoring stations.

    Returns:
        None.
    """
    rows = database.get_stations(DB_PATH)
    if rows:
        st.dataframe(pd.DataFrame(rows)[["station_id", "station_code", "name", "station_type", "river_name",
                                         "latitude", "longitude", "land_use"]], hide_index=True, width="stretch")
    if not database.get_rivers(DB_PATH):
        st.info("Add a river first.")
        return None
    with st.expander("➕ Add a monitoring station"):
        with st.form("add_station"):
            data = station_inputs("new_station")
            if st.form_submit_button("Save station", type="primary"):
                run_action(lambda: database.create_station(DB_PATH, data), "Station created.")
    if not rows:
        return None
    with st.expander("✏️ Update or delete a station"):
        labels = {r["station_id"]: f"{r['station_code']} - {r['name']}" for r in rows}
        station_id = st.selectbox("Station", list(labels), format_func=lambda i: labels[i], key="edit_station_id")
        current = database.get_station(DB_PATH, int(station_id))
        with st.form(f"edit_station_{station_id}"):
            data = station_inputs(f"edit_station_{station_id}", current)
            save, delete = st.columns(2)
            if save.form_submit_button("Update station", type="primary"):
                run_action(lambda: database.update_station(DB_PATH, int(station_id), data), "Station updated.")
            confirm = st.checkbox("Delete this station AND all its readings and incidents",
                                  key=f"confirm_del_s_{station_id}")
            if delete.form_submit_button("Delete station"):
                if confirm:
                    run_action(lambda: database.delete_station(DB_PATH, int(station_id)), "Station deleted.")
                else:
                    st.warning("Tick the confirmation box to delete.")
    return None


def manage_rivers() -> None:
    """
    CRUD interface for rivers.

    Returns:
        None.
    """
    rows = database.get_rivers(DB_PATH)
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    def river_inputs(prefix: str, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Draw river input widgets and return the values entered."""
        c = current or {}
        cols = st.columns(4)
        return {
            "name": cols[0].text_input("River name", c.get("name", ""), key=f"{prefix}_name"),
            "state": cols[1].selectbox("State", MALAYSIAN_STATES,
                                       index=MALAYSIAN_STATES.index(c["state"]) if c.get("state") in MALAYSIAN_STATES
                                       else MALAYSIAN_STATES.index("Selangor"), key=f"{prefix}_state"),
            "basin": cols[2].text_input("Basin", c.get("basin", ""), key=f"{prefix}_basin"),
            "length_km": cols[3].number_input("Length (km)", 0.1, 1000.0, float(c.get("length_km", 10.0)),
                                              key=f"{prefix}_len"),
        }

    with st.expander("➕ Add a river"):
        with st.form("add_river"):
            data = river_inputs("new_river")
            if st.form_submit_button("Save river", type="primary"):
                run_action(lambda: database.create_river(DB_PATH, data), "River created.")
    if not rows:
        return None
    with st.expander("✏️ Update or delete a river"):
        labels = {r["river_id"]: r["name"] for r in rows}
        river_id = st.selectbox("River", list(labels), format_func=lambda i: labels[i], key="edit_river_id")
        current = database.get_river(DB_PATH, int(river_id))
        with st.form(f"edit_river_{river_id}"):
            data = river_inputs(f"edit_river_{river_id}", current)
            save, delete = st.columns(2)
            if save.form_submit_button("Update river", type="primary"):
                run_action(lambda: database.update_river(DB_PATH, int(river_id), data), "River updated.")
            if delete.form_submit_button("Delete river"):
                run_action(lambda: database.delete_river(DB_PATH, int(river_id)), "River deleted.")
        st.caption("A river can only be deleted after its stations are removed (foreign key protection).")
    return None


# ==========================================================================
# Page 6: Reports
# ==========================================================================
def page_reports(readings: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> None:
    """
    Preview the executive summary and offer TXT/CSV downloads.

    Args:
        readings: Enriched readings.
        incidents: Incident records.

    Returns:
        None.
    """
    st.title("📄 Reports & Exports")
    show_flash()
    summary = reports.build_executive_summary(readings, incidents)
    stamp = reports.timestamp()
    datasets = {
        "Executive summary (.txt)": (summary, f"executive_summary_{stamp}.txt", "text/plain"),
        "Water quality readings (.csv)": (reports.rows_to_csv_string(readings, reports.READING_EXPORT_COLUMNS),
                                          f"water_quality_readings_{stamp}.csv", "text/csv"),
        "Pollution incidents (.csv)": (reports.rows_to_csv_string(incidents, reports.INCIDENT_EXPORT_COLUMNS),
                                       f"pollution_incidents_{stamp}.csv", "text/csv"),
        "Station rankings (.csv)": (reports.rows_to_csv_string(analytics.station_rankings(readings),
                                                               reports.RANKING_EXPORT_COLUMNS),
                                    f"station_rankings_{stamp}.csv", "text/csv"),
        "Threshold alerts (.csv)": (reports.rows_to_csv_string(analytics.detect_anomalies(readings),
                                                               reports.ALERT_EXPORT_COLUMNS),
                                    f"threshold_alerts_{stamp}.csv", "text/csv"),
    }
    cols = st.columns(len(datasets))
    for col, (label, (content, filename, mime)) in zip(cols, datasets.items()):
        col.download_button(f"⬇️ {label}", content, file_name=filename, mime=mime, width="stretch")
    if st.button(f"💾 Also save all reports to the '{EXPORT_DIR.name}/' folder"):
        try:
            files = reports.export_all_reports(DB_PATH, EXPORT_DIR)
            st.success("Saved: " + ", ".join(path.name for path in files.values()))
        except HydroSightError as error:
            st.error(f"❌ {error}")
    st.subheader("Executive summary preview")
    st.code(summary, language=None)
    return None


# ==========================================================================
# App entry point
# ==========================================================================
def main() -> None:
    """
    Configure the page, make sure the database is ready and route to the
    selected page.

    Returns:
        None.
    """
    st.set_page_config(page_title=f"{APP_NAME} Dashboard", page_icon="🌊", layout="wide")
    try:
        if seed_data.ensure_seeded(DB_PATH):
            st.toast("Demo data for 4 Malaysian rivers loaded.")
    except HydroSightError as error:
        st.error(f"Database could not be opened: {error}")
        st.stop()

    with st.sidebar:
        st.markdown(f"## 🌊 {APP_NAME}")
        st.caption(APP_TAGLINE)
        page = st.radio("Navigate", ["Overview", "Water Quality", "Pollution Incidents", "Alerts",
                                     "Data Management", "Reports"], label_visibility="collapsed")
        st.divider()
        st.caption("SPARK Youth Water Grant · W.A.T.E.R. Project\n\n"
                   "Data: simulated demo dataset for Sungai Way, Penchala, Selangor and Kinta.")
        if st.button("🔄 Reset demo data"):
            st.session_state["confirm_reset"] = True
        if st.session_state.get("confirm_reset"):
            st.warning("Delete all data and reload the demo dataset?")
            yes, no = st.columns(2)
            if yes.button("Yes, reset"):
                st.session_state["confirm_reset"] = False
                run_action(lambda: seed_data.seed_database(DB_PATH, reset=True), "Demo data reloaded.")
            if no.button("Cancel"):
                st.session_state["confirm_reset"] = False
                st.rerun()

    readings, incidents = load_data()
    if page == "Overview":
        show_flash()
        page_overview(readings, incidents)
    elif page == "Water Quality":
        page_water_quality(readings)
    elif page == "Pollution Incidents":
        page_incidents(incidents)
    elif page == "Alerts":
        page_alerts(readings)
    elif page == "Data Management":
        page_data_management()
    else:
        page_reports(readings, incidents)
    return None


main()
