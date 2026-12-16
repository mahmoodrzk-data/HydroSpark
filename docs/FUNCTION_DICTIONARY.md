# HydroSight Function Dictionary

Generated automatically from the source code by `tools/build_function_dictionary.py`.

## `src/validators.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `validate_text` | `value: Any, field: str, max_length: int, required: bool` | `str` | Validate a free-text field. |
| `validate_float` | `value: Any, field: str, min_value: Optional[float], max_value: Optional[float]` | `float` | Convert a value to float and check that it lies inside [min_value, max_value]. |
| `validate_int` | `value: Any, field: str, min_value: Optional[int], max_value: Optional[int]` | `int` | Convert a value to int (whole numbers only) and check its bounds. |
| `validate_date` | `value: Any, field: str, allow_future: bool` | `str` | Validate a calendar date written as YYYY-MM-DD. |
| `validate_date_range` | `start: Any, end: Any` | `tuple[str, str]` | Validate a start/end date pair and make sure start is not after end. |
| `validate_choice` | `value: Any, allowed: Iterable[str], field: str` | `str` | Check that a value is one of the allowed categories (case-insensitive). |
| `validate_menu_choice` | `value: Any, valid_options: Iterable[str]` | `str` | Validate a CLI menu selection such as "1", "2" or "0". |
| `validate_parameter` | `name: str, value: Any` | `float` | Validate a single water quality parameter against its physical bounds. |
| `validate_river` | `data: dict[str, Any]` | `dict[str, Any]` | Validate the fields of a river record. |
| `validate_station` | `data: dict[str, Any]` | `dict[str, Any]` | Validate the fields of a monitoring station record. |
| `validate_reading` | `data: dict[str, Any]` | `dict[str, Any]` | Validate a water quality reading (one sample at one station on one date). |
| `validate_incident` | `data: dict[str, Any]` | `dict[str, Any]` | Validate a pollution incident report. |

## `src/database.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `get_connection` | `db_path: PathLike` | `Iterator[sqlite3.Connection]` | Open a SQLite connection with foreign keys enforced, commit on success |
| `_friendly_integrity_message` | `error: sqlite3.IntegrityError` | `str` | Translate a raw SQLite integrity error into a message a user understands. |
| `initialize_database` | `db_path: PathLike` | `bool` | Create all tables and indexes if they do not exist yet. |
| `count_records` | `db_path: PathLike` | `dict[str, int]` | Count the rows in every table. |
| `clear_all_data` | `db_path: PathLike` | `bool` | Delete every row from every table (children first to respect foreign keys). |
| `_rows_to_dicts` | `rows: list[sqlite3.Row]` | `list[dict[str, Any]]` | Convert ``sqlite3.Row`` objects into plain dictionaries. |
| `_ensure_changed` | `rowcount: int, entity: str, record_id: int` | `None` | Raise RecordNotFoundError when an UPDATE/DELETE touched no rows. |
| `create_river` | `db_path: PathLike, data: dict[str, Any]` | `int` | Insert a new river. |
| `get_rivers` | `db_path: PathLike` | `list[dict[str, Any]]` | Read all rivers with the number of stations on each. |
| `get_river` | `db_path: PathLike, river_id: int` | `dict[str, Any]` | Read one river by its ID. |
| `update_river` | `db_path: PathLike, river_id: int, data: dict[str, Any]` | `bool` | Update every field of an existing river. |
| `delete_river` | `db_path: PathLike, river_id: int` | `bool` | Delete a river. Refused by the database (ON DELETE RESTRICT) while |
| `create_station` | `db_path: PathLike, data: dict[str, Any]` | `int` | Insert a new monitoring station. |
| `get_stations` | `db_path: PathLike, river_id: Optional[int]` | `list[dict[str, Any]]` | Read monitoring stations joined with their river name. |
| `get_station` | `db_path: PathLike, station_id: int` | `dict[str, Any]` | Read one monitoring station by its ID. |
| `update_station` | `db_path: PathLike, station_id: int, data: dict[str, Any]` | `bool` | Update every field of an existing monitoring station. |
| `delete_station` | `db_path: PathLike, station_id: int` | `bool` | Delete a monitoring station. Its readings and incidents are removed |
| `create_reading` | `db_path: PathLike, data: dict[str, Any]` | `int` | Insert a new water quality reading. |
| `get_readings` | `db_path: PathLike, station_id: Optional[int], river_id: Optional[int], start_date: Optional[str], end_date: Optional[str]` | `list[dict[str, Any]]` | Read water quality readings joined with station and river details, |
| `get_reading` | `db_path: PathLike, reading_id: int` | `dict[str, Any]` | Read one water quality reading by its ID. |
| `update_reading` | `db_path: PathLike, reading_id: int, data: dict[str, Any]` | `bool` | Update every field of an existing water quality reading. |
| `delete_reading` | `db_path: PathLike, reading_id: int` | `bool` | Delete a water quality reading. |
| `create_incident` | `db_path: PathLike, data: dict[str, Any]` | `int` | Insert a new pollution incident report. |
| `get_incidents` | `db_path: PathLike, station_id: Optional[int], river_id: Optional[int], category: Optional[str], severity: Optional[str], status: Optional[str], start_date: Optional[str], end_date: Optional[str]` | `list[dict[str, Any]]` | Read pollution incidents joined with station and river details, |
| `get_incident` | `db_path: PathLike, incident_id: int` | `dict[str, Any]` | Read one pollution incident by its ID. |
| `update_incident` | `db_path: PathLike, incident_id: int, data: dict[str, Any]` | `bool` | Update every field of an existing pollution incident. |
| `delete_incident` | `db_path: PathLike, incident_id: int` | `bool` | Delete a pollution incident. |

