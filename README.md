# 🌊 HydroSight: River Quality & Pollution Monitor

**HydroSight** is a Python data management and analytics system that tracks river water quality and industrial/domestic pollution incidents along Malaysian rivers. It computes the **DOE Malaysia Water Quality Index (WQI)**, flags readings that break the **National Water Quality Standards (NWQS)**, finds trends and pollution hotspots, and exports reports for local monitoring teams.

Built for **SIM2011 Structured Programming** (Option A: River Quality & Industrial/Domestic Pollution Monitor). The project context is the **SPARK Youth Water Grant** and the **W.A.T.E.R. Project** (Working Actively Towards Education and Rehabilitation) by the SPARK Foundation and the Global Environment Centre (GEC).

| | |
|---|---|
| **Rivers** | Sungai Way, Sungai Penchala, Sungai Selangor, Sungai Kinta |
| **Interfaces** | Menu-driven CLI (`cli_app.py`), a Streamlit web dashboard (`streamlit_app.py`) and an Apple-style Reflex web app (`reflex_ui/`) |
| **Storage** | SQLite (`sqlite3`), 4 normalised tables with primary and foreign keys |
| **Analytics** | WQI and DOE class, mean, median, standard deviation, linear-regression trends, threshold alerts, z-score outliers, rankings, multi-filter search |
| **Reports** | `.txt` executive summary and 4 `.csv` datasets in `exports/` |
| **Tests** | 45 automated `pytest` tests (CRUD, validation edge cases, analytics math, exports, dashboard) |

---

## 1. Problem statement

Urban tributaries such as Sungai Way and Sungai Penchala receive solid waste, sewage and industrial effluent, while larger rivers such as Sungai Selangor and Sungai Kinta supply drinking water to millions of people. River rangers, volunteers and local councils collect water samples and pollution reports, but the data often sits in scattered spreadsheets. Because of that, nobody can quickly answer:

* Which stations are **polluted right now**, and which readings break the legal limits?
* Is each river **getting better or worse** over time?
* Which sites are **pollution hotspots**, and what kind of pollution is most common?

HydroSight answers these questions from a single database.

**User requirements**

1. Register rivers and monitoring stations (CRUD).
2. Log water quality samples: pH, dissolved oxygen, BOD, COD, ammoniacal nitrogen, suspended solids, turbidity and temperature (CRUD).
3. Log pollution incidents: chemical runoff, solid waste dumping, sewage, industrial effluent, oil spills and siltation, with severity and status (CRUD).
4. Compute a river health score (WQI and DOE Class I to V) and flag critical thresholds.
5. Show statistics, trends, rankings and hotspots, with filters.
6. Export summary reports for external stakeholders.
7. Never crash on bad input and never lose data on restart.

---

## 2. Architecture

The project uses an **n-tier (layered) design**. All three user interfaces are thin layers on top of the same backend modules, so the CLI and both web apps always show the same numbers.

```mermaid
flowchart TB
    subgraph UI["Presentation layer"]
        CLI["cli_app.py<br/>menu-driven CLI"]
        WEB["streamlit_app.py<br/>web dashboard"]
        RX["reflex_ui/<br/>Apple-style web app"]
    end
    subgraph LOGIC["Business logic layer (src/)"]
        VAL["validators.py<br/>input rules and custom errors"]
        ANA["analytics.py<br/>WQI, statistics, trends, alerts"]
        REP["reports.py<br/>TXT and CSV export engine"]
        SEED["seed_data.py<br/>demo dataset"]
        CFG["config.py<br/>constants and thresholds"]
    end
    subgraph DATA["Data layer"]
        DBPY["database.py<br/>connection manager and CRUD"]
        DB[("data/hydrosight.db<br/>SQLite")]
        EXP[/"exports/<br/>.txt and .csv"/]
    end
    CLI --> VAL & ANA & REP & DBPY
    WEB --> ANA & REP & DBPY
    RX --> ANA & REP & DBPY
    DBPY --> VAL
    REP --> ANA
    REP --> EXP
    SEED --> DBPY
    DBPY --> DB
    VAL & ANA & DBPY -.-> CFG
```

### Project structure

