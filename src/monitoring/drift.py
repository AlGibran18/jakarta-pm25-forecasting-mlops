"""Deteksi drift distribusi dengan PSI; statistik KS dilaporkan sebagai pelengkap."""

import numpy as np
import pandas as pd

MIN_ROWS = 48


def population_stability_index(reference, current, bins=10):
    """PSI dengan batas kuantil dari data pembanding. Nol berarti distribusinya sama."""
    reference, current = _finite(reference), _finite(current)
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)[1:-1]))
    size = len(edges) + 1
    expected = np.bincount(np.searchsorted(edges, reference, side="right"), minlength=size)
    actual = np.bincount(np.searchsorted(edges, current, side="right"), minlength=size)
    # Penambahan 0,5 mencegah pembagian nol pada kelompok kosong.
    expected = (expected + 0.5) / (expected.sum() + 0.5 * size)
    actual = (actual + 0.5) / (actual.sum() + 0.5 * size)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def ks_statistic(reference, current):
    """Selisih terbesar dua distribusi kumulatif.

    P-value sengaja tidak dihitung: data per jam saling berkorelasi sehingga p-value
    akan selalu tampak signifikan.
    """
    reference, current = np.sort(_finite(reference)), np.sort(_finite(current))
    points = np.concatenate([reference, current])
    left = np.searchsorted(reference, points, side="right") / len(reference)
    right = np.searchsorted(current, points, side="right") / len(current)
    return float(np.max(np.abs(left - right)))


def _finite(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < MIN_ROWS:
        raise ValueError(f"Drift memerlukan minimal {MIN_ROWS} nilai valid")
    return values


def seasonal_reference(df, current_start, current_end, window_days):
    """Data sebelum jendela terbaru, pada tanggal yang sama +/- window_days di tahun lalu."""
    past = df[df["timestamp"] < current_start]
    middle = current_start + (current_end - current_start) / 2
    selected = pd.Series(False, index=past.index)
    years = middle.year - past["timestamp"].dt.year.min() + 1 if len(past) else 0
    for offset in range(1, years + 1):
        center = middle - pd.DateOffset(years=offset)
        selected |= (past["timestamp"] - center).abs() <= pd.Timedelta(days=window_days)
    return past[selected]


def drift_report(reference, current, columns, config):
    features = {}
    for column in columns:
        psi = population_stability_index(reference[column], current[column], config["bins"])
        level = (
            "alert"
            if psi >= config["psi_alert"]
            else "warning"
            if psi >= config["psi_warning"]
            else "stable"
        )
        features[column] = {
            "psi": psi,
            "ks": ks_statistic(reference[column], current[column]),
            "level": level,
            "reference_mean": float(reference[column].mean()),
            "current_mean": float(current[column].mean()),
        }
    return {
        "reference_rows": len(reference),
        "current_rows": len(current),
        "features": features,
        "drifted": sorted(name for name, f in features.items() if f["level"] == "alert"),
    }
