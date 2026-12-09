import datetime

import pandas as pd
import pytest

from energy_pipeline.features import build_daily_features, make_target, time_split


def daily_table(days: int = 30) -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=days, freq="D")
    return pd.DataFrame(
        {
            "date": dates.date,
            "mean_mw": [3000.0 + 10 * i for i in range(days)],
            "mean_temperature_c": [8.0] * days,
        }
    )


def test_build_daily_features_uses_previous_days_only():
    table = build_daily_features(daily_table())
    first = table.iloc[0]
    assert first["date"] == datetime.date(2025, 1, 8)
    assert first["mean_mw_lag1"] == 3060.0
    assert first["mean_mw_lag7"] == 3000.0
    assert first["mean_mw"] == 3070.0


def test_time_split_trains_on_the_past():
    table = build_daily_features(daily_table())
    train, test = time_split(table, test_days=5)
    assert len(test) == 5
    assert train["date"].max() < test["date"].min()


def test_make_target_refuses_a_test_period_with_one_class():
    table = build_daily_features(daily_table())
    train, test = time_split(table, test_days=5)
    with pytest.raises(ValueError, match="only one class"):
        make_target(train, test)