```
hydrosight/
├── cli_app.py                 # Menu-driven command line interface
├── streamlit_app.py           # Streamlit web dashboard (6 pages)
├── rxconfig.py                # Reflex configuration (app package: reflex_ui)
├── reflex_ui/                 # Apple-style Reflex web app (4 pages)
│   ├── reflex_ui.py           # App entry point and routes
│   ├── state.py               # rx.State: event handlers calling src/
│   ├── services.py            # Pure-Python bridge to src/ + Plotly chart builders
│   ├── components.py          # Bento cards, frosted nav bar, pills, tables
│   └── pages.py               # Overview, Analytics, Data Records, Export Reports
├── assets/hydrosight.css      # Design tokens for light and dark mode
├── src/
│   ├── config.py              # Paths, allowed categories, NWQS thresholds, WQI classes
│   ├── validators.py          # Validation functions and custom exceptions
│   ├── database.py            # SQLite schema, connection manager, CRUD for 4 tables
│   ├── analytics.py           # WQI, statistics, trends, anomalies, rankings, filters
│   ├── reports.py             # Executive summary (.txt) and CSV exports
│   └── seed_data.py           # Realistic demo data for 4 Malaysian rivers
├── tests/
│   ├── test_core.py           # Backend tests: CRUD, validation, analytics, reports
│   ├── test_streamlit_app.py  # Dashboard tests (every page + a CRUD form)
│   └── test_reflex_ui.py      # Reflex service-layer tests
├── tools/build_function_dictionary.py
├── docs/FUNCTION_DICTIONARY.md  # Every function, its parameters, return type and purpose
├── data/                      # SQLite database (auto-created, git-ignored)
├── exports/                   # Generated reports (git-ignored)
├── requirements.txt
└── pytest.ini
```

---

## 3. Database design (ER diagram)

Four tables in Third Normal Form. Derived values such as the WQI are **calculated, not stored**, so they can never become out of date.

```mermaid
erDiagram
    RIVERS ||--o{ MONITORING_STATIONS : "has"
    MONITORING_STATIONS ||--o{ WATER_QUALITY_READINGS : "records"
    MONITORING_STATIONS ||--o{ POLLUTION_INCIDENTS : "reports"

    RIVERS {
        INTEGER river_id PK
        TEXT name UK
        TEXT state
        TEXT basin
        REAL length_km
    }
    MONITORING_STATIONS {
        INTEGER station_id PK
        INTEGER river_id FK
        TEXT station_code UK
        TEXT name
        TEXT station_type
        REAL latitude
        REAL longitude
        TEXT land_use
    }
    WATER_QUALITY_READINGS {
        INTEGER reading_id PK
        INTEGER station_id FK
        TEXT sample_date
        REAL ph
        REAL dissolved_oxygen
        REAL bod
        REAL cod
        REAL ammoniacal_nitrogen
        REAL suspended_solids
        REAL turbidity
        REAL temperature
        TEXT notes
    }
    POLLUTION_INCIDENTS {
        INTEGER incident_id PK
        INTEGER station_id FK
        TEXT incident_date
        TEXT category
        TEXT source
        TEXT severity
        TEXT status
        TEXT description
        TEXT reported_by
    }
```

**Integrity rules enforced by SQLite** (`PRAGMA foreign_keys = ON`):

* `monitoring_stations.river_id` uses **ON DELETE RESTRICT**, so a river cannot be deleted while it still has stations.
* Readings and incidents use **ON DELETE CASCADE**, so deleting a station removes its records.
* `UNIQUE(station_id, sample_date)` prevents duplicate samples. `CHECK` constraints reject impossible values, such as a pH above 14.
* Every CRUD function validates input first, then runs a parameterised SQL query (`?` placeholders, safe from SQL injection) inside a connection manager that commits on success and rolls back on error.

---

## 4. Analytics

| Feature | Function(s) | Method |
|---|---|---|
| River health score | `calculate_wqi`, `classify_wqi` | DOE Malaysia WQI: `0.22·SIDO + 0.19·SIBOD + 0.16·SICOD + 0.15·SIAN + 0.16·SISS + 0.12·SIpH`, banded into Class I to V |
| Descriptive statistics | `summary_statistics`, `parameter_summary` | count, mean, median, sample standard deviation, min, max |
| Threshold alerts | `check_thresholds`, `detect_anomalies` | WARNING when worse than the NWQS Class III limit, CRITICAL when worse than Class IV |
| Outliers | `detect_outliers_zscore` | flags values where \|z\| = \|(x − mean) / std\| is above the limit |
| Trends | `linear_regression`, `trend_analysis`, `station_trends` | least-squares slope (per month) and R², labelled Improving, Deteriorating or Stable |
| Time series | `monthly_averages` | monthly mean per river or station |
| Filtering | `filter_readings`, `get_readings`, `get_incidents` | river, station, date range, WQI range, class and alerts-only, all combined |
| Rankings | `station_rankings`, `river_summary`, `peak_pollution_sites` | by mean WQI, and by severity-weighted incident score (Low 1, Medium 2, High 3, Critical 5) |
| Incident frequency | `incident_frequency` | count and % by category, source, severity, river or month |

---

## 5. Setup

Requires **Python 3.10 or newer**.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional) build or rebuild the demo database
python -m src.seed_data
```

The database is created and seeded automatically the first time either app starts, so step 3 is only needed to reset the data.

## 6. Running

```bash
# Command line interface
python cli_app.py

# Web dashboard (opens http://localhost:8501)
streamlit run streamlit_app.py

