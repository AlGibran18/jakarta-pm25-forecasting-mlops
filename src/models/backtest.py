"""Validasi maju bertahap, pembanding sederhana, dan metrik untuk data nyata."""

import numpy as np
import pandas as pd

from src.features.schema import TARGET_COL
from src.models.train import metrics

EPISODE_THRESHOLD = 55.0  # µg/m³; batas analisis jam berpolusi tinggi


def expanding_folds(df, folds):
    """Indeks (latih, validasi) per lipatan; label latih selalu tersedia sebelum validasi mulai."""
    result = []
    for start, end in folds:
        start, end = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
        train = np.flatnonzero(df["target_timestamp"] < start)
        valid = np.flatnonzero((df["timestamp"] >= start) & (df["target_timestamp"] < end))
        if not len(train) or not len(valid):
            raise ValueError(f"Lipatan {start.date()} tidak memiliki data latih atau validasi")
        result.append((train, valid))
    return result


def split_test(df, test_start):
    """Pisahkan data pengembangan dan data uji tanpa label yang melewati batas."""
    start = pd.Timestamp(test_start, tz="UTC")
    dev = df[df["target_timestamp"] < start].reset_index(drop=True)
    test = df[df["timestamp"] >= start].reset_index(drop=True)
    if dev.empty or test.empty:
        raise ValueError("Data pengembangan atau data uji kosong")
    return dev, test


def baseline_predictions(train, target):
    """Persistence memakai nilai sekarang; rata-rata per jam hanya dihitung dari data latih."""
    target_hour = target["target_timestamp"].dt.tz_convert("Asia/Jakarta").dt.hour
    train_hour = train["target_timestamp"].dt.tz_convert("Asia/Jakarta").dt.hour
    hourly = train[TARGET_COL].groupby(train_hour).mean()
    return {
        "persistence": target["pm2_5"].to_numpy(),
        "hourly_mean": target_hour.map(hourly).fillna(train[TARGET_COL].mean()).to_numpy(),
    }


def skill(model_error, reference_error):
    """1 = sempurna, 0 = setara pembanding, negatif = lebih buruk dari pembanding."""
    return float(1 - model_error / reference_error)


def compare(y, predictions, reference="persistence"):
    result = {name: metrics(y, value) for name, value in predictions.items()}
    base = result[reference]
    for values in result.values():
        values["mae_skill"] = skill(values["mae"], base["mae"])
        values["rmse_skill"] = skill(values["rmse"], base["rmse"])
    return result


def bootstrap_skill(y, prediction, reference, timestamps, n_boot=2000, seed=42):
    """Rentang 95% skill MAE; diambil ulang per minggu karena galat antarjam saling terkait."""
    week = pd.to_datetime(timestamps, utc=True).dt.tz_localize(None).dt.to_period("W")
    errors = pd.DataFrame(
        {
            "model": np.abs(np.asarray(y) - prediction),
            "reference": np.abs(np.asarray(y) - reference),
        }
    )
    sums = errors.groupby(week.to_numpy()).sum().to_numpy()
    rng = np.random.default_rng(seed)
    total = sums[rng.integers(0, len(sums), (n_boot, len(sums)))].sum(axis=1)
    low, high = np.quantile(1 - total[:, 0] / total[:, 1], [0.025, 0.975])
    return float(low), float(high)


def conformal_margin(y, low, high, coverage):
    """Pelebaran interval kuantil (CQR) agar cakupannya sesuai pada data kalibrasi."""
    scores = np.maximum(low - np.asarray(y), np.asarray(y) - high)
    level = min(1.0, np.ceil((len(scores) + 1) * coverage) / len(scores))
    return float(np.quantile(scores, level, method="higher"))


def interval_report(y, low, high):
    y = np.asarray(y)
    return {
        "coverage": float(np.mean((y >= low) & (y <= high))),
        "mean_width": float(np.mean(high - low)),
    }