## `src/analytics.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `_clamp` | `value: float, low: float, high: float` | `float` | Limit a number to the range [low, high]. |
| `do_saturation_mgl` | `temperature_c: float` | `float` | Estimate the dissolved oxygen saturation concentration of fresh water. |
| `do_percent_saturation` | `do_mgl: float, temperature_c: float` | `float` | Convert dissolved oxygen from mg/L to percent saturation (needed by the WQI). |
| `subindex_do` | `do_percent: float` | `float` | DOE sub-index for dissolved oxygen (% saturation). |
| `subindex_bod` | `bod: float` | `float` | DOE sub-index for biochemical oxygen demand. |
| `subindex_cod` | `cod: float` | `float` | DOE sub-index for chemical oxygen demand. |
| `subindex_an` | `an: float` | `float` | DOE sub-index for ammoniacal nitrogen. |
| `subindex_ss` | `ss: float` | `float` | DOE sub-index for total suspended solids. |
| `subindex_ph` | `ph: float` | `float` | DOE sub-index for pH. |
| `calculate_wqi` | `reading: dict[str, Any]` | `float` | Compute the DOE Malaysia Water Quality Index (0-100) for one reading. |
| `classify_wqi` | `wqi: float` | `str` | Map a WQI score to its DOE river class (Class I = cleanest, Class V = worst). |
| `wqi_status` | `wqi: float` | `str` | Map a WQI score to a plain-language status. |
| `check_thresholds` | `reading: dict[str, Any]` | `list[dict[str, Any]]` | Compare one reading against the NWQS-based warning/critical limits. |
| `alert_level` | `breaches: list[dict[str, Any]]` | `str` | Summarise a list of threshold breaches into one alert level. |
| `enrich_readings` | `readings: list[dict[str, Any]]` | `list[dict[str, Any]]` | Add derived fields (WQI, class, status, alert level, breaches) to readings. |
| `detect_anomalies` | `readings: list[dict[str, Any]], min_level: str` | `list[dict[str, Any]]` | List every threshold breach across many readings, one row per breach. |
| `summary_statistics` | `values: Iterable[float]` | `dict[str, float]` | Compute descriptive statistics for a list of numbers. |
| `parameter_summary` | `readings: list[dict[str, Any]]` | `dict[str, dict[str, float]]` | Compute summary statistics for every water quality parameter and the WQI. |
| `detect_outliers_zscore` | `readings: list[dict[str, Any]], parameter: str, z_limit: float` | `list[dict[str, Any]]` | Find statistically unusual values of one parameter using z-scores. |
| `linear_regression` | `x_values: list[float], y_values: list[float]` | `dict[str, float]` | Fit a straight line y = slope * x + intercept by ordinary least squares. |
| `trend_analysis` | `readings: list[dict[str, Any]], parameter: str` | `dict[str, Any]` | Measure how a parameter changes over time using linear regression. |
| `station_trends` | `readings: list[dict[str, Any]], parameter: str` | `list[dict[str, Any]]` | Run ``trend_analysis`` separately for every station. |
| `monthly_averages` | `readings: list[dict[str, Any]], parameter: str, group_by: Optional[str]` | `list[dict[str, Any]]` | Average a parameter per calendar month, optionally per group (e.g. river). |
| `filter_readings` | `readings: list[dict[str, Any]], river_name: Optional[str], station_code: Optional[str], start_date: Optional[str], end_date: Optional[str], min_wqi: Optional[float], max_wqi: Optional[float], wqi_class: Optional[str], alert_only: bool` | `list[dict[str, Any]]` | Filter enriched readings by several criteria at once (logical AND). |
| `station_rankings` | `readings: list[dict[str, Any]]` | `list[dict[str, Any]]` | Rank monitoring stations from healthiest to most polluted by mean WQI. |
| `river_summary` | `readings: list[dict[str, Any]], incidents: Optional[list[dict[str, Any]]]` | `list[dict[str, Any]]` | Summarise river health per river (mean/median/std WQI and incident count). |
| `incident_frequency` | `incidents: list[dict[str, Any]], key: str` | `list[dict[str, Any]]` | Count pollution incidents grouped by one field. |
| `peak_pollution_sites` | `incidents: list[dict[str, Any]], top_n: int` | `list[dict[str, Any]]` | Rank stations by a severity-weighted pollution score. |
| `dashboard_kpis` | `readings: list[dict[str, Any]], incidents: list[dict[str, Any]]` | `dict[str, Any]` | Compute the headline numbers shown on the dashboard and in reports. |

