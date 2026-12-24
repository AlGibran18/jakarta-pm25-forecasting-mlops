"""Uji terdaftar: apakah cuaca membantu memperingatkan lonjakan PM2.5 tiga jam sebelumnya?

Syaratnya dikunci di configs/experiment_spikes.yaml sebelum percobaan. Hanya lipatan validasi
2019–2021 yang dinilai; data uji dipisahkan sebelum apa pun dihitung.
"""

import argparse
import json
import os
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd

from src.data.ingest_weather import load_weather, load_weather_config
from src.features.schema import TARGET_COL
from src.features.weather import WEATHER_GROUPS, add_weather_features
from src.models.backtest import (
    EPISODE_THRESHOLD,
    alarm_report,
    average_precision,
    bootstrap_average_precision_gain,
    bootstrap_skill,
    expanding_folds,
    spike_episodes,
    split_test,
    threshold_for_recall,
)
from src.models.openaq import (
    feature_sets,
    fit_point,
    load_config,
    load_experiment_frame,
    predict_point,
)
from src.models.spikes import RULES_FILE, round_floats
from src.models.train import verify_data_version

REPORT_FILE = Path("docs/experiments_weather.json")
BASELINE = "none"
CHECK_SEEDS = (1, 2, 3, 4)
PLACEBO_SHIFT = pd.Timedelta(days=364)  # musim dan jamnya sama, kejadian cuacanya berbeda


def weather_variants(rules):
    """Tanpa cuaca, setiap kelompok sendiri, lalu semua kelompok bersama."""
    groups = {name: WEATHER_GROUPS[name] for name in rules["groups"]}
    everything = [column for columns in groups.values() for column in columns]
    return {BASELINE: [], **groups, rules["decision_set"]: everything}


def validation_forecasts(dev, folds, columns, variants, params, seed):
    """Prakiraan setiap varian pada baris yang sama; hanya kolom cuacanya yang berbeda."""
    parts = []
    for number, (train, valid) in enumerate(folds, start=1):
        train_df, valid_df = dev.iloc[train], dev.iloc[valid]
        part = valid_df[["timestamp", "pm2_5", TARGET_COL]].assign(fold=number)
        for name, extra in variants.items():
            model = fit_point(train_df[columns + extra], train_df[TARGET_COL], params, seed)
            part[name] = predict_point(model, valid_df[columns + extra])
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def weather_helps(gain, low, rules):
    """Keduanya wajib: kenaikan cukup besar dan rentang 95% seluruhnya di atas batas bawah."""
    return bool(gain >= rules["min_gain"] and low > rules["min_gain_ci_low"])


def evaluate(forecasts, variants, rules, n_boot=2000):
    calm = forecasts[forecasts["pm2_5"] < EPISODE_THRESHOLD]
    spike = (calm[TARGET_COL] >= EPISODE_THRESHOLD).to_numpy()
    episodes = spike_episodes(spike, calm["timestamp"], rules["episode_gap_hours"])
    result = {}
    for name in variants:
        score = calm[name].to_numpy()
        threshold = threshold_for_recall(spike, score, rules["target_recall"])
        result[name] = {
            "average_precision": average_precision(spike, score),
            "average_precision_by_fold": [
                average_precision(fold[TARGET_COL] >= EPISODE_THRESHOLD, fold[name])
                for _, fold in calm.groupby("fold")
            ],
            "at_target_recall": {
                "threshold": threshold,
                **alarm_report(spike, score >= threshold, episodes),
            },
            "mae": float(np.mean(np.abs(forecasts[TARGET_COL] - forecasts[name]))),
        }
        if name != BASELINE:
            gain, low, high = bootstrap_average_precision_gain(
                spike, score, calm[BASELINE], calm["timestamp"], n_boot
            )
            result[name]["gain"] = {"gain": gain, "low": low, "high": high}
            mae_low, mae_high = bootstrap_skill(
                forecasts[TARGET_COL],
                forecasts[name],
                forecasts[BASELINE],
                forecasts["timestamp"],
                n_boot,
            )
            skill = 1 - result[name]["mae"] / result[BASELINE]["mae"]
            result[name]["mae_improvement"] = {"gain": skill, "low": mae_low, "high": mae_high}
    weather = rules["weather"]
    decision = result[weather["decision_set"]]["gain"]
    return {
        "rows": len(calm),
        "spikes": int(spike.sum()),
        "episodes": int(episodes.max() + 1),
        "variants": result,
        "decision": {
            "set": weather["decision_set"],
            "min_gain": weather["min_gain"],
            "min_gain_ci_low": weather["min_gain_ci_low"],
            **decision,
            "weather_helps": weather_helps(decision["gain"], decision["low"], weather),
        },
    }


