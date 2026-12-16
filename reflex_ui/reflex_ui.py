"""
reflex_ui.py - Reflex application entry point for HydroSight.

Run from the project root:   reflex run
The CLI (cli_app.py) and Streamlit dashboard (streamlit_app.py) are untouched;
this web app imports the same src/ modules.
"""

import reflex as rx

from reflex_ui.pages import analytics_page, overview_page, records_page, reports_page
from reflex_ui.state import AppState

app = rx.App(
    stylesheets=["/hydrosight.css"],
    head_components=[rx.el.meta(name="theme-color", content="#F5F5F7")],
)

app.add_page(overview_page, route="/", title="HydroSight · Overview", on_load=AppState.load_data,
             description="River Quality & Industrial/Domestic Pollution Monitor")
app.add_page(analytics_page, route="/analytics", title="HydroSight · Analytics", on_load=AppState.load_data)
app.add_page(records_page, route="/records", title="HydroSight · Data Records", on_load=AppState.load_data)
app.add_page(reports_page, route="/reports", title="HydroSight · Export Reports", on_load=AppState.load_reports)
