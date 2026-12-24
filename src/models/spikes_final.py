"""Uji akhir peringatan lonjakan: model beku dengan dan tanpa cuaca pada data mulai 2022.

Ambang dan syaratnya dibekukan di configs/experiment_spikes_final.yaml. Skrip ini tidak memilih
apa pun dari data uji.
"""

import argparse
import json
import os
from pathlib import Path

import mlflow
import numpy as np

from src.data.ingest_weather import load_weather, load_weather_config
from src.features.schema import TARGET_COL
from src.features.weather import add_weather_features
from src.models.backtest import (
    EPISODE_THRESHOLD,
    alarm_report,
    average_precision,
    bootstrap_average_precision_gain,
    bootstrap_skill,
    expanding_folds,
    spike_episodes,
)
from src.models.openaq import feature_sets, load_config, load_experiment_frame
from src.models.spikes import RULES_FILE, round_floats
from src.models.train import verify_data_version
from src.models.weather_experiment import BASELINE, validation_forecasts, weather_variants

FINAL_FILE = Path("configs/experiment_spikes_final.yaml")
REPORT_FILE = Path("docs/experiments_spikes_final.json")
PUBLISHED_FILE = Path("docs/experiments_openaq.json")
TOLERANCE = 0.02  # µg/m³; sama dengan pemeriksaan dashboard


def undefined_as_none(value):
    return None if np.isnan(value) else value


def evaluate(forecasts, final, gap_hours, n_boot=2000):
    calm = forecasts[forecasts["pm2_5"] < EPISODE_THRESHOLD]
    spike = (calm[TARGET_COL] >= EPISODE_THRESHOLD).to_numpy()
    episodes = spike_episodes(spike, calm["timestamp"], gap_hours)
    year = calm["timestamp"].dt.tz_convert("Asia/Jakarta").dt.year.to_numpy()

    def report(name, threshold, rows):
        score = calm[name].to_numpy()[rows]
        return {
            "average_precision": undefined_as_none(average_precision(spike[rows], score)),
            "alarm": {
                "threshold": threshold,
                **alarm_report(spike[rows], score >= threshold, episodes[rows]),
            },
        }

    everything: np.ndarray = np.ones(len(calm), dtype=bool)
    variants = {}
    for name, rule in final["variants"].items():
        variants[name] = {
            **report(name, rule["threshold"], everything),
            "alarm_at_limit": report(name, EPISODE_THRESHOLD, everything)["alarm"],
            "mae": float(np.mean(np.abs(forecasts[TARGET_COL] - forecasts[name]))),
            "by_year": {
                str(y): {
                    "rows": int((year == y).sum()),
                    **report(name, rule["threshold"], year == y),
                }
                for y in np.unique(year)
            },
        }
    result = {
        "rows": len(calm),
        "spikes": int(spike.sum()),
        "episodes": int(episodes.max() + 1),
        "current_value_average_precision": average_precision(spike, calm["pm2_5"]),
        "variants": variants,
    }
    for name in variants:
        if name == BASELINE:
            continue
        gain, low, high = bootstrap_average_precision_gain(
            spike, calm[name], calm[BASELINE], calm["timestamp"], n_boot
        )
        mae_low, mae_high = bootstrap_skill(
            forecasts[TARGET_COL],
            forecasts[name],
            forecasts[BASELINE],
            forecasts["timestamp"],
            n_boot,
        )
        result["weather_effect"] = {
            "gain": gain,
            "low": low,
            "high": high,
            "holds": bool(low > final["min_gain_ci_low"]),
            "mae_improvement": {
                "gain": 1 - variants[name]["mae"] / variants[BASELINE]["mae"],
                "low": mae_low,
                "high": mae_high,
            },
        }
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", default=str(REPORT_FILE))
    args = p.parse_args()
    config, rules, final = load_config(), load_config(RULES_FILE), load_config(FINAL_FILE)
    selected = load_config(final["params"])
    df, dataset = load_experiment_frame(config["dataset"])
    data = {
        "features_md5": verify_data_version(dataset.features),
        "raw_md5": verify_data_version(dataset.raw),
        "weather_md5": verify_data_version(load_weather_config()["raw"]),
    }
    df = add_weather_features(df, load_weather())
    columns = feature_sets(dataset)[selected["feature_set"]]
    every_variant = weather_variants(rules["weather"])
    variants = {name: every_variant[name] for name in final["variants"]}
    # Satu lipatan: seluruh data sebelum 2022 untuk melatih, sisanya dinilai.
    forecasts = validation_forecasts(
        df,
        expanding_folds(df, [final["period"]]),
        columns,
        variants,
        selected["params"],
        config["seed"],
    )
    result = evaluate(forecasts, final, rules["episode_gap_hours"])
    published = json.loads(PUBLISHED_FILE.read_text())["test"]["overall"]["metrics"]["model"]["mae"]
    if abs(result["variants"][BASELINE]["mae"] - published) > TOLERANCE:
        raise ValueError("Model tanpa cuaca tidak sama dengan model yang dipublikasikan")
    report = {"period": "test 2022-2025", "data": data, **round_floats(result)}

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(f"{config['experiment']}-Spikes")
    with mlflow.start_run(run_name="spike-final-evaluation"):
        mlflow.set_tags({"data_version_md5": data["features_md5"], "data_source": dataset.source})
        mlflow.set_tag("weather_version_md5", data["weather_md5"])
        for name, values in report["variants"].items():
            mlflow.log_metric(f"test_average_precision_{name}", values["average_precision"])
            mlflow.log_metric(f"test_mae_{name}", values["mae"])
        mlflow.log_dict(report, "spike_final_report.json")
    Path(args.report).write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"[OK] {report['weather_effect']} -> {args.report}")


if __name__ == "__main__":
    main()
