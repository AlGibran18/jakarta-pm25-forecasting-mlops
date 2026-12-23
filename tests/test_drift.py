import numpy as np
import pandas as pd
import pytest

from src.monitoring.compare_sources import compare_sources
from src.monitoring.drift import (
    drift_report,
    ks_statistic,
    population_stability_index,
    seasonal_reference,
)

CONFIG = {"bins": 10, "psi_warning": 0.1, "psi_alert": 0.25}


@pytest.fixture
def rng():
    return np.random.default_rng(0)


def test_same_distribution_is_stable_and_shift_is_detected(rng):
    reference = rng.normal(30, 8, 3000)
    assert population_stability_index(reference, rng.normal(30, 8, 720)) < 0.1
    assert population_stability_index(reference, rng.normal(45, 8, 720)) > 0.25


def test_ks_bounds(rng):
    values = rng.normal(30, 8, 500)
    assert ks_statistic(values, values) == 0
    assert ks_statistic(values, values + 1000) == 1


def test_values_outside_reference_range_are_counted(rng):
    reference = rng.uniform(0, 10, 1000)
    assert np.isfinite(population_stability_index(reference, np.full(100, 999.0)))
    assert population_stability_index(reference, np.full(100, 999.0)) > 0.25


def test_too_little_data_is_an_error_not_stable():
    with pytest.raises(ValueError, match="minimal"):
        population_stability_index(np.arange(100.0), np.full(100, np.nan))


def test_report_marks_only_shifted_feature(rng):
    reference = pd.DataFrame({"a": rng.normal(0, 1, 2000), "b": rng.normal(0, 1, 2000)})
    current = pd.DataFrame({"a": rng.normal(0, 1, 720), "b": rng.normal(3, 1, 720)})
    report = drift_report(reference, current, ["a", "b"], CONFIG)
    assert report["drifted"] == ["b"]
    assert report["features"]["a"]["level"] == "stable"


def test_reference_uses_same_season_of_past_years_only():
    df = pd.DataFrame({"timestamp": pd.date_range("2024-01-01", "2026-06-30", freq="h", tz="UTC")})
    start, end = pd.Timestamp("2026-06-01", tz="UTC"), pd.Timestamp("2026-06-30", tz="UTC")
    reference = seasonal_reference(df, start, end, 45)
    assert set(reference["timestamp"].dt.year) == {2024, 2025}
    assert set(reference["timestamp"].dt.month) <= {5, 6, 7}
    assert reference["timestamp"].max() < start


def test_source_comparison_uses_matching_hours():
    timestamp = pd.date_range("2024-01-01", periods=1000, freq="h", tz="UTC")
    station = pd.DataFrame({"timestamp": timestamp, "pm2_5": np.arange(1000.0)})
    station.loc[:99, "pm2_5"] = np.nan
    estimate = pd.DataFrame({"timestamp": timestamp, "pm2_5": np.arange(1000.0) + 5})
    result = compare_sources(station, estimate)["overall"]
    assert result["hours"] == 900
    assert result["bias"] == result["mae"] == 5
    assert result["correlation"] == 1
    with pytest.raises(ValueError, match="minimal"):
        compare_sources(station.tail(10), estimate)
