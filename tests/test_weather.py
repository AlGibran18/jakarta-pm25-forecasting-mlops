import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.data import ingest_weather
from src.features.weather import (
    WEATHER_COLUMNS,
    WEATHER_GROUPS,
    add_weather_features,
    weather_features,
)
from src.models.openaq import load_config, load_experiment_frame

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ingest_weather.load_weather_config()


@pytest.fixture(scope="module")
def weather():
    return ingest_weather.load_weather()


@pytest.fixture
def small():
    """Dua hari cuaca buatan dengan konfigurasi yang sesuai."""
    config = {**CONFIG, "start": "2020-01-01", "end": "2020-01-02", "known_gaps": {}}
    rng = np.random.default_rng(0)
    data = {name: rng.uniform(r["min"], r["max"], 48) for name, r in CONFIG["variables"].items()}
    return config, pd.DataFrame(
        {"timestamp": ingest_weather.expected_hours(config), **data, "source": config["source"]}
    )


def test_dataset_matches_dvc_and_contract(weather):
    path = ROOT / CONFIG["raw"]
    pointer = yaml.safe_load(Path(f"{path}.dvc").read_text())["outs"][0]
    assert hashlib.md5(path.read_bytes()).hexdigest() == pointer["md5"]
    assert len(weather) == 73800


def test_weather_hours_are_utc(weather):
    """Suhu Jakarta memuncak siang hari WIB; zona waktu yang salah akan menggesernya."""
    hour = weather["timestamp"].dt.tz_convert("Asia/Jakarta").dt.hour
    assert 11 <= weather.groupby(hour)["temperature_2m"].mean().idxmax() <= 15


def test_weather_covers_every_forecast_hour(weather):
    df, _ = load_experiment_frame("openaq_historical")
    result = add_weather_features(df, weather)
    assert len(result) == len(df)
    complete = [c for c in WEATHER_COLUMNS if c != "boundary_layer_height"]
    assert result[complete].notna().all().all()
    # Celah tinggi lapisan batas ada pada 2024, jadi periode validasi harus lengkap.
    assert result.loc[result["timestamp"] < "2024-01-01", WEATHER_COLUMNS].notna().all().all()


@pytest.mark.parametrize("position", [30, 40, 46])
def test_features_ignore_weather_after_forecast_hour(small, position):
    _, weather = small
    variables = list(CONFIG["variables"])
    changed = weather.copy()
    changed.loc[changed.index > position, variables] = 1.0
    before, after = weather_features(weather), weather_features(changed)
    pd.testing.assert_frame_equal(before.iloc[: position + 1], after.iloc[: position + 1])
    assert not before.iloc[position + 1 :].equals(after.iloc[position + 1 :])


def test_features_use_the_forecast_hour_itself(small):
    _, weather = small
    df = pd.DataFrame({"timestamp": weather["timestamp"].iloc[[30, 25]]})
    result = add_weather_features(df, weather)
    assert list(result["temperature"]) == list(weather["temperature_2m"].iloc[[30, 25]])
    assert result["rain_3h"].iloc[0] == pytest.approx(
        weather["precipitation"].iloc[28:31].sum(), abs=0.05
    )
    assert result["rain_24h"].iloc[0] == pytest.approx(
        weather["precipitation"].iloc[7:31].sum(), abs=0.05
    )


@pytest.mark.parametrize(
    ("direction", "u", "v"), [(0, 0, -10), (90, -10, 0), (180, 0, 10), (270, 10, 0)]
)
def test_wind_components_point_where_the_wind_blows(small, direction, u, v):
    _, weather = small
    weather["wind_speed_10m"], weather["wind_direction_10m"] = 10.0, direction
    row = weather_features(weather).iloc[0]
    assert (row["wind_u"], row["wind_v"]) == (pytest.approx(u), pytest.approx(v))


def test_incomplete_weather_rejected(small):
    config, weather = small
    ingest_weather.validate_weather(weather, config)
    with pytest.raises(ValueError, match="lengkap"):
        ingest_weather.validate_weather(weather.drop(index=5), config)
    with pytest.raises(ValueError, match="tanpa celah"):
        weather_features(weather.drop(index=5))
    with pytest.raises(ValueError, match="di luar periode"):
        add_weather_features(
            pd.DataFrame({"timestamp": pd.to_datetime(["2021-01-01"], utc=True)}), weather
        )


def test_bad_values_and_unexplained_gaps_rejected(small):
    config, weather = small
    with pytest.raises(ValueError, match="temperature_2m: nilai di luar"):
        ingest_weather.validate_weather(weather.assign(temperature_2m=300.0), config)
    weather.loc[3, "precipitation"] = np.nan
    with pytest.raises(ValueError, match="precipitation: ada jam kosong"):
        ingest_weather.validate_weather(weather, config)
    config["known_gaps"] = {"precipitation": ["2020-01-01T03:00Z", "2020-01-01T03:00Z"]}
    ingest_weather.validate_weather(weather, config)
    with pytest.raises(ValueError, match="Sumber"):
        ingest_weather.validate_weather(weather.assign(source="simulation"), config)


def test_fetch_locks_model_and_joins_years(monkeypatch, small):
    config, _ = small
    config = {**config, "start": "2020-12-31", "end": "2021-01-01"}
    requests = []

    def fake(url, params, label):
        requests.append(params)
        hours = pd.date_range(params["start_date"], periods=24, freq="h")
        return {
            "hourly": {
                "time": [f"{h:%Y-%m-%dT%H:%M}" for h in hours],
                **{name: [rule["max"]] * 24 for name, rule in config["variables"].items()},
            },
            "hourly_units": {name: rule["unit"] for name, rule in config["variables"].items()},
        }

    monkeypatch.setattr(ingest_weather, "get_json", fake)
    assert len(ingest_weather.fetch_weather(config)) == 48
    assert [(r["start_date"], r["end_date"]) for r in requests] == [
        ("2020-12-31", "2020-12-31"),
        ("2021-01-01", "2021-01-01"),
    ]
    assert {(r["models"], r["timezone"]) for r in requests} == {("era5", "GMT")}


def test_unexpected_unit_rejected(small):
    config, _ = small
    response = {
        "hourly": {name: [] for name in config["variables"]},
        "hourly_units": {**{n: r["unit"] for n, r in config["variables"].items()}},
    }
    response["hourly_units"]["wind_speed_10m"] = "m/s"
    with pytest.raises(ValueError, match="Satuan wind_speed_10m"):
        ingest_weather.parse_weather(response, config)


def test_groups_and_model_follow_registered_rules():
    rules = load_config(ROOT / "configs/experiment_spikes.yaml")["weather"]
    assert list(WEATHER_GROUPS) == rules["groups"]
    assert CONFIG["model"] == rules["source"]
