"""Uji model pada stasiun Jakarta Selatan: tanpa pelatihan ulang dan dengan pelatihan ulang.

Aturannya dibekukan di configs/experiment_second_station.yaml. Skrip ini tidak memilih apa pun
dari data uji dan tidak mendaftarkan model.
"""

import argparse
import json
import os
from pathlib import Path

import mlflow
import pandas as pd

from src.features.schema import TARGET_COL
from src.models.backtest import (
    EPISODE_THRESHOLD,
    alarm_report,
    bootstrap_skill,
    expanding_folds,
    spike_episodes,
    split_test,
)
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
from src.models.spikes import RULES_FILE as SPIKE_RULES_FILE
from src.models.train import verify_data_version
from src.models.train_openaq import REPORT_FILE as PUBLISHED_FILE
from src.models.train_openaq import evaluate, rounded

RULES_FILE = Path("configs/experiment_second_station.yaml")
REPORT_FILE = Path("docs/experiments_second_station.json")
CURRENT = "current"
TOLERANCE = 0.02  # µg/m³; sama dengan pemeriksaan dashboard


def forecast(dev, tests, columns, config, params):
    """Latih satu varian, lalu prakirakan setiap data uji: titik, batas bawah, batas atas."""
    seed, coverage = config["seed"], config["interval_coverage"]
    folds = expanding_folds(dev, config["folds"])
    margin = calibrate_interval(dev, folds, columns, params, coverage, seed)
    point = fit_point(dev[columns], dev[TARGET_COL], params, seed)
    interval = fit_interval(dev[columns], dev[TARGET_COL], params, coverage, seed)
    return [
        (predict_point(point, test[columns]), *predict_interval(interval, test[columns], margin))
        for test in tests
    ]


def spike_alarms(test, prediction, thresholds, gap_hours):
    """Lonjakan baru yang tertangkap; hanya jam yang PM2.5-nya masih di bawah batas."""
    calm = (test["pm2_5"] < EPISODE_THRESHOLD).to_numpy()
    spike = (test.loc[calm, TARGET_COL] >= EPISODE_THRESHOLD).to_numpy()
    episodes = spike_episodes(spike, test.loc[calm, "timestamp"], gap_hours)
    return [
        {"threshold": t, **alarm_report(spike, prediction[calm] >= t, episodes)} for t in thresholds
    ]


def evaluate_station(test, development, forecasts, rules, thresholds, gap_hours, seed):
    """Laporan setiap varian pada baris uji yang sama dan pada periode yang belum terpakai."""
    unseen = (test["timestamp"] >= pd.Timestamp(rules["unseen_from"], tz="UTC")).to_numpy()
    variants = {}
    for name, (prediction, low, high) in forecasts.items():
        dev = development[name]
        later = evaluate(dev, test[unseen], prediction[unseen], low[unseen], high[unseen], seed)
        variants[name] = {
            "development_rows": len(dev),
            **evaluate(dev, test, prediction, low, high, seed),
            "unseen": {key: later[key] for key in ("overall", "mae_skill_95ci")},
            "spikes": spike_alarms(test, prediction, thresholds, gap_hours),
        }
        if name != CURRENT:
            reference = forecasts[CURRENT][0]
            y, hours = test[TARGET_COL], test["timestamp"]
            variants[name]["mae_gain_over_current_95ci"] = list(
                bootstrap_skill(y, prediction, reference, hours, seed=seed)
            )
    low = variants[CURRENT]["mae_skill_95ci"][0]
    return {"variants": variants, "transfers": bool(low > rules["min_skill_ci_low"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", default=str(REPORT_FILE))
    args = p.parse_args()
    config, rules, selected = load_config(), load_config(RULES_FILE), load_config(MODEL_FILE)
    frames, data = {}, {}
    for name in sorted({source for names in rules["variants"].values() for source in names}):
        df, dataset = load_experiment_frame(name)
        frames[name] = split_test(df, config["test_start"])
        data[name] = {
            "features_md5": verify_data_version(dataset.features),
            "raw_md5": verify_data_version(dataset.raw),
        }
        columns = feature_sets(dataset)[selected["feature_set"]]
    test, home_test = frames[rules["station"]][1], frames[config["dataset"]][1]
    development, forecasts = {}, {}
    for name, sources in rules["variants"].items():
        development[name] = pd.concat([frames[s][0] for s in sources], ignore_index=True)
        forecasts[name], home = forecast(
            development[name], [test, home_test], columns, config, selected["params"]
        )
        if name == CURRENT:
            published = json.loads(PUBLISHED_FILE.read_text())["test"]["overall"]["metrics"]
            mae = float((home_test[TARGET_COL] - home[0]).abs().mean())
            if abs(mae - published["model"]["mae"]) > TOLERANCE:
                raise ValueError("Model tidak sama dengan model yang dipublikasikan")

    thresholds = [EPISODE_THRESHOLD, load_config(rules["alarm"])["threshold"]]
    gap_hours = load_config(SPIKE_RULES_FILE)["episode_gap_hours"]
    result = evaluate_station(
        test, development, forecasts, rules, thresholds, gap_hours, config["seed"]
    )
    report = {
        "station": rules["station"],
        "status": "preliminary",
        "data": data,
        "test_start": config["test_start"],
        "test_end": str(test["timestamp"].max()),
        "unseen_from": rules["unseen_from"],
        "transfers": result["transfers"],
        "variants": {},
    }
    for name, values in result["variants"].items():
        spikes = [rounded(alarm) for alarm in values.pop("spikes")]
        ranges = {k: [round(v, 4) for v in values.pop(k)] for k in list(values) if "95ci" in k}
        later = values["unseen"]
        later["mae_skill_95ci"] = [round(v, 4) for v in later["mae_skill_95ci"]]
        report["variants"][name] = {**rounded(values), **ranges, "spikes": spikes}

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(f"{config['experiment']}-SecondStation")
    with mlflow.start_run(run_name="jakarta-south"):
        mlflow.set_tag("data_version_md5", data[rules["station"]]["features_md5"])
        mlflow.set_tag("data_source", rules["station"])
        for name, values in report["variants"].items():
            for metric in ("mae", "mae_skill"):
                value = values["overall"]["metrics"]["model"][metric]
                mlflow.log_metric(f"{metric}_{name}", value)
        mlflow.log_dict(report, "second_station_report.json")
    Path(args.report).write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[OK] berlaku di stasiun ini: {report['transfers']} -> {args.report}")


if __name__ == "__main__":
    main()
