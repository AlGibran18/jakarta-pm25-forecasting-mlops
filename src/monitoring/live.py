"""Satu putaran jalur hidup: drift, nilai model aktif, latih ulang, dan putuskan promosi."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from src.data.datasets import get_dataset
from src.data.ingest_data import generate_simulation
from src.features.history import HISTORY_COLUMNS, add_history_features
from src.features.preprocess import build_features, clean_observations
from src.features.schema import TARGET_COL, feature_columns
from src.models.backtest import compare
from src.models.evaluate_model import check_thresholds, load_thresholds
from src.models.openaq import fit_point, predict_point
from src.monitoring.drift import drift_report, seasonal_reference
from src.monitoring.store import ModelStore, decide_promotion

SOURCE_NOTES = {
    "openmeteo_live": "Target model adalah estimasi Open-Meteo (CAMS), bukan pengukuran stasiun.",
    "owm_live": "Target model adalah estimasi OpenWeatherMap, bukan pengukuran stasiun.",
    "simulation": "DATA SIMULASI: hanya memeriksa alur, bukan hasil kualitas udara.",
}


def load_config(path="configs/monitoring.yaml"):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def score(model, columns, window):
    predictions = {
        "persistence": window["pm2_5"].to_numpy(),
        "model": predict_point(model, window[columns]),
    }
    return compare(window[TARGET_COL], predictions)["model"]


def retrain_reasons(drift, champion_metrics, limits, force=False):
    reasons = []
    if champion_metrics is None:
        reasons.append("belum ada model aktif")
    else:
        reasons += [f"model aktif: {v}" for v in check_thresholds(champion_metrics, limits)]
    if drift["drifted"]:
        reasons.append("drift besar pada " + ", ".join(drift["drifted"]))
    if force:
        reasons.append("diminta manual")
    return reasons


def run(raw, state_dir, config, now, force=False):
    dataset = get_dataset(config["dataset"])
    # Ambang tingkat atas pada thresholds.yaml berlaku untuk data simulasi.
    limits = load_thresholds(section=None if dataset.name == "simulation" else dataset.name)
    observations, quality = clean_observations(raw, dataset)
    observations = observations.sort_values("timestamp", ignore_index=True)
    frame = add_history_features(build_features(observations, dataset.pollutants), observations)
    columns = feature_columns(dataset.pollutants) + HISTORY_COLUMNS

    end = observations["timestamp"].max()
    start = end - pd.Timedelta(days=config["evaluation_days"])
    current = observations[observations["timestamp"] > start]
    reference = seasonal_reference(observations, start, end, config["drift"]["season_window_days"])
    drift = drift_report(reference, current, dataset.pollutants, config["drift"])

    # Kedua model dinilai pada jendela yang sama, yang tidak dilihat saat melatih penantang.
    window = frame[frame["timestamp"] > start]
    training = frame[frame["target_timestamp"] <= start]
    if window.empty or training.empty:
        raise ValueError("Data tidak cukup untuk melatih dan menilai model")

    store = ModelStore(state_dir)
    active = store.champion()
    champion = None
    if active is not None:
        metadata, model = active
        if metadata["source"] != dataset.source:
            raise ValueError(
                f"Model aktif berasal dari '{metadata['source']}', bukan '{dataset.source}'; "
                "pakai folder status yang terpisah"
            )
        if metadata["columns"] != columns:
            raise ValueError("Kolom fitur model aktif berbeda dari kode saat ini")
        champion = {"version": metadata["version"], "metrics": score(model, columns, window)}

    reasons = retrain_reasons(drift, champion and champion["metrics"], limits, force)
    challenger = decision = None
    at = now.isoformat(timespec="seconds")
    if reasons:
        model = fit_point(training[columns], training[TARGET_COL], config["params"], config["seed"])
        metrics = score(model, columns, window)
        promote, reason = decide_promotion(
            champion and champion["metrics"]["mae"],
            metrics["mae"],
            check_thresholds(metrics, limits),
            config["promotion"]["min_improvement"],
        )
        challenger = {"metrics": metrics, "training_rows": len(training)}
        decision = {"promoted": bool(promote), "reason": reason}
        if promote:
            digest = hashlib.md5(
                pd.util.hash_pandas_object(observations, index=False).to_numpy().tobytes()
            ).hexdigest()
            decision["version"] = store.promote(
                model,
                {
                    "source": dataset.source,
                    "columns": columns,
                    "params": config["params"],
                    "metrics": metrics,
                    "trained_until": str(training["target_timestamp"].max()),
                    "data_digest": digest,
                },
                at,
                reason,
                config["promotion"]["keep_versions"],
            )
    report = {
        "generated_at": at,
        "source": dataset.source,
        "window": {"start": str(start), "end": str(end)},
        "quality": quality,
        "drift": drift,
        "champion": champion,
        "retrain_reasons": reasons,
        "challenger": challenger,
        "decision": decision,
    }
    write_report(report, state_dir)
    return report


def write_report(report, state_dir):
    root = Path(state_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (root / "history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(report, ensure_ascii=False) + "\n")


def summarize(report):
    """Ringkasan Markdown untuk halaman GitHub Actions."""
    lines = [
        f"### Pemantauan `{report['source']}`",
        "",
        SOURCE_NOTES[report["source"]],
        "",
        "| Polutan | PSI | KS | Status |",
        "|---|---:|---:|---|",
    ]
    for name, f in report["drift"]["features"].items():
        lines.append(f"| {name} | {f['psi']:.3f} | {f['ks']:.3f} | {f['level']} |")
    lines.append("")
    for title, key in (("Model aktif", "champion"), ("Penantang", "challenger")):
        if report[key]:
            m = report[key]["metrics"]
            lines.append(
                f"- {title}: MAE {m['mae']:.2f}, skill terhadap persistence {m['mae_skill']:.1%}"
            )
    lines.append("- Pelatihan ulang: " + ("; ".join(report["retrain_reasons"]) or "tidak perlu"))
    if report["decision"]:
        verdict = "DIPROMOSIKAN" if report["decision"]["promoted"] else "TIDAK dipromosikan"
        lines.append(f"- Keputusan: **{verdict}** ({report['decision']['reason']})")
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", default="state")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--force", action="store_true", help="latih penantang walau tidak ada drift")
    r.add_argument("--demo", action="store_true", help="pakai data simulasi, tanpa API key")
    b = sub.add_parser("rollback")
    b.add_argument("--reason", required=True)
    args = p.parse_args()
    now = datetime.now(UTC)
    if args.cmd == "rollback":
        version = ModelStore(args.state).rollback(now.isoformat(timespec="seconds"), args.reason)
        print(f"[OK] Model aktif dikembalikan ke v{version}")
        return
    config = load_config()
    if args.demo:
        config["dataset"] = "simulation"
        start = now - pd.Timedelta(days=config["history_days"])
        raw = generate_simulation(start, 24 * config["history_days"])
    else:
        raw = pd.read_csv(get_dataset(config["dataset"]).raw)
    print(summarize(run(raw, args.state, config, now, args.force)))


if __name__ == "__main__":
    main()
