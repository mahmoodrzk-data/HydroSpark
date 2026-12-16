"""
seed_data.py - Populate HydroSight with realistic Malaysian river data.

Creates 4 rivers, 10 monitoring stations, about 240 monthly water quality
readings (the last 24 months) and about 45 pollution incidents, so the
analytics and charts look meaningful the first time the app is opened.

The data is SIMULATED but follows realistic patterns:
* urban tributaries (Sungai Way, Sungai Penchala) are more polluted than the
  upper Sungai Selangor, which is a protected water-supply catchment;
* Sungai Way slowly improves over time (river rehabilitation programmes),
  while Ipoh's stretch of Sungai Kinta slowly deteriorates;
* the north-east monsoon (Nov - Jan) raises suspended solids and turbidity;
* random pollution spikes make some samples breach critical thresholds.

A fixed random seed makes the dataset identical on every run.

Usage (from the project root):
    python -m src.seed_data
"""

import random
import sys
from datetime import date
from pathlib import Path
from typing import Any, Union

from src import database
from src.config import DEFAULT_DB_PATH
from src.validators import HydroSightError

PathLike = Union[str, Path]

RANDOM_SEED: int = 2026
MONTHS_OF_HISTORY: int = 24

RIVERS: list[dict[str, Any]] = [
    {"name": "Sungai Way", "state": "Selangor", "basin": "Klang River Basin", "length_km": 10.5},
    {"name": "Sungai Penchala", "state": "W.P. Kuala Lumpur", "basin": "Klang River Basin", "length_km": 13.0},
    {"name": "Sungai Selangor", "state": "Selangor", "basin": "Selangor River Basin", "length_km": 110.0},
    {"name": "Sungai Kinta", "state": "Perak", "basin": "Perak River Basin", "length_km": 100.0},
]

# pollution = baseline pollution level 0 (pristine) .. 1 (heavily polluted)
# trend     = change in pollution level per month (negative = improving)
STATIONS: list[dict[str, Any]] = [
    {"river": "Sungai Way", "station_code": "SW-01", "name": "Sungai Way Upstream - Kampung Sungai Way",
     "station_type": "Upstream", "latitude": 3.0905, "longitude": 101.6140,
     "land_use": "Residential", "pollution": 0.55, "trend": -0.012},
    {"river": "Sungai Way", "station_code": "SW-02", "name": "Sungai Way Downstream - SS9 Industrial Area",
     "station_type": "Downstream", "latitude": 3.0820, "longitude": 101.6240,
     "land_use": "Industrial", "pollution": 0.75, "trend": -0.008},
    {"river": "Sungai Penchala", "station_code": "SP-01", "name": "Sungai Penchala Upstream - Bukit Kiara",
     "station_type": "Upstream", "latitude": 3.1510, "longitude": 101.6290,
     "land_use": "Forest Park", "pollution": 0.30, "trend": -0.004},
    {"river": "Sungai Penchala", "station_code": "SP-02", "name": "Sungai Penchala Downstream - Damansara",
     "station_type": "Downstream", "latitude": 3.1320, "longitude": 101.6190,
     "land_use": "Commercial", "pollution": 0.60, "trend": 0.0},
    {"river": "Sungai Selangor", "station_code": "SS-01", "name": "Sungai Selangor Upstream - Kuala Kubu Bharu",
     "station_type": "Upstream", "latitude": 3.5650, "longitude": 101.6560,
     "land_use": "Forest Reserve", "pollution": 0.05, "trend": 0.0},
    {"river": "Sungai Selangor", "station_code": "SS-02", "name": "Sungai Selangor Midstream - Rantau Panjang",
     "station_type": "Midstream", "latitude": 3.4020, "longitude": 101.4420,
     "land_use": "Agricultural", "pollution": 0.20, "trend": 0.004},
    {"river": "Sungai Selangor", "station_code": "SS-03", "name": "Sungai Selangor Estuary - Kuala Selangor",
     "station_type": "Estuary", "latitude": 3.3390, "longitude": 101.2560,
     "land_use": "Aquaculture", "pollution": 0.35, "trend": 0.0},
    {"river": "Sungai Kinta", "station_code": "SK-01", "name": "Sungai Kinta Upstream - Tanjung Rambutan",
     "station_type": "Upstream", "latitude": 4.6800, "longitude": 101.1530,
     "land_use": "Forest Reserve", "pollution": 0.12, "trend": 0.0},
    {"river": "Sungai Kinta", "station_code": "SK-02", "name": "Sungai Kinta Midstream - Ipoh City Centre",
     "station_type": "Midstream", "latitude": 4.5975, "longitude": 101.0790,
     "land_use": "Urban", "pollution": 0.42, "trend": 0.016},
    {"river": "Sungai Kinta", "station_code": "SK-03", "name": "Sungai Kinta Downstream - Batu Gajah",
     "station_type": "Downstream", "latitude": 4.4700, "longitude": 101.0420,
     "land_use": "Ex-mining / Agricultural", "pollution": 0.40, "trend": 0.005},
]

