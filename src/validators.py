"""
validators.py - Input validation rules and custom exceptions for HydroSight.

Every value that enters the system (from the CLI, the Streamlit dashboard or
the seed script) passes through these functions first. Each validator either
returns a clean, correctly-typed value or raises ``ValidationError`` with a
human-friendly message, so the user interfaces can show the message and ask
again instead of crashing.
"""

import re
from datetime import date, datetime
from typing import Any, Iterable, Optional

from src.config import (
    DATE_FORMAT,
    INCIDENT_CATEGORIES,
    INCIDENT_STATUSES,
    MALAYSIAN_STATES,
    PARAMETERS,
    POLLUTION_SOURCES,
    SEVERITY_LEVELS,
    STATION_TYPES,
)

DATE_PATTERN: re.Pattern[str] = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Approximate bounding box of Malaysia (Peninsular + Sabah/Sarawak).
LATITUDE_RANGE: tuple[float, float] = (0.8, 7.5)
LONGITUDE_RANGE: tuple[float, float] = (99.5, 119.5)


# --------------------------------------------------------------------------
# Custom exceptions
# --------------------------------------------------------------------------
class HydroSightError(Exception):
    """Base class for every application-specific error in HydroSight."""


class ValidationError(HydroSightError):
    """Raised when user input fails a validation rule."""


# --------------------------------------------------------------------------
# Primitive validators
# --------------------------------------------------------------------------
def validate_text(value: Any, field: str, max_length: int = 100, required: bool = True) -> str:
    """
    Validate a free-text field.

    Args:
        value: Raw input value.
        field: Field name used in error messages.
        max_length: Maximum number of characters allowed.
        required: If True, an empty string is rejected.

    Returns:
        The stripped text (may be "" when ``required`` is False).

    Raises:
        ValidationError: If the text is missing or too long.
    """
    text = "" if value is None else str(value).strip()
    if required and not text:
        raise ValidationError(f"{field} is required and cannot be empty.")
    if len(text) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters (got {len(text)}).")
    return text


def validate_float(value: Any, field: str, min_value: Optional[float] = None,
                   max_value: Optional[float] = None) -> float:
    """
    Convert a value to float and check that it lies inside [min_value, max_value].

    Args:
        value: Raw input value (str, int or float).
        field: Field name used in error messages.
        min_value: Inclusive lower bound, or None for no lower bound.
        max_value: Inclusive upper bound, or None for no upper bound.

    Returns:
        The validated float.

    Raises:
        ValidationError: If the value is not numeric or is out of bounds.
    """
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a number, not a boolean.")
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a number (got '{value}').") from None
    if number != number or number in (float("inf"), float("-inf")):  # NaN / infinity check
        raise ValidationError(f"{field} must be a finite number.")
    if min_value is not None and number < min_value:
        raise ValidationError(f"{field} must be at least {min_value} (got {number}).")
    if max_value is not None and number > max_value:
        raise ValidationError(f"{field} must be at most {max_value} (got {number}).")
    return number


def validate_int(value: Any, field: str, min_value: Optional[int] = None,
                 max_value: Optional[int] = None) -> int:
    """
    Convert a value to int (whole numbers only) and check its bounds.

    Args:
        value: Raw input value.
        field: Field name used in error messages.
        min_value: Inclusive lower bound, or None.
        max_value: Inclusive upper bound, or None.

    Returns:
        The validated integer.

    Raises:
        ValidationError: If the value is not a whole number or is out of bounds.
    """
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a whole number, not a boolean.")
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?\d+", text):
        raise ValidationError(f"{field} must be a whole number (got '{value}').")
    number = int(text)
    if min_value is not None and number < min_value:
        raise ValidationError(f"{field} must be at least {min_value} (got {number}).")
    if max_value is not None and number > max_value:
        raise ValidationError(f"{field} must be at most {max_value} (got {number}).")
    return number


def validate_date(value: Any, field: str = "Date", allow_future: bool = False) -> str:
    """
    Validate a calendar date written as YYYY-MM-DD.

    Two checks are applied: a regex for the shape, then ``datetime.strptime``
    to reject impossible dates such as 2025-02-30.

    Args:
        value: Raw input (str, ``date`` or ``datetime``).
        field: Field name used in error messages.
        allow_future: If False, dates after today are rejected.

    Returns:
        The date as an ISO string "YYYY-MM-DD".

    Raises:
        ValidationError: If the format or the date itself is invalid.
    """
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        value = value.strftime(DATE_FORMAT)
    text = "" if value is None else str(value).strip()
    if not DATE_PATTERN.match(text):
        raise ValidationError(f"{field} must use the format YYYY-MM-DD (got '{text}').")
    try:
        parsed = datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        raise ValidationError(f"{field} '{text}' is not a real calendar date.") from None
    if parsed.year < 1990:
        raise ValidationError(f"{field} must be in 1990 or later.")
    if not allow_future and parsed > date.today():
        raise ValidationError(f"{field} cannot be in the future ({text}).")
    return text


def validate_date_range(start: Any, end: Any) -> tuple[str, str]:
    """
    Validate a start/end date pair and make sure start is not after end.

    Args:
        start: Start date (YYYY-MM-DD).
        end: End date (YYYY-MM-DD).

    Returns:
        A tuple (start, end) of ISO date strings.

    Raises:
        ValidationError: If either date is invalid or start > end.
    """
    start_text = validate_date(start, "Start date", allow_future=True)
    end_text = validate_date(end, "End date", allow_future=True)
    if start_text > end_text:  # ISO strings compare correctly as text
        raise ValidationError(f"Start date {start_text} is after end date {end_text}.")
    return start_text, end_text


