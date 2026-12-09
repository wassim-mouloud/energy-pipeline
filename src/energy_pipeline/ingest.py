import io
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ODRE_URL = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{dataset}/exports/csv"
ODRE_DATASETS = ("eco2mix-regional-cons-def", "eco2mix-regional-tr")
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"

CONSUMPTION_COLUMNS = [
    "date_heure",
    "nature",
    "consommation",
    "thermique",
    "nucleaire",
    "eolien",
    "solaire",
    "hydraulique",
    "bioenergies",
    "ech_physiques",
]
TIMEOUT_SECONDS = 60


def load_frozen(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frozen = Path(data_dir) / "frozen"
    consumption = pd.read_csv(frozen / "consumption_paca.csv", sep=";")
    weather = pd.read_csv(frozen / "weather_marseille.csv")
    return consumption, weather


def fetch_consumption(start: date, end: date, region_code: str) -> pd.DataFrame:
    where = (
        f'code_insee_region="{region_code}" and consommation is not null '
        f'and date_heure >= "{start.isoformat()}" and date_heure < "{end.isoformat()}"'
    )
    parts = []
    for dataset in ODRE_DATASETS:
        response = requests.get(
            ODRE_URL.format(dataset=dataset),
            params={
                "select": ",".join(CONSUMPTION_COLUMNS),
                "where": where,
                "order_by": "date_heure",
                "delimiter": ";",
                "timezone": "UTC",
                "limit": -1,
            },
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        if response.text.strip():
            parts.append(pd.read_csv(io.StringIO(response.text), sep=";"))
    parts = [part for part in parts if not part.empty]
    if not parts:
        return pd.DataFrame(columns=CONSUMPTION_COLUMNS)
    return pd.concat(parts, ignore_index=True)


def fetch_weather(start: date, end: date, latitude: float, longitude: float) -> pd.DataFrame:
    response = requests.get(
        OPEN_METEO_URL,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "hourly": "temperature_2m,wind_speed_10m,relative_humidity_2m",
            "timezone": "UTC",
        },
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return pd.DataFrame(response.json()["hourly"])
