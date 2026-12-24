import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score

from src.features.schema import TARGET_COL
from src.models import spikes
from src.models.backtest import (
    alarm_report,
    average_precision,
    bootstrap_average_precision_gain,
    expanding_folds,
    spike_episodes,
    spike_rows,
    threshold_for_recall,
)
from src.models.openaq import load_config

ROOT = Path(__file__).resolve().parents[1]
RULES = load_config(ROOT / "configs/experiment_spikes.yaml")


@pytest.fixture
def scores():
    """Enam lipatan buatan: `forecast` informatif, dua skor lain hanya derau."""
    rng = np.random.default_rng(0)
    n = 24 * 7 * 24
    spike = rng.random(n) < 0.15
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2019-01-01", periods=n, freq="h", tz="UTC"),
            "fold": np.repeat(np.arange(1, 7), n // 6),
            "spike": spike,
            "forecast": 30 + 15 * spike + rng.normal(0, 5, n),
            "classifier": rng.random(n),
            "current_value": rng.integers(5, 55, n).astype(float),
        }
    )


def test_spike_starts_below_limit_and_ends_at_or_above_it():
    df = pd.DataFrame({"pm2_5": [54.9, 55, 20, 54], TARGET_COL: [55, 90, 54.9, 80]})
    rows, spike = spike_rows(df)
    assert list(rows.index) == [0, 2, 3]
    assert list(spike) == [True, False, True]


def test_average_precision_matches_sklearn_including_ties():
    rng = np.random.default_rng(1)
    y = rng.random(500) < 0.2
    for score in (rng.random(500), rng.integers(0, 6, 500)):
        assert average_precision(y, score) == pytest.approx(average_precision_score(y, score))


def test_metrics_without_spikes_are_undefined_not_zero():
    y, alarm = np.zeros(4, dtype=bool), np.array([True, False, False, False])
    times = pd.date_range("2020-01-01", periods=4, freq="h", tz="UTC")
    assert math.isnan(average_precision(y, np.arange(4)))
    report = alarm_report(y, alarm, spike_episodes(y, times, 6))
    assert report["recall"] is None and report["precision"] == 0
    assert report["episodes"] == report["episodes_caught"] == 0
    with pytest.raises(ValueError, match="Tidak ada lonjakan"):
        threshold_for_recall(y, np.arange(4), 0.5)


def test_precision_is_undefined_without_alarms():
    y = np.array([True, False])
    assert alarm_report(y, [False, False], np.array([0, -1]))["precision"] is None


def test_threshold_catches_at_least_the_requested_share():
    y = np.array([True, True, True, False, True])
    score = np.array([10.0, 40.0, 30.0, 99.0, 20.0])
    assert threshold_for_recall(y, score, 0.5) == 30
    assert threshold_for_recall(y, score, 0.51) == 20


def test_new_episode_needs_more_than_the_gap():
    times = pd.to_datetime(
        ["2020-01-01 00:00", "2020-01-01 06:00", "2020-01-01 07:00", "2020-01-01 13:00"], utc=True
    )
    y = np.array([True, True, False, True])
    assert list(spike_episodes(y, times, 6)) == [0, 0, -1, 1]
    report = alarm_report(y, [False, True, True, False], spike_episodes(y, times, 6))
    assert (report["episodes"], report["episodes_caught"], report["caught"]) == (2, 1, 1)
    with pytest.raises(ValueError, match="berurutan"):
        spike_episodes(y, times[::-1], 6)


def test_bootstrap_gain_separates_real_gain_from_no_gain(scores):
    args = (scores["timestamp"], 200)
    gain, low, high = bootstrap_average_precision_gain(
        scores["spike"], scores["forecast"], scores["classifier"], *args
    )
    assert 0 < low <= gain <= high
    same = bootstrap_average_precision_gain(
        scores["spike"], scores["forecast"], scores["forecast"], *args
    )
    assert same == (0, 0, 0)


def test_forward_threshold_ignores_the_fold_it_is_tested_on(scores):
    episodes = spike_episodes(scores["spike"], scores["timestamp"], 6)
    before = spikes.forward_check(scores, episodes, 0.5)
    changed = scores.copy()
    changed.loc[changed["fold"] == 6, "forecast"] += 100
    after = spikes.forward_check(changed, episodes, 0.5)
    assert [row["threshold"] for row in after] == [row["threshold"] for row in before]
    assert after[-1]["alarms"] > before[-1]["alarms"]


def test_scores_do_not_depend_on_later_data():
    rng = np.random.default_rng(2)
    timestamp = pd.Series(pd.date_range("2020-01-01", periods=2400, freq="h", tz="UTC"))
    dev = pd.DataFrame(
        {
            "timestamp": timestamp,
            "target_timestamp": timestamp + pd.Timedelta(hours=3),
            "pm2_5": rng.uniform(5, 80, 2400),
            TARGET_COL: rng.uniform(5, 80, 2400),
        }
    )
    dates = [["2020-02-01", "2020-03-01"], ["2020-03-01", "2020-04-01"]]
    small = {"n_estimators": 5, "max_depth": 2}

    def first_fold(frame):
        folds = expanding_folds(frame, dates)
        scores = spikes.score_validation(frame, folds, ["pm2_5"], small, small, 42)
        assert (scores["current_value"] < 55).all()
        return scores[scores["fold"] == 1].drop(columns="spike")

    changed = dev.copy()
    changed.loc[changed["timestamp"] >= "2020-02-01", TARGET_COL] = 500.0
    pd.testing.assert_frame_equal(first_fold(dev), first_fold(changed))


def test_report_ranks_the_informative_score_first(scores):
    report = spikes.evaluate(scores, RULES, n_boot=100)
    values = {name: m["average_precision"] for name, m in report["methods"].items()}
    assert max(values, key=lambda name: values[name]) == "forecast"
    assert report["methods"]["classifier"]["gain_over_forecast"]["high"] < 0
    assert report["forecast_alarm"]["chosen"]["recall"] >= RULES["target_recall"]
    json.dumps(spikes.round_floats(report), allow_nan=False)


def test_weather_rules_stay_as_registered():
    """Syarat ini dikunci sebelum data cuaca diuji; mengubahnya berarti eksperimen baru."""
    weather = RULES["weather"]
    assert (weather["metric"], weather["min_gain"], weather["min_gain_ci_low"]) == (
        "average_precision",
        0.03,
        0.0,
    )
    assert (weather["source"], weather["latest_hour"], weather["decision_set"]) == (
        "era5",
        0,
        "all",
    )


def test_published_alarm_matches_report_and_uses_validation_only():
    report = json.loads((ROOT / "docs/experiments_spikes.json").read_text())
    alarm = load_config(ROOT / "configs/alarm_openaq.yaml")
    selected = load_config(ROOT / "configs/model_openaq.yaml")["selection"]
    assert alarm["threshold"] == report["forecast_alarm"]["chosen"]["threshold"]
    assert report["period"] == alarm["selection"]["period"] == "validation 2019-2021"
    assert report["data"]["features_md5"] == selected["features_md5"]
