"""
analytics.py - Statistical and data science computations for HydroSight.

All math in this module is written with the Python standard library
(``statistics``, ``math``) so that every formula is visible and easy to
explain. The functions take plain lists of dictionaries (as returned by
``database.py``) and return new values; they never touch the database or
the screen, which keeps them pure and easy to unit test.

Main features
-------------
* DOE Malaysia Water Quality Index (WQI) and river class (I - V)
* Summary statistics: count, mean, median, standard deviation, min, max
* Threshold-based anomaly flagging (NWQS Class III / IV limits)
* Statistical outlier detection using z-scores
* Trend analysis with least-squares linear regression
* Monthly aggregation, multi-parameter filtering and rankings
"""

import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Iterable, Optional

from src.config import (
    DATE_FORMAT,
    PARAMETERS,
    SEVERITY_WEIGHTS,
    THRESHOLDS,
    WQI_CLASSES,
    WQI_STATUS_BANDS,
)

# Weights of each sub-index in the DOE WQI formula (they sum to 1.0).
WQI_WEIGHTS: dict[str, float] = {
    "do": 0.22, "bod": 0.19, "cod": 0.16, "an": 0.15, "ss": 0.16, "ph": 0.12,
}

# A WQI change smaller than this (points per 30 days) counts as "Stable".
TREND_STABLE_BAND: float = 0.5


# --------------------------------------------------------------------------
# Water Quality Index (DOE Malaysia)
# --------------------------------------------------------------------------
def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    """
    Limit a number to the range [low, high].

    Args:
        value: The number to limit.
        low: Lower bound.
        high: Upper bound.

    Returns:
        The clamped number.
    """
    return max(low, min(high, value))


def do_saturation_mgl(temperature_c: float) -> float:
    """
    Estimate the dissolved oxygen saturation concentration of fresh water.

    Uses the standard cubic approximation of DO saturation at sea level.

    Args:
        temperature_c: Water temperature in °C.

    Returns:
        DO saturation in mg/L.
    """
    t = temperature_c
    return 14.652 - 0.41022 * t + 0.007991 * t ** 2 - 0.000077774 * t ** 3


def do_percent_saturation(do_mgl: float, temperature_c: float) -> float:
    """
    Convert dissolved oxygen from mg/L to percent saturation (needed by the WQI).

    Args:
        do_mgl: Measured dissolved oxygen in mg/L.
        temperature_c: Water temperature in °C.

    Returns:
        Dissolved oxygen as % saturation.
    """
    saturation = do_saturation_mgl(temperature_c)
    if saturation <= 0:
        return 0.0
    return do_mgl / saturation * 100.0


def subindex_do(do_percent: float) -> float:
    """
    DOE sub-index for dissolved oxygen (% saturation).

    Args:
        do_percent: Dissolved oxygen in % saturation.

    Returns:
        Sub-index value between 0 and 100.
    """
    x = do_percent
    if x <= 8:
        return 0.0
    if x >= 92:
        return 100.0
    return _clamp(-0.395 + 0.030 * x ** 2 - 0.00020 * x ** 3)


def subindex_bod(bod: float) -> float:
    """
    DOE sub-index for biochemical oxygen demand.

    Args:
        bod: BOD in mg/L.

    Returns:
        Sub-index value between 0 and 100.
    """
    if bod <= 5:
        return _clamp(100.4 - 4.23 * bod)
    return _clamp(108 * math.exp(-0.055 * bod) - 0.1 * bod)


def subindex_cod(cod: float) -> float:
    """
    DOE sub-index for chemical oxygen demand.

    Args:
        cod: COD in mg/L.

    Returns:
        Sub-index value between 0 and 100.
    """
    if cod <= 20:
        return _clamp(-1.33 * cod + 99.1)
    return _clamp(103 * math.exp(-0.0157 * cod) - 0.04 * cod)


