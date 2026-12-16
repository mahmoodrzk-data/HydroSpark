"""
reports.py - Automated report export engine for HydroSight.

Produces two kinds of output for external stakeholders (local councils,
DOE officers, SPARK / GEC river rangers):

* A formatted plain-text executive summary (``.txt``)
* Structured datasets (``.csv``) that open directly in Excel

The "build" functions return strings (used by the Streamlit download
buttons); the "export" functions write those strings into ``exports/``
and return the file path (used by the CLI).
"""

import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Sequence, Union

from src import analytics, database
from src.config import APP_NAME, APP_TAGLINE, EXPORT_DIR, PARAMETERS
from src.validators import HydroSightError

PathLike = Union[str, Path]

READING_EXPORT_COLUMNS: tuple[str, ...] = (
    "reading_id", "sample_date", "river_name", "station_code", "station_name",
    *PARAMETERS.keys(), "wqi", "wqi_class", "wqi_status", "alert_level", "notes",
)
INCIDENT_EXPORT_COLUMNS: tuple[str, ...] = (
    "incident_id", "incident_date", "river_name", "station_code", "station_name",
    "category", "source", "severity", "status", "description", "reported_by",
)
RANKING_EXPORT_COLUMNS: tuple[str, ...] = (
    "rank", "station_code", "station_name", "river_name", "mean_wqi",
    "latest_wqi", "wqi_class", "status", "samples", "alerts",
)
ALERT_EXPORT_COLUMNS: tuple[str, ...] = (
    "sample_date", "river_name", "station_code", "station_name",
    "label", "value", "level", "limit",
)


class ReportError(HydroSightError):
    """Raised when a report cannot be generated or written to disk."""


def timestamp() -> str:
    """
    Return the current time formatted for use in file names.

    Returns:
        A string like "20261216_143005".
    """
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def ensure_export_dir(export_dir: PathLike = EXPORT_DIR) -> Path:
    """
    Create the export folder if it does not exist.

    Args:
        export_dir: Folder where reports are saved.

    Returns:
        The folder as a ``Path``.

    Raises:
        ReportError: If the folder cannot be created.
    """
    try:
        folder = Path(export_dir)
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    except OSError as error:
        raise ReportError(f"Cannot create export folder '{export_dir}': {error}") from error


def rows_to_csv_string(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> str:
    """
    Convert a list of dictionaries to CSV text with a fixed column order.

    Args:
        rows: Records to write.
        columns: Column names (and order) for the header row.

    Returns:
        The CSV content as a string.
    """
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in columns})
    return buffer.getvalue()


def write_text_file(content: str, filename: str, export_dir: PathLike = EXPORT_DIR) -> Path:
    """
    Write text content to a file inside the export folder.

    Args:
        content: Text to write.
        filename: File name (no folder).
        export_dir: Destination folder.

    Returns:
        The full path of the written file.

    Raises:
        ReportError: If the file cannot be written.
    """
    folder = ensure_export_dir(export_dir)
    path = folder / filename
    try:
        path.write_text(content, encoding="utf-8")
    except OSError as error:
        raise ReportError(f"Cannot write report '{path}': {error}") from error
    return path


def _line(char: str = "=", width: int = 78) -> str:
    """
    Build a horizontal separator line for the text report.

    Args:
        char: Character to repeat.
        width: Line length.

    Returns:
        The separator string.
    """
    return char * width


