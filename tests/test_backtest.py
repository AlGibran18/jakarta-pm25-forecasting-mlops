import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.features.history import HISTORY_COLUMNS, add_history_features
from src.features.schema import TARGET_COL
from src.models.backtest import (
    baseline_predictions,
    bootstrap_skill,
    compare,
    conformal_margin,
    expanding_folds,
    split_test,
)
from src.models.evaluate_model import check_thresholds, load_thresholds
from src.models.openaq import load_config
from src.models.train import get_dvc_md5
from src.models.tune import choose_feature_set

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def frame():
    n = 24 * 60
    timestamp = pd.Series(pd.date_range("2020-01-01", periods=n, freq="h", tz="UTC"))
    values = np.random.default_rng(0).uniform(5, 60, n + 3)
    return pd.DataFrame(
        {
            "timestamp": timestamp,
            "target_timestamp": timestamp + pd.Timedelta(hours=3),
            "pm2_5": values[:-3],
            TARGET_COL: values[3:],
        }
    )


def test_folds_never_train_on_labels_from_validation_period(frame):
    folds = expanding_folds(frame, [["2020-01-15", "2020-02-01"], ["2020-02-01", "2020-02-15"]])
    for (train, valid), start in zip(folds, ["2020-01-15", "2020-02-01"], strict=True):
        assert frame.iloc[train]["target_timestamp"].max() < pd.Timestamp(start, tz="UTC")
        assert frame.iloc[valid]["timestamp"].min() >= pd.Timestamp(start, tz="UTC")
    assert len(folds[1][0]) > len(folds[0][0])


def test_validation_labels_stop_before_next_period(frame):
    ((_, valid),) = expanding_folds(frame, [["2020-01-15", "2020-02-01"]])
    assert frame.iloc[valid]["target_timestamp"].max() < pd.Timestamp("2020-02-01", tz="UTC")


def test_development_data_never_touches_test_period(frame):
    dev, test = split_test(frame, "2020-02-15")
    assert dev["target_timestamp"].max() < test["timestamp"].min()


def test_experiment_folds_end_before_test_period():
    config = load_config()
    assert max(end for _, end in config["folds"]) <= config["test_start"]


def test_baselines_use_current_value_and_training_means_only(frame):
    train, target = frame.iloc[:720], frame.iloc[720:].copy()
    before = baseline_predictions(train, target)
    assert np.array_equal(before["persistence"], target["pm2_5"])
    target[TARGET_COL] += 1000
    assert np.array_equal(baseline_predictions(train, target)["hourly_mean"], before["hourly_mean"])
    hour = target["target_timestamp"].iloc[0].tz_convert("Asia/Jakarta").hour
    same = train["target_timestamp"].dt.tz_convert("Asia/Jakarta").dt.hour == hour
    assert before["hourly_mean"][0] == pytest.approx(train.loc[same, TARGET_COL].mean())


def test_skill_sign():
    y = np.array([10.0, 20.0, 30.0])
    result = compare(y, {"persistence": y + 4, "better": y + 2, "worse": y + 6})
    assert result["persistence"]["mae_skill"] == 0
    assert result["better"]["mae_skill"] == pytest.approx(0.5)
    assert result["worse"]["mae_skill"] == pytest.approx(-0.5)


def test_bootstrap_range_contains_known_skill(frame):
    y = frame[TARGET_COL].to_numpy()
    noise = np.random.default_rng(1).normal(0, 1, len(y))
    low, high = bootstrap_skill(y, y + noise, y + 2 * noise, frame["timestamp"], n_boot=200)
    assert low <= 0.5 <= high


def test_conformal_margin_reaches_target_coverage():
    rng = np.random.default_rng(2)
    y = rng.normal(0, 1, 5000)
    low, high = np.full(5000, -0.5), np.full(5000, 0.5)
    margin = conformal_margin(y, low, high, 0.9)
    fresh = rng.normal(0, 1, 5000)
    assert np.mean((fresh >= -0.5 - margin) & (fresh <= 0.5 + margin)) == pytest.approx(
        0.9, abs=0.02
    )


def test_history_features_ignore_the_future(frame):
    observations = frame[["timestamp", "pm2_5"]]
    original = add_history_features(frame, observations).set_index("timestamp")
    t = pd.Timestamp("2020-02-01", tz="UTC")
    changed = observations.copy()
    changed.loc[changed["timestamp"] > t, "pm2_5"] += 500
    updated = add_history_features(frame, changed).set_index("timestamp")
    pd.testing.assert_series_equal(
        original.loc[t, HISTORY_COLUMNS], updated.loc[t, HISTORY_COLUMNS]
    )
    series = observations.set_index("timestamp")["pm2_5"]
    # Target t+3 dibandingkan dengan jam yang sama kemarin, yaitu t-21.
    assert original.loc[t, "pm2_5_same_hour_yesterday"] == series[t - pd.Timedelta(hours=21)]
    assert original.loc[t, "pm2_5_mean_24h"] == pytest.approx(
        series[t - pd.Timedelta(hours=23) : t].mean()
    )


def test_history_missing_values_stay_missing(frame):
    result = add_history_features(frame, frame[["timestamp", "pm2_5"]])
    assert np.isnan(result.loc[0, "pm2_5_lag_24"]) and np.isnan(result.loc[5, "pm2_5_mean_24h"])


def test_feature_set_needs_meaningful_gain():
    assert choose_feature_set({"base": 10.0, "history": 9.95}, 0.01) == "base"
    assert choose_feature_set({"base": 10.0, "history": 9.5}, 0.01) == "history"


def test_real_data_gate_requires_beating_persistence():
    limits = load_thresholds(section="openaq_historical")
    assert limits["mae_max"] == load_thresholds()["mae_max"] == 15.0
    assert check_thresholds({"mae": 9.0, "mae_skill": 0.10}, limits) == []
    assert "mae_skill" in check_thresholds({"mae": 9.0, "mae_skill": 0.04}, limits)[0]
    assert check_thresholds({"mae": 9.0}, limits)  # skill hilang tidak boleh lolos


def test_published_report_matches_versioned_data_and_model():
    report = json.loads((ROOT / "docs/experiments_openaq.json").read_text())
    selected = load_config(ROOT / "configs/model_openaq.yaml")
    pointer = ROOT / "data/processed/features_openaq.csv.dvc"
    assert report["data"]["features_md5"] == get_dvc_md5(pointer)
    assert report["data"]["features_md5"] == selected["selection"]["features_md5"]
    assert report["model"]["feature_set"] == selected["feature_set"]
    assert report["data"]["test_start"] == load_config()["test_start"]
    limits = load_thresholds(section="openaq_historical")
    assert check_thresholds(report["test"]["overall"]["metrics"]["model"], limits) == []
