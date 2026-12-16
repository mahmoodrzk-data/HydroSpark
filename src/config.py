"""
config.py - Central configuration and domain constants for HydroSight.

Keeping every constant in one module means the database, validation,
analytics and UI layers all share a single source of truth (no "magic
numbers" scattered around the code base).

Water quality limits are based on Malaysia's Department of Environment (DOE)
National Water Quality Standards (NWQS). Class III is the minimum acceptable
level for a river that supports common aquatic life, so readings worse than
Class III raise a WARNING, and readings worse than Class IV raise a CRITICAL
alert for local monitoring teams.
"""

from pathlib import Path

# --------------------------------------------------------------------------
# File system paths
# --------------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
EXPORT_DIR: Path = PROJECT_ROOT / "exports"
DEFAULT_DB_PATH: Path = DATA_DIR / "hydrosight.db"

APP_NAME: str = "HydroSight"
APP_TAGLINE: str = "River Quality & Industrial/Domestic Pollution Monitor"
DATE_FORMAT: str = "%Y-%m-%d"

# --------------------------------------------------------------------------
# Allowed categories (used by validators, CLI menus and Streamlit dropdowns)
# --------------------------------------------------------------------------
MALAYSIAN_STATES: tuple[str, ...] = (
    "Johor", "Kedah", "Kelantan", "Melaka", "Negeri Sembilan", "Pahang",
    "Perak", "Perlis", "Pulau Pinang", "Sabah", "Sarawak", "Selangor",
    "Terengganu", "W.P. Kuala Lumpur", "W.P. Labuan", "W.P. Putrajaya",
)

STATION_TYPES: tuple[str, ...] = ("Upstream", "Midstream", "Downstream", "Estuary")

INCIDENT_CATEGORIES: tuple[str, ...] = (
    "Chemical Runoff",
    "Solid Waste Dumping",
    "Sewage Discharge",
    "Industrial Effluent",
    "Oil & Grease Spill",
    "Sedimentation / Siltation",
)

POLLUTION_SOURCES: tuple[str, ...] = (
    "Industrial", "Domestic", "Commercial", "Agricultural", "Construction", "Unknown",
)

SEVERITY_LEVELS: tuple[str, ...] = ("Low", "Medium", "High", "Critical")

# Weight of each severity level when ranking "peak pollution sites".
SEVERITY_WEIGHTS: dict[str, int] = {"Low": 1, "Medium": 2, "High": 3, "Critical": 5}

INCIDENT_STATUSES: tuple[str, ...] = ("Reported", "Under Investigation", "Resolved")

# --------------------------------------------------------------------------
# Water quality parameters: (column name -> label, unit, min allowed, max allowed)
# The min/max bounds are physical plausibility limits for input validation.
# --------------------------------------------------------------------------
PARAMETERS: dict[str, dict[str, object]] = {
    "ph": {"label": "pH", "unit": "", "min": 0.0, "max": 14.0},
    "dissolved_oxygen": {"label": "Dissolved Oxygen", "unit": "mg/L", "min": 0.0, "max": 20.0},
    "bod": {"label": "BOD", "unit": "mg/L", "min": 0.0, "max": 500.0},
    "cod": {"label": "COD", "unit": "mg/L", "min": 0.0, "max": 2000.0},
    "ammoniacal_nitrogen": {"label": "Ammoniacal Nitrogen", "unit": "mg/L", "min": 0.0, "max": 100.0},
    "suspended_solids": {"label": "Total Suspended Solids", "unit": "mg/L", "min": 0.0, "max": 5000.0},
    "turbidity": {"label": "Turbidity", "unit": "NTU", "min": 0.0, "max": 4000.0},
    "temperature": {"label": "Water Temperature", "unit": "°C", "min": 0.0, "max": 45.0},
}

# Threshold rules for anomaly flagging.
# "direction" = "max" means a value ABOVE the limit is bad,
# "min" means BELOW the limit is bad, "range" means outside [low, high] is bad.
# warning ~ NWQS Class III limit, critical ~ NWQS Class IV limit.
THRESHOLDS: dict[str, dict[str, object]] = {
    "ph": {"direction": "range", "warning": (6.0, 9.0), "critical": (5.0, 9.5)},
    "dissolved_oxygen": {"direction": "min", "warning": 3.0, "critical": 1.0},
    "bod": {"direction": "max", "warning": 6.0, "critical": 12.0},
    "cod": {"direction": "max", "warning": 50.0, "critical": 100.0},
    "ammoniacal_nitrogen": {"direction": "max", "warning": 0.9, "critical": 2.7},
    "suspended_solids": {"direction": "max", "warning": 150.0, "critical": 300.0},
    "turbidity": {"direction": "max", "warning": 50.0, "critical": 150.0},
}

# --------------------------------------------------------------------------
# DOE Water Quality Index (WQI) classification bands (lower bound inclusive).
# --------------------------------------------------------------------------
WQI_CLASSES: tuple[tuple[float, str], ...] = (
    (92.7, "Class I"),
    (76.5, "Class II"),
    (51.9, "Class III"),
    (31.0, "Class IV"),
    (0.0, "Class V"),
)

WQI_STATUS_BANDS: tuple[tuple[float, str], ...] = (
    (81.0, "Clean"),
    (60.0, "Slightly Polluted"),
    (0.0, "Polluted"),
)
