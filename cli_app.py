"""
cli_app.py - Menu-driven Command Line Interface for HydroSight.

Run from the project root:
    python cli_app.py

Structure
---------
* ``main()`` opens the database and runs the main menu loop.
* ``run_menu()`` is one reusable ``while`` loop that shows a menu, validates
  the choice and calls the matching action function.
* Every action function receives the database path as a parameter, talks to
  the ``src`` backend, and prints the result.
* Every prompt re-asks until the input is valid. Typing ``q`` at any prompt
  cancels the current action and returns to the menu.
* All backend errors (``HydroSightError``) are caught inside the menu loop,
  so a bad input or database problem can never crash the program.
"""

import sys
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from src import analytics, database, reports, seed_data
from src.config import (
    APP_NAME,
    APP_TAGLINE,
    DEFAULT_DB_PATH,
    EXPORT_DIR,
    INCIDENT_CATEGORIES,
    INCIDENT_STATUSES,
    MALAYSIAN_STATES,
    PARAMETERS,
    POLLUTION_SOURCES,
    SEVERITY_LEVELS,
    STATION_TYPES,
)
from src.validators import (
    HydroSightError,
    ValidationError,
    validate_date,
    validate_float,
    validate_int,
    validate_menu_choice,
    validate_text,
)

Action = Callable[[Path], None]
MenuOptions = dict[str, tuple[str, Action]]


class CancelledInput(Exception):
    """Raised when the user types 'q' to cancel the current action."""


# ==========================================================================
# Display helpers
# ==========================================================================
def print_header(title: str) -> None:
    """
    Print a boxed section title.

    Args:
        title: Text to display.

    Returns:
        None.
    """
    print("\n" + "=" * 72)
    print(f"  {title}")
    print("=" * 72)
    return None


def format_cell(value: Any, width: int) -> str:
    """
    Convert a value to a fixed-width table cell, truncating long text.

    Args:
        value: The value to display.
        width: Cell width in characters.

    Returns:
        The padded (or truncated) string.
    """
    if isinstance(value, float):
        text = f"{value:.2f}"
    else:
        text = "" if value is None else str(value)
    if len(text) > width:
        text = text[: width - 1] + "…"
    return text.ljust(width)


def print_table(rows: Sequence[dict[str, Any]], columns: Sequence[tuple[str, str, int]]) -> None:
    """
    Print records as an aligned text table.

    Args:
        rows: Records to print.
        columns: (key, header, width) for each column.

    Returns:
        None.
    """
    if not rows:
        print("  (no records found)")
        return None
    print("  " + " ".join(format_cell(header, width) for _, header, width in columns))
    print("  " + " ".join("-" * width for _, _, width in columns))
    for row in rows:
        print("  " + " ".join(format_cell(row.get(key), width) for key, _, width in columns))
    print(f"  {len(rows)} record(s).")
    return None


def pause() -> None:
    """
    Wait for the user to press Enter before showing the menu again.

    Returns:
        None.
    """
    try:
        input("\nPress Enter to continue...")
    except EOFError:
        pass
    return None


# ==========================================================================
# Input helpers (each loops until the input is valid)
# ==========================================================================
def read_input(message: str) -> str:
    """
    Read one line from the keyboard and handle the cancel keyword.

    Args:
        message: Prompt text.

    Returns:
        The stripped input.

    Raises:
        CancelledInput: If the user types 'q' or input ends (Ctrl+D / Ctrl+Z).
    """
    try:
        text = input(message).strip()
    except EOFError:
        raise CancelledInput() from None
    if text.lower() == "q":
        raise CancelledInput()
    return text


def prompt_text(message: str, field: str, max_length: int = 100, required: bool = True,
                default: Optional[str] = None) -> str:
    """
    Ask for a text value until it is valid.

    Args:
        message: Prompt text.
        field: Field name for error messages.
        max_length: Maximum allowed length.
        required: Whether an empty value is rejected.
        default: Value used when the user just presses Enter (for updates).

    Returns:
        The validated text.
    """
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        raw = read_input(f"{message}{suffix}: ")
        if raw == "" and default is not None:
            return default
        try:
            return validate_text(raw, field, max_length, required)
        except ValidationError as error:
            print(f"  ! {error}")


