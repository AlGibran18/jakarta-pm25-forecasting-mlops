import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.datasets import get_dataset
from src.data.ingest_openaq import STATIONS
from src.features.schema import TARGET_COL
from src.models import second_station
from src.models.openaq import load_config
from src.models.train import verify_data_version

ROOT = Path(__file__).resolve().parents[1]
RULES = load_config(ROOT / "configs/experiment_second_station.yaml")


def make_frame(start, periods, seed):
    rng = np.random.default_rng(seed)
    timestamp = pd.date_range(start, periods=periods, freq="h", tz="UTC")
    now = rng.uniform(5, 80, periods)
    return pd.DataFrame(
        {
            "timestamp": timestamp,
            "hour": timestamp.tz_convert("Asia/Jakarta").hour,
            "target_timestamp": timestamp + pd.Timedelta(hours=3),
            "pm2_5": now,
            TARGET_COL: np.clip(now + rng.normal(0, 20, periods), 0, None),
        }
    )


def run(noise):
    test = make_frame("2025-03-01", 24 * 7 * 14, seed=1)
    dev = make_frame("2021-01-01", 24 * 30, seed=2)
    rng = np.random.default_rng(3)
    y = test[TARGET_COL].to_numpy()

    def forecasts(scale):
        prediction = np.clip(y + rng.normal(0, scale, len(y)), 0, None)
        return prediction, prediction - 30, prediction + 30

    named = {name: forecasts(noise if name == "current" else 10) for name in RULES["variants"]}
    development = {name: dev for name in named}
    return second_station.evaluate_station(test, development, named, RULES, [55, 44.8], 6, 42)


def test_every_variant_stops_before_the_test_period():
    config = load_config(ROOT / "configs/experiment_openaq.yaml")
    assert RULES["variants"]["current"] == [config["dataset"]]
    assert RULES["station"] in STATIONS and set(STATIONS) >= {
        source for sources in RULES["variants"].values() for source in sources
    }
    assert RULES["unseen_from"] > config["test_start"]


def test_transfer_depends_only_on_the_current_model():
    good, bad = run(noise=5), run(noise=60)
    assert good["transfers"] is True
    assert bad["transfers"] is False
    low, _ = bad["variants"]["south"]["mae_skill_95ci"]
    assert low > 0, "varian lain yang baik tidak boleh mengubah keputusan"
    assert bad["variants"]["south"]["mae_gain_over_current_95ci"][0] > 0


def test_unseen_period_contains_only_later_hours():
    values = run(noise=5)["variants"]["current"]
    start = pd.Timestamp(RULES["unseen_from"], tz="UTC")
    hours = make_frame("2025-03-01", 24 * 7 * 14, seed=1)["timestamp"]
    assert values["unseen"]["overall"]["rows"] == (hours >= start).sum()
    assert [alarm["threshold"] for alarm in values["spikes"]] == [55, 44.8]


def test_isolated_error_code_is_missing_at_the_south_station():
    raw = pd.read_csv(ROOT / get_dataset("openaq_jakarta_south").raw)
    valid = raw.loc[raw["pm2_5"] < get_dataset("openaq_jakarta_south").max_valid, "pm2_5"]
    assert (raw["pm2_5"] >= 551).sum() == 1
    assert valid.max() == pytest.approx(238)


def test_published_report_matches_the_versioned_data_and_rule():
    report = json.loads((ROOT / second_station.REPORT_FILE).read_text())
    for name, md5 in report["data"].items():
        dataset = get_dataset(name)
        assert verify_data_version(ROOT / dataset.raw) == md5["raw_md5"]
        assert verify_data_version(ROOT / dataset.features) == md5["features_md5"]
    low, _ = report["variants"]["current"]["mae_skill_95ci"]
    assert report["transfers"] is (low > RULES["min_skill_ci_low"])