def subindex_an(an: float) -> float:
    """
    DOE sub-index for ammoniacal nitrogen.

    Args:
        an: Ammoniacal nitrogen in mg/L.

    Returns:
        Sub-index value between 0 and 100.
    """
    if an <= 0.3:
        return _clamp(100.5 - 105 * an)
    if an < 4:
        return _clamp(94 * math.exp(-0.573 * an) - 5 * abs(an - 2))
    return 0.0


def subindex_ss(ss: float) -> float:
    """
    DOE sub-index for total suspended solids.

    Args:
        ss: Suspended solids in mg/L.

    Returns:
        Sub-index value between 0 and 100.
    """
    if ss <= 100:
        return _clamp(97.5 * math.exp(-0.00676 * ss) + 0.05 * ss)
    if ss < 1000:
        return _clamp(71 * math.exp(-0.0061 * ss) - 0.015 * ss)
    return 0.0


def subindex_ph(ph: float) -> float:
    """
    DOE sub-index for pH.

    Args:
        ph: pH value (0-14).

    Returns:
        Sub-index value between 0 and 100.
    """
    if ph < 5.5:
        return _clamp(17.2 - 17.2 * ph + 5.02 * ph ** 2)
    if ph < 7:
        return _clamp(-242 + 95.5 * ph - 6.67 * ph ** 2)
    if ph < 8.75:
        return _clamp(-181 + 82.4 * ph - 6.05 * ph ** 2)
    return _clamp(536 - 77.0 * ph + 2.76 * ph ** 2)


def calculate_wqi(reading: dict[str, Any]) -> float:
    """
    Compute the DOE Malaysia Water Quality Index (0-100) for one reading.

    WQI = 0.22*SIDO + 0.19*SIBOD + 0.16*SICOD + 0.15*SIAN + 0.16*SISS + 0.12*SIpH

    Args:
        reading: A dictionary with ph, dissolved_oxygen, bod, cod,
            ammoniacal_nitrogen, suspended_solids and temperature.

    Returns:
        The WQI rounded to one decimal place.
    """
    do_percent = do_percent_saturation(float(reading["dissolved_oxygen"]), float(reading["temperature"]))
    sub_indices = {
        "do": subindex_do(do_percent),
        "bod": subindex_bod(float(reading["bod"])),
        "cod": subindex_cod(float(reading["cod"])),
        "an": subindex_an(float(reading["ammoniacal_nitrogen"])),
        "ss": subindex_ss(float(reading["suspended_solids"])),
        "ph": subindex_ph(float(reading["ph"])),
    }
    wqi = sum(WQI_WEIGHTS[key] * value for key, value in sub_indices.items())
    return round(_clamp(wqi), 1)


def classify_wqi(wqi: float) -> str:
    """
    Map a WQI score to its DOE river class (Class I = cleanest, Class V = worst).

    Args:
        wqi: Water Quality Index (0-100).

    Returns:
        The class label, e.g. "Class III".
    """
    for lower_bound, label in WQI_CLASSES:
        if wqi >= lower_bound:
            return label
    return WQI_CLASSES[-1][1]


def wqi_status(wqi: float) -> str:
    """
    Map a WQI score to a plain-language status.

    Args:
        wqi: Water Quality Index (0-100).

    Returns:
        "Clean", "Slightly Polluted" or "Polluted".
    """
    for lower_bound, label in WQI_STATUS_BANDS:
        if wqi >= lower_bound:
            return label
    return WQI_STATUS_BANDS[-1][1]


