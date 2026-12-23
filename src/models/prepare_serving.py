"""Pin model stasiun Production dan siapkan input standar MLflow Models."""

import argparse
import json
import math
import os
import shutil
import tempfile
from pathlib import Path

import mlflow
from mlflow import MlflowClient

from src.models.backtest import split_test
from src.models.evaluate_model import check_thresholds, load_thresholds
from src.models.openaq import load_config, load_experiment_frame
from src.models.station import ALIAS, config_md5
from src.models.train import verify_data_version


def validate_production(version, run, expected, thresholds):
    """Hanya run selesai dengan data, protokol, dan konfigurasi aktif yang boleh dibungkus."""
    if run.info.status != "FINISHED":
        raise ValueError("Alias production harus menunjuk model dari run FINISHED")
    tags = {**run.data.tags, **version.tags}
    if any(tags.get(key) != value for key, value in expected.items()):
        raise ValueError("Lineage model Production tidak cocok dengan dataset/protokol aktif")
    if not math.isfinite(run.data.metrics.get("cv_mae", float("inf"))):
        raise ValueError("Model Production tidak memiliki MAE validasi yang valid")
    violations = check_thresholds(run.data.metrics, thresholds)
    if violations:
        raise ValueError("Model Production gagal gerbang kualitas: " + "; ".join(violations))


def example_rows(test, columns):
    """Dua baris terbaru yang lengkap dan satu baris dengan fitur riwayat kosong."""
    complete = test[columns].notna().all(axis=1)
    return [*test.index[complete][-2:], *test.index[~complete][-1:]]


def prepare(tracking_uri, output):
    config = load_config()
    frame, dataset = load_experiment_frame(config["dataset"])
    expected = {
        "raw_data_version_md5": verify_data_version(dataset.raw),
        "data_version_md5": verify_data_version(dataset.features),
        "evaluation_protocol": config["protocol"],
        "config_md5": config_md5(),
        "data_source": dataset.source,
    }
    mlflow.set_tracking_uri(tracking_uri)
    client = MlflowClient()
    name = config["model_name"]
    version = client.get_model_version_by_alias(name, ALIAS)
    run = client.get_run(version.run_id)
    validate_production(version, run, expected, load_thresholds(section=dataset.name))
    # Resolve alias sekali, lalu gunakan versi eksplisit saat mengunduh artefak.
    model_uri = f"models:/{name}/{version.version}"
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        downloaded = mlflow.artifacts.download_artifacts(artifact_uri=model_uri, dst_path=temporary)
        destination = output / "model"
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(downloaded, destination)
    columns = mlflow.models.get_model_info(str(destination)).signature.inputs.input_names()
    _, test = split_test(frame, config["test_start"])
    # Trafik uji memutar ulang periode yang tidak dipakai untuk melatih model.
    test[["timestamp", *columns]].to_csv(output / "replay.csv", index=False)
    rows = test.loc[example_rows(test, columns), columns].astype(float)
    request = {"dataframe_split": json.loads(rows.to_json(orient="split", index=False))}
    (output / "request.json").write_text(json.dumps(request, indent=2) + "\n")
    reference = {
        "model_uri": model_uri,
        "model_name": name,
        "model_version": str(version.version),
        "run_id": version.run_id,
        "alias": ALIAS,
        **expected,
    }
    (output / "model_reference.json").write_text(json.dumps(reference, indent=2) + "\n")
    print(json.dumps(reference, indent=2))
    print(f"Snapshot dan request MLflow siap pada {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
    )
    parser.add_argument("--output", default="build/serving")
    args = parser.parse_args()
    prepare(args.tracking_uri, args.output)


if __name__ == "__main__":
    main()
