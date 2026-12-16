"""
database.py - SQLite persistence layer for HydroSight.

Schema (4 normalised tables, Third Normal Form):

    rivers (1) ──< monitoring_stations (1) ──< water_quality_readings
                                         (1) ──< pollution_incidents

* ``rivers``                 - one row per river (Sungai Way, Sungai Kinta, ...)
* ``monitoring_stations``    - sampling points; FK -> rivers.river_id
* ``water_quality_readings`` - lab/field samples; FK -> monitoring_stations.station_id
* ``pollution_incidents``    - reported pollution events; FK -> monitoring_stations.station_id

Derived values such as the Water Quality Index are NOT stored; they are
computed in ``analytics.py`` from the raw readings so they can never go stale.

Every public function receives the database path as a parameter (no global
connection object) and converts low-level ``sqlite3`` errors into the
application's own ``DatabaseError`` so the user interfaces never crash.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional, Union

from src.config import DEFAULT_DB_PATH, PARAMETERS
from src.validators import (
    HydroSightError,
    validate_incident,
    validate_reading,
    validate_river,
    validate_station,
)

PathLike = Union[str, Path]

READING_COLUMNS: tuple[str, ...] = tuple(PARAMETERS.keys())


class DatabaseError(HydroSightError):
    """Raised when a database operation fails (connection, constraint, SQL error)."""


class RecordNotFoundError(DatabaseError):
    """Raised when a record with the requested ID does not exist."""


SCHEMA_SQL: str = """
CREATE TABLE IF NOT EXISTS rivers (
    river_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    state       TEXT    NOT NULL,
    basin       TEXT    NOT NULL,
    length_km   REAL    NOT NULL CHECK (length_km > 0)
);

