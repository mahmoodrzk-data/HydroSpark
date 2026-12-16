"""
test_core.py - Automated tests for the HydroSight backend.

Run from the project root:
    python -m pytest -v

Every test uses its own temporary database and export folder, so the real
``data/hydrosight.db`` is never touched.
"""

import csv
import sqlite3
import statistics
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from src import analytics, database, reports, seed_data
from src.database import DatabaseError, RecordNotFoundError
from src.validators import (
    ValidationError,
    validate_choice,
    validate_date,
    validate_date_range,
    validate_float,
    validate_int,
    validate_menu_choice,
    validate_reading,
    validate_station,
)


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------
@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """Create an empty database with the schema for one test."""
    path = tmp_path / "test.db"
    database.initialize_database(path)
    return path


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    """Create a database filled with the demo seed data."""
    path = tmp_path / "seeded.db"
    seed_data.seed_database(path)
    return path


def make_river(db_path: Path, name: str = "Sungai Test") -> int:
    """Insert a river and return its ID."""
    return database.create_river(db_path, {"name": name, "state": "Selangor",
                                           "basin": "Klang River Basin", "length_km": 12.5})


def make_station(db_path: Path, river_id: int, code: str = "ST-01") -> int:
    """Insert a station and return its ID."""
    return database.create_station(db_path, {
        "river_id": river_id, "station_code": code, "name": "Test Station", "station_type": "Upstream",
        "latitude": 3.1, "longitude": 101.6, "land_use": "Residential"})


def reading_data(station_id: int, sample_date: str = "2025-06-15", **overrides: Any) -> dict[str, Any]:
    """Build a valid (clean water) reading payload."""
    data = {"station_id": station_id, "sample_date": sample_date, "ph": 7.0, "dissolved_oxygen": 7.5,
            "bod": 1.0, "cod": 8.0, "ammoniacal_nitrogen": 0.1, "suspended_solids": 20.0,
            "turbidity": 10.0, "temperature": 27.0, "notes": ""}
    data.update(overrides)
    return data


def incident_data(station_id: int, **overrides: Any) -> dict[str, Any]:
    """Build a valid incident payload."""
    data = {"station_id": station_id, "incident_date": "2025-07-01", "category": "Solid Waste Dumping",
            "source": "Domestic", "severity": "High", "status": "Reported",
            "description": "Rubbish at the log boom.", "reported_by": "Test Volunteer"}
    data.update(overrides)
    return data