def prompt_float(message: str, field: str, min_value: Optional[float] = None,
                 max_value: Optional[float] = None, default: Optional[float] = None) -> float:
    """
    Ask for a decimal number until it is valid and within bounds.

    Args:
        message: Prompt text.
        field: Field name for error messages.
        min_value: Inclusive lower bound.
        max_value: Inclusive upper bound.
        default: Value used when the user just presses Enter.

    Returns:
        The validated number.
    """
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = read_input(f"{message}{suffix}: ")
        if raw == "" and default is not None:
            return float(default)
        try:
            return validate_float(raw, field, min_value, max_value)
        except ValidationError as error:
            print(f"  ! {error}")


def prompt_int(message: str, field: str, min_value: Optional[int] = None,
               max_value: Optional[int] = None, default: Optional[int] = None) -> int:
    """
    Ask for a whole number until it is valid.

    Args:
        message: Prompt text.
        field: Field name for error messages.
        min_value: Inclusive lower bound.
        max_value: Inclusive upper bound.
        default: Value used when the user just presses Enter.

    Returns:
        The validated integer.
    """
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = read_input(f"{message}{suffix}: ")
        if raw == "" and default is not None:
            return int(default)
        try:
            return validate_int(raw, field, min_value, max_value)
        except ValidationError as error:
            print(f"  ! {error}")


def prompt_date(message: str, default: Optional[str] = None, allow_blank: bool = False,
                allow_future: bool = False) -> Optional[str]:
    """
    Ask for a date in YYYY-MM-DD format until it is valid.

    Args:
        message: Prompt text.
        default: Value used when the user just presses Enter.
        allow_blank: If True, Enter with no default returns None (no filter).
        allow_future: Whether dates after today are accepted.

    Returns:
        The validated date string, or None when left blank and allowed.
    """
    suffix = f" [{default}]" if default else (" (Enter to skip)" if allow_blank else "")
    while True:
        raw = read_input(f"{message} (YYYY-MM-DD){suffix}: ")
        if raw == "":
            if default:
                return default
            if allow_blank:
                return None
        try:
            return validate_date(raw, "Date", allow_future=allow_future)
        except ValidationError as error:
            print(f"  ! {error}")


def prompt_choice(message: str, options: Sequence[str], default: Optional[str] = None,
                  allow_blank: bool = False) -> Optional[str]:
    """
    Show a numbered list and ask the user to pick one entry.

    Args:
        message: Prompt text.
        options: The allowed values.
        default: Value used when the user just presses Enter.
        allow_blank: If True, Enter with no default returns None (no filter).

    Returns:
        The chosen value, or None when left blank and allowed.
    """
    print(f"{message}:")
    for number, option in enumerate(options, start=1):
        marker = " (current)" if option == default else ""
        print(f"   {number}. {option}{marker}")
    hint = " [Enter = keep current]" if default else (" [Enter = any]" if allow_blank else "")
    while True:
        raw = read_input(f"  Select 1-{len(options)}{hint}: ")
        if raw == "":
            if default:
                return default
            if allow_blank:
                return None
        try:
            index = validate_int(raw, "Selection", 1, len(options))
            return options[index - 1]
        except ValidationError as error:
            print(f"  ! {error}")


def prompt_yes_no(message: str) -> bool:
    """
    Ask a yes/no question until the user answers y or n.

    Args:
        message: The question.

    Returns:
        True for yes, False for no.
    """
    while True:
        raw = read_input(f"{message} (y/n): ").lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  ! Please answer 'y' or 'n'.")


def select_station(db_path: Path, message: str = "Station", default_id: Optional[int] = None,
                   allow_blank: bool = False) -> Optional[int]:
    """
    Let the user pick a monitoring station from a numbered list.

    Args:
        db_path: Path to the SQLite database file.
        message: Prompt text.
        default_id: Currently selected station (for updates).
        allow_blank: If True, Enter returns None (meaning "all stations").

    Returns:
        The chosen station_id, or None when left blank and allowed.
    """
    stations = database.get_stations(db_path)
    if not stations:
        raise ValidationError("No monitoring stations exist yet. Please add one first.")
    labels = [f"{s['station_code']} - {s['name']}" for s in stations]
    default_label = next((label for s, label in zip(stations, labels) if s["station_id"] == default_id), None)
    chosen = prompt_choice(message, labels, default_label, allow_blank)
    if chosen is None:
        return None
    return int(stations[labels.index(chosen)]["station_id"])