CREATE TABLE IF NOT EXISTS monitoring_stations (
    station_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    river_id      INTEGER NOT NULL,
    station_code  TEXT    NOT NULL UNIQUE,
    name          TEXT    NOT NULL,
    station_type  TEXT    NOT NULL,
    latitude      REAL    NOT NULL,
    longitude     REAL    NOT NULL,
    land_use      TEXT    DEFAULT '',
    FOREIGN KEY (river_id) REFERENCES rivers (river_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS water_quality_readings (
    reading_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id           INTEGER NOT NULL,
    sample_date          TEXT    NOT NULL,
    ph                   REAL    NOT NULL CHECK (ph BETWEEN 0 AND 14),
    dissolved_oxygen     REAL    NOT NULL CHECK (dissolved_oxygen >= 0),
    bod                  REAL    NOT NULL CHECK (bod >= 0),
    cod                  REAL    NOT NULL CHECK (cod >= 0),
    ammoniacal_nitrogen  REAL    NOT NULL CHECK (ammoniacal_nitrogen >= 0),
    suspended_solids     REAL    NOT NULL CHECK (suspended_solids >= 0),
    turbidity            REAL    NOT NULL CHECK (turbidity >= 0),
    temperature          REAL    NOT NULL,
    notes                TEXT    DEFAULT '',
    FOREIGN KEY (station_id) REFERENCES monitoring_stations (station_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    UNIQUE (station_id, sample_date)
);

CREATE TABLE IF NOT EXISTS pollution_incidents (
    incident_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id     INTEGER NOT NULL,
    incident_date  TEXT    NOT NULL,
    category       TEXT    NOT NULL,
    source         TEXT    NOT NULL,
    severity       TEXT    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'Reported',
    description    TEXT    NOT NULL,
    reported_by    TEXT    NOT NULL,
    FOREIGN KEY (station_id) REFERENCES monitoring_stations (station_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_readings_station_date
    ON water_quality_readings (station_id, sample_date);
CREATE INDEX IF NOT EXISTS idx_incidents_station_date
    ON pollution_incidents (station_id, incident_date);
"""


# --------------------------------------------------------------------------
# Connection management
# --------------------------------------------------------------------------
@contextmanager
def get_connection(db_path: PathLike = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """
    Open a SQLite connection with foreign keys enforced, commit on success
    and roll back on error, then always close it.

    Args:
        db_path: Path to the SQLite database file.

    Yields:
        An open ``sqlite3.Connection`` whose rows behave like dictionaries.

    Raises:
        DatabaseError: If the connection cannot be opened or a query fails.
    """
    connection: Optional[sqlite3.Connection] = None
    try:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(db_path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON;")
        yield connection
        connection.commit()
    except sqlite3.IntegrityError as error:
        if connection is not None:
            connection.rollback()
        raise DatabaseError(_friendly_integrity_message(error)) from error
    except sqlite3.Error as error:
        if connection is not None:
            connection.rollback()
        raise DatabaseError(f"Database error: {error}") from error
    except OSError as error:
        raise DatabaseError(f"Cannot access database file '{db_path}': {error}") from error
    finally:
        if connection is not None:
            connection.close()


def _friendly_integrity_message(error: sqlite3.IntegrityError) -> str:
    """
    Translate a raw SQLite integrity error into a message a user understands.

    Args:
        error: The ``sqlite3.IntegrityError`` raised by SQLite.

    Returns:
        A readable explanation of which rule was broken.
    """
    text = str(error)
    if "FOREIGN KEY" in text:
        return ("This action breaks a relationship between records "
                "(e.g. the parent does not exist, or child records still depend on it).")
    if "UNIQUE" in text:
        return f"A record with the same unique value already exists ({text.split(':')[-1].strip()})."
    if "CHECK" in text:
        return "A value is outside the range allowed by the database."
    return f"Data integrity error: {text}"


def initialize_database(db_path: PathLike = DEFAULT_DB_PATH) -> bool:
    """
    Create all tables and indexes if they do not exist yet.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        True when the schema is ready.

    Raises:
        DatabaseError: If the schema cannot be created.
    """
    with get_connection(db_path) as connection:
        connection.executescript(SCHEMA_SQL)
    return True


def count_records(db_path: PathLike = DEFAULT_DB_PATH) -> dict[str, int]:
    """
    Count the rows in every table.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        A dictionary mapping table name to row count.
    """
    tables = ("rivers", "monitoring_stations", "water_quality_readings", "pollution_incidents")
    counts: dict[str, int] = {}
    with get_connection(db_path) as connection:
        for table in tables:
            counts[table] = int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    return counts


def clear_all_data(db_path: PathLike = DEFAULT_DB_PATH) -> bool:
    """
    Delete every row from every table (children first to respect foreign keys).

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        True when all tables are empty.
    """
    with get_connection(db_path) as connection:
        for table in ("pollution_incidents", "water_quality_readings", "monitoring_stations", "rivers"):
            connection.execute(f"DELETE FROM {table}")
        connection.execute("DELETE FROM sqlite_sequence")
    return True


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """
    Convert ``sqlite3.Row`` objects into plain dictionaries.

    Args:
        rows: Rows returned by a cursor.

    Returns:
        A list of dictionaries (column name -> value).
    """
    return [dict(row) for row in rows]


def _ensure_changed(rowcount: int, entity: str, record_id: int) -> None:
    """
    Raise RecordNotFoundError when an UPDATE/DELETE touched no rows.

    Args:
        rowcount: ``cursor.rowcount`` of the statement.
        entity: Human-readable entity name for the error message.
        record_id: The ID that was requested.

    Returns:
        None. The function only raises when nothing changed.
    """
    if rowcount == 0:
        raise RecordNotFoundError(f"{entity} with ID {record_id} was not found.")
    return None


# --------------------------------------------------------------------------
# CRUD: rivers
# --------------------------------------------------------------------------
def create_river(db_path: PathLike, data: dict[str, Any]) -> int:
    """
    Insert a new river.

    Args:
        db_path: Path to the SQLite database file.
        data: River fields (name, state, basin, length_km).

    Returns:
        The new ``river_id``.
    """
    river = validate_river(data)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            "INSERT INTO rivers (name, state, basin, length_km) VALUES (?, ?, ?, ?)",
            (river["name"], river["state"], river["basin"], river["length_km"]),
        )
        return int(cursor.lastrowid)


def get_rivers(db_path: PathLike) -> list[dict[str, Any]]:
    """
    Read all rivers with the number of stations on each.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        A list of river dictionaries ordered by name.
    """
    with get_connection(db_path) as connection:
        rows = connection.execute(
            """SELECT r.*, COUNT(s.station_id) AS station_count
               FROM rivers r LEFT JOIN monitoring_stations s ON s.river_id = r.river_id
               GROUP BY r.river_id ORDER BY r.name"""
        ).fetchall()
    return _rows_to_dicts(rows)


def get_river(db_path: PathLike, river_id: int) -> dict[str, Any]:
    """
    Read one river by its ID.

    Args:
        db_path: Path to the SQLite database file.
        river_id: Primary key of the river.

    Returns:
        The river as a dictionary.

    Raises:
        RecordNotFoundError: If the river does not exist.
    """
    with get_connection(db_path) as connection:
        row = connection.execute("SELECT * FROM rivers WHERE river_id = ?", (river_id,)).fetchone()
    if row is None:
        raise RecordNotFoundError(f"River with ID {river_id} was not found.")
    return dict(row)


def update_river(db_path: PathLike, river_id: int, data: dict[str, Any]) -> bool:
    """
    Update every field of an existing river.

    Args:
        db_path: Path to the SQLite database file.
        river_id: Primary key of the river to update.
        data: New river fields.

    Returns:
        True when the update succeeded.
    """
    river = validate_river(data)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            "UPDATE rivers SET name = ?, state = ?, basin = ?, length_km = ? WHERE river_id = ?",
            (river["name"], river["state"], river["basin"], river["length_km"], river_id),
        )
        _ensure_changed(cursor.rowcount, "River", river_id)
    return True


def delete_river(db_path: PathLike, river_id: int) -> bool:
    """
    Delete a river. Refused by the database (ON DELETE RESTRICT) while
    monitoring stations still belong to it, which protects historical data.

    Args:
        db_path: Path to the SQLite database file.
        river_id: Primary key of the river to delete.

    Returns:
        True when the river was deleted.
    """
    with get_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM rivers WHERE river_id = ?", (river_id,))
        _ensure_changed(cursor.rowcount, "River", river_id)
    return True


# --------------------------------------------------------------------------
# CRUD: monitoring stations
# --------------------------------------------------------------------------
def create_station(db_path: PathLike, data: dict[str, Any]) -> int:
    """
    Insert a new monitoring station.

    Args:
        db_path: Path to the SQLite database file.
        data: Station fields (river_id, station_code, name, station_type,
            latitude, longitude, land_use).

    Returns:
        The new ``station_id``.
    """
    station = validate_station(data)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO monitoring_stations
               (river_id, station_code, name, station_type, latitude, longitude, land_use)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (station["river_id"], station["station_code"], station["name"], station["station_type"],
             station["latitude"], station["longitude"], station["land_use"]),
        )
        return int(cursor.lastrowid)


def get_stations(db_path: PathLike, river_id: Optional[int] = None) -> list[dict[str, Any]]:
    """
    Read monitoring stations joined with their river name.

    Args:
        db_path: Path to the SQLite database file.
        river_id: If given, only stations on this river are returned.

    Returns:
        A list of station dictionaries ordered by station code.
    """
    sql = """SELECT s.*, r.name AS river_name, r.state AS state
             FROM monitoring_stations s JOIN rivers r ON r.river_id = s.river_id"""
    params: list[Any] = []
    if river_id is not None:
        sql += " WHERE s.river_id = ?"
        params.append(river_id)
    sql += " ORDER BY s.station_code"
    with get_connection(db_path) as connection:
        rows = connection.execute(sql, params).fetchall()
    return _rows_to_dicts(rows)


def get_station(db_path: PathLike, station_id: int) -> dict[str, Any]:
    """
    Read one monitoring station by its ID.

    Args:
        db_path: Path to the SQLite database file.
        station_id: Primary key of the station.

    Returns:
        The station as a dictionary (including river_name).

    Raises:
        RecordNotFoundError: If the station does not exist.
    """
    with get_connection(db_path) as connection:
        row = connection.execute(
            """SELECT s.*, r.name AS river_name, r.state AS state
               FROM monitoring_stations s JOIN rivers r ON r.river_id = s.river_id
               WHERE s.station_id = ?""",
            (station_id,),
        ).fetchone()
    if row is None:
        raise RecordNotFoundError(f"Station with ID {station_id} was not found.")
    return dict(row)


def update_station(db_path: PathLike, station_id: int, data: dict[str, Any]) -> bool:
    """
    Update every field of an existing monitoring station.

    Args:
        db_path: Path to the SQLite database file.
        station_id: Primary key of the station to update.
        data: New station fields.

    Returns:
        True when the update succeeded.
    """
    station = validate_station(data)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            """UPDATE monitoring_stations
               SET river_id = ?, station_code = ?, name = ?, station_type = ?,
                   latitude = ?, longitude = ?, land_use = ?
               WHERE station_id = ?""",
            (station["river_id"], station["station_code"], station["name"], station["station_type"],
             station["latitude"], station["longitude"], station["land_use"], station_id),
        )
        _ensure_changed(cursor.rowcount, "Station", station_id)
    return True


def delete_station(db_path: PathLike, station_id: int) -> bool:
    """
    Delete a monitoring station. Its readings and incidents are removed
    automatically by ON DELETE CASCADE.

    Args:
        db_path: Path to the SQLite database file.
        station_id: Primary key of the station to delete.

    Returns:
        True when the station was deleted.
    """
    with get_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM monitoring_stations WHERE station_id = ?", (station_id,))
        _ensure_changed(cursor.rowcount, "Station", station_id)
    return True


# --------------------------------------------------------------------------
# CRUD: water quality readings
# --------------------------------------------------------------------------
def create_reading(db_path: PathLike, data: dict[str, Any]) -> int:
    """
    Insert a new water quality reading.

    Args:
        db_path: Path to the SQLite database file.
        data: Reading fields (station_id, sample_date, each parameter, notes).

    Returns:
        The new ``reading_id``.
    """
    reading = validate_reading(data)
    columns = ("station_id", "sample_date") + READING_COLUMNS + ("notes",)
    placeholders = ", ".join("?" for _ in columns)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            f"INSERT INTO water_quality_readings ({', '.join(columns)}) VALUES ({placeholders})",
            tuple(reading[column] for column in columns),
        )
        return int(cursor.lastrowid)


def get_readings(db_path: PathLike, station_id: Optional[int] = None, river_id: Optional[int] = None,
                 start_date: Optional[str] = None, end_date: Optional[str] = None) -> list[dict[str, Any]]:
    """
    Read water quality readings joined with station and river details,
    optionally filtered.

    Args:
        db_path: Path to the SQLite database file.
        station_id: Only readings from this station (optional).
        river_id: Only readings from stations on this river (optional).
        start_date: Earliest sample date, inclusive, YYYY-MM-DD (optional).
        end_date: Latest sample date, inclusive, YYYY-MM-DD (optional).

    Returns:
        A list of reading dictionaries ordered by date, then station.
    """
    sql = """SELECT w.*, s.station_code, s.name AS station_name, s.station_type,
                    r.river_id, r.name AS river_name
             FROM water_quality_readings w
             JOIN monitoring_stations s ON s.station_id = w.station_id
             JOIN rivers r ON r.river_id = s.river_id
             WHERE 1 = 1"""
    params: list[Any] = []
    if station_id is not None:
        sql += " AND w.station_id = ?"
        params.append(station_id)
    if river_id is not None:
        sql += " AND r.river_id = ?"
        params.append(river_id)
    if start_date:
        sql += " AND w.sample_date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND w.sample_date <= ?"
        params.append(end_date)
    sql += " ORDER BY w.sample_date, s.station_code"
    with get_connection(db_path) as connection:
        rows = connection.execute(sql, params).fetchall()
    return _rows_to_dicts(rows)


def get_reading(db_path: PathLike, reading_id: int) -> dict[str, Any]:
    """
    Read one water quality reading by its ID.

    Args:
        db_path: Path to the SQLite database file.
        reading_id: Primary key of the reading.

    Returns:
        The reading as a dictionary.

    Raises:
        RecordNotFoundError: If the reading does not exist.
    """
    with get_connection(db_path) as connection:
        row = connection.execute(
            """SELECT w.*, s.station_code, s.name AS station_name, r.name AS river_name
               FROM water_quality_readings w
               JOIN monitoring_stations s ON s.station_id = w.station_id
               JOIN rivers r ON r.river_id = s.river_id
               WHERE w.reading_id = ?""",
            (reading_id,),
        ).fetchone()
    if row is None:
        raise RecordNotFoundError(f"Reading with ID {reading_id} was not found.")
    return dict(row)


def update_reading(db_path: PathLike, reading_id: int, data: dict[str, Any]) -> bool:
    """
    Update every field of an existing water quality reading.

    Args:
        db_path: Path to the SQLite database file.
        reading_id: Primary key of the reading to update.
        data: New reading fields.

    Returns:
        True when the update succeeded.
    """
    reading = validate_reading(data)
    columns = ("station_id", "sample_date") + READING_COLUMNS + ("notes",)
    assignments = ", ".join(f"{column} = ?" for column in columns)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            f"UPDATE water_quality_readings SET {assignments} WHERE reading_id = ?",
            tuple(reading[column] for column in columns) + (reading_id,),
        )
        _ensure_changed(cursor.rowcount, "Reading", reading_id)
    return True


def delete_reading(db_path: PathLike, reading_id: int) -> bool:
    """
    Delete a water quality reading.

    Args:
        db_path: Path to the SQLite database file.
        reading_id: Primary key of the reading to delete.

    Returns:
        True when the reading was deleted.
    """
    with get_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM water_quality_readings WHERE reading_id = ?", (reading_id,))
        _ensure_changed(cursor.rowcount, "Reading", reading_id)
    return True


# --------------------------------------------------------------------------
# CRUD: pollution incidents
# --------------------------------------------------------------------------
INCIDENT_FIELDS: tuple[str, ...] = (
    "station_id", "incident_date", "category", "source", "severity", "status", "description", "reported_by",
)


def create_incident(db_path: PathLike, data: dict[str, Any]) -> int:
    """
    Insert a new pollution incident report.

    Args:
        db_path: Path to the SQLite database file.
        data: Incident fields (see ``INCIDENT_FIELDS``).

    Returns:
        The new ``incident_id``.
    """
    incident = validate_incident(data)
    placeholders = ", ".join("?" for _ in INCIDENT_FIELDS)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            f"INSERT INTO pollution_incidents ({', '.join(INCIDENT_FIELDS)}) VALUES ({placeholders})",
            tuple(incident[field] for field in INCIDENT_FIELDS),
        )
        return int(cursor.lastrowid)


def get_incidents(db_path: PathLike, station_id: Optional[int] = None, river_id: Optional[int] = None,
                  category: Optional[str] = None, severity: Optional[str] = None,
                  status: Optional[str] = None, start_date: Optional[str] = None,
                  end_date: Optional[str] = None) -> list[dict[str, Any]]:
    """
    Read pollution incidents joined with station and river details,
    optionally filtered by several criteria at once.

    Args:
        db_path: Path to the SQLite database file.
        station_id: Only incidents at this station (optional).
        river_id: Only incidents on this river (optional).
        category: Only this incident category (optional).
        severity: Only this severity level (optional).
        status: Only this status (optional).
        start_date: Earliest incident date, inclusive (optional).
        end_date: Latest incident date, inclusive (optional).

    Returns:
        A list of incident dictionaries, newest first.
    """
    sql = """SELECT i.*, s.station_code, s.name AS station_name, r.river_id, r.name AS river_name
             FROM pollution_incidents i
             JOIN monitoring_stations s ON s.station_id = i.station_id
             JOIN rivers r ON r.river_id = s.river_id
             WHERE 1 = 1"""
    params: list[Any] = []
    filters = (("i.station_id", station_id), ("r.river_id", river_id), ("i.category", category),
               ("i.severity", severity), ("i.status", status))
    for column, value in filters:
        if value is not None and value != "":
            sql += f" AND {column} = ?"
            params.append(value)
    if start_date:
        sql += " AND i.incident_date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND i.incident_date <= ?"
        params.append(end_date)
    sql += " ORDER BY i.incident_date DESC, i.incident_id DESC"
    with get_connection(db_path) as connection:
        rows = connection.execute(sql, params).fetchall()
    return _rows_to_dicts(rows)


def get_incident(db_path: PathLike, incident_id: int) -> dict[str, Any]:
    """
    Read one pollution incident by its ID.

    Args:
        db_path: Path to the SQLite database file.
        incident_id: Primary key of the incident.

    Returns:
        The incident as a dictionary.

    Raises:
        RecordNotFoundError: If the incident does not exist.
    """
    with get_connection(db_path) as connection:
        row = connection.execute(
            """SELECT i.*, s.station_code, s.name AS station_name, r.name AS river_name
               FROM pollution_incidents i
               JOIN monitoring_stations s ON s.station_id = i.station_id
               JOIN rivers r ON r.river_id = s.river_id
               WHERE i.incident_id = ?""",
            (incident_id,),
        ).fetchone()
    if row is None:
        raise RecordNotFoundError(f"Incident with ID {incident_id} was not found.")
    return dict(row)


def update_incident(db_path: PathLike, incident_id: int, data: dict[str, Any]) -> bool:
    """
    Update every field of an existing pollution incident.

    Args:
        db_path: Path to the SQLite database file.
        incident_id: Primary key of the incident to update.
        data: New incident fields.

    Returns:
        True when the update succeeded.
    """
    incident = validate_incident(data)
    assignments = ", ".join(f"{field} = ?" for field in INCIDENT_FIELDS)
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            f"UPDATE pollution_incidents SET {assignments} WHERE incident_id = ?",
            tuple(incident[field] for field in INCIDENT_FIELDS) + (incident_id,),
        )
        _ensure_changed(cursor.rowcount, "Incident", incident_id)
    return True


def delete_incident(db_path: PathLike, incident_id: int) -> bool:
    """
    Delete a pollution incident.

    Args:
        db_path: Path to the SQLite database file.
        incident_id: Primary key of the incident to delete.

    Returns:
        True when the incident was deleted.
    """
    with get_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM pollution_incidents WHERE incident_id = ?", (incident_id,))
        _ensure_changed(cursor.rowcount, "Incident", incident_id)
    return True
