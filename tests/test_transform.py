import pandas as pd

from energy_pipeline.transform import build_hourly_table, clean_consumption, clean_weather


def raw_consumption(rows):
    df = pd.DataFrame(rows, columns=["date_heure", "nature", "consommation"])
    for column in ["thermique", "eolien", "solaire", "hydraulique"]:
        df[column] = 10
    return df


def test_clean_consumption_averages_within_the_hour():
    raw = raw_consumption(
        [
            ("2025-01-01T00:00:00+00:00", "Données définitives", 3000),
            ("2025-01-01T00:30:00+00:00", "Données définitives", 4000),
        ]
    )
    assert clean_consumption(raw).loc[0, "consumption_mw"] == 3500.0


def test_clean_consumption_prefers_consolidated():
    raw = raw_consumption(
        [
            ("2025-01-01T00:00:00+00:00", "Données temps réel", 9999),
            ("2025-01-01T00:00:00+00:00", "Données consolidées", 3000),
        ]
    )
    result = clean_consumption(raw)
    assert len(result) == 1
    assert result.loc[0, "consumption_mw"] == 3000.0


def test_clean_consumption_converts_text_numbers():
    raw = raw_consumption([("2025-01-01T00:00:00+00:00", "Données définitives", "3000")])
    value = clean_consumption(raw).loc[0, "consumption_mw"]
    assert value == 3000.0
    assert isinstance(value, float)


def test_clean_consumption_dst_day_has_24_hours():
    times = pd.date_range("2025-03-30T00:00", "2025-03-30T23:30", freq="30min", tz="UTC")
    rows = [(t.isoformat(), "Données définitives", 3000) for t in times]
    result = clean_consumption(raw_consumption(rows))
    assert result["timestamp"].nunique() == 24


def test_clean_weather_does_not_modify_raw_and_drops_missing_temperature():
    raw = pd.DataFrame(
        {
            "time": [
                "2025-01-01T01:00",
                "2025-01-01T00:00",
                "2025-01-01T00:00",
                "2025-01-01T02:00",
            ],
            "temperature_2m": ["12.5", 10.0, 10.0, None],
            "wind_speed_10m": [5, 6, 6, 7],
            "relative_humidity_2m": [60, 70, 70, 80],
        }
    )
    before = raw.copy()
    result = clean_weather(raw)
    pd.testing.assert_frame_equal(raw, before)
    assert list(result.columns) == ["timestamp", "temperature_c", "wind_kmh", "humidity_pct"]
    assert len(result) == 2
    assert result["timestamp"].is_monotonic_increasing
    assert result.loc[1, "temperature_c"] == 12.5


def test_clean_weather_drops_negative_wind():
    raw = pd.DataFrame(
        {
            "time": ["2025-01-01T00:00", "2025-01-01T01:00", "2025-01-01T02:00"],
            "temperature_2m": [10.0, 11.0, 12.0],
            "wind_speed_10m": [5.0, -3.0, 0.0],
            "relative_humidity_2m": [60, 70, 80],
        }
    )
    result = clean_weather(raw)
    assert len(result) == 2
    assert (result["wind_kmh"] >= 0).all()
    assert -3.0 not in result["wind_kmh"].tolist()


def test_build_hourly_table_keeps_only_common_hours():
    consumption = clean_consumption(
        raw_consumption(
            [
                ("2025-01-01T00:00:00+00:00", "Données définitives", 3000),
                ("2025-01-01T01:00:00+00:00", "Données définitives", 3100),
            ]
        )
    )
    weather = clean_weather(
        pd.DataFrame(
            {
                "time": ["2025-01-01T01:00", "2025-01-01T02:00"],
                "temperature_2m": [10.0, 11.0],
                "wind_speed_10m": [5, 6],
                "relative_humidity_2m": [60, 70],
            }
        )
    )
    result = build_hourly_table(consumption, weather)
    assert len(result) == 1
    assert result.loc[0, "consumption_mw"] == 3100.0
