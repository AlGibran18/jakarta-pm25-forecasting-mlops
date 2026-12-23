"""Prediksi model data stasiun langsung dari pembacaan PM2.5 per jam.

Fitur dihitung oleh kode yang sama dengan pelatihan, sehingga hasil API sama dengan evaluasi.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import mlflow.xgboost
import pandas as pd
from mlflow import MlflowClient
from xgboost import XGBRegressor

from src.data.datasets import get_dataset
from src.features.history import add_history_features
from src.features.preprocess import hourly_features
from src.features.schema import HORIZON, feature_columns
from src.models.openaq import EXPERIMENT_FILE, MODEL_FILE, predict_interval, predict_point

DATASET = "openaq_historical"
ALIAS = "production"
MIN_READINGS = 12  # sama dengan syarat rata-rata 24 jam pada fitur riwayat


def config_md5():
    """Sidik konfigurasi, agar perubahan fitur atau parameter memicu pelatihan ulang."""
    content = b"".join(Path(path).read_bytes() for path in (EXPERIMENT_FILE, MODEL_FILE))
    return hashlib.md5(content).hexdigest()


def features_from_readings(readings: pd.DataFrame) -> pd.DataFrame:
    """Satu baris fitur untuk jam terakhir. `readings` berisi `timestamp` (UTC) dan `pm2_5`."""
    dataset = get_dataset(DATASET)
    observations = readings.assign(source=dataset.source).sort_values("timestamp")
    row = hourly_features(observations, dataset.pollutants).tail(1)
    if row[feature_columns(dataset.pollutants)].isna().any(axis=None):
        raise ValueError("Pembacaan 6 jam terakhir terlalu berlubang; celah maksimal 2 jam")
    latest = row["timestamp"].iloc[0]
    if (observations["timestamp"] > latest - pd.Timedelta(hours=24)).sum() < MIN_READINGS:
        raise ValueError(f"Perlu minimal {MIN_READINGS} pembacaan dalam 24 jam terakhir")
    return add_history_features(row, observations)


@dataclass
class StationForecaster:
    point: XGBRegressor
    interval: XGBRegressor
    margin: float
    version: str
    run_id: str

    @classmethod
    def load(cls, model_name: str) -> "StationForecaster":
        """Kedua model berasal dari run yang sama dengan versi `production`."""
        version = MlflowClient().get_model_version_by_alias(model_name, ALIAS)
        return cls(
            point=mlflow.xgboost.load_model(f"models:/{model_name}/{version.version}"),
            interval=mlflow.xgboost.load_model(f"runs:/{version.run_id}/interval_model"),
            margin=float(version.tags["interval_margin"]),
            version=str(version.version),
            run_id=version.run_id,
        )

    def forecast(self, readings: pd.DataFrame) -> dict:
        row = features_from_readings(readings)
        X = row[self.point.get_booster().feature_names]
        low, high = predict_interval(self.interval, X, self.margin)
        return {
            "forecast_for": row["timestamp"].iloc[0] + pd.Timedelta(hours=HORIZON),
            "pm2_5": float(predict_point(self.point, X)[0]),
            "interval_90": [float(low[0]), float(high[0])],
        }
