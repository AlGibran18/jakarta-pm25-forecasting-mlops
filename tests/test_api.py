"""Kontrak HTTP inferensi: input lengkap, fitur kurang, dan nilai non-finite."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api import app as serving
from src.models.station import features_from_readings


class Model:
    metadata = SimpleNamespace(
        get_input_schema=lambda: SimpleNamespace(
            input_names=lambda: ["pm2_5"],
            inputs=[SimpleNamespace(name="pm2_5", type=SimpleNamespace(name="double"))],
        )
    )

    def predict(self, frame):
        if "hour" in frame:
            assert str(frame["hour"].dtype) == "int64"
        return np.array([12.5] * len(frame))


class Station:
    version, run_id = "7", "station-run"

    def forecast(self, readings):
        row = features_from_readings(readings)
        when = row["timestamp"].iloc[0] + pd.Timedelta(hours=3)
        return {"forecast_for": when, "pm2_5": 20.0, "interval_90": [5.0, 40.0]}


@pytest.fixture
def client(monkeypatch):
    version = SimpleNamespace(version="1", run_id="test-run")
    monkeypatch.setattr(serving, "initialize_model", lambda: (Model(), version))
    monkeypatch.setattr(serving, "initialize_station", lambda: ("pm25-openaq", Station()))
    with TestClient(serving.app) as client:
        yield client


def test_predict_returns_model_output(client):
    response = client.post("/predict", json={"instances": [{"pm2_5": 35.0}]})
    assert response.status_code == 200
    assert response.json() == {
        "predictions": [12.5],
        "unit": "ug/m3",
        "horizon_hours": 3,
        "model_version": "1",
        "data_source": "simulation",
    }


def test_missing_feature_rejected(client):
    response = client.post("/predict", json={"instances": [{}]})
    assert response.status_code == 422
    assert response.json()["detail"]["missing"] == ["pm2_5"]


def test_empty_batch_and_non_finite_rejected(client):
    assert client.post("/predict", json={"instances": []}).status_code == 422
    assert client.post("/predict", json={"instances": [{"pm2_5": "NaN"}]}).status_code == 422


def test_integer_signature_is_preserved(client):
    client.app.state.columns = ["pm2_5", "hour"]
    client.app.state.types = {"pm2_5": "double", "hour": "long"}
    assert (
        client.post("/predict", json={"instances": [{"pm2_5": 35, "hour": 8.0}]}).status_code == 200
    )
    assert (
        client.post("/predict", json={"instances": [{"pm2_5": 35, "hour": 8.5}]}).status_code == 422
    )


def readings(hours=25, drop=()):
    """Pembacaan per jam yang berakhir 9 April 2025 12.00 UTC; `drop` = jam sebelum akhir."""
    end = pd.Timestamp("2025-04-09T12:00:00Z")
    return [
        {"timestamp": (end - pd.Timedelta(hours=h)).isoformat(), "pm2_5": 30.0 + h}
        for h in range(hours)
        if h not in drop
    ]


def send(client, rows):
    return client.post("/forecast", json={"readings": rows})


def test_forecast_reports_time_source_and_warning(client):
    response = send(client, readings())
    assert response.status_code == 200
    body = response.json()
    assert pd.Timestamp(body["forecast_for"]) == pd.Timestamp("2025-04-09T15:00:00Z")
    assert body["interval_90"] == [5.0, 40.0]
    assert (body["model"], body["model_version"]) == ("pm25-openaq", "7")
    assert body["data_source"] == "openaq_historical" and "peringatan" in body["warning"]


def test_health_separates_demo_and_station_models(client):
    body = client.get("/health").json()
    assert body["data_source"] == "simulation"
    assert body["station_model"]["data_source"] == "openaq_historical"


def test_forecast_accepts_other_time_zones_and_order(client):
    rows = readings()
    rows[0]["timestamp"] = "2025-04-09T19:00:00+07:00"
    body = send(client, rows[::-1]).json()
    assert pd.Timestamp(body["forecast_for"]) == pd.Timestamp("2025-04-09T15:00:00Z")


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (readings(drop=(2, 3, 4)), "berlubang"),
        (readings(hours=10), "minimal 12"),
        ([*readings(), readings()[0]], "duplikat"),
        ([*readings(), {"timestamp": "2025-04-08T01:30:00Z", "pm2_5": 5}], "grid per jam"),
    ],
)
def test_forecast_explains_unusable_readings(client, rows, message):
    response = send(client, rows)
    assert response.status_code == 422 and message in response.json()["detail"]


@pytest.mark.parametrize(
    "bad",
    [
        {"pm2_5": -999},
        {"pm2_5": 985},
        {"pm2_5": "NaN"},
        {"timestamp": "2025-04-09T12:00:00"},  # tanpa zona waktu
    ],
)
def test_forecast_rejects_error_codes_and_naive_time(client, bad):
    rows = readings()
    rows[0].update(bad)
    assert send(client, rows).status_code == 422


def test_documented_sample_is_accepted(client):
    sample = json.loads(Path("samples/forecast_request.json").read_text())
    body = client.post("/forecast", json=sample).json()
    assert pd.Timestamp(body["forecast_for"]) == pd.Timestamp("2025-04-09T17:00:00Z")
