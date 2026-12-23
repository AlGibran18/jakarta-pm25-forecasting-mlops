"""Latih model data nyata terpilih, nilai pada data uji, dan terapkan gerbang kualitas.

Jalankan setelah konfigurasi model dibekukan oleh `src.models.tune`. Hasil data uji hanya
untuk pelaporan; jangan memakainya untuk memilih ulang fitur atau hiperparameter.
"""

import argparse
import json
import os
from pathlib import Path

import mlflow
import mlflow.xgboost
import numpy as np
import yaml
from mlflow import MlflowClient
from mlflow.models import infer_signature

from src.features.schema import HORIZON, TARGET_COL
from src.models.backtest import (
    EPISODE_THRESHOLD,
    baseline_predictions,
    bootstrap_skill,
    compare,
    expanding_folds,
    interval_report,
    split_test,
)
from src.models.evaluate_model import check_thresholds, load_thresholds
from src.models.openaq import (
    MODEL_FILE,
    calibrate_interval,
    feature_sets,
    fit_interval,
    fit_point,
    load_config,
    load_experiment_frame,
    predict_interval,
    predict_point,
)
from src.models.station import ALIAS, config_md5
from src.models.train import verify_data_version

REPORT_FILE = Path("docs/experiments_openaq.json")
PIP_REQUIREMENTS = [
    "mlflow-skinny==3.18.2",
    "xgboost-cpu==3.4.1",
    "numpy==2.5.5",
    "pandas==3.0.6",
    "scikit-learn==1.9.1",
]


def rounded(value):
    if isinstance(value, dict):
        return {str(k): rounded(v) for k, v in value.items()}
    return round(value, 4) if isinstance(value, float) else value


def evaluate(train, test, prediction, low, high, seed):
    """Laporan data uji: keseluruhan, per tahun, dan khusus jam berpolusi tinggi."""
    predictions = {"model": prediction, **baseline_predictions(train, test)}
    y = test[TARGET_COL].to_numpy()

    def report(mask):
        part = {name: values[mask] for name, values in predictions.items()}
        return {
            "rows": int(mask.sum()),
            "metrics": compare(y[mask], part),
            "interval": interval_report(y[mask], low[mask], high[mask]),
        }

    years = test["timestamp"].dt.tz_convert("Asia/Jakarta").dt.year.to_numpy()
    skill_range = bootstrap_skill(
        y, prediction, predictions["persistence"], test["timestamp"], seed=seed
    )
    return {
        "overall": report(np.ones(len(y), dtype=bool)),
        "mae_skill_95ci": list(skill_range),
        "by_year": {int(year): report(years == year) for year in np.unique(years)},
        "high_pollution": {"threshold": EPISODE_THRESHOLD, **report(y >= EPISODE_THRESHOLD)},
    }


def register(model_name, run_id, tags, alias):
    version = mlflow.register_model(f"runs:/{run_id}/model", model_name).version
    client = MlflowClient()
    for key, value in tags.items():
        client.set_model_version_tag(model_name, version, key, value)
    client.set_registered_model_alias(model_name, alias, version)
    print(f"[OK] {model_name} v{version} terdaftar sebagai {alias}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run_name", default="final")
    p.add_argument("--report", default=str(REPORT_FILE))
    p.add_argument("--register", action="store_true", help="daftarkan bila lolos gerbang")
    p.add_argument("--promote", action="store_true", help="daftarkan lalu layani lewat API")
    args = p.parse_args()
    config = load_config()
    selected = load_config(MODEL_FILE)
    seed, coverage = config["seed"], config["interval_coverage"]
    df, dataset = load_experiment_frame(config["dataset"])
    data_md5 = verify_data_version(dataset.features)
    raw_md5 = verify_data_version(dataset.raw)
    if selected["selection"]["features_md5"] != data_md5:
        raise SystemExit("Konfigurasi model dipilih dari versi data lain; jalankan tune kembali")
    dev, test = split_test(df, config["test_start"])
    folds = expanding_folds(dev, config["folds"])
    columns, params = feature_sets(dataset)[selected["feature_set"]], selected["params"]

    margin = calibrate_interval(dev, folds, columns, params, coverage, seed)
    point = fit_point(dev[columns], dev[TARGET_COL], params, seed)
    interval = fit_interval(dev[columns], dev[TARGET_COL], params, coverage, seed)
    prediction = predict_point(point, test[columns])
    low, high = predict_interval(interval, test[columns], margin)
    result = evaluate(dev, test, prediction, low, high, seed)

    overall = result["overall"]["metrics"]
    gate_metrics = overall["model"]
    violations = check_thresholds(gate_metrics, load_thresholds(section=dataset.name))
    report = rounded(
        {
            "data": {
                "source": dataset.source,
                "status": "preliminary",
                "features_md5": data_md5,
                "raw_md5": raw_md5,
                "development_rows": len(dev),
                "test_start": config["test_start"],
                "test_end": str(test["timestamp"].max()),
            },
            "model": {"feature_set": selected["feature_set"], "params": params},
            "validation_mae": selected["selection"]["cv_mae"],
            "test": result,
            "interval": {"target_coverage": coverage, "margin": margin},
            "gate": {"passed": not violations, "violations": violations},
        }
    )
    Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(config["experiment"])
    with mlflow.start_run(run_name=args.run_name) as run:
        mlflow.set_tags(
            {
                "data_version_md5": data_md5,
                "raw_data_version_md5": raw_md5,
                "evaluation_protocol": config["protocol"],
                "data_source": dataset.source,
                "data_status": "preliminary",
                "task": f"PM2.5 forecasting +{HORIZON}h",
                "quality_gate": "failed" if violations else "passed",
            }
        )
        mlflow.log_params({**params, "feature_set": selected["feature_set"]})
        mlflow.log_params({"interval_margin": margin, "test_start": config["test_start"]})
        mlflow.log_metrics(
            {
                **gate_metrics,
                "cv_mae": selected["selection"]["cv_mae"]["model"],
                "baseline_mae": overall["persistence"]["mae"],
                "baseline_rmse": overall["persistence"]["rmse"],
                "interval_coverage": result["overall"]["interval"]["coverage"],
                "interval_mean_width": result["overall"]["interval"]["mean_width"],
            }
        )
        mlflow.log_dict(report, "evaluation.json")
        sample = dev[columns].head(3).astype(float)
        for name, model in (("model", point), ("interval_model", interval)):
            mlflow.xgboost.log_model(
                model,
                name=name,
                signature=infer_signature(sample, model.predict(sample)),
                input_example=sample,
                pip_requirements=PIP_REQUIREMENTS,
            )
    print(yaml.safe_dump(report["test"]["overall"], sort_keys=False))
    if violations:
        raise SystemExit("[GAGAL] " + "; ".join(violations))
    print(f"[OK] run_id={run.info.run_id}; lolos gerbang kualitas")
    if args.register or args.promote:
        tags = {
            "data_version_md5": data_md5,
            "evaluation_protocol": config["protocol"],
            "config_md5": config_md5(),
            "interval_margin": margin,
        }
        alias = ALIAS if args.promote else "candidate"
        register(config["model_name"], run.info.run_id, tags, alias)


if __name__ == "__main__":
    main()
