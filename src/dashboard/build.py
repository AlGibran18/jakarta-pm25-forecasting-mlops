"""Bangun dashboard publik statis: prediksi model produksi pada data uji stasiun.

Halamannya ada di `dashboard/`; skrip ini hanya menghitung `data.json`. Pembangunan dihentikan bila
prediksinya tidak cocok dengan hasil yang dipublikasikan.
"""

import argparse
import json
import os
import shutil
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
import xgboost as xgb

from src.dashboard.browser_model import export_model, reference
from src.data.datasets import ROOT
from src.features.preprocess import clean_observations
from src.features.schema import HORIZON, TARGET_COL
from src.models.backtest import EPISODE_THRESHOLD, split_test
from src.models.openaq import load_config, load_experiment_frame, predict_interval, predict_point
from src.models.station import StationForecaster

PAGE = ROOT / "dashboard"
REPORT_FILE = ROOT / "docs/experiments_openaq.json"
STUDY_FILES = {
    "baseline": ROOT / "docs/experiments_spikes.json",
    "weather": ROOT / "docs/experiments_weather.json",
    "final": ROOT / "docs/experiments_spikes_final.json",
}
STATION_FILE = ROOT / "docs/experiments_second_station.json"
TOLERANCE = 0.02  # µg/m³; sama dengan tes yang mencocokkan pelatihan ulang dengan laporan
DIRECTION_CHANGE = 5  # µg/m³; perubahan yang cukup besar untuk dinilai arahnya
HISTORY_HOURS = 48
OUTCOME_LEVELS = [0, 15, 35, 55, np.inf]
ALARM_THRESHOLDS = range(10, 101)  # µg/m³; ambang yang bisa dicoba pengunjung
MISS_COSTS = range(1, 21)  # satu jam tinggi terlewat setara berapa alarm palsu
FORECAST_LEVELS = [0, 15, 25, 35, 55, np.inf]
FEATURE_GROUPS = {
    "now": ["pm2_5"],
    "recent": [f"pm2_5_lag_{hour}" for hour in range(1, 7)],
    "day": ["pm2_5_same_hour_yesterday", "pm2_5_lag_24", "pm2_5_mean_24h", "pm2_5_max_24h"],
    "hour": ["hour", "hour_sin", "hour_cos"],
    "season": ["month_sin", "month_cos", "is_weekend"],
}


