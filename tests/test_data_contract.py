"""Dataset DVC harus tersedia: CI menarik data sebelum menjalankan seluruh tes."""

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.data.datasets import load_datasets
from src.features.preprocess import build_features, clean_observations
from src.features.schema import TARGET_COL, feature_columns
from src.models.train import load_frame

ROOT = Path(__file__).resolve().parents[1]
VERSIONED = [d for d in load_datasets().values() if d.versioned]


@pytest.fixture(params=VERSIONED, ids=lambda d: d.name)
def dataset(request):
    return request.param


def load_features(dataset):
    return load_frame(ROOT / dataset.features, feature_columns(dataset.pollutants))


def load_observations(dataset):
    return clean_observations(pd.read_csv(ROOT / dataset.raw), dataset)[0]


def test_simulation_dataset_is_always_versioned():
    assert "simulation" in {d.name for d in VERSIONED}


def test_raw_and_features_checksums_match_dvc(dataset):
    for path in [ROOT / dataset.raw, ROOT / dataset.features]:
        assert path.exists(), "Jalankan dvc pull sebelum pytest"
        metadata = yaml.safe_load(Path(str(path) + ".dvc").read_text())["outs"][0]
        assert hashlib.md5(path.read_bytes()).hexdigest() == metadata["md5"]


def test_feature_contract_and_sufficient_rows(dataset):
    df = load_features(dataset)
    assert len(df) >= 100
    assert set(df["source"]) == {dataset.source}
    columns = feature_columns(dataset.pollutants)
    assert np.isfinite(df[columns + [TARGET_COL]].to_numpy()).all()
    assert (df[dataset.pollutants] >= 0).all().all()
    if dataset.max_valid is not None:
        assert (df[[*dataset.pollutants, TARGET_COL]] < dataset.max_valid).all().all()


def test_wib_encoding_matches_time(dataset):
    df = load_features(dataset)
    assert (df.hour == df.timestamp.dt.tz_convert("Asia/Jakarta").dt.hour).all()
    assert np.allclose(df.hour_sin, np.sin(2 * np.pi * df.hour / 24))


def test_target_matches_raw_observation_exactly_three_hours_later(dataset):
    df = load_features(dataset)
    observations = load_observations(dataset).set_index("timestamp").pm2_5
    assert np.allclose(df[TARGET_COL], df.target_timestamp.map(observations))


def test_lags_match_past_raw_hours(dataset):
    df = load_features(dataset)
    raw = load_observations(dataset).set_index("timestamp")[dataset.pollutants]
    raw = raw.sort_index().asfreq("h").ffill(limit=2)
    for column in dataset.pollutants:
        for lag in range(1, 7):
            expected = (df.timestamp - pd.Timedelta(hours=lag)).map(raw[column])
            assert np.allclose(df[f"{column}_lag_{lag}"], expected)


def test_features_are_reproducible_from_raw(dataset, tmp_path):
    result = build_features(load_observations(dataset), dataset.pollutants)
    path = tmp_path / "features.csv"
    result.to_csv(path, index=False)
    assert path.read_bytes() == (ROOT / dataset.features).read_bytes()