# --------------------------------------------------------------------------
# Threshold flagging (anomaly alerts)
# --------------------------------------------------------------------------
def check_thresholds(reading: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Compare one reading against the NWQS-based warning/critical limits.

    Args:
        reading: A reading dictionary containing parameter values.

    Returns:
        A list of breach dictionaries with keys parameter, label, value,
        level ("WARNING" or "CRITICAL") and limit. Empty if all values are OK.
    """
    breaches: list[dict[str, Any]] = []
    for parameter, rule in THRESHOLDS.items():
        if parameter not in reading or reading[parameter] is None:
            continue
        value = float(reading[parameter])
        level: Optional[str] = None
        limit_text = ""
        direction = rule["direction"]
        if direction == "max":
            if value > float(rule["critical"]):
                level, limit_text = "CRITICAL", f"> {rule['critical']}"
            elif value > float(rule["warning"]):
                level, limit_text = "WARNING", f"> {rule['warning']}"
        elif direction == "min":
            if value < float(rule["critical"]):
                level, limit_text = "CRITICAL", f"< {rule['critical']}"
            elif value < float(rule["warning"]):
                level, limit_text = "WARNING", f"< {rule['warning']}"
        else:  # "range"
            crit_low, crit_high = rule["critical"]
            warn_low, warn_high = rule["warning"]
            if value < crit_low or value > crit_high:
                level, limit_text = "CRITICAL", f"outside {crit_low}-{crit_high}"
            elif value < warn_low or value > warn_high:
                level, limit_text = "WARNING", f"outside {warn_low}-{warn_high}"
        if level is not None:
            breaches.append({
                "parameter": parameter,
                "label": PARAMETERS[parameter]["label"],
                "value": value,
                "level": level,
                "limit": limit_text,
            })
    return breaches


def alert_level(breaches: list[dict[str, Any]]) -> str:
    """
    Summarise a list of threshold breaches into one alert level.

    Args:
        breaches: Output of ``check_thresholds``.

    Returns:
        "CRITICAL" if any breach is critical, "WARNING" if any is a warning,
        otherwise "NORMAL".
    """
    levels = {breach["level"] for breach in breaches}
    if "CRITICAL" in levels:
        return "CRITICAL"
    if "WARNING" in levels:
        return "WARNING"
    return "NORMAL"


def enrich_readings(readings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Add derived fields (WQI, class, status, alert level, breaches) to readings.

    Args:
        readings: Raw readings from the database.

    Returns:
        New dictionaries (the input list is not modified) with the extra keys
        wqi, wqi_class, wqi_status, alert_level and breaches.
    """
    enriched: list[dict[str, Any]] = []
    for reading in readings:
        row = dict(reading)
        row["wqi"] = calculate_wqi(row)
        row["wqi_class"] = classify_wqi(row["wqi"])
        row["wqi_status"] = wqi_status(row["wqi"])
        row["breaches"] = check_thresholds(row)
        row["alert_level"] = alert_level(row["breaches"])
        enriched.append(row)
    return enriched


def detect_anomalies(readings: list[dict[str, Any]], min_level: str = "WARNING") -> list[dict[str, Any]]:
    """
    List every threshold breach across many readings, one row per breach.

    Args:
        readings: Raw or enriched readings.
        min_level: "WARNING" to include warnings and criticals,
            "CRITICAL" to include criticals only.

    Returns:
        A list of alert dictionaries, critical alerts first, newest first.
    """
    alerts: list[dict[str, Any]] = []
    for reading in readings:
        for breach in check_thresholds(reading):
            if min_level == "CRITICAL" and breach["level"] != "CRITICAL":
                continue
            alerts.append({
                "reading_id": reading.get("reading_id"),
                "sample_date": reading.get("sample_date"),
                "station_code": reading.get("station_code"),
                "station_name": reading.get("station_name"),
                "river_name": reading.get("river_name"),
                **breach,
            })
    alerts.sort(key=lambda a: str(a["sample_date"]), reverse=True)
    alerts.sort(key=lambda a: 0 if a["level"] == "CRITICAL" else 1)
    return alerts


# --------------------------------------------------------------------------
# Descriptive statistics
# --------------------------------------------------------------------------
def summary_statistics(values: Iterable[float]) -> dict[str, float]:
    """
    Compute descriptive statistics for a list of numbers.

    Args:
        values: Numeric values (None values are ignored).

    Returns:
        Dictionary with count, mean, median, std_dev (sample), min and max.
        All statistics are 0.0 when the list is empty.
    """
    numbers = [float(v) for v in values if v is not None]
    if not numbers:
        return {"count": 0, "mean": 0.0, "median": 0.0, "std_dev": 0.0, "min": 0.0, "max": 0.0}
    return {
        "count": len(numbers),
        "mean": round(statistics.mean(numbers), 3),
        "median": round(statistics.median(numbers), 3),
        "std_dev": round(statistics.stdev(numbers), 3) if len(numbers) > 1 else 0.0,
        "min": round(min(numbers), 3),
        "max": round(max(numbers), 3),
    }


def parameter_summary(readings: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """
    Compute summary statistics for every water quality parameter and the WQI.

    Args:
        readings: Raw or enriched readings.

    Returns:
        Mapping of parameter key -> statistics dictionary.
    """
    summary: dict[str, dict[str, float]] = {}
    for parameter in PARAMETERS:
        summary[parameter] = summary_statistics(r.get(parameter) for r in readings)
    summary["wqi"] = summary_statistics(
        r["wqi"] if "wqi" in r else calculate_wqi(r) for r in readings
    )
    return summary


def detect_outliers_zscore(readings: list[dict[str, Any]], parameter: str,
                           z_limit: float = 2.5) -> list[dict[str, Any]]:
    """
    Find statistically unusual values of one parameter using z-scores.

    z = (value - mean) / standard deviation. Values with |z| > z_limit are
    flagged even if they do not break a regulatory threshold.

    Args:
        readings: Raw or enriched readings.
        parameter: Parameter key, e.g. "turbidity".
        z_limit: Absolute z-score above which a value is an outlier.

    Returns:
        A list of dictionaries (reading_id, station_code, sample_date, value, z_score).
    """
    values = [float(r[parameter]) for r in readings if r.get(parameter) is not None]
    if len(values) < 3:
        return []
    mean = statistics.mean(values)
    std_dev = statistics.stdev(values)
    if std_dev == 0:
        return []
    outliers: list[dict[str, Any]] = []
    for reading in readings:
        if reading.get(parameter) is None:
            continue
        z_score = (float(reading[parameter]) - mean) / std_dev
        if abs(z_score) > z_limit:
            outliers.append({
                "reading_id": reading.get("reading_id"),
                "station_code": reading.get("station_code"),
                "sample_date": reading.get("sample_date"),
                "value": float(reading[parameter]),
                "z_score": round(z_score, 2),
            })
    return outliers


# --------------------------------------------------------------------------
# Trend analysis
# --------------------------------------------------------------------------
def linear_regression(x_values: list[float], y_values: list[float]) -> dict[str, float]:
    """
    Fit a straight line y = slope * x + intercept by ordinary least squares.

    Args:
        x_values: Independent variable (e.g. days since first sample).
        y_values: Dependent variable (e.g. WQI).

    Returns:
        Dictionary with slope, intercept and r_squared (goodness of fit).
        Returns zeros when fewer than two distinct x values are given.
    """
    n = len(x_values)
    if n < 2 or n != len(y_values) or len(set(x_values)) < 2:
        return {"slope": 0.0, "intercept": float(y_values[0]) if y_values else 0.0, "r_squared": 0.0}
    mean_x = sum(x_values) / n
    mean_y = sum(y_values) / n
    ss_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_values, y_values))
    ss_xx = sum((x - mean_x) ** 2 for x in x_values)
    slope = ss_xy / ss_xx
    intercept = mean_y - slope * mean_x
    ss_tot = sum((y - mean_y) ** 2 for y in y_values)
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(x_values, y_values))
    r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return {"slope": slope, "intercept": intercept, "r_squared": round(r_squared, 3)}


