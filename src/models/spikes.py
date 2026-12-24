"""Pembanding resmi peringatan lonjakan PM2.5, hanya pada lipatan validasi 2019–2021.

Data uji dipisahkan sebelum apa pun dihitung dan tidak pernah dinilai oleh skrip ini.
"""

import argparse
import json
import math
import os
from pathlib import Path

import mlflow
import pandas as pd
import yaml
from xgboost import XGBClassifier

from src.features.schema import TARGET_COL
from src.models.backtest import (
    EPISODE_THRESHOLD,
    alarm_report,
    average_precision,
    bootstrap_average_precision_gain,
    expanding_folds,
    spike_episodes,
    spike_rows,
    split_test,
    threshold_for_recall,
)
from src.models.openaq import (
    MODEL_FILE,
    feature_sets,
    fit_point,
    load_config,
    load_experiment_frame,
    predict_point,
)
from src.models.train import verify_data_version

RULES_FILE = Path("configs/experiment_spikes.yaml")
ALARM_FILE = Path("configs/alarm_openaq.yaml")
REPORT_FILE = Path("docs/experiments_spikes.json")
METHODS = ("forecast", "classifier", "current_value")


def score_validation(dev, folds, columns, params, classifier_params, seed):
    """Skor lonjakan setiap metode pada baris validasi; lipatan hanya dilatih dari masa lalunya."""
    parts = []
    for number, (train, valid) in enumerate(folds, start=1):
        train_df = dev.iloc[train]
        rows, spike = spike_rows(dev.iloc[valid])
        calm, calm_spike = spike_rows(train_df)
        point = fit_point(train_df[columns], train_df[TARGET_COL], params, seed)
        classifier = XGBClassifier(n_jobs=4, random_state=seed, **classifier_params)
        classifier.fit(calm[columns], calm_spike)
        parts.append(
            pd.DataFrame(
                {
                    "timestamp": rows["timestamp"],
                    "fold": number,
                    "spike": spike,
                    "forecast": predict_point(point, rows[columns]),
                    "classifier": classifier.predict_proba(rows[columns])[:, 1],
                    "current_value": rows["pm2_5"],
                }
            )
        )
    return pd.concat(parts, ignore_index=True)


def choose_alarm_threshold(scores, recall):
    """Dibulatkan ke bawah satu desimal, sehingga tangkapannya tidak kurang dari target."""
    return math.floor(threshold_for_recall(scores["spike"], scores["forecast"], recall) * 10) / 10


def forward_check(scores, episodes, recall):
    """Ambang dari lipatan sebelumnya diterapkan pada lipatan berikutnya."""
    result = []
    for fold in range(2, int(scores["fold"].max()) + 1):
        past, now = scores[scores["fold"] < fold], (scores["fold"] == fold).to_numpy()
        threshold = choose_alarm_threshold(past, recall)
        alarm = scores["forecast"].to_numpy()[now] >= threshold
        report = alarm_report(scores["spike"].to_numpy()[now], alarm, episodes[now])
        result.append({"fold": fold, "threshold": threshold, **report})
    return result


def evaluate(scores, rules, n_boot=2000):
    recall = rules["target_recall"]
    spike = scores["spike"].to_numpy()
    episodes = spike_episodes(spike, scores["timestamp"], rules["episode_gap_hours"])
    methods = {}
    for name in METHODS:
        score = scores[name].to_numpy()
        threshold = threshold_for_recall(spike, score, recall)
        methods[name] = {
            "average_precision": average_precision(spike, score),
            "average_precision_by_fold": [
                average_precision(fold["spike"], fold[name]) for _, fold in scores.groupby("fold")
            ],
            "at_target_recall": {
                "threshold": threshold,
                **alarm_report(spike, score >= threshold, episodes),
            },
        }
        if name != "forecast":
            gain, low, high = bootstrap_average_precision_gain(
                spike, score, scores["forecast"], scores["timestamp"], n_boot
            )
            methods[name]["gain_over_forecast"] = {"gain": gain, "low": low, "high": high}
    forecast, alarm = scores["forecast"].to_numpy(), choose_alarm_threshold(scores, recall)
    return {
        "rows": len(scores),
        "spikes": int(spike.sum()),
        "episodes": int(episodes.max() + 1),
        "methods": methods,
        "forecast_alarm": {
            "current_practice": {
                "threshold": EPISODE_THRESHOLD,
                **alarm_report(spike, forecast >= EPISODE_THRESHOLD, episodes),
            },
            "chosen": {"threshold": alarm, **alarm_report(spike, forecast >= alarm, episodes)},
            "forward_check": forward_check(scores, episodes, recall),
        },
    }


def round_floats(value, digits=4):
    if isinstance(value, dict):
        return {key: round_floats(item, digits) for key, item in value.items()}
    if isinstance(value, list):
        return [round_floats(item, digits) for item in value]
    return round(value, digits) if isinstance(value, float) else value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", default=str(REPORT_FILE))
    p.add_argument("--alarm", default=str(ALARM_FILE))
    args = p.parse_args()
    config, rules = load_config(), load_config(RULES_FILE)
    selected = load_config(MODEL_FILE)
    df, dataset = load_experiment_frame(config["dataset"])
    data = {
        "features_md5": verify_data_version(dataset.features),
        "raw_md5": verify_data_version(dataset.raw),
    }
    dev, _ = split_test(df, config["test_start"])
    folds = expanding_folds(dev, config["folds"])
    columns = feature_sets(dataset)[selected["feature_set"]]
    scores = score_validation(
        dev, folds, columns, selected["params"], rules["classifier_params"], config["seed"]
    )
    result = round_floats(evaluate(scores, rules))
    report = {"period": "validation 2019-2021", "data": data, **result}
    chosen = result["forecast_alarm"]["chosen"]
    alarm = {
        "threshold": chosen["threshold"],
        "selection": {
            **data,
            "period": report["period"],
            "target_recall": rules["target_recall"],
            "recall": chosen["recall"],
            "precision": chosen["precision"],
        },
    }

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(f"{config['experiment']}-Spikes")
    with mlflow.start_run(run_name="spike-baseline"):
        mlflow.set_tags({"data_version_md5": data["features_md5"], "data_source": dataset.source})
        for name, values in result["methods"].items():
            mlflow.log_metric(f"average_precision_{name}", values["average_precision"])
        mlflow.log_dict(report, "spike_report.json")

    Path(args.report).write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    with open(args.alarm, "w", encoding="utf-8") as f:
        f.write(
            "# Dihasilkan oleh `python -m src.models.spikes`; hanya data validasi.\n"
        )
        f.write("# Ambang prakiraan untuk peringatan lonjakan. Bukan dasar peringatan kesehatan.\n")
        yaml.safe_dump(alarm, f, sort_keys=False)
    for name, values in result["methods"].items():
        at = values["at_target_recall"]
        print(f"[INFO] {name}: AP {values['average_precision']}, tepat {at['precision']}")
    print(f"[OK] ambang {alarm['threshold']} -> {args.alarm}; laporan -> {args.report}")


if __name__ == "__main__":
    main()
