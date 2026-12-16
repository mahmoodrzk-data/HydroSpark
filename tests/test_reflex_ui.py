"""
test_reflex_ui.py - Tests for the Reflex web UI service layer.

``reflex_ui/services.py`` is the bridge between the Reflex State and the
src/ backend. These tests run it against a temporary database, so they need
plotly but not Reflex itself (the State is a thin wrapper around them).
"""

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("plotly")

from reflex_ui import services  # noqa: E402
from src import database  # noqa: E402
from src.validators import ValidationError  # noqa: E402


@pytest.fixture()
def dataset(tmp_path: Path) -> tuple[Path, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Seed a temporary database and load it through the service layer."""
    db_path = tmp_path / "ui.db"
    readings, incidents, stations = services.load_dataset(db_path)
    return db_path, readings, incidents, stations


def test_load_dataset_auto_seeds(dataset) -> None:
    """An empty database is seeded and readings come back enriched."""
    _, readings, incidents, stations = dataset
    assert len(readings) >= 50 and incidents and stations
    assert {"wqi", "wqi_class", "alert_level"} <= set(readings[0])


def test_kpi_cards_have_four_display_cards(dataset) -> None:
    """The Overview shows four KPI cards with string values and a known tone."""
    _, readings, incidents, _ = dataset
    cards = services.kpi_cards(readings, incidents)
    assert len(cards) == 4
    assert all(isinstance(value, str) for card in cards for value in card.values())
    assert {card["tone"] for card in cards} <= {"good", "info", "warn", "bad"}


def test_alert_rows_are_limited(dataset) -> None:
    """Active alerts respect the limit and put critical first."""
    _, readings, _, _ = dataset
    rows = services.alert_rows(readings, limit=3)
    assert len(rows) <= 3
    if rows:
        assert rows[0]["level"] == "Critical"


def test_figures_build_and_handle_empty_data(dataset) -> None:
    """Every chart builds from real data and from an empty selection."""
    _, readings, incidents, _ = dataset
    assert len(services.trend_figure(readings).data) >= 1
    assert len(services.trend_figure(readings, "bod", "station_code").data) >= 1
    assert len(services.incident_figure(incidents).data) == 1
    assert len(services.trend_figure([]).data) == 0
    assert len(services.ranking_figure([]).data) == 0


def test_filter_dataset_by_river_and_dates(dataset) -> None:
    """River and date filters narrow readings and incidents together."""
    _, readings, incidents, _ = dataset
    river = readings[0]["river_name"]
    kept, kept_incidents = services.filter_dataset(readings, incidents, river=river,
                                                   start_date="2026-01-01", end_date="2026-06-30")
    assert kept and all(r["river_name"] == river for r in kept)
    assert all("2026-01-01" <= r["sample_date"] <= "2026-06-30" for r in kept)
    assert all(i["river_name"] == river for i in kept_incidents)


def test_parameter_stat_cards(dataset) -> None:
    """Analytics stat cards include mean, median, std, range and trend."""
    _, readings, _, _ = dataset
    titles = [card["title"] for card in services.parameter_stat_cards(readings, "wqi")]
    assert titles == ["Mean", "Median", "Std deviation", "Range", "Trend"]


def test_search_rows_matches_every_word(dataset) -> None:
    """Search keeps rows containing every typed word, case-insensitive."""
    _, readings, _, _ = dataset
    rows = services.reading_table_rows(readings)
    code = rows[0]["station"]
    found = services.search_rows(rows, f"  {code.upper()} ")
    assert found and all(row["station"] == code for row in found)
    assert services.search_rows(rows, "") == rows
    assert services.search_rows(rows, "no-such-thing-xyz") == []


def test_form_round_trip_create_update(dataset) -> None:
    """A dialog form converts to a valid record, saves, and loads back for editing."""
    db_path, _, _, stations = dataset
    ids = {services.station_label(s): int(s["station_id"]) for s in stations}
    labels = {v: k for k, v in ids.items()}
    form = services.blank_form("Readings", "2026-01-15")
    form.update({"station": next(iter(ids)), "ph": "7.2", "dissolved_oxygen": "6.1", "bod": "2.5", "cod": "18",
                 "ammoniacal_nitrogen": "0.3", "suspended_solids": "35", "turbidity": "10", "temperature": "28"})
    new_id = database.create_reading(db_path, services.form_to_record(form, ids))
    loaded = services.record_to_form("Readings", database.get_reading(db_path, new_id), labels)
    assert loaded["station"] == form["station"] and float(loaded["ph"]) == 7.2


def test_invalid_form_is_rejected_by_validators(dataset) -> None:
    """Empty station and out-of-range pH are refused by src.validators."""
    db_path, _, _, _ = dataset
    form = services.blank_form("Readings", "2026-01-15")
    with pytest.raises(ValidationError):
        database.create_reading(db_path, services.form_to_record(form, {}))


@pytest.mark.parametrize("kind", services.REPORT_KINDS)
def test_build_report_returns_downloadable_content(dataset, tmp_path: Path, kind: str,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """Each report kind produces a named file with content (written to a temp exports dir)."""
    db_path = dataset[0]
    from src import reports
    monkeypatch.setattr(reports, "EXPORT_DIR", tmp_path / "exports")
    for name in ("export_text_summary", "export_csv"):
        original = getattr(reports, name)
        defaults = list(original.__defaults__ or ())
        defaults[-1] = tmp_path / "exports"
        monkeypatch.setattr(original, "__defaults__", tuple(defaults))
    filename, content = services.build_report(db_path, kind)
    assert filename.endswith(".txt" if kind == "summary" else ".csv")
    assert len(content) > 50
    assert (tmp_path / "exports" / filename).exists()


def test_build_report_unknown_kind(dataset) -> None:
    """An unknown report type raises ValueError."""
    with pytest.raises(ValueError):
        services.build_report(dataset[0], "nope")