def trend_analysis(readings: list[dict[str, Any]], parameter: str = "wqi") -> dict[str, Any]:
    """
    Measure how a parameter changes over time using linear regression.

    Args:
        readings: Raw or enriched readings (each with sample_date).
        parameter: The value to analyse ("wqi" or any parameter key).

    Returns:
        Dictionary with slope_per_month, r_squared, direction
        ("Improving", "Deteriorating", "Stable" or "Insufficient data"),
        n_samples, first_date and last_date.
    """
    points: list[tuple[datetime, float]] = []
    for reading in readings:
        try:
            when = datetime.strptime(str(reading["sample_date"]), DATE_FORMAT)
            value = float(reading["wqi"]) if parameter == "wqi" and "wqi" in reading else (
                calculate_wqi(reading) if parameter == "wqi" else float(reading[parameter]))
        except (KeyError, TypeError, ValueError):
            continue
        points.append((when, value))
    points.sort(key=lambda p: p[0])
    if len(points) < 3:
        return {"parameter": parameter, "slope_per_month": 0.0, "r_squared": 0.0,
                "direction": "Insufficient data", "n_samples": len(points),
                "first_date": points[0][0].strftime(DATE_FORMAT) if points else None,
                "last_date": points[-1][0].strftime(DATE_FORMAT) if points else None}
    start = points[0][0]
    x_values = [(when - start).days for when, _ in points]
    y_values = [value for _, value in points]
    fit = linear_regression(x_values, y_values)
    slope_per_month = fit["slope"] * 30.0
    # For WQI and DO higher is better; for every pollutant higher is worse.
    higher_is_better = parameter in ("wqi", "dissolved_oxygen")
    if abs(slope_per_month) < TREND_STABLE_BAND:
        direction = "Stable"
    elif (slope_per_month > 0) == higher_is_better:
        direction = "Improving"
    else:
        direction = "Deteriorating"
    return {"parameter": parameter, "slope_per_month": round(slope_per_month, 3),
            "r_squared": fit["r_squared"], "direction": direction, "n_samples": len(points),
            "first_date": points[0][0].strftime(DATE_FORMAT),
            "last_date": points[-1][0].strftime(DATE_FORMAT)}


