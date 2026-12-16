"""
pages.py - The four HydroSight pages: Overview, Analytics, Data Records, Export Reports.
"""

from __future__ import annotations

from typing import Any

import reflex as rx

from reflex_ui import components as ui
from reflex_ui.state import PARAMETER_LABELS, AppState
from src.config import INCIDENT_CATEGORIES, INCIDENT_STATUSES, PARAMETERS, POLLUTION_SOURCES, SEVERITY_LEVELS


# =========================================================================
# Overview (Bento dashboard)
# =========================================================================
def alert_item(alert: Any) -> rx.Component:
    """
    One row of the Active Alerts card.

    Args:
        alert: Alert dictionary Var.

    Returns:
        The alert row.
    """
    return rx.hstack(
        rx.box(class_name=f"hs-dot hs-dot-{alert['tone']}", margin_top="6px"),
        rx.vstack(
            rx.hstack(
                rx.text(alert["label"], weight="bold", size="2", color="var(--hs-text)"),
                rx.text(alert["value"], size="2", class_name="hs-num", color="var(--hs-text)"),
                rx.text(f"({alert['limit']})", size="1", color="var(--hs-muted)"),
                spacing="1", align="baseline", wrap="wrap",
            ),
            rx.text(f"{alert['station']} · {alert['river']} · {alert['date']}", size="1", color="var(--hs-muted)"),
            spacing="0",
        ),
        rx.spacer(),
        ui.pill(alert["level"], alert["tone"]),
        align="start", width="100%", spacing="3", padding_y="9px",
        border_bottom="1px solid var(--hs-hairline)",
    )


def overview_page() -> rx.Component:
    """
    Bento dashboard: KPI row, WQI trend chart, active alerts, incident sources.

    Returns:
        The page.
    """
    return ui.layout(
        "Overview",
        ui.page_header("River health at a glance",
                       "Live DOE Water Quality Index and pollution telemetry across Malaysian river basins."),
        ui.loading_guard(
            rx.grid(rx.foreach(AppState.kpis, ui.kpi_card),
                    columns=rx.breakpoints(initial="1", sm="2", lg="4"), gap="16px", width="100%"),
            rx.grid(
                ui.card(
                    ui.card_title("Water Quality Index trend", "Monthly average per river · dotted line = "
                                  "Class III boundary", "activity"),
                    ui.chart(AppState.trend_fig),
                    grid_column=rx.breakpoints(initial="span 1", lg="span 2"), static=True,
                ),
                ui.card(
                    rx.hstack(ui.card_title("Active alerts", "NWQS threshold breaches", "bell"),
                              rx.link("View analytics", href="/analytics", size="1", color="var(--hs-blue)"),
                              justify="between", width="100%", align="start"),
                    rx.cond(AppState.alerts.length() > 0,
                            rx.vstack(rx.foreach(AppState.alerts, alert_item), spacing="0", width="100%"),
                            rx.text("All readings are within limits.", size="2", color="var(--hs-muted)")),
                    static=True,
                ),
                columns=rx.breakpoints(initial="1", lg="3"), gap="16px", width="100%",
            ),
            rx.grid(
                ui.card(ui.card_title("Incidents by pollution source", "Industrial vs domestic contributors",
                                      "factory"),
                        ui.chart(AppState.source_fig), static=True),
                ui.card(
                    ui.card_title("About this monitor", "SPARK W.A.T.E.R. project context", "info"),
                    rx.text("HydroSight turns field samples into the DOE Malaysia Water Quality Index (WQI), "
                            "flags readings that breach National Water Quality Standards, and ranks stations so "
                            "community teams know where to act first.", size="2", color="var(--hs-muted)"),
                    rx.hstack(ui.pill("Class I–II · Clean", "good"), ui.pill("Class III", "info"),
                              ui.pill("Class IV", "warn"), ui.pill("Class V", "bad"),
                              wrap="wrap", spacing="2", margin_top="16px"),
                    rx.hstack(
                        ui.primary_button("Add a reading", "plus",
                                          on_click=[rx.redirect("/records")]),
                        ui.secondary_button("Export report", "download", on_click=rx.redirect("/reports")),
                        spacing="2", margin_top="20px", wrap="wrap",
                    ),
                ),
                columns=rx.breakpoints(initial="1", lg="2"), gap="16px", width="100%",
            ),
        ),
    )


# =========================================================================
# Analytics
# =========================================================================
def river_pill(river: Any) -> rx.Component:
    """
    One river filter pill.

    Args:
        river: River name Var.

    Returns:
        The pill button.
    """
    return rx.el.button(
        river,
        class_name=rx.cond(AppState.f_river == river, "hs-filter hs-filter-active", "hs-filter"),
        on_click=AppState.set_river(river),
    )