def select_river(db_path: Path, message: str = "River", default_id: Optional[int] = None,
                 allow_blank: bool = False) -> Optional[int]:
    """
    Let the user pick a river from a numbered list.

    Args:
        db_path: Path to the SQLite database file.
        message: Prompt text.
        default_id: Currently selected river (for updates).
        allow_blank: If True, Enter returns None (meaning "all rivers").

    Returns:
        The chosen river_id, or None when left blank and allowed.
    """
    rivers = database.get_rivers(db_path)
    if not rivers:
        raise ValidationError("No rivers exist yet. Please add one first.")
    names = [r["name"] for r in rivers]
    default_name = next((r["name"] for r in rivers if r["river_id"] == default_id), None)
    chosen = prompt_choice(message, names, default_name, allow_blank)
    if chosen is None:
        return None
    return int(rivers[names.index(chosen)]["river_id"])


# ==========================================================================
# Generic menu loop
# ==========================================================================
def run_menu(title: str, options: MenuOptions, db_path: Path, exit_label: str = "Back",
             pause_after: bool = True) -> None:
    """
    Display a menu repeatedly until the user chooses 0.

    Args:
        title: Menu title.
        options: Mapping of key -> (label, action function).
        db_path: Path to the SQLite database file, passed to every action.
        exit_label: Label of option 0 ("Back" or "Exit").
        pause_after: Wait for Enter after each action (False for menus of sub-menus).

    Returns:
        None.
    """
    while True:
        print_header(title)
        for key, (label, _) in options.items():
            print(f"  [{key}] {label}")
        print(f"  [0] {exit_label}")
        try:
            choice = validate_menu_choice(read_input("\nSelect an option: "), ["0", *options.keys()])
        except ValidationError as error:
            print(f"  ! {error}")
            continue
        except CancelledInput:
            return None
        if choice == "0":
            return None
        _, action = options[choice]
        try:
            action(db_path)
        except CancelledInput:
            print("  Action cancelled.")
        except HydroSightError as error:
            print(f"  ! Error: {error}")
        if pause_after:
            pause()


# ==========================================================================
# Rivers & stations
# ==========================================================================
def list_rivers(db_path: Path) -> None:
    """
    Print every river.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Rivers")
    print_table(database.get_rivers(db_path), [
        ("river_id", "ID", 4), ("name", "River", 18), ("state", "State", 18),
        ("basin", "Basin", 22), ("length_km", "Km", 7), ("station_count", "Stations", 8)])
    return None


def river_form(db_path: Path, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Ask for all river fields (current values are defaults when updating).

    Args:
        db_path: Path to the SQLite database file (unused, kept for a uniform signature).
        current: Existing river record, or None when creating.

    Returns:
        Dictionary of river fields.
    """
    c = current or {}
    return {
        "name": prompt_text("River name", "River name", 80, default=c.get("name")),
        "state": prompt_choice("State", MALAYSIAN_STATES, c.get("state")),
        "basin": prompt_text("River basin", "River basin", 80, default=c.get("basin")),
        "length_km": prompt_float("Length (km)", "Length", 0.1, 1000, c.get("length_km")),
    }


def add_river(db_path: Path) -> None:
    """
    Create a new river from user input.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Add River  (type q to cancel)")
    new_id = database.create_river(db_path, river_form(db_path))
    print(f"  ✓ River created with ID {new_id}.")
    return None


def update_river(db_path: Path) -> None:
    """
    Update an existing river.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Update River  (Enter keeps the current value, q cancels)")
    river_id = select_river(db_path, "River to update")
    current = database.get_river(db_path, int(river_id))
    database.update_river(db_path, int(river_id), river_form(db_path, current))
    print("  ✓ River updated.")
    return None


def delete_river(db_path: Path) -> None:
    """
    Delete a river (only possible when it has no stations).

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Delete River")
    river_id = select_river(db_path, "River to delete")
    river = database.get_river(db_path, int(river_id))
    if prompt_yes_no(f"Delete '{river['name']}' permanently?"):
        database.delete_river(db_path, int(river_id))
        print("  ✓ River deleted.")
    return None


def list_stations(db_path: Path) -> None:
    """
    Print monitoring stations, optionally for one river.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Monitoring Stations")
    river_id = select_river(db_path, "Filter by river", allow_blank=True)
    print_table(database.get_stations(db_path, river_id), [
        ("station_id", "ID", 4), ("station_code", "Code", 6), ("name", "Name", 36),
        ("station_type", "Type", 10), ("river_name", "River", 16), ("land_use", "Land use", 14)])
    return None


