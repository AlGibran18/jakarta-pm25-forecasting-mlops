"""Fitur riwayat opsional untuk data nyata; hanya memakai observasi pada atau sebelum `t`."""

import numpy as np
import pandas as pd

from src.features.schema import HORIZON

HISTORY_COLUMNS = [
    "pm2_5_same_hour_yesterday",
    "pm2_5_lag_24",
    "pm2_5_mean_24h",
    "pm2_5_max_24h",
    "month_sin",
    "month_cos",
    "is_weekend",
]


def add_history_features(df, observations):
    """Tambahkan fitur 24 jam dan kalender. Nilai yang tidak tersedia dibiarkan NaN."""
    series = observations.set_index("timestamp")["pm2_5"].sort_index().asfreq("h")
    window = series.rolling(24, min_periods=12)
    features = pd.DataFrame(
        {
            # Jam yang sama dengan target, satu hari sebelumnya: t + 3 - 24.
            "pm2_5_same_hour_yesterday": series.shift(24 - HORIZON),
            "pm2_5_lag_24": series.shift(24),
            "pm2_5_mean_24h": window.mean(),
            "pm2_5_max_24h": window.max(),
        }
    )
    result = df.join(features, on="timestamp")
    local = result["target_timestamp"].dt.tz_convert("Asia/Jakarta")
    angle = 2 * np.pi * (local.dt.month - 1) / 12
    result["month_sin"], result["month_cos"] = np.sin(angle), np.cos(angle)
    result["is_weekend"] = (local.dt.dayofweek >= 5).astype(int)
    return result