def labelled(label: str, control: rx.Component) -> rx.Component:
    """
    Small caption above a filter control.

    Args:
        label: Caption.
        control: The control.

    Returns:
        The labelled control.
    """
    return rx.vstack(rx.text(label, size="1", weight="medium", color="var(--hs-muted)"), control, spacing="1")


def ranking_row(row: Any) -> rx.Component:
    """Render one station ranking row."""
    return rx.el.tr(
        rx.el.td(rx.text(row["rank"], weight="bold")),
        rx.el.td(rx.vstack(rx.text(row["station"], weight="medium"),
                           rx.text(row["name"], size="1", color="var(--hs-muted)"), spacing="0")),
        rx.el.td(row["mean_wqi"]), rx.el.td(row["latest_wqi"]),
        rx.el.td(ui.pill(row["wqi_class"], row["tone"])),
        rx.el.td(row["samples"]), rx.el.td(row["alerts"]),
    )


def river_row(row: Any) -> rx.Component:
    """Render one river summary row."""
    return rx.el.tr(
        rx.el.td(rx.text(row["river"], weight="medium")), rx.el.td(row["samples"]), rx.el.td(row["mean"]),
        rx.el.td(row["median"]), rx.el.td(row["std"]), rx.el.td(row["range"]),
        rx.el.td(ui.pill(row["wqi_class"], row["tone"])), rx.el.td(row["incidents"]),
    )


def hotspot_row(row: Any) -> rx.Component:
    """Render one pollution hotspot row."""
    return rx.el.tr(
        rx.el.td(rx.text(row["rank"], weight="bold")),
        rx.el.td(rx.vstack(rx.text(row["station"], weight="medium"),
                           rx.text(row["name"], size="1", color="var(--hs-muted)"), spacing="0")),
        rx.el.td(row["incidents"]), rx.el.td(row["critical"]), rx.el.td(row["open"]),
        rx.el.td(rx.text(row["score"], weight="bold")),
    )


def analytics_page() -> rx.Component:
    """
    Interactive river basin insights driven by filter pills.

    Returns:
        The page.
    """
    filters = ui.card(
        rx.vstack(
            rx.hstack(rx.foreach(AppState.river_pills, river_pill), wrap="wrap", spacing="2"),
            rx.flex(
                labelled("Station", rx.select(AppState.station_filter_options, value=AppState.f_station,
                                              on_change=AppState.set_station_filter, radius="full", size="2")),
                labelled("Parameter", rx.select(list(PARAMETER_LABELS.values()), value=AppState.param_label,
                                                on_change=AppState.set_param, radius="full", size="2")),
                labelled("From", rx.input(type="date", value=AppState.f_start, on_change=AppState.set_start,
                                          radius="full", size="2")),
                labelled("To", rx.input(type="date", value=AppState.f_end, on_change=AppState.set_end,
                                        radius="full", size="2")),
                rx.box(ui.secondary_button("Reset", "rotate-ccw", on_click=AppState.reset_filters),
                       align_self="end"),
                rx.spacer(),
                rx.text(f"{AppState.filtered_count} samples match", size="2", color="var(--hs-muted)",
                        align_self="end", class_name="hs-num"),
                gap="14px", wrap="wrap", width="100%",
            ),
            spacing="4", width="100%",
        ),
        static=True, padding="18px 20px",
    )
    return ui.layout(
        "Analytics",
        ui.page_header("River basin insights",
                       "Filter by basin, station and date. Statistics, rankings and charts update instantly."),
        ui.loading_guard(
            filters,
            rx.grid(rx.foreach(AppState.stat_cards, ui.stat_card),
                    columns=rx.breakpoints(initial="2", md="3", lg="5"), gap="16px", width="100%"),
            rx.grid(
                ui.card(ui.card_title(f"{AppState.param_label} · monthly trend",
                                      "Spline of monthly means (analytics.monthly_averages)", "trending-up"),
                        ui.chart(AppState.analytics_trend_fig), static=True),
                ui.card(ui.card_title("Station comparison", "Mean WQI coloured by DOE class", "bar-chart-3"),
                        ui.chart(AppState.ranking_fig), static=True),
                columns=rx.breakpoints(initial="1", lg="2"), gap="16px", width="100%",
            ),
            ui.card(ui.card_title("Station rankings", "Healthiest to most polluted (analytics.station_rankings)",
                                  "trophy"),
                    ui.table(["#", "Station", "Mean WQI", "Latest", "Class", "Samples", "Alerts"],
                             AppState.ranking_table, ranking_row), static=True),
            rx.grid(
                ui.card(ui.card_title("River basin summary", "Mean, median and standard deviation of WQI",
                                      "waves"),
                        ui.table(["River", "n", "Mean", "Median", "Std", "Range", "Class", "Incidents"],
                                 AppState.river_table, river_row), static=True),
                ui.card(ui.card_title("Pollution hotspots", "Severity-weighted score (Low 1 … Critical 5)",
                                      "flame"),
                        ui.table(["#", "Station", "Incidents", "Critical", "Open", "Score"],
                                 AppState.hotspot_table, hotspot_row), static=True),
                columns=rx.breakpoints(initial="1", lg="2"), gap="16px", width="100%",
            ),
        ),
    )