def station_form(db_path: Path, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Ask for all station fields (current values are defaults when updating).

    Args:
        db_path: Path to the SQLite database file.
        current: Existing station record, or None when creating.

    Returns:
        Dictionary of station fields.
    """
    c = current or {}
    return {
        "river_id": select_river(db_path, "River", c.get("river_id")),
        "station_code": prompt_text("Station code (e.g. SW-03)", "Station code", 12,
                                    default=c.get("station_code")),
        "name": prompt_text("Station name", "Station name", 100, default=c.get("name")),
        "station_type": prompt_choice("Station type", STATION_TYPES, c.get("station_type")),
        "latitude": prompt_float("Latitude (0.8 - 7.5)", "Latitude", 0.8, 7.5, c.get("latitude")),
        "longitude": prompt_float("Longitude (99.5 - 119.5)", "Longitude", 99.5, 119.5, c.get("longitude")),
        "land_use": prompt_text("Surrounding land use", "Land use", 60, required=False,
                                default=c.get("land_use", "")),
    }


def add_station(db_path: Path) -> None:
    """
    Create a new monitoring station from user input.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Add Monitoring Station  (type q to cancel)")
    new_id = database.create_station(db_path, station_form(db_path))
    print(f"  ✓ Station created with ID {new_id}.")
    return None


def update_station(db_path: Path) -> None:
    """
    Update an existing monitoring station.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Update Station  (Enter keeps the current value, q cancels)")
    station_id = int(select_station(db_path, "Station to update"))
    current = database.get_station(db_path, station_id)
    database.update_station(db_path, station_id, station_form(db_path, current))
    print("  ✓ Station updated.")
    return None


def delete_station(db_path: Path) -> None:
    """
    Delete a station together with its readings and incidents (cascade).

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Delete Station")
    station_id = int(select_station(db_path, "Station to delete"))
    station = database.get_station(db_path, station_id)
    print("  Warning: all readings and incidents of this station will also be deleted.")
    if prompt_yes_no(f"Delete '{station['station_code']} - {station['name']}'?"):
        database.delete_station(db_path, station_id)
        print("  ✓ Station deleted.")
    return None


def rivers_menu(db_path: Path) -> None:
    """
    Sub-menu for rivers and monitoring stations.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    run_menu("Rivers & Monitoring Stations", {
        "1": ("List rivers", list_rivers),
        "2": ("Add river", add_river),
        "3": ("Update river", update_river),
        "4": ("Delete river", delete_river),
        "5": ("List monitoring stations", list_stations),
        "6": ("Add monitoring station", add_station),
        "7": ("Update monitoring station", update_station),
        "8": ("Delete monitoring station", delete_station),
    }, db_path)
    return None


# ==========================================================================
# Water quality readings
# ==========================================================================
READING_TABLE: list[tuple[str, str, int]] = [
    ("reading_id", "ID", 4), ("sample_date", "Date", 10), ("station_code", "Station", 7),
    ("ph", "pH", 5), ("dissolved_oxygen", "DO", 5), ("bod", "BOD", 6), ("cod", "COD", 6),
    ("ammoniacal_nitrogen", "AN", 5), ("suspended_solids", "TSS", 6), ("wqi", "WQI", 5),
    ("wqi_class", "Class", 9), ("alert_level", "Alert", 8),
]


def list_readings(db_path: Path) -> None:
    """
    Print water quality readings filtered by station and date range.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Water Quality Readings")
    station_id = select_station(db_path, "Filter by station", allow_blank=True)
    start = prompt_date("From date", allow_blank=True, allow_future=True)
    end = prompt_date("To date", allow_blank=True, allow_future=True)
    readings = analytics.enrich_readings(database.get_readings(db_path, station_id=station_id,
                                                               start_date=start, end_date=end))
    print_table(readings, READING_TABLE)
    return None


def view_reading(db_path: Path) -> None:
    """
    Show one reading in detail, with its WQI and any threshold breaches.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Reading Details")
    reading_id = prompt_int("Reading ID", "Reading ID", 1)
    reading = analytics.enrich_readings([database.get_reading(db_path, reading_id)])[0]
    print(f"  Station : {reading['station_code']} - {reading['station_name']} ({reading['river_name']})")
    print(f"  Date    : {reading['sample_date']}")
    for key, spec in PARAMETERS.items():
        print(f"  {str(spec['label']):<24}: {reading[key]} {spec['unit']}")
    print(f"  {'Water Quality Index':<24}: {reading['wqi']}  ->  {reading['wqi_class']} ({reading['wqi_status']})")
    print(f"  {'Alert level':<24}: {reading['alert_level']}")
    for breach in reading["breaches"]:
        print(f"     - {breach['level']}: {breach['label']} = {breach['value']} (limit {breach['limit']})")
    if reading.get("notes"):
        print(f"  Notes   : {reading['notes']}")
    return None


def reading_form(db_path: Path, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Ask for all reading fields (current values are defaults when updating).

    Args:
        db_path: Path to the SQLite database file.
        current: Existing reading, or None when creating.

    Returns:
        Dictionary of reading fields.
    """
    c = current or {}
    data: dict[str, Any] = {
        "station_id": select_station(db_path, "Station", c.get("station_id")),
        "sample_date": prompt_date("Sample date", c.get("sample_date")),
    }
    for key, spec in PARAMETERS.items():
        unit = f" ({spec['unit']})" if spec["unit"] else ""
        data[key] = prompt_float(f"{spec['label']}{unit} [{spec['min']}-{spec['max']}]", str(spec["label"]),
                                 float(spec["min"]), float(spec["max"]), c.get(key))
    data["notes"] = prompt_text("Notes (optional)", "Notes", 200, required=False, default=c.get("notes", ""))
    return data


def add_reading(db_path: Path) -> None:
    """
    Record a new water quality sample and immediately show its WQI and alerts.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Add Water Quality Reading  (type q to cancel)")
    data = reading_form(db_path)
    new_id = database.create_reading(db_path, data)
    wqi = analytics.calculate_wqi(data)
    breaches = analytics.check_thresholds(data)
    print(f"  ✓ Reading saved with ID {new_id}. WQI = {wqi} ({analytics.classify_wqi(wqi)}), "
          f"alert level: {analytics.alert_level(breaches)}")
    for breach in breaches:
        print(f"     - {breach['level']}: {breach['label']} = {breach['value']} (limit {breach['limit']})")
    return None


def update_reading(db_path: Path) -> None:
    """
    Update an existing water quality reading.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Update Reading  (Enter keeps the current value, q cancels)")
    reading_id = prompt_int("Reading ID", "Reading ID", 1)
    current = database.get_reading(db_path, reading_id)
    database.update_reading(db_path, reading_id, reading_form(db_path, current))
    print("  ✓ Reading updated.")
    return None


def delete_reading(db_path: Path) -> None:
    """
    Delete a water quality reading.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Delete Reading")
    reading_id = prompt_int("Reading ID", "Reading ID", 1)
    reading = database.get_reading(db_path, reading_id)
    if prompt_yes_no(f"Delete reading {reading_id} ({reading['station_code']}, {reading['sample_date']})?"):
        database.delete_reading(db_path, reading_id)
        print("  ✓ Reading deleted.")
    return None


def readings_menu(db_path: Path) -> None:
    """
    Sub-menu for water quality readings.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    run_menu("Water Quality Readings", {
        "1": ("List / filter readings", list_readings),
        "2": ("View reading details (WQI + alerts)", view_reading),
        "3": ("Add reading", add_reading),
        "4": ("Update reading", update_reading),
        "5": ("Delete reading", delete_reading),
    }, db_path)
    return None


# ==========================================================================
# Pollution incidents
# ==========================================================================
INCIDENT_TABLE: list[tuple[str, str, int]] = [
    ("incident_id", "ID", 4), ("incident_date", "Date", 10), ("station_code", "Station", 7),
    ("category", "Category", 22), ("source", "Source", 12), ("severity", "Severity", 8),
    ("status", "Status", 19),
]


def list_incidents(db_path: Path) -> None:
    """
    Print pollution incidents using several optional filters.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Pollution Incidents")
    river_id = select_river(db_path, "Filter by river", allow_blank=True)
    category = prompt_choice("Filter by category", INCIDENT_CATEGORIES, allow_blank=True)
    severity = prompt_choice("Filter by severity", SEVERITY_LEVELS, allow_blank=True)
    status = prompt_choice("Filter by status", INCIDENT_STATUSES, allow_blank=True)
    incidents = database.get_incidents(db_path, river_id=river_id, category=category,
                                       severity=severity, status=status)
    print_table(incidents, INCIDENT_TABLE)
    return None


def incident_form(db_path: Path, current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """
    Ask for all incident fields (current values are defaults when updating).

    Args:
        db_path: Path to the SQLite database file.
        current: Existing incident, or None when creating.

    Returns:
        Dictionary of incident fields.
    """
    c = current or {}
    return {
        "station_id": select_station(db_path, "Nearest station", c.get("station_id")),
        "incident_date": prompt_date("Incident date", c.get("incident_date")),
        "category": prompt_choice("Category", INCIDENT_CATEGORIES, c.get("category")),
        "source": prompt_choice("Pollution source", POLLUTION_SOURCES, c.get("source")),
        "severity": prompt_choice("Severity", SEVERITY_LEVELS, c.get("severity")),
        "status": prompt_choice("Status", INCIDENT_STATUSES, c.get("status", "Reported")),
        "description": prompt_text("Description", "Description", 300, default=c.get("description")),
        "reported_by": prompt_text("Reported by", "Reported by", 80, default=c.get("reported_by")),
    }


def add_incident(db_path: Path) -> None:
    """
    Log a new pollution incident.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Report Pollution Incident  (type q to cancel)")
    new_id = database.create_incident(db_path, incident_form(db_path))
    print(f"  ✓ Incident logged with ID {new_id}.")
    return None


def update_incident(db_path: Path) -> None:
    """
    Update an existing incident (e.g. change its status to Resolved).

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Update Incident  (Enter keeps the current value, q cancels)")
    incident_id = prompt_int("Incident ID", "Incident ID", 1)
    current = database.get_incident(db_path, incident_id)
    database.update_incident(db_path, incident_id, incident_form(db_path, current))
    print("  ✓ Incident updated.")
    return None


def delete_incident(db_path: Path) -> None:
    """
    Delete a pollution incident.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Delete Incident")
    incident_id = prompt_int("Incident ID", "Incident ID", 1)
    incident = database.get_incident(db_path, incident_id)
    if prompt_yes_no(f"Delete incident {incident_id} ({incident['category']}, {incident['incident_date']})?"):
        database.delete_incident(db_path, incident_id)
        print("  ✓ Incident deleted.")
    return None


def incidents_menu(db_path: Path) -> None:
    """
    Sub-menu for pollution incidents.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    run_menu("Pollution Incidents", {
        "1": ("List / filter incidents", list_incidents),
        "2": ("Report new incident", add_incident),
        "3": ("Update incident", update_incident),
        "4": ("Delete incident", delete_incident),
    }, db_path)
    return None


# ==========================================================================
# Analytics
# ==========================================================================
def load_enriched(db_path: Path) -> list[dict[str, Any]]:
    """
    Load all readings and add WQI/alert fields.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        Enriched readings.
    """
    return analytics.enrich_readings(database.get_readings(db_path))


def show_kpis(db_path: Path) -> None:
    """
    Print the headline river health indicators.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("River Health Dashboard")
    kpis = analytics.dashboard_kpis(load_enriched(db_path), database.get_incidents(db_path))
    labels = {
        "total_readings": "Samples analysed", "stations_monitored": "Stations monitored",
        "mean_wqi": "Average WQI", "overall_class": "Overall DOE class",
        "overall_trend": "Overall WQI trend", "trend_slope": "Trend (WQI points/month)",
        "critical_alerts": "Samples with CRITICAL alerts", "warning_alerts": "Samples with WARNING alerts",
        "total_incidents": "Pollution incidents", "open_incidents": "Open incidents",
        "latest_sample_date": "Latest sample date",
    }
    for key, label in labels.items():
        print(f"  {label:<30}: {kpis[key]}")
    return None


def show_statistics(db_path: Path) -> None:
    """
    Print mean, median, standard deviation, min and max per parameter.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Parameter Statistics")
    river_id = select_river(db_path, "River", allow_blank=True)
    readings = analytics.enrich_readings(database.get_readings(db_path, river_id=river_id))
    stats = analytics.parameter_summary(readings)
    rows = []
    for key, values in stats.items():
        label = "Water Quality Index" if key == "wqi" else str(PARAMETERS[key]["label"])
        rows.append({"parameter": label, **values})
    print_table(rows, [("parameter", "Parameter", 24), ("count", "N", 4), ("mean", "Mean", 8),
                       ("median", "Median", 8), ("std_dev", "Std Dev", 8), ("min", "Min", 8),
                       ("max", "Max", 8)])
    return None


def show_rankings(db_path: Path) -> None:
    """
    Print river summaries and the station ranking by mean WQI.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    readings = load_enriched(db_path)
    print_header("River Health Ranking")
    print_table(analytics.river_summary(readings, database.get_incidents(db_path)), [
        ("river_name", "River", 18), ("samples", "N", 4), ("mean_wqi", "Mean", 6),
        ("median_wqi", "Median", 7), ("std_wqi", "Std", 6), ("wqi_class", "Class", 9),
        ("incidents", "Incidents", 9)])
    print_header("Station Ranking (healthiest first)")
    print_table(analytics.station_rankings(readings), [
        ("rank", "#", 3), ("station_code", "Code", 6), ("station_name", "Station", 34),
        ("mean_wqi", "Mean", 6), ("latest_wqi", "Latest", 6), ("wqi_class", "Class", 9),
        ("alerts", "Alerts", 6)])
    return None


def show_trends(db_path: Path) -> None:
    """
    Print the WQI (or another parameter) trend for every station.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Trend Analysis (linear regression)")
    keys = ["wqi", *PARAMETERS.keys()]
    labels = ["Water Quality Index", *[str(spec["label"]) for spec in PARAMETERS.values()]]
    label = prompt_choice("Parameter to analyse", labels, "Water Quality Index")
    parameter = keys[labels.index(str(label))]
    readings = load_enriched(db_path)
    print_table(analytics.station_trends(readings, parameter), [
        ("station_code", "Code", 6), ("river_name", "River", 16), ("direction", "Direction", 18),
        ("slope_per_month", "Slope/month", 11), ("r_squared", "R²", 5), ("n_samples", "N", 4)])
    print("\n  Monthly average (all stations):")
    monthly = analytics.monthly_averages(readings, parameter)[-12:]
    largest = max((row["mean"] for row in monthly), default=0.0)
    for row in monthly:
        bar = "#" * int(row["mean"] / largest * 40) if largest > 0 else ""
        print(f"   {row['month']}  {row['mean']:>8.2f}  {bar}")
    return None


def show_alerts(db_path: Path) -> None:
    """
    Print threshold breaches (anomaly alerts) for monitoring teams.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Threshold Alerts")
    level = prompt_choice("Show", ["CRITICAL only", "WARNING and CRITICAL"], "CRITICAL only")
    min_level = "CRITICAL" if level == "CRITICAL only" else "WARNING"
    alerts = analytics.detect_anomalies(database.get_readings(db_path), min_level)
    print_table(alerts[:40], [("sample_date", "Date", 10), ("station_code", "Station", 7),
                              ("label", "Parameter", 22), ("value", "Value", 8),
                              ("level", "Level", 8), ("limit", "Limit", 16)])
    if len(alerts) > 40:
        print(f"  (showing 40 of {len(alerts)} alerts - export a report for the full list)")
    return None


def show_incident_analysis(db_path: Path) -> None:
    """
    Print incident frequency by category/source/month and the peak pollution sites.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    incidents = database.get_incidents(db_path)
    for key, title in (("category", "Incidents by Category"), ("source", "Incidents by Source"),
                       ("severity", "Incidents by Severity")):
        print_header(title)
        print_table(analytics.incident_frequency(incidents, key),
                    [("value", key.title(), 26), ("count", "Count", 6), ("percent", "%", 6)])
    print_header("Peak Pollution Sites (severity-weighted)")
    print_table(analytics.peak_pollution_sites(incidents, 5), [
        ("rank", "#", 3), ("station_code", "Code", 6), ("station_name", "Station", 34),
        ("incidents", "Count", 5), ("critical", "Crit.", 5), ("open_cases", "Open", 4), ("score", "Score", 5)])
    return None


def advanced_search(db_path: Path) -> None:
    """
    Multi-parameter filter: river, date range, WQI range, DOE class, alerts only.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Advanced Reading Search  (Enter skips a filter)")
    rivers = [r["name"] for r in database.get_rivers(db_path)]
    river = prompt_choice("River", rivers, allow_blank=True)
    start = prompt_date("From date", allow_blank=True, allow_future=True)
    end = prompt_date("To date", allow_blank=True, allow_future=True)
    min_wqi = prompt_float("Minimum WQI (0-100)", "Minimum WQI", 0, 100, 0.0)
    max_wqi = prompt_float("Maximum WQI (0-100)", "Maximum WQI", min_wqi, 100, 100.0)
    wqi_class = prompt_choice("DOE class", ["Class I", "Class II", "Class III", "Class IV", "Class V"],
                              allow_blank=True)
    alert_only = prompt_yes_no("Only samples with alerts?")
    results = analytics.filter_readings(load_enriched(db_path), river_name=river, start_date=start,
                                        end_date=end, min_wqi=min_wqi, max_wqi=max_wqi,
                                        wqi_class=wqi_class, alert_only=alert_only)
    print_table(results, READING_TABLE)
    if results:
        stats = analytics.summary_statistics(r["wqi"] for r in results)
        print(f"  WQI of matches: mean {stats['mean']}, median {stats['median']}, std {stats['std_dev']}")
    return None


def show_outliers(db_path: Path) -> None:
    """
    Print statistical outliers (|z-score| > 2.5) for a chosen parameter.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Statistical Outliers (z-score)")
    keys = list(PARAMETERS.keys())
    labels = [str(spec["label"]) for spec in PARAMETERS.values()]
    label = prompt_choice("Parameter", labels, "Turbidity")
    z_limit = prompt_float("z-score limit", "z-score limit", 1.0, 5.0, 2.5)
    outliers = analytics.detect_outliers_zscore(database.get_readings(db_path),
                                                keys[labels.index(str(label))], z_limit)
    print_table(outliers, [("reading_id", "ID", 5), ("sample_date", "Date", 10),
                           ("station_code", "Station", 7), ("value", "Value", 9), ("z_score", "z", 6)])
    return None


def analytics_menu(db_path: Path) -> None:
    """
    Sub-menu for analytics and insights.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    run_menu("Analytics & Insights", {
        "1": ("River health dashboard (KPIs)", show_kpis),
        "2": ("Parameter statistics (mean, median, std dev)", show_statistics),
        "3": ("River & station rankings", show_rankings),
        "4": ("Trend analysis over time", show_trends),
        "5": ("Threshold alerts (anomalies)", show_alerts),
        "6": ("Incident frequency & peak pollution sites", show_incident_analysis),
        "7": ("Advanced multi-filter search", advanced_search),
        "8": ("Statistical outliers (z-score)", show_outliers),
    }, db_path)
    return None


# ==========================================================================
# Reports & database tools
# ==========================================================================
def export_summary(db_path: Path) -> None:
    """
    Export the executive summary as a .txt file.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    path = reports.export_text_summary(db_path, EXPORT_DIR)
    print(f"  ✓ Executive summary saved to: {path}")
    if prompt_yes_no("Show it on screen now?"):
        print(path.read_text(encoding="utf-8"))
    return None


def export_everything(db_path: Path) -> None:
    """
    Export the summary and all CSV datasets.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    files = reports.export_all_reports(db_path, EXPORT_DIR)
    print("  ✓ Reports exported:")
    for name, path in files.items():
        print(f"     {name:<18} -> {path}")
    return None


def reports_menu(db_path: Path) -> None:
    """
    Sub-menu for report exports.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    run_menu("Reports & Exports", {
        "1": ("Export executive summary (.txt)", export_summary),
        "2": ("Export all reports (.txt + 4 .csv files)", export_everything),
    }, db_path)
    return None


def show_counts(db_path: Path) -> None:
    """
    Print how many rows each table contains.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    print_header("Database Status")
    print(f"  File: {db_path}")
    for table, count in database.count_records(db_path).items():
        print(f"  {table:<26}{count:>6} rows")
    return None


def reset_database(db_path: Path) -> None:
    """
    Delete all data and reload the demo seed dataset.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    if prompt_yes_no("This deletes ALL current data and reloads the demo dataset. Continue?"):
        counts = seed_data.seed_database(db_path, reset=True)
        print(f"  ✓ Database reset: {counts}")
    return None


def tools_menu(db_path: Path) -> None:
    """
    Sub-menu for database maintenance.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        None.
    """
    run_menu("Database Tools", {
        "1": ("Show record counts", show_counts),
        "2": ("Reset to demo seed data", reset_database),
    }, db_path)
    return None


# ==========================================================================
# Entry point
# ==========================================================================
def main(db_path: Path = DEFAULT_DB_PATH) -> int:
    """
    Start the HydroSight CLI.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        Process exit code (0 = normal exit, 1 = start-up failure).
    """
    try:
        sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    try:
        if seed_data.ensure_seeded(db_path):
            print("First run detected: demo data for 4 Malaysian rivers has been loaded.")
    except HydroSightError as error:
        print(f"Could not open the database: {error}")
        return 1
    print(f"\nWelcome to {APP_NAME} - {APP_TAGLINE}")
    print("SPARK Youth Water Grant | W.A.T.E.R. Project")
    try:
        run_menu(f"{APP_NAME} Main Menu", {
            "1": ("Rivers & monitoring stations", rivers_menu),
            "2": ("Water quality readings", readings_menu),
            "3": ("Pollution incidents", incidents_menu),
            "4": ("Analytics & insights", analytics_menu),
            "5": ("Reports & exports", reports_menu),
            "6": ("Database tools", tools_menu),
        }, db_path, exit_label="Exit", pause_after=False)
    except KeyboardInterrupt:
        print("\nInterrupted.")
    print(f"Thank you for using {APP_NAME}. Selamat menjaga sungai kita!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
