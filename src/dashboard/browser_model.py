"""Ekspor model produksi agar bisa dihitung di browser, beserta acuan untuk memeriksanya.

`dashboard/model.js` menghitung ulang fitur dan pohon keputusan. Acuannya berasal dari kode Python
yang sama dengan API; tests/browser/check_site.py membandingkan keduanya.
"""

import json

import numpy as np
import pandas as pd

from src.models.openaq import predict_interval, predict_point
from src.models.station import features_from_readings

EDITED_CASES = 300


def export_trees(model):
    """Semua pohon disambung menjadi satu; anak kanan selalu tepat setelah anak kiri."""
    learner = json.loads(model.get_booster().save_raw("json"))["learner"]
    trees = learner["gradient_booster"]["model"]["trees"]

    def join(name):
        return [value for tree in trees for value in tree[name]]

    left, right = join("left_children"), join("right_children")
    if any(r != (left[i] + 1 if left[i] >= 0 else -1) for i, r in enumerate(right)):
        raise ValueError("Susunan pohon XGBoost berubah; perbarui dashboard/model.js")
    if any(tree["categories"] for tree in trees):
        raise ValueError("Pemisahan kategori tidak didukung di browser")
    return {
        "base": json.loads(learner["learner_model_param"]["base_score"]),
        "sizes": [len(tree["left_children"]) for tree in trees],
        "output": learner["gradient_booster"]["model"]["tree_info"],
        "left": left,
        "feature": join("split_indices"),
        "missing_left": [int(value) for value in join("default_left")],
        # Teks float32 terpendek; browser membulatkannya kembali ke float32 yang sama.
        "value": [float(str(np.float32(value))) for value in join("split_conditions")],
    }


def export_model(forecaster, development):
    return {
        "features": forecaster.point.get_booster().feature_names,
        "margin": forecaster.margin,
        "common_max": round(float(development["pm2_5"].quantile(0.99))),
        "point": export_trees(forecaster.point),
        "interval": export_trees(forecaster.interval),
    }


def predictions(forecaster, X):
    low, high = predict_interval(forecaster.interval, X, forecaster.margin)
    columns = (predict_point(forecaster.point, X), low, high)
    return np.column_stack(columns).astype(float).tolist()


def edited_features(observed, timestamp, now, history, hour, month):
    """Fitur setelah pengunjung mengubah angka: `history` persen untuk 24 jam sebelumnya."""
    window = observed.loc[timestamp - pd.Timedelta(hours=24) : timestamp] * (history / 100)
    window.loc[timestamp] = now
    row = features_from_readings(window.rename("pm2_5").rename_axis("timestamp").reset_index())
    angle = 2 * np.pi * (month - 1) / 12
    return row.assign(
        hour=hour,
        hour_sin=np.sin(2 * np.pi * hour / 24),
        hour_cos=np.cos(2 * np.pi * hour / 24),
        month_sin=np.sin(angle),
        month_cos=np.cos(angle),
    )


def reference(forecaster, test, observed, hours, editable, cases=EDITED_CASES):
    """Prediksi Python untuk seluruh jam uji dan contoh acak angka yang diubah pengunjung."""
    names = forecaster.point.get_booster().feature_names
    series = observed.set_index("timestamp")["pm2_5"]
    rng = np.random.default_rng(0)
    edits, rows = [], []
    for index in rng.choice(editable, cases):
        edit = {
            "now": int(rng.integers(0, 201)),
            "history": int(rng.integers(0, 31)) * 10,
            "hour": int(rng.integers(0, 24)),
            "month": int(rng.integers(1, 13)),
        }
        rows.append(edited_features(series, test["timestamp"].iloc[index], **edit))
        edits.append({"index": int(index), **edit})
    return {
        "hours": list(hours),
        "expected": predictions(forecaster, test[names]),
        "edits": edits,
        "edits_expected": predictions(forecaster, pd.concat(rows)[names]),
    }