# =========================================================================
# Data Records (CRUD)
# =========================================================================
def row_actions(row: Any) -> rx.Component:
    """
    Edit and delete buttons for one table row.

    Args:
        row: Row dictionary Var.

    Returns:
        The action buttons.
    """
    return rx.hstack(
        rx.tooltip(rx.el.button(rx.icon("pencil", size=15), class_name="hs-icon-btn",
                                on_click=AppState.open_edit(row["id"])), content="Edit"),
        rx.tooltip(rx.el.button(rx.icon("trash-2", size=15), class_name="hs-icon-btn hs-danger",
                                on_click=AppState.ask_delete(row["id"])), content="Delete"),
        spacing="1",
    )


def reading_row(row: Any) -> rx.Component:
    """Render one water quality reading row."""
    return rx.el.tr(
        rx.el.td(rx.text(row["id"], color="var(--hs-muted)")), rx.el.td(row["date"]),
        rx.el.td(rx.vstack(rx.text(row["station"], weight="medium"),
                           rx.text(row["river"], size="1", color="var(--hs-muted)"), spacing="0")),
        rx.el.td(rx.text(row["wqi"], weight="bold")), rx.el.td(row["wqi_class"]),
        rx.el.td(ui.pill(row["alert"], row["tone"])),
        rx.el.td(row["ph"]), rx.el.td(row["do"]), rx.el.td(row["bod"]), rx.el.td(row["cod"]),
        rx.el.td(row["an"]), rx.el.td(row["tss"]),
        rx.el.td(row_actions(row)),
    )


def incident_row(row: Any) -> rx.Component:
    """Render one pollution incident row."""
    return rx.el.tr(
        rx.el.td(rx.text(row["id"], color="var(--hs-muted)")), rx.el.td(row["date"]),
        rx.el.td(rx.vstack(rx.text(row["station"], weight="medium"),
                           rx.text(row["river"], size="1", color="var(--hs-muted)"), spacing="0")),
        rx.el.td(row["category"]), rx.el.td(row["source"]),
        rx.el.td(ui.pill(row["severity"], row["tone"])), rx.el.td(row["status"]),
        rx.el.td(rx.text(row["description"], max_width="260px", overflow="hidden", text_overflow="ellipsis")),
        rx.el.td(row_actions(row)),
    )


def field(label: str, control: rx.Component, **props: Any) -> rx.Component:
    """
    Form field with a caption.

    Args:
        label: Field caption.
        control: The input component.
        **props: Extra layout props.

    Returns:
        The field.
    """
    return rx.vstack(rx.text(label, size="1", weight="medium", color="var(--hs-muted)"), control,
                     spacing="1", width="100%", **props)


def text_input(name: str, **props: Any) -> rx.Component:
    """
    Controlled input bound to ``AppState.form[name]``.

    Args:
        name: Form field name.
        **props: Extra input props (type, placeholder, step...).

    Returns:
        The input.
    """
    return rx.input(value=AppState.form[name], on_change=lambda value: AppState.set_field(name, value),
                    radius="large", size="2", width="100%", **props)


def choice_input(name: str, options: Any) -> rx.Component:
    """
    Controlled dropdown bound to ``AppState.form[name]``.

    Args:
        name: Form field name.
        options: List (or list Var) of allowed values.

    Returns:
        The select.
    """
    return rx.select(options, value=AppState.form[name], on_change=lambda value: AppState.set_field(name, value),
                     placeholder="Choose…", radius="large", size="2", width="100%")