def station_trends(readings: list[dict[str, Any]], parameter: str = "wqi") -> list[dict[str, Any]]:
    """
    Run ``trend_analysis`` separately for every station.

    Args:
        readings: Raw or enriched readings.
        parameter: The value to analyse.

    Returns:
        A list of trend dictionaries (one per station) with station_code,
        station_name and river_name added, sorted by slope (best first).
    """
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for reading in readings:
        groups[str(reading.get("station_code"))].append(reading)
    trends: list[dict[str, Any]] = []
    for code, rows in groups.items():
        trend = trend_analysis(rows, parameter)
        trend.update({"station_code": code, "station_name": rows[0].get("station_name"),
                      "river_name": rows[0].get("river_name")})
        trends.append(trend)
    trends.sort(key=lambda t: t["slope_per_month"], reverse=True)
    return trends


def monthly_averages(readings: list[dict[str, Any]], parameter: str = "wqi",
                     group_by: Optional[str] = None) -> list[dict[str, Any]]:
    """
    Average a parameter per calendar month, optionally per group (e.g. river).

    Args:
        readings: Raw or enriched readings.
        parameter: The value to average ("wqi" or any parameter key).
        group_by: Optional key to split by, e.g. "river_name" or "station_code".

    Returns:
        A list of dictionaries with month ("YYYY-MM"), group (or "All"),
        mean and count, sorted by month then group.
    """
    buckets: dict[tuple[str, str], list[float]] = defaultdict(list)
    for reading in readings:
        month = str(reading.get("sample_date", ""))[:7]
        if len(month) != 7:
            continue
        if parameter == "wqi":
            value = float(reading["wqi"]) if "wqi" in reading else calculate_wqi(reading)
        else:
            value = float(reading[parameter])
        group = str(reading.get(group_by, "Unknown")) if group_by else "All"
        buckets[(month, group)].append(value)
    result = [{"month": month, "group": group, "mean": round(statistics.mean(values), 2),
               "count": len(values)} for (month, group), values in buckets.items()]
    result.sort(key=lambda row: (row["month"], row["group"]))
    return result


