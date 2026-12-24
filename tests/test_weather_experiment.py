from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.features.schema import TARGET_COL
from src.features.weather import WEATHER_COLUMNS
from src.models import weather_experiment as experiment
from src.models.backtest import expanding_folds
from src.models.openaq import load_config

ROOT = Path(__file__).resolve().parents[1]
RULES = load_config(ROOT / "configs/experiment_spikes.yaml")


@pytest.mark.parametrize(
    ("gain", "low", "expected"),
    [(0.03, 0.001, True), (0.029, 0.02, False), (0.05, 0.0, False), (0.05, -0.01, False)],
)
def test_weather_needs_both_registered_conditions(gain, low, expected):
    assert experiment.weather_helps(gain, low, RULES["weather"]) is expected


def test_variants_differ_only_in_weather_columns():
    variants = experiment.weather_variants(RULES["weather"])
    assert list(variants) == ["none", *RULES["weather"]["groups"], "all"]
    assert variants["none"] == []
    assert variants["all"] == WEATHER_COLUMNS


def test_every_variant_is_scored_on_the_same_past_only_rows():
    rng = np.random.default_rng(0)
    timestamp = pd.Series(pd.date_range("2020-01-01", periods=2400, freq="h", tz="UTC"))
    signal = rng.uniform(5, 80, 2400)
    dev = pd.DataFrame(
        {
            "timestamp": timestamp,
            "target_timestamp": timestamp + pd.Timedelta(hours=3),
            "pm2_5": rng.uniform(5, 80, 2400),
            "signal": signal,
            TARGET_COL: signal,
        }
    )
    folds = expanding_folds(dev, [["2020-02-01", "2020-03-01"], ["2020-03-01", "2020-04-01"]])
    variants = {"none": [], "all": ["signal"]}
    params = {"n_estimators": 60, "max_depth": 4}
    forecasts = experiment.validation_forecasts(dev, folds, ["pm2_5"], variants, params, 42)
    assert len(forecasts) == sum(len(valid) for _, valid in folds)

    report = experiment.evaluate(forecasts, variants, RULES, n_boot=100)
    assert report["decision"]["weather_helps"] is True
    assert report["variants"]["all"]["mae"] < report["variants"]["none"]["mae"]
    assert report["variants"]["all"]["mae_improvement"]["low"] > 0

    changed = dev.copy()
    changed.loc[changed["timestamp"] >= "2020-02-01", TARGET_COL] = 500.0
    again = experiment.validation_forecasts(changed, folds, ["pm2_5"], variants, params, 42)
    first = forecasts["fold"] == 1
    pd.testing.assert_frame_equal(
        forecasts.loc[first, ["none", "all"]], again.loc[first, ["none", "all"]]
    )