def reading_form() -> rx.Component:
    """Fields for a water quality reading."""
    numeric = [
        field(f"{meta['label']}{' (' + str(meta['unit']) + ')' if meta['unit'] else ''}",
              text_input(key, type="number", step="any",
                         placeholder=f"{meta['min']} – {meta['max']}"))
        for key, meta in PARAMETERS.items()
    ]
    return rx.vstack(
        rx.grid(field("Monitoring station", choice_input("station", AppState.station_options)),
                field("Sample date", text_input("sample_date", type="date")),
                columns=rx.breakpoints(initial="1", sm="2"), gap="12px", width="100%"),
        rx.grid(*numeric, columns=rx.breakpoints(initial="2", sm="4"), gap="12px", width="100%"),
        field("Notes (optional)", text_input("notes", placeholder="Field observations")),
        spacing="4", width="100%",
    )


def incident_form() -> rx.Component:
    """Fields for a pollution incident."""
    return rx.vstack(
        rx.grid(field("Monitoring station", choice_input("station", AppState.station_options)),
                field("Incident date", text_input("incident_date", type="date")),
                field("Category", choice_input("category", list(INCIDENT_CATEGORIES))),
                field("Pollution source", choice_input("source", list(POLLUTION_SOURCES))),
                field("Severity", choice_input("severity", list(SEVERITY_LEVELS))),
                field("Status", choice_input("status", list(INCIDENT_STATUSES))),
                columns=rx.breakpoints(initial="1", sm="2"), gap="12px", width="100%"),
        field("Description", rx.text_area(value=AppState.form["description"],
                                          on_change=lambda value: AppState.set_field("description", value),
                                          radius="large", rows="3", width="100%")),
        field("Reported by", text_input("reported_by", placeholder="Name or agency")),
        spacing="4", width="100%",
    )


def record_dialog() -> rx.Component:
    """
    Create / update modal dialog. Saving runs ``src.validators`` through ``src.database``.

    Returns:
        The dialog.
    """
    noun = rx.cond(AppState.record_kind == "Readings", "water quality reading", "pollution incident")
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(AppState.form_mode == "create", f"New {noun}", f"Edit {noun} #{AppState.edit_id}"),
                            letter_spacing="-0.02em"),
            rx.dialog.description("Values are checked by src/validators.py before they are saved.",
                                  size="2", color="var(--hs-muted)", margin_bottom="16px"),
            rx.cond(AppState.record_kind == "Readings", reading_form(), incident_form()),
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Cancel", "x")),
                ui.primary_button(rx.cond(AppState.form_mode == "create", "Create", "Save changes"), "check",
                                  on_click=AppState.save_form),
                justify="end", spacing="2", margin_top="20px",
            ),
            max_width="680px", border_radius="20px", padding="28px",
        ),
        open=AppState.form_open, on_open_change=AppState.set_form_open,
    )


def delete_dialog() -> rx.Component:
    """
    Delete confirmation dialog.

    Returns:
        The alert dialog.
    """
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(f"Delete {AppState.delete_label}?"),
            rx.alert_dialog.description("This permanently removes the record from the SQLite database.",
                                        size="2", color="var(--hs-muted)"),
            rx.hstack(
                rx.alert_dialog.cancel(ui.secondary_button("Cancel", "x")),
                rx.button(rx.icon("trash-2", size=15), "Delete", radius="full", color_scheme="red",
                          on_click=AppState.confirm_delete, style={"cursor": "pointer"}),
                justify="end", spacing="2", margin_top="20px",
            ),
            max_width="420px", border_radius="20px", padding="24px",
        ),
        open=AppState.delete_open, on_open_change=AppState.set_delete_open,
    )


def records_page() -> rx.Component:
    """
    Searchable records table with create, update and delete dialogs.

    Returns:
        The page.
    """
    toolbar = rx.flex(
        rx.segmented_control.root(
            rx.segmented_control.item("Readings", value="Readings"),
            rx.segmented_control.item("Incidents", value="Incidents"),
            value=AppState.record_kind, on_change=AppState.set_record_kind, radius="full", size="2",
        ),
        rx.input(rx.input.slot(rx.icon("search", size=15)), placeholder="Search station, river, class, date…",
                 value=AppState.search, on_change=AppState.set_search.debounce(250), radius="full", size="2",
                 width=rx.breakpoints(initial="100%", sm="320px")),
        rx.spacer(),
        ui.primary_button(rx.cond(AppState.record_kind == "Readings", "New reading", "New incident"), "plus",
                          on_click=AppState.open_create),
        gap="12px", wrap="wrap", align="center", width="100%",
    )
    pager = rx.hstack(
        rx.text(AppState.page_caption, size="2", color="var(--hs-muted)", class_name="hs-num"),
        rx.spacer(),
        rx.el.button(rx.icon("chevron-left", size=16), class_name="hs-icon-btn", on_click=AppState.prev_page),
        rx.text(f"{AppState.page + 1} / {AppState.page_count}", size="2", class_name="hs-num"),
        rx.el.button(rx.icon("chevron-right", size=16), class_name="hs-icon-btn", on_click=AppState.next_page),
        align="center", width="100%", padding_top="12px",
    )
    return ui.layout(
        "Data Records",
        ui.page_header("Data records", "Create, update and delete readings and incidents stored in SQLite."),
        ui.loading_guard(
            ui.card(
                toolbar,
                rx.box(height="16px"),
                rx.cond(
                    AppState.record_kind == "Readings",
                    ui.table(["ID", "Date", "Station", "WQI", "Class", "Alert", "pH", "DO", "BOD", "COD",
                              "NH₃-N", "TSS", ""], AppState.page_rows, reading_row),
                    ui.table(["ID", "Date", "Station", "Category", "Source", "Severity", "Status",
                              "Description", ""], AppState.page_rows, incident_row),
                ),
                pager,
                static=True,
            ),
        ),
        record_dialog(),
        delete_dialog(),
    )


