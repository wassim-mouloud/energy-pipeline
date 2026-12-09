import shutil
from pathlib import Path

import pandas as pd
import pytest
import requests

from energy_pipeline import pipeline

FROZEN = Path(__file__).resolve().parents[1] / "data" / "frozen"


@pytest.fixture
def no_internet(monkeypatch):
    def refuse(*args, **kwargs):
        raise requests.ConnectionError("no internet in this test")

    monkeypatch.setattr(requests, "get", refuse)


def data_dir_with_frozen_copy(folder: Path) -> Path:
    shutil.copytree(FROZEN, folder / "frozen")
    return folder


def test_pipeline_frozen_runs_offline(tmp_path, no_internet):
    output = pipeline.run("frozen", data_dir_with_frozen_copy(tmp_path))
    table = pd.read_parquet(output)
    assert len(table) > 10_000
    assert table["consumption_mw"].notna().all()


def test_pipeline_is_idempotent(tmp_path, no_internet):
    data_dir = data_dir_with_frozen_copy(tmp_path)
    first = pd.read_parquet(pipeline.run("frozen", data_dir))
    second = pd.read_parquet(pipeline.run("frozen", data_dir))
    assert len(second) == len(first)
    assert second["timestamp"].is_unique


def test_pipeline_works_in_path_with_spaces_and_accents(tmp_path, no_internet):
    folder = tmp_path / "Mes données 2026"
    folder.mkdir()
    output = pipeline.run("frozen", data_dir_with_frozen_copy(folder))
    table = pd.read_parquet(output)
    assert len(table) > 10_000
    assert table["consumption_mw"].notna().all()


def test_merge_with_existing_keeps_the_new_row(tmp_path):
    times = pd.date_range("2025-01-01", periods=3, freq="1h", tz="UTC")
    existing = pd.DataFrame({"timestamp": times[:2], "consumption_mw": [3000.0, 9999.0]})
    path = tmp_path / "table.parquet"
    existing.to_parquet(path, index=False)
    new = pd.DataFrame({"timestamp": times[1:][::-1], "consumption_mw": [3200.0, 3100.0]})

    merged = pipeline.merge_with_existing(new, path)

    assert list(merged["timestamp"]) == list(times)
    assert list(merged["consumption_mw"]) == [3000.0, 3100.0, 3200.0]


def test_main_exits_with_code_1_on_invalid_data(tmp_path, monkeypatch, no_internet):
    data_dir = data_dir_with_frozen_copy(tmp_path)
    consumption_file = data_dir / "frozen" / "consumption_paca.csv"
    raw = pd.read_csv(consumption_file, sep=";")
    raw.loc[0, "consommation"] = -40
    raw.to_csv(consumption_file, sep=";", index=False)
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setattr("sys.argv", ["pipeline", "--source", "frozen"])

    with pytest.raises(SystemExit) as exit_info:
        pipeline.main()

    assert exit_info.value.code == 1
    assert not (data_dir / "processed" / pipeline.OUTPUT_NAME).exists()
