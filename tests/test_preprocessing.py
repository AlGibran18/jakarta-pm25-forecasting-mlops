import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_series_equal

from src.data.datasets import get_dataset
from src.features.preprocess import build_features, clean_observations
from src.features.schema import FEATURE_COLUMNS, TARGET_COL, feature_columns


@pytest.fixture
def raw():
    n = 24
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-09-01", periods=n, freq="h", tz="UTC"),
            **{c: np.arange(n, dtype=float) + 1 for c in ["pm2_5", "pm10", "no2", "so2", "co"]},
            "source": "simulation",
        }
    )


def test_wib_and_exact_horizon(raw):
    df = build_features(raw)
    row = df.iloc[0]
    assert row.timestamp.hour == 6 and row.hour == 13
    assert row.pm2_5_lag_6 == 1 and row[TARGET_COL] == 10
    assert row.target_timestamp - row.timestamp == pd.Timedelta(hours=3)


def test_gaps_use_hour_grid_and_labels_remain_observed(raw):
    df = build_features(raw.drop(index=8)).set_index("timestamp")
    at_gap = pd.Timestamp("2026-09-01T08:00:00Z")
    assert df.loc[at_gap, "pm2_5"] == 8  # masa lalu, bukan nilai setelah gap
    assert df.loc[at_gap, TARGET_COL] == 12
    assert at_gap - pd.Timedelta(hours=3) not in df.index  # label yang hilang tidak diimputasi


def test_future_changes_do_not_change_present_features(raw):
    original = build_features(raw).set_index("timestamp")
    changed = raw.copy()
    changed.loc[changed.index > 12, "pm2_5"] += 100
    updated = build_features(changed).set_index("timestamp")
    t = pd.Timestamp("2026-09-01T12:00:00Z")
    assert_series_equal(original.loc[t, FEATURE_COLUMNS], updated.loc[t, FEATURE_COLUMNS])


def test_duplicate_timestamp_rejected(raw):
    with pytest.raises(ValueError, match="duplikat"):
        build_features(pd.concat([raw, raw.iloc[:1]]))


def test_mixed_provenance_rejected(raw):
    raw.loc[0, "source"] = "owm_live"
    with pytest.raises(ValueError, match="sumber"):
        build_features(raw)


@pytest.fixture
def station():
    """Data stasiun: hanya PM2.5, dengan kode galat seperti di arsip OpenAQ."""
    n = 24
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2020-01-01", periods=n, freq="h", tz="UTC"),
            "pm2_5": np.arange(n, dtype=float) + 1,
            "source": "openaq_historical",
        }
    )


def test_error_codes_become_missing_not_values(station):
    station.loc[[3, 4, 5], "pm2_5"] = [-999, 985, -1]
    cleaned, report = clean_observations(station, get_dataset("openaq_historical"))
    assert cleaned["pm2_5"].isna().sum() == 3 and cleaned["pm2_5"].max() == 24
    assert report == {
        "rows": 24,
        "exact_duplicates": 0,
        "negative": 2,
        "above_max": 1,
        "valid_hours": 21,
    }


def test_exact_duplicates_dropped_but_conflicts_rejected(station):
    dataset = get_dataset("openaq_historical")
    repeated = pd.concat([station, station.iloc[:2]])
    cleaned, report = clean_observations(repeated, dataset)
    assert len(cleaned) == 24 and report["exact_duplicates"] == 2
    conflict = station.iloc[:1].assign(pm2_5=99.0)
    with pytest.raises(ValueError, match="duplikat"):
        clean_observations(pd.concat([station, conflict]), dataset)


def test_simulation_still_rejects_negative_values(raw):
    raw.loc[0, "pm10"] = -1
    with pytest.raises(ValueError, match="negatif"):
        clean_observations(raw, get_dataset("simulation"))


@pytest.mark.parametrize("name", ["simulation", "openaq_historical"])
def test_infinite_value_rejected(raw, station, name):
    data = raw if name == "simulation" else station
    data.loc[0, "pm2_5"] = np.inf
    with pytest.raises(ValueError, match="infinite"):
        clean_observations(data, get_dataset(name))


def test_wrong_source_rejected_for_dataset(raw):
    with pytest.raises(ValueError, match="Sumber"):
        clean_observations(raw, get_dataset("openaq_historical"))


def test_pm25_only_features_and_long_gap_not_filled(station):
    station.loc[10:13, "pm2_5"] = -999
    cleaned, _ = clean_observations(station, get_dataset("openaq_historical"))
    df = build_features(cleaned, ["pm2_5"]).set_index("timestamp")
    columns = feature_columns(["pm2_5"])
    assert len(columns) == 10 and set(columns) <= set(df)
    assert not {"pm10", "no2_lag_1"} & set(df)
    start = pd.Timestamp("2020-01-01", tz="UTC")
    # Jam 10-11 boleh diisi dari jam 9; jam 12-13 tetap hilang beserta window yang memuatnya.
    assert df.loc[start + pd.Timedelta(hours=11), "pm2_5"] == 10
    assert not any(start + pd.Timedelta(hours=h) in df.index for h in range(12, 20))
    # Target pada jam 10-13 tidak pernah diisi.
    assert not any(start + pd.Timedelta(hours=h - 3) in df.index for h in range(10, 14))
