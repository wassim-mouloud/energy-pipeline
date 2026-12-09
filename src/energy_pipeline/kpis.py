import numpy as np
import pandas as pd

LOCAL_TIMEZONE = "Europe/Paris"
RENEWABLE_COLUMNS = ["solar_mw", "wind_mw", "hydro_mw"]
HEATING_THRESHOLD_C = 15.0
MIN_HOURS_PER_DAY = 20


def daily_summary(hourly: pd.DataFrame) -> pd.DataFrame:
    df = hourly.copy()
    local = df["timestamp"].dt.tz_convert(LOCAL_TIMEZONE)
    df["date"] = local.dt.date
    df["hour"] = local.dt.hour
    df["renewable_mw"] = df[RENEWABLE_COLUMNS].sum(axis=1)

    grouped = df.groupby("date")
    daily = pd.DataFrame(
        {
            "hours": grouped["consumption_mw"].size(),
            "mean_mw": grouped["consumption_mw"].mean(),
            "peak_mw": grouped["consumption_mw"].max(),
            "peak_hour": df.loc[grouped["consumption_mw"].idxmax(), ["date", "hour"]].set_index(
                "date"
            )["hour"],
            "energy_gwh": grouped["consumption_mw"].sum() / 1000,
            "mean_temperature_c": grouped["temperature_c"].mean(),
            "renewable_share": grouped["renewable_mw"].sum() / grouped["consumption_mw"].sum(),
        }
    )
    daily = daily[daily["hours"] >= MIN_HOURS_PER_DAY]
    return daily.reset_index()


def thermosensitivity(daily: pd.DataFrame, threshold_c: float = HEATING_THRESHOLD_C) -> float:
    cold = daily[daily["mean_temperature_c"] < threshold_c]
    if len(cold) < 2 or cold["mean_temperature_c"].nunique() < 2:
        return float("nan")
    slope, _ = np.polyfit(cold["mean_temperature_c"], cold["mean_mw"], deg=1)
    return float(-slope)


def high_demand_threshold(daily: pd.DataFrame, quantile: float = 0.85) -> float:
    return float(daily["mean_mw"].quantile(quantile))


def weekend_weekday_ratio(daily: pd.DataFrame) -> float:
    day_of_week = pd.to_datetime(daily["date"]).dt.dayofweek
    weekend = daily.loc[day_of_week >= 5, "mean_mw"]
    weekday = daily.loc[day_of_week < 5, "mean_mw"]
    if weekend.empty or weekday.empty:
        return float("nan")
    return float(weekend.mean() / weekday.mean())
