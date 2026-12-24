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


def spike_rows(df, limit=EPISODE_THRESHOLD):
    """Baris yang bisa menjadi awal lonjakan (nilai sekarang di bawah batas) dan labelnya."""
    rows = df[df["pm2_5"] < limit]
    return rows, (rows[TARGET_COL] >= limit).to_numpy()


def _precision_curve(score):
    """Urutan skor menurun dan posisi terakhir setiap nilai skor, agar nilai seri dihitung bersama."""
    order = np.argsort(-score, kind="stable")
    ranked = score[order]
    return order, np.flatnonzero(np.append(ranked[1:] != ranked[:-1], True))


def _weighted_precision(y, curve, weights):
    order, ends = curve
    ranked = weights[order]
    hits = np.cumsum(ranked * y[order])[ends]
    if hits[-1] == 0:
        return float("nan")
    alarms = np.cumsum(ranked)[ends]
    precision = np.divide(hits, alarms, out=np.zeros(len(ends)), where=alarms > 0)
    return float(np.sum(np.diff(hits, prepend=0.0) * precision) / hits[-1])


def average_precision(y, score):
    """Rata-rata ketepatan alarm pada semua ambang; NaN bila tidak ada lonjakan."""
    y, score = np.asarray(y, dtype=bool), np.asarray(score, dtype=float)
    if not y.any():
        return float("nan")
    return _weighted_precision(y, _precision_curve(score), np.ones(len(y)))


def bootstrap_average_precision_gain(y, score, reference, timestamps, n_boot=2000, seed=42):
    """Selisih average precision terhadap pembanding dan rentang 95%, diambil ulang per minggu."""
    y = np.asarray(y, dtype=bool)
    week = pd.to_datetime(timestamps, utc=True).dt.tz_localize(None).dt.to_period("W")
    code, weeks = pd.factorize(week)
    curves = [_precision_curve(np.asarray(s, dtype=float)) for s in (score, reference)]
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(len(weeks), np.full(len(weeks), 1 / len(weeks)), size=n_boot)
    gains = []
    for draw in draws:
        weights = draw[code].astype(float)
        model, base = (_weighted_precision(y, curve, weights) for curve in curves)
        gains.append(model - base)
    low, high = np.nanquantile(gains, [0.025, 0.975])
    return average_precision(y, score) - average_precision(y, reference), float(low), float(high)


def threshold_for_recall(y, score, recall):
    """Ambang tertinggi yang masih menangkap minimal `recall` dari lonjakan."""
    caught = np.sort(np.asarray(score, dtype=float)[np.asarray(y, dtype=bool)])[::-1]
    if not len(caught):
        raise ValueError("Tidak ada lonjakan untuk menentukan ambang")
    return float(caught[int(np.ceil(recall * len(caught))) - 1])


def spike_episodes(y, timestamps, gap_hours):
    """Nomor episode setiap lonjakan; -1 untuk jam lain. Waktu harus berurutan."""
    y = np.asarray(y, dtype=bool)
    times = pd.Series(pd.to_datetime(timestamps, utc=True)).reset_index(drop=True)
    if not times.is_monotonic_increasing:
        raise ValueError("Waktu harus berurutan untuk menghitung episode")
    episodes = np.full(len(y), -1)
    episodes[y] = (times[y].diff() > pd.Timedelta(hours=gap_hours)).cumsum()
    return episodes


def alarm_report(y, alarm, episodes):
    """Lonjakan dan episode yang tertangkap serta ketepatan alarm; None bila tidak terdefinisi."""
    y, alarm = np.asarray(y, dtype=bool), np.asarray(alarm, dtype=bool)
    hit = int((alarm & y).sum())
    return {
        "alarms": int(alarm.sum()),
        "spikes": int(y.sum()),
        "caught": hit,
        "recall": hit / int(y.sum()) if y.any() else None,
        "precision": hit / int(alarm.sum()) if alarm.any() else None,
        "episodes": len(np.unique(episodes[y])),
        "episodes_caught": len(np.unique(episodes[y & alarm])),
    }
