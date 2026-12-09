import pandas as pd
import pandera.errors
import pytest

from energy_pipeline.validate import validate_hourly


def hourly_table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=3, freq="1h", tz="UTC"),
            "consumption_mw": [3000.0, 3100.0, 3200.0],
            "solar_mw": [0.0, 0.0, 10.0],
            "wind_mw": [5.0, 6.0, 7.0],
            "hydro_mw": [-20.0, 300.0, 400.0],
            "thermal_mw": [100.0, 110.0, 120.0],
            "temperature_c": [8.0, 7.5, 7.0],
            "wind_kmh": [10.0, 12.0, 15.0],
            "humidity_pct": [70, 72, 75],
        }
    )


def test_validate_hourly_accepts_a_correct_table():
    table = hourly_table()
    result = validate_hourly(table)
    assert len(result) == len(table)


def test_validate_hourly_rejects_negative_consumption():
    table = hourly_table()
    table.loc[1, "consumption_mw"] = -40.0
    with pytest.raises(pandera.errors.SchemaErrors):
        validate_hourly(table)


def test_validate_hourly_rejects_unknown_column():
    table = hourly_table()
    table["extra"] = 1
    with pytest.raises(pandera.errors.SchemaErrors):
        validate_hourly(table)
