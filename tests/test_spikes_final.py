import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.features.schema import TARGET_COL
from src.models import spikes_final
from src.models.openaq import load_config
from src.models.spikes import round_floats

ROOT = Path(__file__).resolve().parents[1]
FINAL = load_config(ROOT / "configs/experiment_spikes_final.yaml")


def test_frozen_thresholds_come_from_validation():
    alarm = load_config(ROOT / "configs/alarm_openaq.yaml")
    weather = json.loads((ROOT / "docs/experiments_weather.json").read_text())["variants"]
    assert FINAL["variants"]["none"]["threshold"] == alarm["threshold"]
    for name, rule in FINAL["variants"].items():
        exact = weather[name]["at_target_recall"]["threshold"]
        assert 0 <= exact - rule["threshold"] < 0.1


def test_final_period_starts_where_validation_ends():
    assert FINAL["period"][0] == load_config()["test_start"] == load_config()["folds"][-1][1]


def test_final_report_uses_fixed_thresholds_and_handles_years_without_spikes():
    rng = np.random.default_rng(0)
    n = 24 * 7 * 60
    timestamp = pd.date_range("2022-06-01", periods=n, freq="h", tz="UTC")
    local_year = timestamp.tz_convert("Asia/Jakarta").year
    y = np.where((rng.random(n) < 0.2) & (local_year == 2022), 70.0, 20.0)
    forecasts = pd.DataFrame({"timestamp": timestamp, "pm2_5": rng.uniform(5, 80, n)})
    forecasts[TARGET_COL] = y
    forecasts["none"] = 20 + (y - 20) * 0.5 + rng.normal(0, 15, n)
    forecasts["all"] = 20 + (y - 20) * 0.5 + rng.normal(0, 5, n)
    result = spikes_final.evaluate(forecasts, FINAL, 6, n_boot=200)
    assert result["rows"] == (forecasts["pm2_5"] < 55).sum()
    assert result["weather_effect"]["holds"] is True
    assert result["weather_effect"]["mae_improvement"]["low"] > 0
    for name, rule in FINAL["variants"].items():
        assert result["variants"][name]["alarm"]["threshold"] == rule["threshold"]
        assert result["variants"][name]["by_year"]["2023"]["average_precision"] is None
        assert result["variants"][name]["by_year"]["2023"]["alarm"]["recall"] is None
    json.dumps(round_floats(result), allow_nan=False)

    swapped = forecasts.rename(columns={"none": "all", "all": "none"})
    assert spikes_final.evaluate(swapped, FINAL, 6, n_boot=200)["weather_effect"]["holds"] is False


def test_published_final_report_follows_the_frozen_setup():
    report = json.loads((ROOT / "docs/experiments_spikes_final.json").read_text())
    weather = json.loads((ROOT / "docs/experiments_weather.json").read_text())
    effect = report["weather_effect"]
    assert effect["holds"] is (effect["low"] > FINAL["min_gain_ci_low"])
    assert report["data"] == weather["data"]
    for name, rule in FINAL["variants"].items():
        assert report["variants"][name]["alarm"]["threshold"] == rule["threshold"]