## `src/reports.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `timestamp` | `` | `str` | Return the current time formatted for use in file names. |
| `ensure_export_dir` | `export_dir: PathLike` | `Path` | Create the export folder if it does not exist. |
| `rows_to_csv_string` | `rows: Sequence[dict[str, Any]], columns: Sequence[str]` | `str` | Convert a list of dictionaries to CSV text with a fixed column order. |
| `write_text_file` | `content: str, filename: str, export_dir: PathLike` | `Path` | Write text content to a file inside the export folder. |
| `_line` | `char: str, width: int` | `str` | Build a horizontal separator line for the text report. |
| `build_executive_summary` | `readings: list[dict[str, Any]], incidents: list[dict[str, Any]], generated_at: Optional[datetime]` | `str` | Build a formatted plain-text executive summary of river health. |
| `_recommendations` | `rankings: list[dict[str, Any]], hotspots: list[dict[str, Any]], kpis: dict[str, Any]` | `list[str]` | Produce simple rule-based recommendations for the monitoring team. |
| `load_report_data` | `db_path: PathLike` | `tuple[list[dict[str, Any]], list[dict[str, Any]]]` | Load and enrich all readings and incidents from the database. |
| `export_text_summary` | `db_path: PathLike, export_dir: PathLike` | `Path` | Generate the executive summary from the database and save it as .txt. |
| `export_csv` | `rows: Sequence[dict[str, Any]], columns: Sequence[str], filename: str, export_dir: PathLike` | `Path` | Save records as a CSV file in the export folder. |
| `export_all_reports` | `db_path: PathLike, export_dir: PathLike` | `dict[str, Path]` | Export the text summary plus every CSV dataset in one go. |

## `src/seed_data.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `history_months` | `months: int, today: date \| None` | `list[tuple[int, int]]` | List the last ``months`` complete calendar months before today. |
| `_noise` | `rng: random.Random, scale: float` | `float` | Draw a normally distributed random value. |
| `generate_reading` | `rng: random.Random, pollution: float, month: int` | `dict[str, float]` | Generate one realistic set of water quality parameters. |
| `seed_database` | `db_path: PathLike, reset: bool, seed: int` | `dict[str, int]` | Fill the database with the simulated Malaysian river dataset. |
| `_seed_incidents` | `db_path: PathLike, rng: random.Random, station_id: int, station: dict[str, Any], months: list[tuple[int, int]], spike_months: set[int]` | `int` | Create pollution incidents for one station. Polluted stations get more |
| `ensure_seeded` | `db_path: PathLike` | `bool` | Create the schema and seed the database only if it has no rivers yet. |
| `main` | `` | `int` | Command-line entry point: rebuild the database with fresh seed data. |