def robustness(dev, weather, folds, columns, variants, params, seed, name):
    """Pemeriksaan tambahan setelah keputusan; tidak mengubahnya.

    Kenaikan diulang dengan seed lain, lalu dengan cuaca dari tahun lain. Cuaca yang salah tahun
    seharusnya tidak membantu; bila membantu, kenaikannya bukan berasal dari cuaca.
    """
    pair = {BASELINE: variants[BASELINE], name: variants[name]}

    def gain(frame, number):
        rows = validation_forecasts(frame, folds, columns, pair, params, number)
        rows = rows[rows["pm2_5"] < EPISODE_THRESHOLD]
        spike = rows[TARGET_COL] >= EPISODE_THRESHOLD
        return average_precision(spike, rows[name]) - average_precision(spike, rows[BASELINE])

    shifted = weather.assign(timestamp=weather["timestamp"] - PLACEBO_SHIFT)
    placebo = dev.drop(columns=variants[name])
    placebo = add_weather_features(placebo, shifted[shifted["timestamp"] <= dev["timestamp"].max()])
    return {
        "gain_by_seed": {str(number): gain(dev, number) for number in CHECK_SEEDS},
        "gain_with_weather_from_another_year": gain(placebo, seed),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", default=str(REPORT_FILE))
    args = p.parse_args()
    config, rules = load_config(), load_config(RULES_FILE)
    selected = load_config(rules["weather"]["params"])
    df, dataset = load_experiment_frame(config["dataset"])
    data = {
        "features_md5": verify_data_version(dataset.features),
        "raw_md5": verify_data_version(dataset.raw),
        "weather_md5": verify_data_version(load_weather_config()["raw"]),
    }
    dev, _ = split_test(df, config["test_start"])
    weather = load_weather()
    dev = add_weather_features(dev, weather)
    folds = expanding_folds(dev, config["folds"])
    columns = feature_sets(dataset)[selected["feature_set"]]
    variants = weather_variants(rules["weather"])
    forecasts = validation_forecasts(
        dev, folds, columns, variants, selected["params"], config["seed"]
    )
    report = {
        "period": "validation 2019-2021",
        "data": data,
        **round_floats(evaluate(forecasts, variants, rules)),
    }
    decided = report["decision"]["set"]
    report["robustness"] = round_floats(
        robustness(
            dev, weather, folds, columns, variants, selected["params"], config["seed"], decided
        )
    )

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(f"{config['experiment']}-Spikes")
    with mlflow.start_run(run_name="weather-experiment"):
        mlflow.set_tags({"data_version_md5": data["features_md5"], "data_source": dataset.source})
        mlflow.set_tag("weather_version_md5", data["weather_md5"])
        for name, values in report["variants"].items():
            with mlflow.start_run(run_name=f"weather-{name}", nested=True):
                mlflow.log_params({**selected["params"], "weather": name})
                mlflow.log_metrics(
                    {
                        "average_precision": values["average_precision"],
                        "cv_mae_pooled": values["mae"],
                    }
                )
        mlflow.log_dict(report, "weather_report.json")

    Path(args.report).write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    for name, values in report["variants"].items():
        print(f"[INFO] {name}: AP {values['average_precision']}, MAE {values['mae']}")
    print(f"[OK] keputusan {report['decision']} -> {args.report}")


if __name__ == "__main__":
    main()
