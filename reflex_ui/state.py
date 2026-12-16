"""
state.py - The Reflex ``State`` for HydroSight.

The state is a thin controller: every calculation and every database call is
delegated to the existing ``src/`` modules (through ``reflex_ui.services``).
Event handlers wrap that work in ``try-except`` blocks and report the outcome
with toast notifications, so the web app never crashes on bad input.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import plotly.graph_objects as go
import reflex as rx

from reflex_ui import services
from src import analytics, database
from src.config import PARAMETERS
from src.validators import HydroSightError

PARAMETER_CHOICES: list[str] = ["wqi", *PARAMETERS.keys()]
PARAMETER_LABELS: dict[str, str] = {"wqi": "Water Quality Index",
                                    **{key: str(meta["label"]) for key, meta in PARAMETERS.items()}}


class AppState(rx.State):
    """Holds everything the four HydroSight pages display."""

    # ---- backend-only data (never sent to the browser) -------------------
    _readings: list[dict[str, Any]] = []
    _incidents: list[dict[str, Any]] = []
    _station_ids: dict[str, int] = {}
    _station_labels: dict[int, str] = {}

    loaded: bool = False

    # ---- Overview ---------------------------------------------------------
    kpis: list[dict[str, str]] = []
    alerts: list[dict[str, str]] = []
    trend_fig: go.Figure = go.Figure()
    source_fig: go.Figure = go.Figure()

    # ---- Analytics --------------------------------------------------------
    rivers: list[str] = []
    river_stations: dict[str, list[str]] = {}
    f_river: str = services.ALL
    f_station: str = services.ALL
    f_start: str = ""
    f_end: str = ""
    f_param: str = "wqi"
    stat_cards: list[dict[str, str]] = []
    ranking_table: list[dict[str, str]] = []
    river_table: list[dict[str, str]] = []
    hotspot_table: list[dict[str, str]] = []
    analytics_trend_fig: go.Figure = go.Figure()
    ranking_fig: go.Figure = go.Figure()
    filtered_count: int = 0

    # ---- Data records -----------------------------------------------------
    record_kind: str = "Readings"
    search: str = ""
    page: int = 0
    reading_rows: list[dict[str, str]] = []
    incident_rows: list[dict[str, str]] = []
    station_options: list[str] = []

    form_open: bool = False
    form_mode: str = "create"
    form: dict[str, str] = {}
    edit_id: int = 0
    saving: bool = False

    delete_open: bool = False
    delete_id: int = 0
    delete_label: str = ""

    # ---- Reports ----------------------------------------------------------
    summary_text: str = ""
    last_export: str = ""

    # =====================================================================
    # Loading
    # =====================================================================
    def _refresh(self) -> None:
        """
        Reload data from SQLite and recompute every derived view.

        Returns:
            None. Updates state variables in place.
        """
        readings, incidents, stations = services.load_dataset(services.get_db_path())
        self._readings, self._incidents = readings, incidents
        self._station_ids = {services.station_label(s): int(s["station_id"]) for s in stations}
        self._station_labels = {int(s["station_id"]): services.station_label(s) for s in stations}
        self.station_options = list(self._station_ids.keys())
        self.rivers = sorted({str(s["river_name"]) for s in stations})
        grouped: dict[str, list[str]] = {}
        for station in stations:
            grouped.setdefault(str(station["river_name"]), []).append(str(station["station_code"]))
        self.river_stations = grouped

        self.kpis = services.kpi_cards(readings, incidents)
        self.alerts = services.alert_rows(readings, limit=6)
        self.trend_fig = services.trend_figure(readings, "wqi", "river_name", height=420)
        self.source_fig = services.incident_figure(incidents)
        self.reading_rows = services.reading_table_rows(readings)
        self.incident_rows = services.incident_table_rows(incidents)
        self._recompute_analytics()
        self.loaded = True

    def _recompute_analytics(self) -> None:
        """
        Re-run the analytics for the current filter pills.

        Returns:
            None. Updates the Analytics state variables.
        """
        readings, incidents = services.filter_dataset(self._readings, self._incidents, self.f_river,
                                                      self.f_station, self.f_start, self.f_end)
        self.filtered_count = len(readings)
        rankings = analytics.station_rankings(readings)
        self.stat_cards = services.parameter_stat_cards(readings, self.f_param)
        self.ranking_table = services.ranking_rows(rankings)
        self.river_table = services.river_rows(readings, incidents)
        self.hotspot_table = services.hotspot_rows(incidents)
        group_by = "river_name" if self.f_river == services.ALL else "station_code"
        self.analytics_trend_fig = services.trend_figure(readings, self.f_param, group_by)
        self.ranking_fig = services.ranking_figure(rankings)

    @rx.event
    def load_data(self):
        """
        Page ``on_load`` handler: load everything from the database.

        Returns:
            A toast on failure, otherwise nothing.
        """
        try:
            self._refresh()
        except Exception as error:  # noqa: BLE001 - shown to the user, app keeps running
            return rx.toast.error(f"Could not load data: {error}")
        return None

    # =====================================================================
    # Analytics filters
    # =====================================================================
    @rx.var
    def station_filter_options(self) -> list[str]:
        """Station codes offered by the station filter for the selected river."""
        if self.f_river == services.ALL:
            codes = sorted(code for codes in self.river_stations.values() for code in codes)
        else:
            codes = self.river_stations.get(self.f_river, [])
        return [services.ALL, *codes]

    @rx.var
    def river_pills(self) -> list[str]:
        """River filter pills, starting with "All"."""
        return [services.ALL, *self.rivers]

    @rx.var
    def param_label(self) -> str:
        """Readable name of the selected parameter."""
        return PARAMETER_LABELS.get(self.f_param, self.f_param)

    @rx.event
    def set_river(self, river: str) -> None:
        """
        Select a river pill (resets the station filter).

        Args:
            river: River name or "All".
        """
        self.f_river = river
        self.f_station = services.ALL
        self._recompute_analytics()

    @rx.event
    def set_station_filter(self, station: str) -> None:
        """
        Select a station in the Analytics filter.

        Args:
            station: Station code or "All".
        """
        self.f_station = station
        self._recompute_analytics()

    @rx.event
    def set_param(self, parameter: str) -> None:
        """
        Choose which parameter the statistics and trend chart analyse.

        Args:
            parameter: Parameter label shown in the dropdown.
        """
        for key, label in PARAMETER_LABELS.items():
            if label == parameter:
                self.f_param = key
                break
        self._recompute_analytics()

    @rx.event
    def set_start(self, value: str):
        """
        Update the start date filter.

        Args:
            value: Date string (YYYY-MM-DD) or "".

        Returns:
            A toast if the range is invalid.
        """
        self.f_start = value
        if self.f_start and self.f_end and self.f_start > self.f_end:
            return rx.toast.warning("Start date is after end date.")
        self._recompute_analytics()
        return None

    @rx.event
    def set_end(self, value: str):
        """
        Update the end date filter.

        Args:
            value: Date string (YYYY-MM-DD) or "".

        Returns:
            A toast if the range is invalid.
        """
        self.f_end = value
        if self.f_start and self.f_end and self.f_start > self.f_end:
            return rx.toast.warning("Start date is after end date.")
        self._recompute_analytics()
        return None

    @rx.event
    def reset_filters(self) -> None:
        """Clear every Analytics filter."""
        self.f_river, self.f_station, self.f_start, self.f_end = services.ALL, services.ALL, "", ""
        self._recompute_analytics()

    # =====================================================================
    # Data records: table
    # =====================================================================
    @rx.var
    def matched_rows(self) -> list[dict[str, str]]:
        """Rows of the selected table that match the search box."""
        rows = self.reading_rows if self.record_kind == "Readings" else self.incident_rows
        return services.search_rows(rows, self.search)

    @rx.var
    def page_count(self) -> int:
        """Number of table pages."""
        return max(1, -(-len(self.matched_rows) // services.PAGE_SIZE))

    @rx.var
    def page_rows(self) -> list[dict[str, str]]:
        """Rows shown on the current page."""
        start = self.page * services.PAGE_SIZE
        return self.matched_rows[start:start + services.PAGE_SIZE]

    @rx.var
    def page_caption(self) -> str:
        """Caption such as "1–12 of 240"."""
        total = len(self.matched_rows)
        if total == 0:
            return "No matching records"
        start = self.page * services.PAGE_SIZE
        return f"{start + 1}–{min(start + services.PAGE_SIZE, total)} of {total:,}"

    @rx.event
    def set_record_kind(self, kind: str | list[str]) -> None:
        """
        Switch between the readings and incidents tables.

        Args:
            kind: "Readings" or "Incidents" (the segmented control may send a list).
        """
        self.record_kind = kind[0] if isinstance(kind, list) else kind
        self.page = 0

    @rx.event
    def set_search(self, value: str) -> None:
        """
        Update the search text and go back to page one.

        Args:
            value: Search text.
        """
        self.search = value
        self.page = 0

    @rx.event
    def next_page(self) -> None:
        """Go to the next table page."""
        self.page = min(self.page + 1, self.page_count - 1)

    @rx.event
    def prev_page(self) -> None:
        """Go to the previous table page."""
        self.page = max(self.page - 1, 0)

    # =====================================================================
    # Data records: create / update dialog
    # =====================================================================
    @rx.event
    def open_create(self) -> None:
        """Open an empty form for a new reading or incident."""
        self.form = services.blank_form(self.record_kind, date.today().isoformat())
        self.form_mode, self.edit_id, self.form_open = "create", 0, True

    @rx.event
    def open_edit(self, record_id: str):
        """
        Load a record from SQLite into the form for editing.

        Args:
            record_id: Primary key (as text) of the record.

        Returns:
            A toast if the record cannot be loaded.
        """
        try:
            key = int(record_id)
            if self.record_kind == "Readings":
                record = database.get_reading(services.get_db_path(), key)
            else:
                record = database.get_incident(services.get_db_path(), key)
            self.form = services.record_to_form(self.record_kind, record, self._station_labels)
            self.form_mode, self.edit_id, self.form_open = "edit", key, True
        except (HydroSightError, ValueError) as error:
            return rx.toast.error(str(error))
        return None

    @rx.event
    def set_form_open(self, is_open: bool) -> None:
        """
        Open or close the form dialog.

        Args:
            is_open: New dialog state.
        """
        self.form_open = is_open

    @rx.event
    def set_field(self, field: str, value: str) -> None:
        """
        Update one form field.

        Args:
            field: Field name.
            value: New value typed or selected by the user.
        """
        self.form[field] = value

    @rx.event
    def save_form(self):
        """
        Validate (via ``src.validators``) and save the form with ``src.database``.

        Returns:
            A success or error toast.
        """
        db_path = services.get_db_path()
        try:
            record = services.form_to_record(self.form, self._station_ids)
            noun = "Reading" if self.record_kind == "Readings" else "Incident"
            if self.form_mode == "create":
                if self.record_kind == "Readings":
                    new_id = database.create_reading(db_path, record)
                else:
                    new_id = database.create_incident(db_path, record)
                message = f"{noun} #{new_id} created."
            else:
                if self.record_kind == "Readings":
                    database.update_reading(db_path, self.edit_id, record)
                else:
                    database.update_incident(db_path, self.edit_id, record)
                message = f"{noun} #{self.edit_id} updated."
            self.form_open = False
            self._refresh()
            return rx.toast.success(message)
        except HydroSightError as error:
            return rx.toast.error("Please check the form", description=str(error))
        except Exception as error:  # noqa: BLE001 - unexpected, but never crash the UI
            return rx.toast.error(f"Unexpected error: {error}")

    # =====================================================================
    # Data records: delete with confirmation
    # =====================================================================
    @rx.event
    def ask_delete(self, record_id: str) -> None:
        """
        Open the delete confirmation dialog.

        Args:
            record_id: Primary key (as text) of the record.
        """
        noun = "reading" if self.record_kind == "Readings" else "incident"
        self.delete_id = int(record_id)
        self.delete_label = f"{noun} #{record_id}"
        self.delete_open = True

    @rx.event
    def set_delete_open(self, is_open: bool) -> None:
        """
        Open or close the delete dialog.

        Args:
            is_open: New dialog state.
        """
        self.delete_open = is_open

    @rx.event
    def confirm_delete(self):
        """
        Delete the chosen record with ``src.database``.

        Returns:
            A success or error toast.
        """
        try:
            if self.record_kind == "Readings":
                database.delete_reading(services.get_db_path(), self.delete_id)
            else:
                database.delete_incident(services.get_db_path(), self.delete_id)
            self.delete_open = False
            self._refresh()
            self.page = min(self.page, self.page_count - 1)
            return rx.toast.success(f"Deleted {self.delete_label}.")
        except HydroSightError as error:
            self.delete_open = False
            return rx.toast.error(str(error))

    # =====================================================================
    # Export reports
    # =====================================================================
    @rx.event
    def load_reports(self):
        """
        ``on_load`` for the Export page: load data and build the summary preview.

        Returns:
            A toast on failure.
        """
        try:
            self._refresh()
            self.summary_text = services.summary_preview(self._readings, self._incidents)
        except Exception as error:  # noqa: BLE001
            return rx.toast.error(f"Could not build the summary: {error}")
        return None

    @rx.event
    def download_report(self, kind: str):
        """
        Generate a report with ``src.reports`` and send it to the browser.

        Args:
            kind: One of ``services.REPORT_KINDS``.

        Returns:
            A download event plus a toast, or an error toast.
        """
        try:
            filename, content = services.build_report(services.get_db_path(), kind)
            self.last_export = filename
            mime = "text/plain" if filename.endswith(".txt") else "text/csv"
            return [rx.download(data=content, filename=filename, mime_type=mime),
                    rx.toast.success(f"{filename} saved to exports/ and downloaded.")]
        except (HydroSightError, OSError, ValueError) as error:
            return rx.toast.error(f"Export failed: {error}")

    @rx.event
    def export_all(self):
        """
        Save the summary and every CSV to the exports/ folder (``reports.export_all_reports``).

        Returns:
            A success or error toast.
        """
        try:
            names = services.export_everything(services.get_db_path())
            self.last_export = names[0] if names else ""
            return rx.toast.success(f"{len(names)} reports saved to the exports/ folder.")
        except (HydroSightError, OSError) as error:
            return rx.toast.error(f"Export failed: {error}")