def build_executive_summary(readings: list[dict[str, Any]], incidents: list[dict[str, Any]],
                            generated_at: Optional[datetime] = None) -> str:
    """
    Build a formatted plain-text executive summary of river health.

    Args:
        readings: Enriched readings (output of ``analytics.enrich_readings``).
        incidents: Incident dictionaries.
        generated_at: Report time (defaults to now).

    Returns:
        The full report as a string.
    """
    when = (generated_at or datetime.now()).strftime("%d %B %Y, %H:%M")
    kpis = analytics.dashboard_kpis(readings, incidents)
    rivers = analytics.river_summary(readings, incidents)
    rankings = analytics.station_rankings(readings)
    trends = analytics.station_trends(readings)
    stats = analytics.parameter_summary(readings)
    categories = analytics.incident_frequency(incidents, "category")
    sources = analytics.incident_frequency(incidents, "source")
    hotspots = analytics.peak_pollution_sites(incidents, top_n=5)
    critical = analytics.detect_anomalies(readings, min_level="CRITICAL")

    lines: list[str] = [
        _line(),
        f"{APP_NAME.upper()} - RIVER HEALTH EXECUTIVE SUMMARY".center(78),
        APP_TAGLINE.center(78),
        "SPARK Youth Water Grant | W.A.T.E.R. Project".center(78),
        _line(),
        f"Generated : {when}",
        f"Data range: {min((str(r['sample_date']) for r in readings), default='N/A')}"
        f" to {kpis['latest_sample_date']}",
        "",
        "1. KEY INDICATORS",
        _line("-"),
        f"  Water quality samples analysed : {kpis['total_readings']}",
        f"  Monitoring stations            : {kpis['stations_monitored']}",
        f"  Average Water Quality Index    : {kpis['mean_wqi']} ({kpis['overall_class']})",
        f"  Overall WQI trend              : {kpis['overall_trend']} "
        f"({kpis['trend_slope']:+.2f} points / month)",
        f"  Samples with CRITICAL alerts   : {kpis['critical_alerts']}",
        f"  Samples with WARNING alerts    : {kpis['warning_alerts']}",
        f"  Pollution incidents logged     : {kpis['total_incidents']} ({kpis['open_incidents']} still open)",
        "",
        "2. RIVER HEALTH BY RIVER (DOE WQI)",
        _line("-"),
        f"  {'River':<20}{'Samples':>8}{'Mean':>8}{'Median':>8}{'Std':>7}{'Class':>11}{'Incidents':>11}",
    ]
    for row in rivers:
        lines.append(f"  {row['river_name']:<20}{row['samples']:>8}{row['mean_wqi']:>8.1f}"
                     f"{row['median_wqi']:>8.1f}{row['std_wqi']:>7.2f}{row['wqi_class']:>11}{row['incidents']:>11}")

    lines += ["", "3. STATION RANKING (healthiest to most polluted)", _line("-"),
              f"  {'#':<4}{'Code':<8}{'Station':<34}{'Mean WQI':>9}{'Class':>11}{'Alerts':>8}"]
    for row in rankings:
        lines.append(f"  {row['rank']:<4}{row['station_code']:<8}{str(row['station_name'])[:33]:<34}"
                     f"{row['mean_wqi']:>9.1f}{row['wqi_class']:>11}{row['alerts']:>8}")

    lines += ["", "4. WQI TREND PER STATION (linear regression)", _line("-")]
    for trend in trends:
        lines.append(f"  {trend['station_code']:<8}{trend['direction']:<20}"
                     f"{trend['slope_per_month']:+7.2f} pts/month   R² = {trend['r_squared']:.2f}")

    lines += ["", "5. PARAMETER STATISTICS (all samples)", _line("-"),
              f"  {'Parameter':<32}{'Mean':>9}{'Median':>9}{'Std Dev':>9}{'Min':>9}{'Max':>9}"]
    for key, values in stats.items():
        label = "Water Quality Index" if key == "wqi" else str(PARAMETERS[key]["label"])
        unit = "" if key == "wqi" else str(PARAMETERS[key]["unit"])
        name = f"{label} {('(' + unit + ')') if unit else ''}".strip()
        lines.append(f"  {name[:31]:<32}{values['mean']:>9.2f}{values['median']:>9.2f}"
                     f"{values['std_dev']:>9.2f}{values['min']:>9.2f}{values['max']:>9.2f}")

    lines += ["", "6. POLLUTION INCIDENTS", _line("-"), "  By category:"]
    for row in categories:
        lines.append(f"    - {row['value']:<28}{row['count']:>4}  ({row['percent']:.1f}%)")
    lines.append("  By source:")
    for row in sources:
        lines.append(f"    - {row['value']:<28}{row['count']:>4}  ({row['percent']:.1f}%)")
    lines.append("  Peak pollution sites (severity-weighted score):")
    for site in hotspots:
        lines.append(f"    {site['rank']}. {site['station_code']} {site['station_name']} - "
                     f"{site['incidents']} incidents, score {site['score']}, {site['open_cases']} open")

    lines += ["", "7. LATEST CRITICAL THRESHOLD BREACHES", _line("-")]
    if not critical:
        lines.append("  No critical breaches recorded.")
    for alert in critical[:10]:
        lines.append(f"  {alert['sample_date']}  {alert['station_code']:<7} {alert['label']:<24}"
                     f"{alert['value']:>8.2f}  (limit {alert['limit']})")

    lines += ["", "8. RECOMMENDATIONS", _line("-")]
    lines += _recommendations(rankings, hotspots, kpis)
    lines += ["", _line(), "WQI method: DOE Malaysia Water Quality Index. Alert limits follow the",
              "National Water Quality Standards (Class III = warning, Class IV = critical).", _line()]
    return "\n".join(lines) + "\n"


