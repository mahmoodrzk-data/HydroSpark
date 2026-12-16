"""
services.py - Pure-Python bridge between the Reflex UI and the src/ backend.

Everything in this module is plain Python (no Reflex imports), so it can be
unit-tested with pytest exactly like the rest of the project. The Reflex
``State`` class only calls these functions and stores the results.

Responsibilities:
    * load and enrich data through ``src.database`` and ``src.analytics``;
    * shape rows into display-ready string dictionaries for tables;
    * build the Plotly figures in the Apple-inspired chart style;
    * convert form input (strings) to the dictionaries ``src.validators``
      expects, and back again for the edit dialogs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import plotly.graph_objects as go

from src import analytics, database, reports, seed_data
from src.config import DEFAULT_DB_PATH, PARAMETERS, THRESHOLDS

# --------------------------------------------------------------------------
# Constants shared by the UI
# --------------------------------------------------------------------------
ALL: str = "All"
PAGE_SIZE: int = 12

ACCENT_BLUE: str = "#0071E3"
ACCENT_MINT: str = "#34C759"
ACCENT_AMBER: str = "#FF9F0A"
ACCENT_CORAL: str = "#FF3B30"
MUTED: str = "#86868B"

# Calm, distinguishable series colours (iOS system palette).
SERIES_COLORS: tuple[str, ...] = (
    "#0071E3", "#34C759", "#FF9F0A", "#AF52DE", "#FF3B30",
    "#5AC8FA", "#FF2D55", "#A2845E", "#5856D6", "#30B0C7",
)

CLASS_COLORS: dict[str, str] = {
    "Class I": ACCENT_MINT, "Class II": ACCENT_MINT, "Class III": ACCENT_BLUE,
    "Class IV": ACCENT_AMBER, "Class V": ACCENT_CORAL,
}

READING_FORM_FIELDS: tuple[str, ...] = ("station", "sample_date", *PARAMETERS.keys(), "notes")
INCIDENT_FORM_FIELDS: tuple[str, ...] = (
    "station", "incident_date", "category", "source", "severity", "status", "description", "reported_by",
)


def get_db_path() -> Path:
    """
    Return the database path used by the Reflex UI.

    The ``HYDROSIGHT_DB`` environment variable overrides the default, the same
    convention used by ``streamlit_app.py`` (handy for tests).

    Returns:
        Path of the SQLite database file.
    """
    return Path(os.environ.get("HYDROSIGHT_DB", str(DEFAULT_DB_PATH)))


def load_dataset(db_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Make sure the database exists, then load enriched readings, incidents and stations.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        A tuple (enriched_readings, incidents, stations).
    """
    seed_data.ensure_seeded(db_path)
    readings = analytics.enrich_readings(database.get_readings(db_path))
    incidents = database.get_incidents(db_path)
    stations = database.get_stations(db_path)
    return readings, incidents, stations


# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------
def fmt_number(value: Any, decimals: int = 2) -> str:
    """
    Format a number for display, tolerating missing values.

    Args:
        value: Number (or None).
        decimals: Digits after the decimal point.

    Returns:
        The formatted string, or an en dash when the value is missing.
    """
    try:
        return f"{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return "–"


def tone_for_class(wqi_class: str) -> str:
    """
    Map a DOE WQI class to a UI tone name.

    Args:
        wqi_class: e.g. "Class III".

    Returns:
        "good", "info", "warn" or "bad".
    """
    return {"Class I": "good", "Class II": "good", "Class III": "info",
            "Class IV": "warn", "Class V": "bad"}.get(wqi_class, "info")


def tone_for_level(level: str) -> str:
    """
    Map an alert level or incident severity to a UI tone name.

    Args:
        level: "NORMAL", "WARNING", "CRITICAL", "Low", "Medium", "High" or "Critical".

    Returns:
        "good", "info", "warn" or "bad".
    """
    return {"NORMAL": "good", "WARNING": "warn", "CRITICAL": "bad", "Low": "good",
            "Medium": "info", "High": "warn", "Critical": "bad"}.get(level, "info")


def station_label(station: dict[str, Any]) -> str:
    """
    Build the human label used in station dropdowns, e.g. "SW-01 · Sungai Way Upstream".

    Args:
        station: Station dictionary from ``database.get_stations``.

    Returns:
        The label string.
    """
    return f"{station['station_code']} · {station['name']}"


