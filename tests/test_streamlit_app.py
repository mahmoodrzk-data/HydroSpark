"""
test_streamlit_app.py - Smoke and CRUD tests for the Streamlit dashboard.

Uses Streamlit's built-in ``AppTest`` runner (no browser needed) against a
temporary database selected through the HYDROSIGHT_DB environment variable.
"""

from pathlib import Path

import pytest

from src import database

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP_FILE = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")
PAGES = ["Overview", "Water Quality", "Pollution Incidents", "Alerts", "Data Management", "Reports"]


@pytest.fixture()
def app_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the dashboard at a fresh temporary database."""
    path = tmp_path / "app.db"
    monkeypatch.setenv("HYDROSIGHT_DB", str(path))
    return path


def open_page(page: str) -> AppTest:
    """Start the app and navigate to one page."""
    app = AppTest.from_file(APP_FILE, default_timeout=60)
    app.run()
    app.sidebar.radio[0].set_value(page).run()
    return app


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_errors(app_db: Path, page: str) -> None:
    """Each page loads the auto-seeded data and raises no exception."""
    app = open_page(page)
    assert not app.exception, [e.value for e in app.exception]
    assert not app.error, [e.value for e in app.error]
    assert database.count_records(app_db)["rivers"] == 4


def test_add_reading_through_dashboard_form(app_db: Path) -> None:
    """Submitting the 'Add reading' form stores a new row in the database."""
    app = open_page("Data Management")
    before = database.count_records(app_db)["water_quality_readings"]
    form_button = next(b for b in app.button if b.label == "Save reading")
    form_button.click().run()
    assert not app.exception
    assert database.count_records(app_db)["water_quality_readings"] == before + 1