def validate_choice(value: Any, allowed: Iterable[str], field: str) -> str:
    """
    Check that a value is one of the allowed categories (case-insensitive).

    Args:
        value: Raw input.
        allowed: The permitted values.
        field: Field name used in error messages.

    Returns:
        The matching allowed value, in its canonical spelling.

    Raises:
        ValidationError: If the value is not in the allowed list.
    """
    options = list(allowed)
    text = "" if value is None else str(value).strip()
    for option in options:
        if option.lower() == text.lower():
            return option
    raise ValidationError(f"{field} must be one of: {', '.join(options)} (got '{text}').")


def validate_menu_choice(value: Any, valid_options: Iterable[str]) -> str:
    """
    Validate a CLI menu selection such as "1", "2" or "0".

    Args:
        value: The raw keyboard input.
        valid_options: The menu keys that are allowed.

    Returns:
        The selected key.

    Raises:
        ValidationError: If the key is not a valid menu option.
    """
    options = [str(option) for option in valid_options]
    text = "" if value is None else str(value).strip()
    if text not in options:
        raise ValidationError(f"Invalid option '{text}'. Please choose one of: {', '.join(options)}.")
    return text


def validate_parameter(name: str, value: Any) -> float:
    """
    Validate a single water quality parameter against its physical bounds.

    Args:
        name: Parameter key from ``config.PARAMETERS`` (e.g. "ph").
        value: Raw input value.

    Returns:
        The validated float value.

    Raises:
        ValidationError: If the parameter is unknown or out of bounds.
    """
    if name not in PARAMETERS:
        raise ValidationError(f"Unknown water quality parameter '{name}'.")
    spec = PARAMETERS[name]
    return validate_float(value, str(spec["label"]), float(spec["min"]), float(spec["max"]))


# --------------------------------------------------------------------------
# Record-level validators (validate a whole dictionary at once)
# --------------------------------------------------------------------------
def validate_river(data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate the fields of a river record.

    Args:
        data: Dictionary with keys name, state, basin, length_km.

    Returns:
        A cleaned dictionary ready for the database layer.

    Raises:
        ValidationError: If any field is invalid.
    """
    return {
        "name": validate_text(data.get("name"), "River name", 80),
        "state": validate_choice(data.get("state"), MALAYSIAN_STATES, "State"),
        "basin": validate_text(data.get("basin"), "River basin", 80),
        "length_km": validate_float(data.get("length_km"), "River length (km)", 0.1, 1000.0),
    }


def validate_station(data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate the fields of a monitoring station record.

    Args:
        data: Dictionary with keys river_id, station_code, name, station_type,
            latitude, longitude, land_use.

    Returns:
        A cleaned dictionary ready for the database layer.

    Raises:
        ValidationError: If any field is invalid.
    """
    code = validate_text(data.get("station_code"), "Station code", 12).upper()
    if not re.fullmatch(r"[A-Z]{2,4}-\d{2,3}", code):
        raise ValidationError("Station code must look like 'SW-01' (2-4 letters, dash, 2-3 digits).")
    return {
        "river_id": validate_int(data.get("river_id"), "River ID", 1),
        "station_code": code,
        "name": validate_text(data.get("name"), "Station name", 100),
        "station_type": validate_choice(data.get("station_type"), STATION_TYPES, "Station type"),
        "latitude": validate_float(data.get("latitude"), "Latitude", *LATITUDE_RANGE),
        "longitude": validate_float(data.get("longitude"), "Longitude", *LONGITUDE_RANGE),
        "land_use": validate_text(data.get("land_use"), "Surrounding land use", 60, required=False),
    }


def validate_reading(data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate a water quality reading (one sample at one station on one date).

    Args:
        data: Dictionary with station_id, sample_date, every key in
            ``config.PARAMETERS`` and an optional ``notes`` field.

    Returns:
        A cleaned dictionary ready for the database layer.

    Raises:
        ValidationError: If any field is invalid.
    """
    cleaned: dict[str, Any] = {
        "station_id": validate_int(data.get("station_id"), "Station ID", 1),
        "sample_date": validate_date(data.get("sample_date"), "Sample date"),
    }
    for name in PARAMETERS:
        cleaned[name] = validate_parameter(name, data.get(name))
    cleaned["notes"] = validate_text(data.get("notes"), "Notes", 200, required=False)
    return cleaned


def validate_incident(data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate a pollution incident report.

    Args:
        data: Dictionary with station_id, incident_date, category, source,
            severity, status, description and reported_by.

    Returns:
        A cleaned dictionary ready for the database layer.

    Raises:
        ValidationError: If any field is invalid.
    """
    return {
        "station_id": validate_int(data.get("station_id"), "Station ID", 1),
        "incident_date": validate_date(data.get("incident_date"), "Incident date"),
        "category": validate_choice(data.get("category"), INCIDENT_CATEGORIES, "Category"),
        "source": validate_choice(data.get("source"), POLLUTION_SOURCES, "Pollution source"),
        "severity": validate_choice(data.get("severity"), SEVERITY_LEVELS, "Severity"),
        "status": validate_choice(data.get("status", "Reported"), INCIDENT_STATUSES, "Status"),
        "description": validate_text(data.get("description"), "Description", 300),
        "reported_by": validate_text(data.get("reported_by"), "Reported by", 80),
    }