# --------------------------------------------------------------------------
# Overview
# --------------------------------------------------------------------------
def kpi_cards(readings: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> list[dict[str, str]]:
    """
    Build the four headline KPI cards from ``analytics.dashboard_kpis``.

    Args:
        readings: Enriched readings.
        incidents: Incident dictionaries.

    Returns:
        Four dictionaries with title, value, unit, caption, pill and tone.
    """
    kpis = analytics.dashboard_kpis(readings, incidents)
    trend = str(kpis["overall_trend"])
    trend_tone = {"Improving": "good", "Deteriorating": "bad"}.get(trend, "info")
    alerts = int(kpis["critical_alerts"]) + int(kpis["warning_alerts"])
    return [
        {"title": "Mean WQI", "value": fmt_number(kpis["mean_wqi"], 1), "unit": "/ 100",
         "caption": f"Latest sample {kpis['latest_sample_date']}",
         "pill": str(kpis["overall_class"]), "tone": tone_for_class(str(kpis["overall_class"]))},
        {"title": "Network", "value": str(kpis["stations_monitored"]), "unit": "stations",
         "caption": f"{kpis['total_readings']:,} water samples analysed",
         "pill": trend, "tone": trend_tone},
        {"title": "Alerts", "value": str(alerts), "unit": "samples",
         "caption": f"{kpis['critical_alerts']} critical · {kpis['warning_alerts']} warning",
         "pill": "Critical" if kpis["critical_alerts"] else "Clear",
         "tone": "bad" if kpis["critical_alerts"] else "good"},
        {"title": "Open Cases", "value": str(kpis["open_incidents"]), "unit": "open",
         "caption": f"of {kpis['total_incidents']} incidents reported",
         "pill": "Action needed" if kpis["open_incidents"] else "All resolved",
         "tone": "warn" if kpis["open_incidents"] else "good"},
    ]


def alert_rows(readings: list[dict[str, Any]], limit: int = 6) -> list[dict[str, str]]:
    """
    Latest threshold breaches (critical first) for the Active Alerts card.

    Args:
        readings: Enriched readings.
        limit: Maximum rows to return.

    Returns:
        Display dictionaries with station, river, label, value, limit, date, level and tone.
    """
    rows: list[dict[str, str]] = []
    for alert in analytics.detect_anomalies(readings)[:max(0, limit)]:
        rows.append({
            "station": str(alert.get("station_code")), "river": str(alert.get("river_name")),
            "label": str(alert.get("label")), "value": fmt_number(alert.get("value")),
            "limit": str(alert.get("limit")), "date": str(alert.get("sample_date")),
            "level": str(alert.get("level")).title(), "tone": tone_for_level(str(alert.get("level"))),
        })
    return rows


# --------------------------------------------------------------------------
# Plotly figures (transparent, minimal grid, spline curves)
# --------------------------------------------------------------------------
def style_figure(figure: go.Figure, height: int = 340) -> go.Figure:
    """
    Apply the HydroSight "Apple" chart style to a Plotly figure.

    Works in light and dark mode because every surface is transparent and the
    text uses a neutral grey.

    Args:
        figure: The figure to style.
        height: Height in pixels.

    Returns:
        The same figure (for chaining).
    """
    figure.update_layout(
        height=height, margin={"l": 8, "r": 8, "t": 8, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif",
              "color": MUTED, "size": 12},
        hovermode="x unified",
        hoverlabel={"bgcolor": "rgba(255,255,255,0.96)", "bordercolor": "rgba(0,0,0,0.06)",
                    "font": {"color": "#1D1D1F", "size": 12}},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0,
                "bgcolor": "rgba(0,0,0,0)", "title": {"text": ""}},
        showlegend=True,
    )
    figure.update_xaxes(showgrid=False, zeroline=False, showline=False, ticks="")
    figure.update_yaxes(showgrid=True, gridcolor="rgba(134,134,139,0.14)", zeroline=False,
                        showline=False, ticks="")
    return figure


def empty_figure(message: str = "No data for this selection", height: int = 340) -> go.Figure:
    """
    Build a blank figure with a centred message.

    Args:
        message: Text to display.
        height: Height in pixels.

    Returns:
        The styled figure.
    """
    figure = go.Figure()
    figure.add_annotation(text=message, showarrow=False, x=0.5, y=0.5, xref="paper", yref="paper",
                          font={"size": 14, "color": MUTED})
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    style_figure(figure, height)
    figure.update_layout(showlegend=False)
    return figure