# --------------------------------------------------------------------------
# Filtering and rankings
# --------------------------------------------------------------------------
def filter_readings(readings: list[dict[str, Any]], river_name: Optional[str] = None,
                    station_code: Optional[str] = None, start_date: Optional[str] = None,
                    end_date: Optional[str] = None, min_wqi: Optional[float] = None,
                    max_wqi: Optional[float] = None, wqi_class: Optional[str] = None,
                    alert_only: bool = False) -> list[dict[str, Any]]:
    """
    Filter enriched readings by several criteria at once (logical AND).

    Args:
        readings: Enriched readings (output of ``enrich_readings``).
        river_name: Keep only this river (optional).
        station_code: Keep only this station (optional).
        start_date: Keep samples on/after this date (optional).
        end_date: Keep samples on/before this date (optional).
        min_wqi: Keep samples with WQI >= this value (optional).
        max_wqi: Keep samples with WQI <= this value (optional).
        wqi_class: Keep only this DOE class, e.g. "Class IV" (optional).
        alert_only: If True, keep only WARNING/CRITICAL samples.

    Returns:
        The matching readings.
    """
    result: list[dict[str, Any]] = []
    for reading in readings:
        if river_name and reading.get("river_name") != river_name:
            continue
        if station_code and reading.get("station_code") != station_code:
            continue
        if start_date and str(reading.get("sample_date")) < start_date:
            continue
        if end_date and str(reading.get("sample_date")) > end_date:
            continue
        if min_wqi is not None and reading["wqi"] < min_wqi:
            continue
        if max_wqi is not None and reading["wqi"] > max_wqi:
            continue
        if wqi_class and reading.get("wqi_class") != wqi_class:
            continue
        if alert_only and reading.get("alert_level") == "NORMAL":
            continue
        result.append(reading)
    return result


