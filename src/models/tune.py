"""Pilih fitur dan hiperparameter model data nyata hanya dengan lipatan validasi.

Data uji dipisahkan sebelum percobaan pertama dan tidak pernah dinilai oleh skrip ini.
"""

import argparse
import os

import mlflow
import numpy as np
import optuna
import yaml

from src.features.schema import TARGET_COL
from src.models.backtest import baseline_predictions, compare, expanding_folds, split_test
from src.models.openaq import (
    MODEL_FILE,
    feature_sets,
    fit_point,
    load_config,
    load_experiment_frame,
    predict_point,
)
from src.models.train import verify_data_version


def cross_validate(df, folds, columns, params, seed):
    """Metrik per lipatan untuk model dan pembanding."""
    results = []
    for train, valid in folds:
        train_df, valid_df = df.iloc[train], df.iloc[valid]
        model = fit_point(train_df[columns], train_df[TARGET_COL], params, seed)
        predictions = baseline_predictions(train_df, valid_df)
        predictions["model"] = predict_point(model, valid_df[columns])
        results.append(compare(valid_df[TARGET_COL], predictions))
    return results


def mean_metric(results, name, metric="mae"):
    return float(np.mean([fold[name][metric] for fold in results]))


def choose_feature_set(scores, min_gain):
    """Fitur tambahan harus memberi perbaikan yang berarti, bukan sekadar lebih kecil."""
    return "history" if 1 - scores["history"] / scores["base"] >= min_gain else "base"


def suggest_params(trial):
    return {
        "n_estimators": trial.suggest_int("n_estimators", 100, 600, step=50),
        "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.15, log=True),
        "max_depth": trial.suggest_int("max_depth", 2, 7),
        "min_child_weight": trial.suggest_float("min_child_weight", 1, 100, log=True),
        "subsample": trial.suggest_float("subsample", 0.5, 1.0),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
        "reg_lambda": trial.suggest_float("reg_lambda", 0.1, 50, log=True),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--n_trials", type=int, default=None)
    p.add_argument("--output", default=str(MODEL_FILE))
    args = p.parse_args()
    config = load_config()
    seed = config["seed"]
    df, dataset = load_experiment_frame(config["dataset"])
    data_md5 = verify_data_version(dataset.features)
    raw_md5 = verify_data_version(dataset.raw)
    dev, _ = split_test(df, config["test_start"])
    folds = expanding_folds(dev, config["folds"])
    sets = feature_sets(dataset)

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(config["experiment"])
    with mlflow.start_run(run_name="tuning"):
        mlflow.set_tags(
            {
                "data_version_md5": data_md5,
                "raw_data_version_md5": raw_md5,
                "evaluation_protocol": config["protocol"],
                "data_source": dataset.source,
            }
        )
        initial = config["initial_params"]
        scores = {
            name: mean_metric(cross_validate(dev, folds, columns, initial, seed), "model")
            for name, columns in sets.items()
        }
        mlflow.log_metrics({f"cv_mae_features_{name}": v for name, v in scores.items()})
        chosen = choose_feature_set(scores, config["min_feature_gain"])
        columns = sets[chosen]
        print(f"[INFO] MAE validasi per himpunan fitur: {scores}; dipilih: {chosen}")

        def objective(trial):
            params = suggest_params(trial)
            results = cross_validate(dev, folds, columns, params, seed)
            score = mean_metric(results, "model")
            with mlflow.start_run(run_name=f"trial-{trial.number}", nested=True):
                mlflow.log_params(params)
                mlflow.log_metrics(
                    {"cv_mae": score, "cv_rmse": mean_metric(results, "model", "rmse")}
                )
            return score

        optuna.logging.set_verbosity(optuna.logging.WARNING)
        study = optuna.create_study(
            direction="minimize", sampler=optuna.samplers.TPESampler(seed=seed)
        )
        study.optimize(objective, n_trials=args.n_trials or config["n_trials"])
        params = suggest_params(optuna.trial.FixedTrial(study.best_params))
        results = cross_validate(dev, folds, columns, params, seed)
        output = {
            "feature_set": chosen,
            "params": {k: round(v, 6) if isinstance(v, float) else v for k, v in params.items()},
            "selection": {
                "features_md5": data_md5,
                "raw_md5": raw_md5,
                "n_trials": len(study.trials),
                "initial_cv_mae": {k: round(v, 4) for k, v in scores.items()},
                "cv_mae": {
                    name: round(mean_metric(results, name), 4)
                    for name in ("model", "persistence", "hourly_mean")
                },
            },
        }
        mlflow.log_dict(output, "selected_model.yaml")
    with open(args.output, "w", encoding="utf-8") as f:
        f.write("# Dihasilkan oleh `python -m src.models.tune`; hanya memakai lipatan validasi.\n")
        yaml.safe_dump(output, f, sort_keys=False)
    print(f"[OK] {output['selection']['cv_mae']} -> {args.output}")


if __name__ == "__main__":
    main()
