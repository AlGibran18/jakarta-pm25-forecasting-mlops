"""Pemuatan data, model titik, dan model interval bersama untuk eksperimen data nyata."""

from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from xgboost import XGBRegressor

from src.data.datasets import get_dataset
from src.features.history import HISTORY_COLUMNS, add_history_features
from src.features.preprocess import clean_observations
from src.features.schema import TARGET_COL, feature_columns
from src.models.backtest import conformal_margin
from src.models.train import load_frame

EXPERIMENT_FILE = Path("configs/experiment_openaq.yaml")
MODEL_FILE = Path("configs/model_openaq.yaml")


def load_config(path=EXPERIMENT_FILE):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_experiment_frame(dataset_name):
    dataset = get_dataset(dataset_name)
    df = load_frame(dataset.features, feature_columns(dataset.pollutants))
    observations, _ = clean_observations(pd.read_csv(dataset.raw), dataset)
    return add_history_features(df, observations), dataset


def feature_sets(dataset):
    base = feature_columns(dataset.pollutants)
    return {"base": base, "history": base + HISTORY_COLUMNS}


def fit_point(X, y, params, seed):
    model = XGBRegressor(objective="reg:absoluteerror", n_jobs=4, random_state=seed, **params)
    return model.fit(X, y)


def predict_point(model, X):
    """Konsentrasi tidak mungkin negatif."""
    return np.clip(model.predict(X), 0, None)


def fit_interval(X, y, params, coverage, seed):
    tail = (1 - coverage) / 2
    model = XGBRegressor(
        objective="reg:quantileerror",
        quantile_alpha=np.array([tail, 1 - tail]),
        n_jobs=4,
        random_state=seed,
        **params,
    )
    return model.fit(X, y)


def predict_interval(model, X, margin=0.0):
    bounds = np.sort(model.predict(X), axis=1)
    return np.clip(bounds[:, 0] - margin, 0, None), bounds[:, 1] + margin


def calibrate_interval(df, folds, columns, params, coverage, seed):
    """Hitung margin dari prediksi di luar data latih pada seluruh lipatan validasi."""
    y, lows, highs = [], [], []
    for train, valid in folds:
        model = fit_interval(
            df.iloc[train][columns], df.iloc[train][TARGET_COL], params, coverage, seed
        )
        bounds = np.sort(model.predict(df.iloc[valid][columns]), axis=1)
        y.append(df.iloc[valid][TARGET_COL].to_numpy())
        lows.append(bounds[:, 0])
        highs.append(bounds[:, 1])
    return conformal_margin(
        np.concatenate(y), np.concatenate(lows), np.concatenate(highs), coverage
    )
