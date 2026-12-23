"""API inferensi; metadata dan artefak model diambil dari MLflow via HTTP.

`/forecast` melayani model data stasiun. `/predict` melayani model demo dari data simulasi.
"""

import logging
import os
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import mlflow
import pandas as pd
from fastapi import FastAPI, HTTPException
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from pydantic import AwareDatetime, BaseModel, Field, FiniteFloat

from src.data.datasets import get_dataset
from src.features.schema import HORIZON, PROTOCOL
from src.models.openaq import load_config
from src.models.station import ALIAS, DATASET, StationForecaster, config_md5
from src.models.train import verify_data_version

LOGGER = logging.getLogger("uvicorn.error")
TRACKING_URI = os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow-server:5000")
MODEL_NAME = os.environ.get("MODEL_NAME", "pm25-xgboost")
MODEL_URI = f"models:/{MODEL_NAME}@production"
STATION = get_dataset(DATASET)
STATION_WARNING = (
    "Bukan untuk peringatan kesehatan. Model hanya diuji pada stasiun Jakarta Central dan "
    "cenderung memprediksi terlalu rendah saat polusi tinggi."
)


def initialize_model():
    """Registry Compose baru diisi sekali menggunakan pipeline dan snapshot proyek."""
    mlflow.set_tracking_uri(TRACKING_URI)
    client = MlflowClient()
    checksum = verify_data_version("data/processed/features.csv")
    needs_model = False
    try:
        version = client.get_model_version_by_alias(MODEL_NAME, "production")
        needs_model = (
            version.tags.get("data_version_md5") != checksum
            or version.tags.get("evaluation_protocol") != PROTOCOL
        )
    except MlflowException as exc:
        if exc.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        needs_model = True
    if needs_model:
        LOGGER.info(
            "Registry baru/lineage berubah: menyiapkan model dari snapshot DVC terverifikasi."
        )
        run_name = "lk09-compose-bootstrap"
        commands = [
            [
                "src.models.train",
                "--run_name",
                run_name,
                "--n_estimators",
                "200",
                "--learning_rate",
                "0.05",
                "--max_depth",
                "3",
                "--subsample",
                "1.0",
                "--colsample_bytree",
                "1.0",
            ],
            ["src.models.evaluate_model", "--run_name", run_name],
            ["src.models.registry_ops", "register", "--run_name", run_name],
            ["src.models.registry_ops", "promote", "--best", "--stage", "Staging"],
            ["src.models.registry_ops", "promote", "--best", "--stage", "Production"],
        ]
        for script, *args in commands:
            subprocess.run(
                [sys.executable, "-m", script, "--tracking_uri", TRACKING_URI, *args], check=True
            )
        version = client.get_model_version_by_alias(MODEL_NAME, "production")
    # Pin versi agar identitas pada health sama dengan artefak yang dimuat.
    model = mlflow.pyfunc.load_model(f"models:/{MODEL_NAME}/{version.version}")
    LOGGER.info(
        "Model berhasil dimuat dari %s: %s versi %s, run_id=%s",
        TRACKING_URI,
        MODEL_NAME,
        version.version,
        version.run_id,
    )
    return model, version


def initialize_station():
    """Muat model data stasiun; latih sekali bila data atau konfigurasinya berubah."""
    mlflow.set_tracking_uri(TRACKING_URI)
    config = load_config()
    expected = {
        "data_version_md5": verify_data_version(STATION.features),
        "evaluation_protocol": config["protocol"],
        "config_md5": config_md5(),
    }
    try:
        tags = MlflowClient().get_model_version_by_alias(config["model_name"], ALIAS).tags
    except MlflowException as exc:
        if exc.error_code not in ("RESOURCE_DOES_NOT_EXIST", "INVALID_PARAMETER_VALUE"):
            raise
        tags = {}
    if any(tags.get(key) != value for key, value in expected.items()):
        LOGGER.info("Menyiapkan model stasiun dari snapshot DVC terverifikasi.")
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, "-m", "src.models.train_openaq", "--promote"]
            report = str(Path(folder) / "report.json")
            command += ["--run_name", "api-bootstrap", "--report", report]
            subprocess.run(
                command, check=True, env={**os.environ, "MLFLOW_TRACKING_URI": TRACKING_URI}
            )
    station = StationForecaster.load(config["model_name"])
    LOGGER.info("Model stasiun %s versi %s dimuat.", config["model_name"], station.version)
    return config["model_name"], station


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model, app.state.version = initialize_model()
    app.state.station_name, app.state.station = initialize_station()
    schema = app.state.model.metadata.get_input_schema()
    app.state.columns = schema.input_names()
    app.state.types = {field.name: field.type.name for field in schema.inputs}
    yield


app = FastAPI(title="API Prediksi PM2.5 Jakarta", lifespan=lifespan)


class PredictionRequest(BaseModel):
    instances: list[dict[str, FiniteFloat]] = Field(min_length=1)


class Reading(BaseModel):
    timestamp: AwareDatetime = Field(description="Akhir jam pengukuran, dengan zona waktu")
    pm2_5: FiniteFloat = Field(ge=0, lt=STATION.max_valid, description="µg/m³")


class ForecastRequest(BaseModel):
    """Pembacaan per jam sampai sekarang; 25 jam terakhir memberi fitur yang lengkap."""

    readings: list[Reading] = Field(min_length=1, max_length=72)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "tracking_uri": TRACKING_URI,
        "model_uri": MODEL_URI,
        "model_version": app.state.version.version,
        "run_id": app.state.version.run_id,
        "data_source": "simulation",
        "station_model": {
            "name": app.state.station_name,
            "model_version": app.state.station.version,
            "run_id": app.state.station.run_id,
            "data_source": STATION.source,
        },
    }


@app.post("/forecast")
def forecast(payload: ForecastRequest):
    """PM2.5 tiga jam setelah pembacaan terakhir, dari model data stasiun."""
    readings = pd.DataFrame([reading.model_dump() for reading in payload.readings])
    readings["timestamp"] = pd.to_datetime(readings["timestamp"], utc=True)
    try:
        result = app.state.station.forecast(readings)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return {
        **result,
        "unit": "ug/m3",
        "horizon_hours": HORIZON,
        "model": app.state.station_name,
        "model_version": app.state.station.version,
        "data_source": STATION.source,
        "warning": STATION_WARNING,
    }


@app.post("/predict")
def predict(payload: PredictionRequest):
    """Demo dari model data simulasi; bukan prediksi kualitas udara nyata."""
    required = set(app.state.columns)
    for i, row in enumerate(payload.instances):
        if set(row) != required:
            raise HTTPException(
                status_code=422,
                detail={
                    "row": i,
                    "missing": sorted(required - set(row)),
                    "extra": sorted(set(row) - required),
                },
            )
    frame = pd.DataFrame(payload.instances, columns=app.state.columns).astype(float)
    for column, kind in app.state.types.items():
        if kind in ("integer", "long"):
            values = frame[column].tolist()
            if any(not value.is_integer() for value in values):
                raise HTTPException(status_code=422, detail=f"{column} harus bilangan bulat")
            try:
                frame[column] = pd.Series(
                    [int(value) for value in values], dtype="int64" if kind == "long" else "int32"
                )
            except (OverflowError, ValueError):
                raise HTTPException(
                    status_code=422, detail=f"{column} di luar rentang integer"
                ) from None
    predictions = app.state.model.predict(frame)
    return {
        "predictions": [float(value) for value in predictions],
        "unit": "ug/m3",
        "horizon_hours": HORIZON,
        "model_version": app.state.version.version,
        "data_source": "simulation",
    }
