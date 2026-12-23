"""Fitur per jam, hanya memakai informasi saat ini/masa lalu."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.datasets import DEFAULT_DATASET, get_dataset, load_datasets
from src.features.schema import HORIZON, LAGS, POLLUTANTS, TARGET_COL, feature_columns

MAX_FILL_HOURS = 2


def clean_observations(raw, dataset):
    """Terapkan aturan kualitas dataset; kembalikan data bersih dan jumlah setiap tindakan.

    Baris yang sama persis dibuang. Dua nilai berbeda pada jam yang sama ditolak karena
    tidak ada dasar untuk memilih salah satunya. Kode galat menjadi nilai hilang, bukan nol.
    """
    df = raw.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="raise")
    if set(df["source"].unique()) != {dataset.source}:
        raise ValueError(f"Sumber data bukan '{dataset.source}'")
    before = len(df)
    df = df.drop_duplicates(["timestamp", *dataset.pollutants])
    report = {"rows": before, "exact_duplicates": before - len(df), "negative": 0, "above_max": 0}
    if df["timestamp"].duplicated().any():
        raise ValueError("Timestamp raw duplikat dengan nilai berbeda")
    for column in dataset.pollutants:
        values = pd.to_numeric(df[column], errors="raise")
        if np.isinf(values).any():
            raise ValueError(f"{column}: nilai infinite tidak diterima")
        negative = values < 0
        if negative.any() and dataset.negative == "reject":
            raise ValueError(f"{column}: nilai negatif tidak diterima untuk {dataset.name}")
        limit = np.inf if dataset.max_valid is None else dataset.max_valid
        above = values >= limit
        report["negative"] += int(negative.sum())
        report["above_max"] += int(above.sum())
        df[column] = values.mask(negative | above)
    report["valid_hours"] = int(df["pm2_5"].notna().sum())
    return df, report


def hourly_features(raw, pollutants=POLLUTANTS):
    """Fitur dan target pada setiap jam; baris yang belum lengkap tetap ada."""
    pollutants = list(pollutants)
    required = {"timestamp", "source", *pollutants}
    if required - set(raw):
        raise ValueError(f"Kolom raw kurang: {sorted(required - set(raw))}")
    df = raw.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="raise")
    if (df["timestamp"] != df["timestamp"].dt.floor("h")).any():
        raise ValueError("Timestamp raw harus tepat pada grid per jam")
    if df["timestamp"].duplicated().any():
        raise ValueError("Timestamp raw duplikat")
    if df["source"].nunique() != 1 or df["source"].isna().any():
        raise ValueError("Satu dataset harus memiliki satu sumber yang diketahui")
    for c in pollutants:
        df[c] = pd.to_numeric(df[c], errors="raise")
    values = df[pollutants].to_numpy(dtype=float)
    if np.isinf(values).any() or (values < 0).any():
        raise ValueError("Polutan negatif/infinite tidak diterima")
    source = df["source"].iloc[0]
    df = df.sort_values("timestamp").set_index("timestamp").asfreq("h")
    # Label tetap observasi asli: jangan mengimputasi ground truth.
    target = df["pm2_5"].shift(-HORIZON)
    # Hanya carry-forward maksimum 2 jam; tidak interpolasi dari masa depan.
    df[pollutants] = df[pollutants].ffill(limit=MAX_FILL_HOURS)
    df["source"] = source
    df["timestamp_wib"] = df.index.tz_convert("Asia/Jakarta")
    df["hour"] = df["timestamp_wib"].dt.hour
    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    for col in pollutants:
        for lag in LAGS:
            df[f"{col}_lag_{lag}"] = df[col].shift(lag)
    df[TARGET_COL] = target
    df["target_timestamp"] = df.index + pd.Timedelta(hours=HORIZON)
    return df.reset_index()


def build_features(raw, pollutants=POLLUTANTS):
    """Hanya baris dengan fitur dan target lengkap, untuk pelatihan dan evaluasi."""
    df = hourly_features(raw, pollutants)
    complete = feature_columns(pollutants) + [TARGET_COL]
    return df.dropna(subset=complete).reset_index(drop=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", choices=sorted(load_datasets()), default=DEFAULT_DATASET)
    p.add_argument("--input", default=None, help="kosong = berkas raw dataset")
    p.add_argument("--output", default=None, help="kosong = berkas fitur dataset")
    args = p.parse_args()
    dataset = get_dataset(args.dataset)
    cleaned, report = clean_observations(pd.read_csv(args.input or dataset.raw), dataset)
    result = build_features(cleaned, dataset.pollutants)
    if result.empty:
        raise ValueError("Tidak ada window/target lengkap; kumpulkan data lebih panjang")
    path = Path(args.output or dataset.features)
    path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(path, index=False)
    print("[INFO] kualitas raw: " + ", ".join(f"{k}={v}" for k, v in report.items()))
    n_features = len(feature_columns(dataset.pollutants))
    print(f"[OK] {len(result)} baris, {n_features} fitur -> {path}")


if __name__ == "__main__":
    main()