# --------------------------------------------------------------------------
# Database schema and CRUD
# --------------------------------------------------------------------------
def test_schema_has_four_tables_with_foreign_keys(db_path: Path) -> None:
    """The schema contains the 4 tables and the expected foreign keys."""
    with sqlite3.connect(db_path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        station_fks = connection.execute("PRAGMA foreign_key_list(monitoring_stations)").fetchall()
        reading_fks = connection.execute("PRAGMA foreign_key_list(water_quality_readings)").fetchall()
        incident_fks = connection.execute("PRAGMA foreign_key_list(pollution_incidents)").fetchall()
    assert {"rivers", "monitoring_stations", "water_quality_readings", "pollution_incidents"} <= tables
    assert station_fks[0][2] == "rivers"
    assert reading_fks[0][2] == "monitoring_stations"
    assert incident_fks[0][2] == "monitoring_stations"


def test_river_crud(db_path: Path) -> None:
    """Create, read, update and delete a river."""
    river_id = make_river(db_path)
    assert database.get_river(db_path, river_id)["name"] == "Sungai Test"
    database.update_river(db_path, river_id, {"name": "Sungai Baru", "state": "Perak",
                                              "basin": "Perak River Basin", "length_km": 40})
    updated = database.get_river(db_path, river_id)
    assert (updated["name"], updated["state"], updated["length_km"]) == ("Sungai Baru", "Perak", 40.0)
    assert database.delete_river(db_path, river_id) is True
    with pytest.raises(RecordNotFoundError):
        database.get_river(db_path, river_id)


def test_station_crud(db_path: Path) -> None:
    """Create, read, update and delete a monitoring station."""
    river_id = make_river(db_path)
    station_id = make_station(db_path, river_id)
    station = database.get_station(db_path, station_id)
    assert station["river_name"] == "Sungai Test"
    database.update_station(db_path, station_id, {**station, "name": "Renamed", "station_type": "Estuary"})
    assert database.get_station(db_path, station_id)["name"] == "Renamed"
    assert len(database.get_stations(db_path, river_id)) == 1
    database.delete_station(db_path, station_id)
    assert database.get_stations(db_path) == []


def test_reading_crud(db_path: Path) -> None:
    """Create, read, update and delete a water quality reading."""
    station_id = make_station(db_path, make_river(db_path))
    reading_id = database.create_reading(db_path, reading_data(station_id))
    assert database.get_reading(db_path, reading_id)["ph"] == 7.0
    database.update_reading(db_path, reading_id, reading_data(station_id, ph=6.2, notes="re-sampled"))
    updated = database.get_reading(db_path, reading_id)
    assert updated["ph"] == 6.2 and updated["notes"] == "re-sampled"
    database.delete_reading(db_path, reading_id)
    with pytest.raises(RecordNotFoundError):
        database.get_reading(db_path, reading_id)


def test_incident_crud_and_filters(db_path: Path) -> None:
    """Create, read (with filters), update and delete a pollution incident."""
    station_id = make_station(db_path, make_river(db_path))
    incident_id = database.create_incident(db_path, incident_data(station_id))
    database.create_incident(db_path, incident_data(station_id, category="Oil & Grease Spill", severity="Low"))
    assert len(database.get_incidents(db_path)) == 2
    assert len(database.get_incidents(db_path, severity="High")) == 1
    assert len(database.get_incidents(db_path, category="Oil & Grease Spill")) == 1
    database.update_incident(db_path, incident_id, incident_data(station_id, status="Resolved"))
    assert database.get_incident(db_path, incident_id)["status"] == "Resolved"
    database.delete_incident(db_path, incident_id)
    assert len(database.get_incidents(db_path)) == 1


def test_reading_date_filter(db_path: Path) -> None:
    """get_readings filters by date range inclusively."""
    station_id = make_station(db_path, make_river(db_path))
    for day in ("2025-01-10", "2025-02-10", "2025-03-10"):
        database.create_reading(db_path, reading_data(station_id, day))
    result = database.get_readings(db_path, start_date="2025-02-01", end_date="2025-03-10")
    assert [r["sample_date"] for r in result] == ["2025-02-10", "2025-03-10"]


def test_update_and_delete_missing_records_raise(db_path: Path) -> None:
    """Updating or deleting an ID that does not exist raises RecordNotFoundError."""
    river_id = make_river(db_path)
    with pytest.raises(RecordNotFoundError):
        database.delete_reading(db_path, 999)
    with pytest.raises(RecordNotFoundError):
        database.update_river(db_path, 999, database.get_river(db_path, river_id))


def test_foreign_key_and_unique_constraints(db_path: Path) -> None:
    """The database protects relationships and unique values."""
    river_id = make_river(db_path)
    station_id = make_station(db_path, river_id)
    with pytest.raises(DatabaseError):  # station on a river that does not exist
        make_station(db_path, 999, "ST-99")
    with pytest.raises(DatabaseError):  # duplicate station code
        make_station(db_path, river_id, "ST-01")
    with pytest.raises(DatabaseError):  # river still has a station (ON DELETE RESTRICT)
        database.delete_river(db_path, river_id)
    database.create_reading(db_path, reading_data(station_id))
    with pytest.raises(DatabaseError):  # same station + same date twice
        database.create_reading(db_path, reading_data(station_id))


def test_delete_station_cascades(db_path: Path) -> None:
    """Deleting a station removes its readings and incidents (ON DELETE CASCADE)."""
    station_id = make_station(db_path, make_river(db_path))
    database.create_reading(db_path, reading_data(station_id))
    database.create_incident(db_path, incident_data(station_id))
    database.delete_station(db_path, station_id)
    counts = database.count_records(db_path)
    assert counts["water_quality_readings"] == 0 and counts["pollution_incidents"] == 0


def test_data_persists_after_reconnect(db_path: Path) -> None:
    """Data is still there after the connection is closed and reopened."""
    make_river(db_path)
    assert database.count_records(db_path)["rivers"] == 1
    assert database.get_rivers(db_path)[0]["name"] == "Sungai Test"


# --------------------------------------------------------------------------
# Validation edge cases
# --------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["2025-13-01", "2025-02-30", "15-06-2025", "2025/06/15", "", "abc", None])
def test_invalid_dates_rejected(bad: Any) -> None:
    """Badly formatted or impossible dates are rejected."""
    with pytest.raises(ValidationError):
        validate_date(bad)


def test_date_rules() -> None:
    """Valid dates pass; future dates only pass when allowed; ranges must be ordered."""
    assert validate_date("2024-02-29") == "2024-02-29"  # leap day
    future = (date.today() + timedelta(days=5)).isoformat()
    with pytest.raises(ValidationError):
        validate_date(future)
    assert validate_date(future, allow_future=True) == future
    with pytest.raises(ValidationError):
        validate_date_range("2025-05-01", "2025-01-01")


@pytest.mark.parametrize("value, low, high", [("abc", 0, 14), ("15", 0, 14), ("-1", 0, 14),
                                              ("nan", 0, 14), ("inf", None, None), (True, 0, 1)])
def test_invalid_numbers_rejected(value: Any, low: Any, high: Any) -> None:
    """Non-numeric, out-of-range, NaN, infinite and boolean values are rejected."""
    with pytest.raises(ValidationError):
        validate_float(value, "Value", low, high)


def test_numeric_and_choice_validators() -> None:
    """Valid numbers and choices are converted to canonical values."""
    assert validate_float(" 7.25 ", "pH", 0, 14) == 7.25
    assert validate_int("3", "Menu", 1, 5) == 3
    with pytest.raises(ValidationError):
        validate_int("3.5", "Menu")
    assert validate_choice("critical", ["Low", "Critical"], "Severity") == "Critical"
    with pytest.raises(ValidationError):
        validate_choice("Extreme", ["Low", "Critical"], "Severity")
    assert validate_menu_choice("2", ["0", "1", "2"]) == "2"
    with pytest.raises(ValidationError):
        validate_menu_choice("9", ["0", "1", "2"])


def test_record_validators() -> None:
    """Whole-record validators reject bad station codes, coordinates and parameters."""
    with pytest.raises(ValidationError):
        validate_station({"river_id": 1, "station_code": "bad code", "name": "X", "station_type": "Upstream",
                          "latitude": 3.1, "longitude": 101.6})
    with pytest.raises(ValidationError):  # latitude outside Malaysia
        validate_station({"river_id": 1, "station_code": "AB-01", "name": "X", "station_type": "Upstream",
                          "latitude": 40.0, "longitude": 101.6})
    with pytest.raises(ValidationError):  # pH above 14
        validate_reading(reading_data(1, ph=15))
    with pytest.raises(ValidationError):  # missing parameter
        validate_reading({"station_id": 1, "sample_date": "2025-01-01"})


def test_invalid_input_never_reaches_database(db_path: Path) -> None:
    """A rejected record leaves the database unchanged."""
    station_id = make_station(db_path, make_river(db_path))
    with pytest.raises(ValidationError):
        database.create_reading(db_path, reading_data(station_id, dissolved_oxygen=-3))
    with pytest.raises(ValidationError):
        database.create_incident(db_path, incident_data(station_id, severity="Apocalyptic"))
    counts = database.count_records(db_path)
    assert counts["water_quality_readings"] == 0 and counts["pollution_incidents"] == 0


# --------------------------------------------------------------------------
# Analytics math
# --------------------------------------------------------------------------
def test_summary_statistics_match_statistics_module() -> None:
    """Mean, median and sample standard deviation are correct."""
    values = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
    stats = analytics.summary_statistics(values)
    assert stats["count"] == 8
    assert stats["mean"] == 5.0
    assert stats["median"] == 4.5
    assert stats["std_dev"] == pytest.approx(statistics.stdev(values), abs=1e-3)
    assert (stats["min"], stats["max"]) == (2.0, 9.0)
    assert analytics.summary_statistics([])["count"] == 0


def test_linear_regression_exact_line() -> None:
    """A perfect line y = 2x + 1 is recovered with R² = 1."""
    fit = analytics.linear_regression([0, 1, 2, 3, 4], [1, 3, 5, 7, 9])
    assert fit["slope"] == pytest.approx(2.0)
    assert fit["intercept"] == pytest.approx(1.0)
    assert fit["r_squared"] == pytest.approx(1.0)


def test_wqi_clean_vs_polluted() -> None:
    """Clean water scores Class I/II; heavily polluted water scores Class IV/V."""
    clean = reading_data(1)
    polluted = reading_data(1, dissolved_oxygen=1.0, bod=25, cod=120, ammoniacal_nitrogen=4.5,
                            suspended_solids=400, ph=5.2)
    clean_wqi, polluted_wqi = analytics.calculate_wqi(clean), analytics.calculate_wqi(polluted)
    assert 0 <= polluted_wqi < clean_wqi <= 100
    assert analytics.classify_wqi(clean_wqi) in ("Class I", "Class II")
    assert analytics.classify_wqi(polluted_wqi) in ("Class IV", "Class V")
    assert analytics.classify_wqi(92.7) == "Class I" and analytics.classify_wqi(31.0) == "Class IV"
    assert analytics.wqi_status(85) == "Clean" and analytics.wqi_status(40) == "Polluted"


def test_threshold_flagging() -> None:
    """Warnings and critical alerts follow the NWQS-based limits."""
    assert analytics.check_thresholds(reading_data(1)) == []
    warning = analytics.check_thresholds(reading_data(1, bod=8))
    assert warning[0]["parameter"] == "bod" and warning[0]["level"] == "WARNING"
    critical = analytics.check_thresholds(reading_data(1, dissolved_oxygen=0.5, ph=4.0))
    assert {b["parameter"] for b in critical} == {"dissolved_oxygen", "ph"}
    assert analytics.alert_level(critical) == "CRITICAL"


def test_trend_detection() -> None:
    """A steadily rising pollutant is 'Deteriorating'; rising WQI is 'Improving'."""
    rows = [reading_data(1, f"2025-{month:02d}-15", bod=1 + month) for month in range(1, 9)]
    assert analytics.trend_analysis(rows, "bod")["direction"] == "Deteriorating"
    assert analytics.trend_analysis(rows, "wqi")["direction"] == "Deteriorating"  # WQI falls as BOD rises
    flat = [reading_data(1, f"2025-{month:02d}-15") for month in range(1, 9)]
    assert analytics.trend_analysis(flat, "bod")["direction"] == "Stable"
    assert analytics.trend_analysis(flat[:2], "bod")["direction"] == "Insufficient data"


def test_zscore_outlier_detection() -> None:
    """One extreme value among normal values is flagged as an outlier."""
    rows = [reading_data(1, f"2025-01-{day:02d}", turbidity=10.0 + day % 3) for day in range(1, 21)]
    rows.append(reading_data(1, "2025-01-25", turbidity=300.0))
    outliers = analytics.detect_outliers_zscore(rows, "turbidity", 2.5)
    assert len(outliers) == 1 and outliers[0]["value"] == 300.0


def test_filters_rankings_and_frequency(seeded_db: Path) -> None:
    """Multi-filtering, rankings and incident frequency behave consistently on seed data."""
    readings = analytics.enrich_readings(database.get_readings(seeded_db))
    incidents = database.get_incidents(seeded_db)
    filtered = analytics.filter_readings(readings, river_name="Sungai Way", min_wqi=40, alert_only=True)
    assert filtered and all(r["river_name"] == "Sungai Way" and r["wqi"] >= 40
                            and r["alert_level"] != "NORMAL" for r in filtered)
    ranking = analytics.station_rankings(readings)
    assert [row["rank"] for row in ranking] == list(range(1, len(ranking) + 1))
    assert ranking[0]["mean_wqi"] >= ranking[-1]["mean_wqi"]
    frequency = analytics.incident_frequency(incidents, "category")
    assert sum(row["count"] for row in frequency) == len(incidents)
    assert sum(row["percent"] for row in frequency) == pytest.approx(100, abs=0.5)
    hotspots = analytics.peak_pollution_sites(incidents, 3)
    assert len(hotspots) == 3 and hotspots[0]["score"] >= hotspots[-1]["score"]


def test_seed_data_is_rich_and_realistic(seeded_db: Path) -> None:
    """Seeding creates 4 rivers, 10 stations and well over 50 records."""
    counts = database.count_records(seeded_db)
    assert counts["rivers"] == 4 and counts["monitoring_stations"] == 10
    assert counts["water_quality_readings"] >= 200 and counts["pollution_incidents"] >= 30
    readings = analytics.enrich_readings(database.get_readings(seeded_db))
    by_river = {row["river_name"]: row["mean_wqi"] for row in analytics.river_summary(readings)}
    assert by_river["Sungai Selangor"] > by_river["Sungai Way"]  # protected catchment vs urban tributary
    assert seed_data.ensure_seeded(seeded_db) is False  # does not seed twice


# --------------------------------------------------------------------------
# Report exports
# --------------------------------------------------------------------------
def test_export_all_reports(seeded_db: Path, tmp_path: Path) -> None:
    """All report files are written, non-empty and well-formed."""
    export_dir = tmp_path / "exports"
    files = reports.export_all_reports(seeded_db, export_dir)
    assert set(files) == {"executive_summary", "readings", "incidents", "rankings", "alerts"}
    for path in files.values():
        assert path.exists() and path.stat().st_size > 0 and path.parent == export_dir
    summary = files["executive_summary"].read_text(encoding="utf-8")
    assert "EXECUTIVE SUMMARY" in summary and "Sungai Kinta" in summary
    with files["readings"].open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == database.count_records(seeded_db)["water_quality_readings"]
    assert {"wqi", "wqi_class", "alert_level"} <= set(rows[0])


def test_report_on_empty_database(db_path: Path, tmp_path: Path) -> None:
    """Reports still work (no crash) when the database is empty."""
    path = reports.export_text_summary(db_path, tmp_path / "out")
    assert "No critical breaches" in path.read_text(encoding="utf-8")


def test_report_write_error_is_wrapped(tmp_path: Path) -> None:
    """Writing into an invalid folder raises the app's ReportError, not a raw OSError."""
    blocker = tmp_path / "not_a_folder"
    blocker.write_text("x")
    with pytest.raises(reports.ReportError):
        reports.write_text_file("hello", "report.txt", blocker)