# Which incident categories are typical for each type of land use.
CATEGORY_BY_LAND_USE: dict[str, list[str]] = {
    "Residential": ["Solid Waste Dumping", "Sewage Discharge", "Solid Waste Dumping", "Oil & Grease Spill"],
    "Industrial": ["Industrial Effluent", "Chemical Runoff", "Oil & Grease Spill", "Solid Waste Dumping"],
    "Commercial": ["Oil & Grease Spill", "Solid Waste Dumping", "Sewage Discharge"],
    "Urban": ["Sewage Discharge", "Solid Waste Dumping", "Oil & Grease Spill", "Sedimentation / Siltation"],
    "Agricultural": ["Chemical Runoff", "Sedimentation / Siltation"],
    "Aquaculture": ["Sewage Discharge", "Chemical Runoff"],
    "Ex-mining / Agricultural": ["Sedimentation / Siltation", "Chemical Runoff"],
    "Forest Park": ["Solid Waste Dumping", "Sedimentation / Siltation"],
    "Forest Reserve": ["Sedimentation / Siltation"],
}

SOURCE_BY_CATEGORY: dict[str, list[str]] = {
    "Chemical Runoff": ["Agricultural", "Industrial"],
    "Solid Waste Dumping": ["Domestic", "Commercial", "Domestic"],
    "Sewage Discharge": ["Domestic", "Commercial"],
    "Industrial Effluent": ["Industrial"],
    "Oil & Grease Spill": ["Commercial", "Industrial"],
    "Sedimentation / Siltation": ["Construction", "Agricultural", "Unknown"],
}

DESCRIPTIONS: dict[str, list[str]] = {
    "Chemical Runoff": ["Foamy discharge with chemical odour observed after heavy rain.",
                        "Fertiliser runoff suspected; algae bloom forming near the bank."],
    "Solid Waste Dumping": ["Plastic bottles and household rubbish trapped at the log boom.",
                            "Illegal dumping of bulky waste (mattresses, furniture) on riverbank."],
    "Sewage Discharge": ["Grey water and sewage smell from an unsealed outlet pipe.",
                         "Overflow from a septic tank; dark water with strong odour."],
    "Industrial Effluent": ["Discoloured (blue-black) effluent from a factory drain.",
                            "Warm, oily effluent released at night from an industrial outlet."],
    "Oil & Grease Spill": ["Oil sheen on the water surface downstream of food outlets.",
                           "Used engine oil dumped into a monsoon drain by a workshop."],
    "Sedimentation / Siltation": ["Brown, muddy water from an uncontrolled construction site.",
                                  "Silt plume after land clearing; no silt trap installed."],
}

REPORTERS: list[str] = [
    "SPARK Youth Volunteer", "GEC River Ranger", "DOE Officer", "Local Council Enforcement",
    "Community Member", "River Information Centre", "Mobile River Care Unit",
]


def history_months(months: int = MONTHS_OF_HISTORY, today: date | None = None) -> list[tuple[int, int]]:
    """
    List the last ``months`` complete calendar months before today.

    Args:
        months: Number of months to generate.
        today: Reference date (defaults to the real current date).

    Returns:
        A list of (year, month) tuples, oldest first.
    """
    current = today or date.today()
    year, month = current.year, current.month
    result: list[tuple[int, int]] = []
    for _ in range(months):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        result.append((year, month))
    result.reverse()
    return result


def _noise(rng: random.Random, scale: float) -> float:
    """
    Draw a normally distributed random value.

    Args:
        rng: The random number generator.
        scale: Standard deviation.

    Returns:
        A random number centred on 0.
    """
    return rng.gauss(0.0, scale)


def generate_reading(rng: random.Random, pollution: float, month: int) -> dict[str, float]:
    """
    Generate one realistic set of water quality parameters.

    Args:
        rng: The random number generator.
        pollution: Pollution level for this sample (0 = pristine, 1 = severe).
        month: Calendar month (used for the monsoon effect on sediment).

    Returns:
        Dictionary of parameter values rounded to sensible precision.
    """
    p = max(0.0, min(1.2, pollution))
    monsoon = 1.0 if month in (11, 12, 1) else 0.0
    suspended = max(3.0, 18 + 190 * p + 70 * monsoon + _noise(rng, 15))
    return {
        "ph": round(max(4.5, min(9.6, 7.1 - 0.7 * p + _noise(rng, 0.25))), 2),
        "dissolved_oxygen": round(max(0.3, 7.6 - 6.0 * p + _noise(rng, 0.35)), 2),
        "bod": round(max(0.5, 1.0 + 15.0 * p + _noise(rng, 0.8)), 2),
        "cod": round(max(4.0, 7.0 + 85.0 * p + _noise(rng, 4.0)), 1),
        "ammoniacal_nitrogen": round(max(0.02, 0.05 + 3.2 * p + _noise(rng, 0.12)), 3),
        "suspended_solids": round(suspended, 1),
        "turbidity": round(max(1.0, suspended * 0.55 + _noise(rng, 6)), 1),
        "temperature": round(max(22.0, min(34.0, 27.0 + 2.5 * p + _noise(rng, 0.8))), 1),
    }