## `cli_app.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `print_header` | `title: str` | `None` | Print a boxed section title. |
| `format_cell` | `value: Any, width: int` | `str` | Convert a value to a fixed-width table cell, truncating long text. |
| `print_table` | `rows: Sequence[dict[str, Any]], columns: Sequence[tuple[str, str, int]]` | `None` | Print records as an aligned text table. |
| `pause` | `` | `None` | Wait for the user to press Enter before showing the menu again. |
| `read_input` | `message: str` | `str` | Read one line from the keyboard and handle the cancel keyword. |
| `prompt_text` | `message: str, field: str, max_length: int, required: bool, default: Optional[str]` | `str` | Ask for a text value until it is valid. |
| `prompt_float` | `message: str, field: str, min_value: Optional[float], max_value: Optional[float], default: Optional[float]` | `float` | Ask for a decimal number until it is valid and within bounds. |
| `prompt_int` | `message: str, field: str, min_value: Optional[int], max_value: Optional[int], default: Optional[int]` | `int` | Ask for a whole number until it is valid. |
| `prompt_date` | `message: str, default: Optional[str], allow_blank: bool, allow_future: bool` | `Optional[str]` | Ask for a date in YYYY-MM-DD format until it is valid. |
| `prompt_choice` | `message: str, options: Sequence[str], default: Optional[str], allow_blank: bool` | `Optional[str]` | Show a numbered list and ask the user to pick one entry. |
| `prompt_yes_no` | `message: str` | `bool` | Ask a yes/no question until the user answers y or n. |
| `select_station` | `db_path: Path, message: str, default_id: Optional[int], allow_blank: bool` | `Optional[int]` | Let the user pick a monitoring station from a numbered list. |
| `select_river` | `db_path: Path, message: str, default_id: Optional[int], allow_blank: bool` | `Optional[int]` | Let the user pick a river from a numbered list. |
| `run_menu` | `title: str, options: MenuOptions, db_path: Path, exit_label: str, pause_after: bool` | `None` | Display a menu repeatedly until the user chooses 0. |
| `list_rivers` | `db_path: Path` | `None` | Print every river. |
| `river_form` | `db_path: Path, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Ask for all river fields (current values are defaults when updating). |
| `add_river` | `db_path: Path` | `None` | Create a new river from user input. |
| `update_river` | `db_path: Path` | `None` | Update an existing river. |
| `delete_river` | `db_path: Path` | `None` | Delete a river (only possible when it has no stations). |
| `list_stations` | `db_path: Path` | `None` | Print monitoring stations, optionally for one river. |
| `station_form` | `db_path: Path, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Ask for all station fields (current values are defaults when updating). |
| `add_station` | `db_path: Path` | `None` | Create a new monitoring station from user input. |
| `update_station` | `db_path: Path` | `None` | Update an existing monitoring station. |
| `delete_station` | `db_path: Path` | `None` | Delete a station together with its readings and incidents (cascade). |
| `rivers_menu` | `db_path: Path` | `None` | Sub-menu for rivers and monitoring stations. |
| `list_readings` | `db_path: Path` | `None` | Print water quality readings filtered by station and date range. |
| `view_reading` | `db_path: Path` | `None` | Show one reading in detail, with its WQI and any threshold breaches. |
| `reading_form` | `db_path: Path, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Ask for all reading fields (current values are defaults when updating). |
| `add_reading` | `db_path: Path` | `None` | Record a new water quality sample and immediately show its WQI and alerts. |
| `update_reading` | `db_path: Path` | `None` | Update an existing water quality reading. |
| `delete_reading` | `db_path: Path` | `None` | Delete a water quality reading. |
| `readings_menu` | `db_path: Path` | `None` | Sub-menu for water quality readings. |
| `list_incidents` | `db_path: Path` | `None` | Print pollution incidents using several optional filters. |
| `incident_form` | `db_path: Path, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Ask for all incident fields (current values are defaults when updating). |
| `add_incident` | `db_path: Path` | `None` | Log a new pollution incident. |
| `update_incident` | `db_path: Path` | `None` | Update an existing incident (e.g. change its status to Resolved). |
| `delete_incident` | `db_path: Path` | `None` | Delete a pollution incident. |
| `incidents_menu` | `db_path: Path` | `None` | Sub-menu for pollution incidents. |
| `load_enriched` | `db_path: Path` | `list[dict[str, Any]]` | Load all readings and add WQI/alert fields. |
| `show_kpis` | `db_path: Path` | `None` | Print the headline river health indicators. |
| `show_statistics` | `db_path: Path` | `None` | Print mean, median, standard deviation, min and max per parameter. |
| `show_rankings` | `db_path: Path` | `None` | Print river summaries and the station ranking by mean WQI. |
| `show_trends` | `db_path: Path` | `None` | Print the WQI (or another parameter) trend for every station. |
| `show_alerts` | `db_path: Path` | `None` | Print threshold breaches (anomaly alerts) for monitoring teams. |
| `show_incident_analysis` | `db_path: Path` | `None` | Print incident frequency by category/source/month and the peak pollution sites. |
| `advanced_search` | `db_path: Path` | `None` | Multi-parameter filter: river, date range, WQI range, DOE class, alerts only. |
| `show_outliers` | `db_path: Path` | `None` | Print statistical outliers (|z-score| > 2.5) for a chosen parameter. |
| `analytics_menu` | `db_path: Path` | `None` | Sub-menu for analytics and insights. |
| `export_summary` | `db_path: Path` | `None` | Export the executive summary as a .txt file. |
| `export_everything` | `db_path: Path` | `None` | Export the summary and all CSV datasets. |
| `reports_menu` | `db_path: Path` | `None` | Sub-menu for report exports. |
| `show_counts` | `db_path: Path` | `None` | Print how many rows each table contains. |
| `reset_database` | `db_path: Path` | `None` | Delete all data and reload the demo seed dataset. |
| `tools_menu` | `db_path: Path` | `None` | Sub-menu for database maintenance. |
| `main` | `db_path: Path` | `int` | Start the HydroSight CLI. |

