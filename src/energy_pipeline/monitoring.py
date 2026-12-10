import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset, DataSummaryPreset

from energy_pipeline.config import PROJECT_ROOT, load_config
from energy_pipeline.pipeline import OUTPUT_NAME

logger = logging.getLogger("energy_pipeline")
REPORTS_DIR = PROJECT_ROOT / "reports"

MAX_AGE_HOURS = 72
MAX_MISSING_HOURS_SHARE = 0.02
CURRENT_DAYS = 30
MONITORED_COLUMNS = ["consumption_mw", "temperature_c", "wind_kmh", "humidity_pct", "solar_mw"]
DRIFT_METHOD = "wasserstein"


def freshness(hourly: pd.DataFrame, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    last = hourly["timestamp"].max()
    age_hours = (pd.Timestamp(now) - last).total_seconds() / 3600
    return {
        "last_timestamp": last.isoformat(),
        "age_hours": round(age_hours, 1),
        "ok": age_hours <= MAX_AGE_HOURS,
    }


def completeness(hourly: pd.DataFrame, days: int = CURRENT_DAYS) -> dict:
    end = hourly["timestamp"].max()
    expected = pd.date_range(end - pd.Timedelta(days=days) + pd.Timedelta(hours=1), end, freq="1h")
    present = hourly.loc[hourly["timestamp"] >= expected[0], "timestamp"].nunique()
    missing_share = 1 - present / len(expected)
    return {
        "expected_hours": len(expected),
        "missing_hours": len(expected) - present,
        "missing_share": round(missing_share, 4),
        "ok": missing_share <= MAX_MISSING_HOURS_SHARE,
    }


def split_reference_current(
    hourly: pd.DataFrame, days: int = CURRENT_DAYS
) -> tuple[pd.DataFrame, pd.DataFrame]:
    end = hourly["timestamp"].max()
    start = end - pd.Timedelta(days=days)
    current = hourly[hourly["timestamp"] > start]
    one_year = pd.Timedelta(days=365)
    reference = hourly[
        (hourly["timestamp"] > start - one_year) & (hourly["timestamp"] <= end - one_year)
    ]
    return reference, current


def drift_report(reference: pd.DataFrame, current: pd.DataFrame, html_path: Path) -> dict:
    report = Report(
        [DataDriftPreset(columns=MONITORED_COLUMNS, method=DRIFT_METHOD), DataSummaryPreset()]
    )
    snapshot = report.run(current[MONITORED_COLUMNS], reference[MONITORED_COLUMNS])
    html_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot.save_html(str(html_path))

    drifted = {}
    for metric in snapshot.dict()["metrics"]:
        config = metric.get("config", {})
        if str(config.get("type", "")).endswith("ValueDrift"):
            value, threshold = float(metric["value"]), float(config["threshold"])
            drifted[config["column"]] = {
                "score": round(value, 4),
                "threshold": threshold,
                "drifted": value > threshold,
            }
    return drifted


def run(reports_dir: Path = REPORTS_DIR, now: datetime | None = None) -> dict:
    hourly = pd.read_parquet(load_config().data_dir / "processed" / OUTPUT_NAME)
    reference, current = split_reference_current(hourly)
    summary = {
        "generated_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
        "rows": len(hourly),
        "freshness": freshness(hourly, now),
        "completeness": completeness(hourly),
        "reference_period": [str(reference["timestamp"].min()), str(reference["timestamp"].max())],
        "current_period": [str(current["timestamp"].min()), str(current["timestamp"].max())],
        "drift": drift_report(reference, current, reports_dir / "monitoring.html"),
    }
    (reports_dir / "monitoring.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def failed_checks(summary: dict) -> list[str]:
    problems = []
    if not summary["freshness"]["ok"]:
        problems.append(f"data is stale: last row is {summary['freshness']['age_hours']} h old")
    if not summary["completeness"]["ok"]:
        problems.append(f"{summary['completeness']['missing_hours']} hours missing in 30 days")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description="Monitor the hourly table.")
    parser.add_argument("--check", action="store_true", help="exit with code 1 if a check fails")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    summary = run()
    logger.info("freshness: %s", summary["freshness"])
    logger.info("completeness: %s", summary["completeness"])
    for column, result in summary["drift"].items():
        logger.info("drift %s: %s", column, result)

    problems = failed_checks(summary)
    for problem in problems:
        logger.error("CHECK FAILED: %s", problem)
    if args.check and problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