def trend_figure(readings: list[dict[str, Any]], parameter: str = "wqi",
                 group_by: str = "river_name", height: int = 340) -> go.Figure:
    """
    Monthly average spline chart of one parameter, one line per group.

    Uses ``analytics.monthly_averages`` for the maths. For the WQI a dotted
    line marks the Class III boundary; for pollutants the warning limit.

    Args:
        readings: Enriched readings.
        parameter: "wqi" or a key of ``config.PARAMETERS``.
        group_by: "river_name" or "station_code".
        height: Height in pixels.

    Returns:
        The styled Plotly figure.
    """
    rows = analytics.monthly_averages(readings, parameter, group_by=group_by)
    if not rows:
        return empty_figure(height=height)
    groups: dict[str, tuple[list[str], list[float]]] = {}
    for row in rows:
        months, values = groups.setdefault(str(row["group"]), ([], []))
        months.append(f"{row['month']}-01")
        values.append(round(float(row["mean"]), 2))
    figure = go.Figure()
    label = "WQI" if parameter == "wqi" else str(PARAMETERS[parameter]["label"])
    unit = "" if parameter == "wqi" else str(PARAMETERS[parameter]["unit"])
    for index, (name, (months, values)) in enumerate(sorted(groups.items())):
        color = SERIES_COLORS[index % len(SERIES_COLORS)]
        figure.add_trace(go.Scatter(
            x=months, y=values, name=name, mode="lines",
            line={"shape": "spline", "smoothing": 0.8, "width": 2.6, "color": color},
            hovertemplate=f"<b>{name}</b> %{{y:.2f}} {unit}<extra></extra>",
        ))
    reference = _reference_line(parameter)
    if reference is not None:
        figure.add_hline(y=reference[0], line={"dash": "dot", "width": 1, "color": ACCENT_CORAL},
                         annotation_text=reference[1], annotation_position="top left",
                         annotation_font={"size": 11, "color": ACCENT_CORAL})
    style_figure(figure, height)
    figure.update_xaxes(tickformat="%b %Y", hoverformat="%B %Y")
    figure.update_yaxes(title={"text": f"{label} {('(' + unit + ')') if unit else ''}".strip(),
                               "font": {"size": 11}})
    return figure


def _reference_line(parameter: str) -> Optional[tuple[float, str]]:
    """
    Return the (value, caption) of the regulatory line to draw for a parameter.

    Args:
        parameter: "wqi" or a parameter key.

    Returns:
        A tuple, or None when there is no single limit to show.
    """
    if parameter == "wqi":
        return 51.9, "Class III boundary"
    rule = THRESHOLDS.get(parameter)
    if not rule or rule["direction"] == "range":
        return None
    return float(rule["warning"]), "Warning limit"


def ranking_figure(rankings: list[dict[str, Any]], height: int = 360) -> go.Figure:
    """
    Horizontal bar chart comparing mean WQI per station, coloured by DOE class.

    Args:
        rankings: Output of ``analytics.station_rankings``.
        height: Height in pixels.

    Returns:
        The styled Plotly figure.
    """
    if not rankings:
        return empty_figure(height=height)
    ordered = list(reversed(rankings))
    figure = go.Figure(go.Bar(
        x=[row["mean_wqi"] for row in ordered], y=[row["station_code"] for row in ordered],
        orientation="h", marker={"color": [CLASS_COLORS.get(row["wqi_class"], ACCENT_BLUE) for row in ordered],
                                 "cornerradius": 6},
        customdata=[[row["station_name"], row["wqi_class"]] for row in ordered],
        hovertemplate="<b>%{customdata[0]}</b><br>Mean WQI %{x:.1f} · %{customdata[1]}<extra></extra>",
        text=[f"{row['mean_wqi']:.1f}" for row in ordered], textposition="outside", cliponaxis=False,
    ))
    style_figure(figure, height)
    figure.update_layout(showlegend=False, hovermode="closest", bargap=0.35)
    figure.update_xaxes(range=[0, 100], showgrid=True, gridcolor="rgba(134,134,139,0.14)")
    figure.update_yaxes(showgrid=False)
    return figure