## `streamlit_app.py`

| Function | Parameters | Returns | Purpose |
|---|---|---|---|
| `river_color_map` | `names: list[str]` | `dict[str, str]` | Return a stable colour for every river name. |
| `load_data` | `` | `tuple[list[dict[str, Any]], list[dict[str, Any]]]` | Load enriched readings and incidents from the database. |
| `readings_frame` | `readings: list[dict[str, Any]]` | `pd.DataFrame` | Convert enriched readings to a DataFrame with a real date column. |
| `style_figure` | `figure: go.Figure, height: int` | `go.Figure` | Apply a consistent, quiet chart style (thin grid, readable fonts, hover). |
| `show_flash` | `` | `None` | Show (once) a success message stored before the last page rerun. |
| `run_action` | `action: Callable[[], Any], success_message: str` | `bool` | Run a database action, show errors nicely and refresh the page on success. |
| `page_overview` | `readings: list[dict[str, Any]], incidents: list[dict[str, Any]]` | `None` | Render KPI cards, station map, river health bars and monthly WQI trend. |
| `page_water_quality` | `readings: list[dict[str, Any]]` | `None` | Render parameter trends, distributions, statistics, trend fits and outliers |
| `_add_threshold_lines` | `figure: go.Figure, parameter: str` | `go.Figure` | Draw the warning / critical limits of a parameter as dashed lines. |
| `page_incidents` | `incidents: list[dict[str, Any]]` | `None` | Render incident frequency charts, peak pollution sites and the incident log. |
| `page_alerts` | `readings: list[dict[str, Any]]` | `None` | Render threshold breaches based on National Water Quality Standards. |
| `page_data_management` | `` | `None` | Render Create / Read / Update / Delete forms for every table. |
| `station_selector` | `label: str, key: str, current_id: Optional[int]` | `Optional[int]` | Dropdown of monitoring stations. |
| `reading_inputs` | `prefix: str, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Draw input widgets for every reading field. |
| `manage_readings` | `` | `None` | CRUD interface for water quality readings. |
| `incident_inputs` | `prefix: str, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Draw input widgets for every incident field. |
| `manage_incidents` | `` | `None` | CRUD interface for pollution incidents. |
| `station_inputs` | `prefix: str, current: Optional[dict[str, Any]]` | `dict[str, Any]` | Draw input widgets for every station field. |
| `manage_stations` | `` | `None` | CRUD interface for monitoring stations. |
| `manage_rivers` | `` | `None` | CRUD interface for rivers. |
| `page_reports` | `readings: list[dict[str, Any]], incidents: list[dict[str, Any]]` | `None` | Preview the executive summary and offer TXT/CSV downloads. |
| `main` | `` | `None` | Configure the page, make sure the database is ready and route to the |

_Total: 163 top-level functions._