def epoch_hours(timestamps):
    """Jam sejak 1970 (UTC), agar halaman tidak perlu mengurai ribuan teks tanggal."""
    return (timestamps - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(hours=1)


def rounded(values):
    return [round(float(value), 1) for value in values]


def error_by_level(levels, values, frame):
    """MAE model dan persistence untuk setiap rentang `values`."""
    result = []
    for low, high in zip(levels, levels[1:], strict=False):
        rows = frame[(values >= low) & (values < high)]
        result.append(
            {
                "from": low,
                "to": None if np.isinf(high) else high,
                "n": len(rows),
                "model": round(float((rows["y"] - rows["p"]).abs().mean()), 2),
                "persistence": round(float((rows["y"] - rows["now"]).abs().mean()), 2),
                "coverage": round(float(rows["y"].between(rows["lo"], rows["hi"]).mean()), 3),
            }
        )
    return result


def spike_report(frame, limit=EPISODE_THRESHOLD):
    """Seandainya dipakai sebagai alarm: jam tinggi yang tertangkap dan alarm yang salah.

    Lonjakan baru adalah jam tinggi yang tiga jam sebelumnya masih di bawah batas.
    """
    high = frame["y"] >= limit
    new = high & (frame["now"] < limit)
    result = {"limit": limit, "high": int(high.sum()), "new": int(new.sum())}
    for name, column in (("model", "p"), ("upper", "hi"), ("persistence", "now")):
        alarm = frame[column] >= limit
        result[name] = {
            "alarms": int(alarm.sum()),
            "hit": int((alarm & high).sum()),
            "false": int((alarm & ~high).sum()),
            "new": int((alarm & new).sum()),
        }
    return result


def caught_with_alarms(score, caught, count):
    """Tangkapan rata-rata bila `count` alarm diberikan pada nilai tertinggi.

    Pengukuran sering bernilai sama. Jam yang seri dihitung sebagian, bukan dipilih sembarang.
    """
    if count == 0:
        return 0.0
    cutoff = np.sort(score)[-count]
    above, tied = score > cutoff, score == cutoff
    share = (count - above.sum()) / tied.sum()
    return float(caught[above].sum() + share * caught[tied].sum())


def alarm_tradeoff(frame, limit=EPISODE_THRESHOLD, thresholds=ALARM_THRESHOLDS):
    """Hasil alarm pada setiap ambang, dibanding alarm dari nilai sekarang.

    `matched` memberi persistence jumlah alarm yang sama dengan model, supaya adil. Ini simulasi
    keputusan pada data uji; hasilnya tidak dipakai untuk memilih model atau ambang produksi.
    """
    high = (frame["y"] >= limit).to_numpy()
    new = high & (frame["now"] < limit).to_numpy()
    result: dict = {"thresholds": list(thresholds)}
    for name, column in (("model", "p"), ("persistence", "now")):
        alarms = [frame[column].to_numpy() >= threshold for threshold in thresholds]
        result[name] = {
            "alarms": [int(alarm.sum()) for alarm in alarms],
            "hit": [int((alarm & high).sum()) for alarm in alarms],
            "new": [int((alarm & new).sum()) for alarm in alarms],
        }
    now, counts = frame["now"].to_numpy(), result["model"]["alarms"]
    result["matched"] = {
        "hit": rounded(caught_with_alarms(now, high, count) for count in counts),
        "new": rounded(caught_with_alarms(now, new, count) for count in counts),
    }
    return result


def alarm_savings(
    frame, limit=EPISODE_THRESHOLD, thresholds=ALARM_THRESHOLDS, costs=MISS_COSTS, n_boot=2000
):
    """Penghematan alarm model terhadap alarm nilai sekarang, keduanya pada ambang termurahnya.

    Rentang 95% diambil ulang per minggu seperti skill MAE. Ambang dipilih ulang pada setiap
    sampel, sehingga keberuntungan memilih ambang ikut terhitung.
    """
    high = (frame["y"] >= limit).to_numpy()[:, None]
    week = pd.factorize((frame["h"] // 24 + 3) // 7)[0]
    weeks = week.max() + 1
    steps = np.array(list(thresholds))

    def weekly(column):
        alarm = frame[column].to_numpy()[:, None] >= steps
        false, missed = np.zeros((weeks, len(steps))), np.zeros((weeks, len(steps)))
        np.add.at(false, week, alarm & ~high)
        np.add.at(missed, week, ~alarm & high)
        return false, missed

    model, current = weekly("p"), weekly("now")
    rng = np.random.default_rng(42)
    draws = rng.multinomial(weeks, np.full(weeks, 1 / weeks), size=n_boot)
    result = []
    for cost in costs:
        ours, theirs = (false + cost * missed for false, missed in (model, current))
        samples = 1 - (draws @ ours).min(axis=1) / (draws @ theirs).min(axis=1)
        low, upper = np.quantile(samples, [0.025, 0.975])
        saving = 1 - ours.sum(axis=0).min() / theirs.sum(axis=0).min()
        result.append(
            {
                "cost": cost,
                "saving": round(float(saving), 4),
                "low": round(float(low), 4),
                "high": round(float(upper), 4),
            }
        )
    return result


def direction_accuracy(frame, change=DIRECTION_CHANGE):
    """Seberapa sering arahnya benar saat model memprakirakan perubahan yang cukup besar."""
    rows = frame[(frame["p"] - frame["now"]).abs() > change]
    correct = np.sign(rows["p"] - rows["now"]) == np.sign(rows["y"] - rows["now"])
    return {"change": change, "accuracy": round(float(correct.mean()), 3), "rows": len(rows)}


def notable_events(frame, limit=EPISODE_THRESHOLD):
    """Contoh dipilih dengan aturan tetap, termasuk kegagalan terburuk, bukan dipilih tangan."""
    error = (frame["y"] - frame["p"]).abs()
    new = (frame["now"] < limit) & (frame["y"] >= limit)
    rules = {
        "miss": (new & (frame["p"] < limit), frame["y"] - frame["p"]),
        "caught": (new & (frame["p"] >= limit), -error),
        "drop": ((frame["now"] >= limit) & (frame["y"] < 30), -error),
        "false": (
            (frame["now"] < limit) & (frame["p"] >= limit) & (frame["y"] < 35),
            frame["p"] - frame["y"],
        ),
    }
    result = {}
    for name, (rows, score) in rules.items():
        candidates = score[rows & frame["complete"]]
        if len(candidates):
            result[name] = int(candidates.idxmax())
    return result


def contributions(model, X):
    """Kontribusi setiap kelompok fitur; jumlahnya ditambah `base` sama dengan prediksi."""
    values = model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)
    grouped = [column for columns in FEATURE_GROUPS.values() for column in columns]
    if sorted(grouped) != sorted(X.columns):
        raise ValueError("Kelompok fitur dashboard tidak sesuai dengan fitur model")
    parts = pd.DataFrame(values[:, :-1], columns=X.columns)
    groups = {name: parts[columns].sum(axis=1) for name, columns in FEATURE_GROUPS.items()}
    return groups, float(values[0, -1])


def check_published(frame, published):
    """Halaman tidak boleh menampilkan prediksi yang berbeda dari laporan evaluasi."""
    overall = published["test"]["overall"]
    if len(frame) != overall["rows"]:
        raise SystemExit("[GAGAL] Jumlah baris uji berbeda dari laporan")
    for name, column in (("model", "p"), ("persistence", "now")):
        actual = float((frame["y"] - frame[column]).abs().mean())
        if abs(actual - overall["metrics"][name]["mae"]) > TOLERANCE:
            raise SystemExit(f"[GAGAL] MAE {name} {actual:.3f} berbeda dari laporan")


def spike_study(baseline, weather, final):
    """Ringkasan percobaan lonjakan: hasil validasi berdampingan dengan hasil data uji."""

    def alarm(report):
        return {name: report[name] for name in ("threshold", "recall", "precision")}

    def effect(variants, change):
        return {
            "without": variants["none"]["average_precision"],
            "with": variants["all"]["average_precision"],
            **{name: change[name] for name in ("gain", "low", "high")},
        }

    tested = final["variants"]
    past = baseline["forecast_alarm"]
    return {
        "alarm": {
            "validation": [alarm(past["current_practice"]), alarm(past["chosen"])],
            "test": [alarm(tested["none"]["alarm_at_limit"]), alarm(tested["none"]["alarm"])],
        },
        "weather": {
            "validation": effect(weather["variants"], weather["variants"]["all"]["gain"]),
            "test": effect(tested, final["weather_effect"]),
            "holds": final["weather_effect"]["holds"],
            "mae_improvement": final["weather_effect"]["mae_improvement"]["gain"],
        },
    }


def station_study(published, second):
    """Hasil model yang sama di dua stasiun, lalu hasil pelatihan ulang di stasiun kedua."""

    def result(overall, skill_range):
        metrics = overall["metrics"]
        return {
            "rows": overall["rows"],
            "mae": metrics["model"]["mae"],
            "persistence": metrics["persistence"]["mae"],
            "skill": metrics["model"]["mae_skill"],
            "range": skill_range,
            "coverage": overall["interval"]["coverage"],
        }

    variants = second["variants"]
    current = variants["current"]
    return {
        "home": result(published["test"]["overall"], published["test"]["mae_skill_95ci"]),
        "south": result(current["overall"], current["mae_skill_95ci"]),
        "unseen": result(current["unseen"]["overall"], current["unseen"]["mae_skill_95ci"]),
        "transfers": second["transfers"],
        "retrained": {
            name: {
                "mae": variants[name]["overall"]["metrics"]["model"]["mae"],
                "range": variants[name]["mae_gain_over_current_95ci"],
            }
            for name in ("south", "both")
        },
    }


def load_test(config):
    """Data pengembangan, data uji, dan pengukuran asli stasiun."""
    df, dataset = load_experiment_frame(config["dataset"])
    development, test = split_test(df, config["test_start"])
    observed = clean_observations(pd.read_csv(dataset.raw), dataset)[0]
    return development, test, observed.dropna(subset=["pm2_5"]).sort_values("timestamp")


def dashboard_data(forecaster, config, published, test, observed):
    X = test[forecaster.point.get_booster().feature_names]
    low, high = predict_interval(forecaster.interval, X, forecaster.margin)
    frame = pd.DataFrame(
        {
            "h": epoch_hours(test["timestamp"]),
            "y": test[TARGET_COL],
            "now": test["pm2_5"],
            "p": predict_point(forecaster.point, X),
            "lo": low,
            "hi": high,
        }
    )
    check_published(frame, published)
    measured = set(epoch_hours(observed["timestamp"]))
    frame["measured"] = frame["h"].isin(measured)
    # Jam contoh dan soal tebakan: riwayat 24 jam hampir penuh dan nilai sekarang terukur.
    recent = [sum(hour - k in measured for k in range(24)) for hour in frame["h"]]
    frame["complete"] = frame["measured"] & (np.array(recent) >= 22)
    groups, base = contributions(forecaster.point, X)
    start = test["timestamp"].min() - pd.Timedelta(hours=HISTORY_HOURS)
    shown = observed[observed["timestamp"] >= start]
    return {
        "horizon": HORIZON,
        **{name: rounded(frame[name]) for name in ("y", "p", "lo", "hi", "now")},
        "h": frame["h"].tolist(),
        "filled": np.flatnonzero(~frame["measured"]).tolist(),
        "quiz": np.flatnonzero(frame["complete"]).tolist(),
        "contributions": {name: rounded(values) for name, values in groups.items()},
        "base": round(base, 1),
        "readings": {
            "h": epoch_hours(shown["timestamp"]).tolist(),
            "v": rounded(shown["pm2_5"]),
        },
        "events": notable_events(frame),
        "spikes": spike_report(frame),
        "alarm": alarm_tradeoff(frame),
        "savings": alarm_savings(frame),
        "study": spike_study(
            **{name: json.loads(file.read_text()) for name, file in STUDY_FILES.items()}
        ),
        "stations": station_study(published, json.loads(STATION_FILE.read_text())),
        "direction": direction_accuracy(frame),
        "by_outcome": error_by_level(OUTCOME_LEVELS, frame["y"], frame),
        "by_forecast": error_by_level(FORECAST_LEVELS, frame["p"], frame),
        "test": published["test"],
        "model": {
            "name": config["model_name"],
            "protocol": config["protocol"],
            "features_md5": published["data"]["features_md5"],
            "development_rows": published["data"]["development_rows"],
        },
    }


def build(output, tracking_uri, reference_file=None):
    """Salin halaman lalu tulis `data.json` dan `model.json` dari model beralias `production`."""
    mlflow.set_tracking_uri(tracking_uri)
    config = load_config()
    published = json.loads(REPORT_FILE.read_text(encoding="utf-8"))
    forecaster = StationForecaster.load(config["model_name"])
    development, test, observed = load_test(config)
    data = dashboard_data(forecaster, config, published, test, observed)
    output = Path(output)
    shutil.copytree(PAGE, output, dirs_exist_ok=True)
    files = {
        output / "data.json": data,
        output / "model.json": export_model(forecaster, development),
    }
    if reference_file:
        files[Path(reference_file)] = reference(forecaster, test, observed, data["h"], data["quiz"])
    for path, value in files.items():
        content = json.dumps(value, separators=(",", ":"), allow_nan=False)
        path.write_text(content, encoding="utf-8")
    print(f"[OK] {len(data['h'])} prakiraan -> {output / 'data.json'}")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", default="build/site")
    p.add_argument("--reference", help="tulis acuan Python untuk memeriksa model di browser")
    p.add_argument(
        "--tracking_uri", default=os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    )
    args = p.parse_args()
    build(args.output, args.tracking_uri, args.reference)


if __name__ == "__main__":
    main()