def station_rankings(readings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Rank monitoring stations from healthiest to most polluted by mean WQI.

    Args:
        readings: Enriched readings.

    Returns:
        A list of dictionaries with rank, station_code, station_name,
        river_name, mean_wqi, latest_wqi, wqi_class, samples and alerts.
    """
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for reading in readings:
        groups[str(reading.get("station_code"))].append(reading)
    rows: list[dict[str, Any]] = []
    for code, items in groups.items():
        items_sorted = sorted(items, key=lambda r: str(r["sample_date"]))
        mean_wqi = round(statistics.mean(r["wqi"] for r in items), 1)
        rows.append({
            "station_code": code,
            "station_name": items[0].get("station_name"),
            "river_name": items[0].get("river_name"),
            "mean_wqi": mean_wqi,
            "latest_wqi": items_sorted[-1]["wqi"],
            "wqi_class": classify_wqi(mean_wqi),
            "status": wqi_status(mean_wqi),
            "samples": len(items),
            "alerts": sum(1 for r in items if r.get("alert_level") != "NORMAL"),
        })
    rows.sort(key=lambda row: row["mean_wqi"], reverse=True)
    for position, row in enumerate(rows, start=1):
        row["rank"] = position
    return rows


def river_summary(readings: list[dict[str, Any]],
                  incidents: Optional[list[dict[str, Any]]] = None) -> list[dict[str, Any]]:
    """
    Summarise river health per river (mean/median/std WQI and incident count).

    Args:
        readings: Enriched readings.
        incidents: Optional incident list to count incidents per river.

    Returns:
        A list of dictionaries sorted by mean WQI (healthiest first).
    """
    groups: dict[str, list[float]] = defaultdict(list)
    for reading in readings:
        groups[str(reading.get("river_name"))].append(float(reading["wqi"]))
    incident_counts = Counter(str(i.get("river_name")) for i in (incidents or []))
    rows: list[dict[str, Any]] = []
    for river, values in groups.items():
        stats = summary_statistics(values)
        rows.append({
            "river_name": river,
            "samples": stats["count"],
            "mean_wqi": round(stats["mean"], 1),
            "median_wqi": round(stats["median"], 1),
            "std_wqi": round(stats["std_dev"], 2),
            "min_wqi": stats["min"],
            "max_wqi": stats["max"],
            "wqi_class": classify_wqi(stats["mean"]),
            "incidents": incident_counts.get(river, 0),
        })
    rows.sort(key=lambda row: row["mean_wqi"], reverse=True)
    return rows


def incident_frequency(incidents: list[dict[str, Any]], key: str = "category") -> list[dict[str, Any]]:
    """
    Count pollution incidents grouped by one field.

    Args:
        incidents: Incident dictionaries.
        key: Field to group by, e.g. "category", "source", "severity",
            "river_name" or "month".

    Returns:
        A list of {"value", "count", "percent"} dictionaries, most frequent first.
    """
    if key == "month":
        values = [str(i.get("incident_date", ""))[:7] for i in incidents]
    else:
        values = [str(i.get(key, "Unknown")) for i in incidents]
    counts = Counter(values)
    total = sum(counts.values())
    rows = [{"value": value, "count": count,
             "percent": round(count / total * 100, 1) if total else 0.0}
            for value, count in counts.items()]
    if key == "month":
        rows.sort(key=lambda row: row["value"])
    else:
        rows.sort(key=lambda row: (-row["count"], row["value"]))
    return rows


def peak_pollution_sites(incidents: list[dict[str, Any]], top_n: int = 5) -> list[dict[str, Any]]:
    """
    Rank stations by a severity-weighted pollution score.

    Score = sum of severity weights (Low=1, Medium=2, High=3, Critical=5).

    Args:
        incidents: Incident dictionaries.
        top_n: How many sites to return.

    Returns:
        A list of dictionaries with rank, station_code, station_name,
        river_name, incidents, critical, open_cases and score.
    """
    sites: dict[str, dict[str, Any]] = {}
    for incident in incidents:
        code = str(incident.get("station_code"))
        site = sites.setdefault(code, {
            "station_code": code,
            "station_name": incident.get("station_name"),
            "river_name": incident.get("river_name"),
            "incidents": 0, "critical": 0, "open_cases": 0, "score": 0,
        })
        site["incidents"] += 1
        site["score"] += SEVERITY_WEIGHTS.get(str(incident.get("severity")), 1)
        if incident.get("severity") == "Critical":
            site["critical"] += 1
        if incident.get("status") != "Resolved":
            site["open_cases"] += 1
    ranked = sorted(sites.values(), key=lambda s: (-s["score"], -s["incidents"], s["station_code"]))
    for position, site in enumerate(ranked, start=1):
        site["rank"] = position
    return ranked[:max(0, top_n)]


def dashboard_kpis(readings: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compute the headline numbers shown on the dashboard and in reports.

    Args:
        readings: Enriched readings.
        incidents: Incident dictionaries.

    Returns:
        Dictionary with total_readings, total_incidents, stations_monitored,
        mean_wqi, overall_class, critical_alerts, warning_alerts,
        open_incidents, overall_trend and latest_sample_date.
    """
    wqi_values = [float(r["wqi"]) for r in readings]
    mean_wqi = round(statistics.mean(wqi_values), 1) if wqi_values else 0.0
    trend = trend_analysis(readings, "wqi") if readings else {"direction": "Insufficient data",
                                                              "slope_per_month": 0.0}
    return {
        "total_readings": len(readings),
        "total_incidents": len(incidents),
        "stations_monitored": len({r.get("station_code") for r in readings}),
        "mean_wqi": mean_wqi,
        "overall_class": classify_wqi(mean_wqi) if wqi_values else "N/A",
        "critical_alerts": sum(1 for r in readings if r.get("alert_level") == "CRITICAL"),
        "warning_alerts": sum(1 for r in readings if r.get("alert_level") == "WARNING"),
        "open_incidents": sum(1 for i in incidents if i.get("status") != "Resolved"),
        "overall_trend": trend["direction"],
        "trend_slope": trend["slope_per_month"],
        "latest_sample_date": max((str(r["sample_date"]) for r in readings), default="N/A"),
    }