def _recommendations(rankings: list[dict[str, Any]], hotspots: list[dict[str, Any]],
                     kpis: dict[str, Any]) -> list[str]:
    """
    Produce simple rule-based recommendations for the monitoring team.

    Args:
        rankings: Output of ``analytics.station_rankings``.
        hotspots: Output of ``analytics.peak_pollution_sites``.
        kpis: Output of ``analytics.dashboard_kpis``.

    Returns:
        A list of formatted recommendation lines.
    """
    tips: list[str] = []
    worst = [row for row in rankings if row["wqi_class"] in ("Class IV", "Class V")]
    if worst:
        names = ", ".join(f"{row['station_code']} ({row['river_name']})" for row in worst)
        tips.append(f"  * Prioritise rehabilitation and enforcement at {names}.")
    if hotspots:
        tips.append(f"  * Schedule a river walk / clean-up at {hotspots[0]['station_name']}, "
                    f"the highest-scoring pollution hotspot.")
    if kpis["open_incidents"]:
        tips.append(f"  * Follow up on {kpis['open_incidents']} open incident reports with the local council.")
    if kpis["overall_trend"] == "Deteriorating":
        tips.append("  * Overall water quality is declining: increase sampling frequency.")
    if not tips:
        tips.append("  * Water quality is within acceptable limits. Continue routine monitoring.")
    return tips


def load_report_data(db_path: PathLike) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Load and enrich all readings and incidents from the database.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        A tuple (enriched_readings, incidents).
    """
    readings = analytics.enrich_readings(database.get_readings(db_path))
    incidents = database.get_incidents(db_path)
    return readings, incidents


def export_text_summary(db_path: PathLike, export_dir: PathLike = EXPORT_DIR) -> Path:
    """
    Generate the executive summary from the database and save it as .txt.

    Args:
        db_path: Path to the SQLite database file.
        export_dir: Destination folder.

    Returns:
        Path of the saved report.
    """
    readings, incidents = load_report_data(db_path)
    content = build_executive_summary(readings, incidents)
    return write_text_file(content, f"executive_summary_{timestamp()}.txt", export_dir)


def export_csv(rows: Sequence[dict[str, Any]], columns: Sequence[str], filename: str,
               export_dir: PathLike = EXPORT_DIR) -> Path:
    """
    Save records as a CSV file in the export folder.

    Args:
        rows: Records to write.
        columns: Column order for the CSV.
        filename: File name (no folder).
        export_dir: Destination folder.

    Returns:
        Path of the saved CSV file.
    """
    return write_text_file(rows_to_csv_string(rows, columns), filename, export_dir)


def export_all_reports(db_path: PathLike, export_dir: PathLike = EXPORT_DIR) -> dict[str, Path]:
    """
    Export the text summary plus every CSV dataset in one go.

    Args:
        db_path: Path to the SQLite database file.
        export_dir: Destination folder.

    Returns:
        Mapping of report name -> saved file path.
    """
    readings, incidents = load_report_data(db_path)
    stamp = timestamp()
    return {
        "executive_summary": write_text_file(build_executive_summary(readings, incidents),
                                             f"executive_summary_{stamp}.txt", export_dir),
        "readings": export_csv(readings, READING_EXPORT_COLUMNS, f"water_quality_readings_{stamp}.csv", export_dir),
        "incidents": export_csv(incidents, INCIDENT_EXPORT_COLUMNS, f"pollution_incidents_{stamp}.csv", export_dir),
        "rankings": export_csv(analytics.station_rankings(readings), RANKING_EXPORT_COLUMNS,
                               f"station_rankings_{stamp}.csv", export_dir),
        "alerts": export_csv(analytics.detect_anomalies(readings), ALERT_EXPORT_COLUMNS,
                             f"threshold_alerts_{stamp}.csv", export_dir),
    }