# =========================================================================
# Export Reports
# =========================================================================
REPORT_TILES: tuple[tuple[str, str, str, str, str], ...] = (
    ("summary", "Executive summary", "Formatted .txt briefing with KPIs, rankings, hotspots and actions.",
     "file-text", ".TXT"),
    ("readings", "Water quality readings", "Every sample with WQI, DOE class and alert level.", "table", ".CSV"),
    ("incidents", "Pollution incidents", "Industrial and domestic incident log with severity.", "factory", ".CSV"),
    ("rankings", "Station rankings", "Stations ranked by mean WQI, healthiest first.", "trophy", ".CSV"),
    ("alerts", "Threshold alerts", "One row per NWQS breach, critical first.", "triangle-alert", ".CSV"),
)


def report_tile(kind: str, title: str, description: str, icon: str, badge: str) -> rx.Component:
    """
    One download tile.

    Args:
        kind: Report key passed to ``AppState.download_report``.
        title: Tile title.
        description: One-line description.
        icon: Lucide icon name.
        badge: File type badge.

    Returns:
        The tile.
    """
    return ui.card(
        rx.vstack(
            rx.hstack(
                rx.center(rx.icon(icon, size=18, color="var(--hs-blue)"), width="38px", height="38px",
                          border_radius="12px", background="rgba(0,113,227,0.10)"),
                rx.spacer(),
                rx.text(badge, size="1", weight="bold", color="var(--hs-muted)", letter_spacing="0.06em"),
                width="100%", align="center",
            ),
            rx.text(title, weight="bold", size="4", letter_spacing="-0.02em", color="var(--hs-text)"),
            rx.text(description, size="2", color="var(--hs-muted)", min_height="40px"),
            ui.primary_button("Download", "download", on_click=AppState.download_report(kind), width="100%"),
            spacing="3", width="100%",
        ),
    )


def export_all_tile() -> rx.Component:
    """
    Tile that saves every report to the exports/ folder in one click.

    Returns:
        The tile.
    """
    return ui.card(
        rx.vstack(
            rx.hstack(
                rx.center(rx.icon("folder-down", size=18, color="white"), width="38px", height="38px",
                          border_radius="12px", background="var(--hs-blue)"),
                rx.spacer(),
                rx.text("ALL", size="1", weight="bold", color="var(--hs-muted)", letter_spacing="0.06em"),
                width="100%", align="center",
            ),
            rx.text("Export everything", weight="bold", size="4", letter_spacing="-0.02em", color="var(--hs-text)"),
            rx.text("Summary plus all four CSV datasets, saved to exports/ on the server.", size="2",
                    color="var(--hs-muted)", min_height="40px"),
            ui.secondary_button("Save all to exports/", "folder-down", on_click=AppState.export_all, width="100%"),
            spacing="3", width="100%",
        ),
    )


def reports_page() -> rx.Component:
    """
    One-click CSV/TXT exports powered by ``src.reports``.

    Returns:
        The page.
    """
    return ui.layout(
        "Export Reports",
        ui.page_header("Export reports",
                       "Each download is generated by src/reports.py and also saved to the exports/ folder."),
        ui.loading_guard(
            rx.grid(*[report_tile(*tile) for tile in REPORT_TILES], export_all_tile(),
                    columns=rx.breakpoints(initial="1", sm="2", lg="3"), gap="16px", width="100%"),
            rx.cond(AppState.last_export != "",
                    rx.text(f"Last export: exports/{AppState.last_export}", size="2", color="var(--hs-muted)")),
            ui.card(ui.card_title("Executive summary preview", "Exactly what the .txt report contains", "eye"),
                    rx.el.pre(AppState.summary_text, class_name="hs-pre"), static=True),
        ),
    )