def seed_database(db_path: PathLike = DEFAULT_DB_PATH, reset: bool = True,
                  seed: int = RANDOM_SEED) -> dict[str, int]:
    """
    Fill the database with the simulated Malaysian river dataset.

    Args:
        db_path: Path to the SQLite database file.
        reset: If True, delete existing data first.
        seed: Random seed (same seed -> same data).

    Returns:
        Row counts per table after seeding.
    """
    rng = random.Random(seed)
    database.initialize_database(db_path)
    if reset:
        database.clear_all_data(db_path)

    river_ids: dict[str, int] = {}
    for river in RIVERS:
        river_ids[river["name"]] = database.create_river(db_path, river)

    months = history_months()
    for station in STATIONS:
        station_id = database.create_station(db_path, {**station, "river_id": river_ids[station["river"]]})
        spike_months: set[int] = set()
        for index, (year, month) in enumerate(months):
            pollution = station["pollution"] + station["trend"] * index + _noise(rng, 0.05)
            notes = ""
            if rng.random() < 0.07:  # occasional pollution event
                pollution += rng.uniform(0.25, 0.45)
                spike_months.add(index)
                notes = "Pollution event suspected during sampling."
            values = generate_reading(rng, pollution, month)
            sample_day = rng.randint(3, 26)
            database.create_reading(db_path, {
                "station_id": station_id,
                "sample_date": f"{year:04d}-{month:02d}-{sample_day:02d}",
                "notes": notes,
                **values,
            })
        _seed_incidents(db_path, rng, station_id, station, months, spike_months)
    return database.count_records(db_path)


def _seed_incidents(db_path: PathLike, rng: random.Random, station_id: int, station: dict[str, Any],
                    months: list[tuple[int, int]], spike_months: set[int]) -> int:
    """
    Create pollution incidents for one station. Polluted stations get more
    incidents, and every pollution spike month gets a matching incident.

    Args:
        db_path: Path to the SQLite database file.
        rng: The random number generator.
        station_id: Database ID of the station.
        station: Station profile from ``STATIONS``.
        months: The (year, month) list used for readings.
        spike_months: Month indexes with a simulated pollution spike.

    Returns:
        Number of incidents created.
    """
    expected = round(1 + station["pollution"] * 8)
    chosen = set(spike_months)
    while len(chosen) < expected:
        chosen.add(rng.randrange(len(months)))
    categories = CATEGORY_BY_LAND_USE.get(station["land_use"], ["Solid Waste Dumping"])
    created = 0
    for index in sorted(chosen):
        year, month = months[index]
        category = rng.choice(categories)
        is_spike = index in spike_months
        severity = rng.choice(["High", "Critical"]) if is_spike else rng.choices(
            ["Low", "Medium", "High", "Critical"], weights=[4, 4, 2, 1])[0]
        age_in_months = len(months) - index
        status = "Resolved" if age_in_months > 4 and rng.random() < 0.85 else rng.choice(
            ["Reported", "Under Investigation", "Resolved"])
        database.create_incident(db_path, {
            "station_id": station_id,
            "incident_date": f"{year:04d}-{month:02d}-{rng.randint(1, 28):02d}",
            "category": category,
            "source": rng.choice(SOURCE_BY_CATEGORY[category]),
            "severity": severity,
            "status": status,
            "description": rng.choice(DESCRIPTIONS[category]),
            "reported_by": rng.choice(REPORTERS),
        })
        created += 1
    return created


def ensure_seeded(db_path: PathLike = DEFAULT_DB_PATH) -> bool:
    """
    Create the schema and seed the database only if it has no rivers yet.
    Called by both user interfaces at start-up.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        True if seed data was inserted, False if data already existed.
    """
    database.initialize_database(db_path)
    if database.count_records(db_path)["rivers"] == 0:
        seed_database(db_path, reset=False)
        return True
    return False


def main() -> int:
    """
    Command-line entry point: rebuild the database with fresh seed data.

    Returns:
        Process exit code (0 = success, 1 = failure).
    """
    try:
        counts = seed_database(DEFAULT_DB_PATH, reset=True)
    except HydroSightError as error:
        print(f"Seeding failed: {error}")
        return 1
    print(f"Database seeded at {DEFAULT_DB_PATH}")
    for table, count in counts.items():
        print(f"  {table:<24} {count:>4} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