def incident_figure(incidents: list[dict[str, Any]], height: int = 300) -> go.Figure:
    """
    Donut chart of incidents by pollution source (``analytics.incident_frequency``).

    Args:
        incidents: Incident dictionaries.
        height: Height in pixels.

    Returns:
        The styled Plotly figure.
    """
    rows = analytics.incident_frequency(incidents, "source")
    if not rows:
        return empty_figure(height=height)
    figure = go.Figure(go.Pie(
        labels=[row["value"] for row in rows], values=[row["count"] for row in rows], hole=0.68,
        marker={"colors": list(SERIES_COLORS[:len(rows)]), "line": {"width": 0}}, sort=False,
        textinfo="none", hovertemplate="<b>%{label}</b><br>%{value} incidents · %{percent}<extra></extra>",
    ))
    style_figure(figure, height)
    figure.update_layout(hovermode="closest", legend={"orientation": "v", "y": 0.5, "yanchor": "middle",
                                                      "x": 1.0, "xanchor": "left"})
    return figure


# --------------------------------------------------------------------------
# Analytics page
# --------------------------------------------------------------------------
def filter_dataset(readings: list[dict[str, Any]], incidents: list[dict[str, Any]], river: str = ALL,
                   station: str = ALL, start_date: str = "", end_date: str = "",
                   ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Apply the Analytics filter pills to readings (via ``analytics.filter_readings``) and incidents.

    Args:
        readings: Enriched readings.
        incidents: Incident dictionaries.
        river: River name or "All".
        station: Station code or "All".
        start_date: Earliest date (YYYY-MM-DD) or "".
        end_date: Latest date (YYYY-MM-DD) or "".

    Returns:
        A tuple (filtered_readings, filtered_incidents).
    """
    river_name = None if river == ALL else river
    station_code = None if station == ALL else station
    filtered = analytics.filter_readings(readings, river_name=river_name, station_code=station_code,
                                         start_date=start_date or None, end_date=end_date or None)
    kept: list[dict[str, Any]] = []
    for incident in incidents:
        if river_name and incident.get("river_name") != river_name:
            continue
        if station_code and incident.get("station_code") != station_code:
            continue
        if start_date and str(incident.get("incident_date")) < start_date:
            continue
        if end_date and str(incident.get("incident_date")) > end_date:
            continue
        kept.append(incident)
    return filtered, kept


def parameter_stat_cards(readings: list[dict[str, Any]], parameter: str) -> list[dict[str, str]]:
    """
    Descriptive statistics plus trend for the selected parameter.

    Args:
        readings: Filtered, enriched readings.
        parameter: "wqi" or a parameter key.

    Returns:
        Display cards (title, value, caption).
    """
    stats = analytics.summary_statistics(float(r[parameter]) for r in readings if r.get(parameter) is not None)
    trend = analytics.trend_analysis(readings, parameter)
    unit = "" if parameter == "wqi" else str(PARAMETERS[parameter]["unit"])
    return [
        {"title": "Mean", "value": fmt_number(stats["mean"]), "caption": f"{unit} · n = {stats['count']}".strip(" ·")},
        {"title": "Median", "value": fmt_number(stats["median"]), "caption": unit or "index points"},
        {"title": "Std deviation", "value": fmt_number(stats["std_dev"]), "caption": "spread of samples"},
        {"title": "Range", "value": f"{fmt_number(stats['min'], 1)} – {fmt_number(stats['max'], 1)}",
         "caption": "min – max"},
        {"title": "Trend", "value": str(trend["direction"]),
         "caption": f"{trend['slope_per_month']:+.3f} per month · R² {trend['r_squared']:.2f}"},
    ]


def ranking_rows(rankings: list[dict[str, Any]]) -> list[dict[str, str]]:
    """
    Format ``analytics.station_rankings`` output for the rankings table.

    Args:
        rankings: Station ranking dictionaries.

    Returns:
        Display rows with string values and a tone for the class pill.
    """
    return [{"rank": str(r["rank"]), "station": str(r["station_code"]), "name": str(r["station_name"]),
             "river": str(r["river_name"]), "mean_wqi": fmt_number(r["mean_wqi"], 1),
             "latest_wqi": fmt_number(r["latest_wqi"], 1), "wqi_class": str(r["wqi_class"]),
             "status": str(r["status"]), "samples": str(r["samples"]), "alerts": str(r["alerts"]),
             "tone": tone_for_class(str(r["wqi_class"]))} for r in rankings]


def river_rows(readings: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> list[dict[str, str]]:
    """
    Format ``analytics.river_summary`` output for the river basin table.

    Args:
        readings: Filtered, enriched readings.
        incidents: Filtered incidents.

    Returns:
        Display rows with string values.
    """
    return [{"river": str(r["river_name"]), "samples": str(r["samples"]), "mean": fmt_number(r["mean_wqi"], 1),
             "median": fmt_number(r["median_wqi"], 1), "std": fmt_number(r["std_wqi"]),
             "range": f"{fmt_number(r['min_wqi'], 1)} – {fmt_number(r['max_wqi'], 1)}",
             "wqi_class": str(r["wqi_class"]), "incidents": str(r["incidents"]),
             "tone": tone_for_class(str(r["wqi_class"]))}
            for r in analytics.river_summary(readings, incidents)]


def hotspot_rows(incidents: list[dict[str, Any]], top_n: int = 5) -> list[dict[str, str]]:
    """
    Format ``analytics.peak_pollution_sites`` output.

    Args:
        incidents: Filtered incidents.
        top_n: Number of sites.

    Returns:
        Display rows with string values.
    """
    return [{"rank": str(s["rank"]), "station": str(s["station_code"]), "name": str(s["station_name"]),
             "incidents": str(s["incidents"]), "critical": str(s["critical"]),
             "open": str(s["open_cases"]), "score": str(s["score"])}
            for s in analytics.peak_pollution_sites(incidents, top_n)]


# --------------------------------------------------------------------------
# Data records page
# --------------------------------------------------------------------------
def reading_table_rows(readings: list[dict[str, Any]]) -> list[dict[str, str]]:
    """
    Format enriched readings for the records table (newest first).

    Args:
        readings: Enriched readings.

    Returns:
        Display rows; the ``search`` key holds lower-case text for searching.
    """
    rows: list[dict[str, str]] = []
    for r in sorted(readings, key=lambda item: (str(item["sample_date"]), int(item["reading_id"])), reverse=True):
        row = {"id": str(r["reading_id"]), "date": str(r["sample_date"]), "station": str(r["station_code"]),
               "river": str(r["river_name"]), "wqi": fmt_number(r["wqi"], 1), "wqi_class": str(r["wqi_class"]),
               "alert": str(r["alert_level"]).title(), "tone": tone_for_level(str(r["alert_level"])),
               "ph": fmt_number(r["ph"]), "do": fmt_number(r["dissolved_oxygen"]), "bod": fmt_number(r["bod"]),
               "cod": fmt_number(r["cod"], 1), "an": fmt_number(r["ammoniacal_nitrogen"], 3),
               "tss": fmt_number(r["suspended_solids"], 1)}
        row["search"] = " ".join([*row.values(), str(r.get("station_name", "")), str(r.get("notes", ""))]).lower()
        rows.append(row)
    return rows


def incident_table_rows(incidents: list[dict[str, Any]]) -> list[dict[str, str]]:
    """
    Format incidents for the records table (newest first).

    Args:
        incidents: Incident dictionaries.

    Returns:
        Display rows; the ``search`` key holds lower-case text for searching.
    """
    rows: list[dict[str, str]] = []
    for i in sorted(incidents, key=lambda item: (str(item["incident_date"]), int(item["incident_id"])), reverse=True):
        row = {"id": str(i["incident_id"]), "date": str(i["incident_date"]), "station": str(i["station_code"]),
               "river": str(i["river_name"]), "category": str(i["category"]), "source": str(i["source"]),
               "severity": str(i["severity"]), "tone": tone_for_level(str(i["severity"])),
               "status": str(i["status"]), "description": str(i["description"])}
        row["search"] = " ".join([*row.values(), str(i.get("reported_by", ""))]).lower()
        rows.append(row)
    return rows


def search_rows(rows: list[dict[str, str]], query: str) -> list[dict[str, str]]:
    """
    Keep rows whose search text contains every word of the query.

    Args:
        rows: Rows produced by ``reading_table_rows`` or ``incident_table_rows``.
        query: Free text typed by the user.

    Returns:
        Matching rows (all rows for an empty query).
    """
    words = [word for word in query.lower().split() if word]
    return [row for row in rows if all(word in row["search"] for word in words)]


def blank_form(kind: str, today: str) -> dict[str, str]:
    """
    Return an empty form for the create dialog.

    Args:
        kind: "Readings" or "Incidents".
        today: Default date (YYYY-MM-DD).

    Returns:
        A dictionary of field -> string value.
    """
    if kind == "Readings":
        form = {field: "" for field in READING_FORM_FIELDS}
        form["sample_date"] = today
        return form
    form = {field: "" for field in INCIDENT_FORM_FIELDS}
    form.update({"incident_date": today, "status": "Reported"})
    return form


def record_to_form(kind: str, record: dict[str, Any], station_labels: dict[int, str]) -> dict[str, str]:
    """
    Convert a database record into string form values for the edit dialog.

    Args:
        kind: "Readings" or "Incidents".
        record: Record from ``database.get_reading`` / ``database.get_incident``.
        station_labels: Mapping station_id -> dropdown label.

    Returns:
        A dictionary of field -> string value.
    """
    fields = READING_FORM_FIELDS if kind == "Readings" else INCIDENT_FORM_FIELDS
    form = {field: "" if record.get(field) is None else str(record.get(field)) for field in fields}
    form["station"] = station_labels.get(int(record["station_id"]), "")
    return form


def form_to_record(form: dict[str, str], station_ids: dict[str, int]) -> dict[str, Any]:
    """
    Convert dialog form values into the dictionary that ``src.validators`` expects.

    The station dropdown label is translated to its ``station_id``; every other
    value is passed through unchanged so the validators do all the checking.

    Args:
        form: Field -> string value from the dialog.
        station_ids: Mapping dropdown label -> station_id.

    Returns:
        The record dictionary (not yet validated).
    """
    record: dict[str, Any] = {key: value for key, value in form.items() if key != "station"}
    record["station_id"] = station_ids.get(form.get("station", ""), "")
    return record


# --------------------------------------------------------------------------
# Export Reports page
# --------------------------------------------------------------------------
REPORT_KINDS: tuple[str, ...] = ("summary", "readings", "incidents", "rankings", "alerts")


def build_report(db_path: Path, kind: str) -> tuple[str, str]:
    """
    Generate one report with ``src.reports`` (also saved to the exports/ folder).

    Args:
        db_path: Path to the SQLite database file.
        kind: One of ``REPORT_KINDS``.

    Returns:
        A tuple (file_name, file_content) for the browser download.

    Raises:
        ValueError: If ``kind`` is unknown.
    """
    if kind == "summary":
        path = reports.export_text_summary(db_path)
        return path.name, path.read_text(encoding="utf-8")
    readings, incidents = reports.load_report_data(db_path)
    stamp = reports.timestamp()
    if kind == "readings":
        path = reports.export_csv(readings, reports.READING_EXPORT_COLUMNS, f"water_quality_readings_{stamp}.csv")
    elif kind == "incidents":
        path = reports.export_csv(incidents, reports.INCIDENT_EXPORT_COLUMNS, f"pollution_incidents_{stamp}.csv")
    elif kind == "rankings":
        path = reports.export_csv(analytics.station_rankings(readings), reports.RANKING_EXPORT_COLUMNS,
                                  f"station_rankings_{stamp}.csv")
    elif kind == "alerts":
        path = reports.export_csv(analytics.detect_anomalies(readings), reports.ALERT_EXPORT_COLUMNS,
                                  f"threshold_alerts_{stamp}.csv")
    else:
        raise ValueError(f"Unknown report type: {kind}")
    return path.name, path.read_text(encoding="utf-8")


def export_everything(db_path: Path) -> list[str]:
    """
    Save every report at once with ``reports.export_all_reports``.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        File names written to the exports/ folder.
    """
    return [path.name for path in reports.export_all_reports(db_path).values()]


def summary_preview(readings: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> str:
    """
    Build the executive summary text for on-screen preview (not saved).

    Args:
        readings: Enriched readings.
        incidents: Incident dictionaries.

    Returns:
        The report text from ``reports.build_executive_summary``.
    """
    return reports.build_executive_summary(readings, incidents)