# Apple-style Reflex web app (opens http://localhost:3000)
reflex run

# Automated tests
python -m pytest -v
```

### CLI flow

```mermaid
flowchart TD
    A([Start]) --> B[ensure_seeded: create schema and load demo data if empty]
    B --> C{Main menu}
    C -->|1| R[Rivers and stations CRUD]
    C -->|2| W[Water quality readings CRUD]
    C -->|3| I[Pollution incidents CRUD]
    C -->|4| N[Analytics and insights]
    C -->|5| X[Reports and exports]
    C -->|6| T[Database tools]
    C -->|0| Z([Exit])
    R & W & I & N & X & T --> V{Input valid?}
    V -->|No: show error, ask again| V
    V -->|Yes| S[Call src backend]
    S --> E{Error raised?}
    E -->|HydroSightError: show message| C
    E -->|No: show result| C
```

Every prompt loops until the input is valid. Typing **`q`** at any prompt cancels the current action. When updating a record, pressing **Enter** keeps the current value.

### Dashboard pages

1. **Overview**: KPI cards, station map coloured by DOE class, mean WQI per river, monthly WQI trend and station ranking.
2. **Water Quality**: filter by river, station, parameter and date range. Shows statistics, trend line, distributions, class breakdown and z-score outliers.
3. **Pollution Incidents**: incidents by category, severity, source and month, peak pollution sites and the full incident log.
4. **Alerts**: NWQS threshold breaches (warning or critical) per station.
5. **Data Management**: Create, Read, Update and Delete forms for all four tables.
6. **Reports**: executive summary preview, one-click TXT and CSV downloads, and saving to `exports/`.

> The station map loads its background tiles from the internet. Everything else in the app works offline.

### Reflex web app (Apple-style UI)

`reflex_ui/` is a second web front end built with [Reflex](https://reflex.dev). It imports the same `src/` modules, so the CLI, Streamlit dashboard and Reflex app all share one backend and one database.

![HydroSight Reflex overview](docs/screenshots/overview.png)

| Page | What it does | Backend functions used |
|------|--------------|------------------------|
| Overview | 4 KPI cards, spline WQI trend per river, active alerts, incident sources | `analytics.dashboard_kpis`, `monthly_averages`, `detect_anomalies`, `incident_frequency` |
| Analytics | River pills, station, parameter and date filters; stats, trend, rankings, river summary, hotspots | `analytics.filter_readings`, `summary_statistics`, `trend_analysis`, `station_rankings`, `river_summary`, `peak_pollution_sites` |
| Data Records | Searchable table, create/edit dialogs, delete confirmation, toast messages | `database.create_/get_/update_/delete_reading` and `_incident`, `validators` (via the database layer) |
| Export Reports | One-click TXT/CSV downloads, also saved to `exports/` | `reports.export_text_summary`, `export_csv`, `export_all_reports` |

Light mode is the default; the moon/sun button switches to dark mode. Setup, troubleshooting and Reflex Cloud deployment are in [docs/REFLEX_UI.md](docs/REFLEX_UI.md).

---

## 7. Structured programming standards

* **Modular**: one responsibility per module, and no global mutable state. The database path is passed as a parameter to every function.
* **Functions**: every function has **type hints**, a **docstring** (Args / Returns / Raises) and an explicit `return`. See [`docs/FUNCTION_DICTIONARY.md`](docs/FUNCTION_DICTIONARY.md).
* **Validation**: numeric bounds, real calendar dates in `YYYY-MM-DD` (regex plus `datetime.strptime`), allowed categories, menu choices, Malaysian coordinates and station code format.
* **Error handling**: a custom exception hierarchy (`HydroSightError` → `ValidationError`, `DatabaseError` → `RecordNotFoundError`, `ReportError`). Raw `sqlite3` and `OSError` errors are wrapped into readable messages, and both UIs catch them so the app never crashes.

---

## 8. Data sources and assumptions

* **The demo data is simulated** by `src/seed_data.py` (fixed random seed, so it is the same on every run). It follows realistic patterns: urban tributaries are more polluted than the protected upper Sungai Selangor catchment, Sungai Way improves over time (rehabilitation), Ipoh's stretch of Sungai Kinta deteriorates, and the north-east monsoon (Nov to Jan) raises sediment. **It is not official DOE monitoring data.**
* Station coordinates and river lengths are approximate.
* WQI sub-index formulas and Class I to V bands follow the DOE Malaysia WQI. Alert limits are simplified from the NWQS Class III and Class IV limits (see `src/config.py`).
* Dissolved oxygen is entered in mg/L and converted to % saturation for the WQI using a standard temperature-based approximation.

## 9. Acknowledgements

SPARK Foundation and Global Environment Centre (GEC), for the SPARK Youth Water Grant and the W.A.T.E.R. Project that inspired this system.
