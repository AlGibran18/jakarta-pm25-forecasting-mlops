"""Rantai latih, gerbang, registry, dan serving dengan MLflow sungguhan di folder sementara."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import mlflow
import numpy as np
import pandas as pd
import pytest
import yaml
from mlflow import MlflowClient

from src.api import app as serving
from src.dashboard import build as dashboard
from src.features.preprocess import clean_observations
from src.models import (
    evaluate_model,
    inference_check,
    prepare_serving,
    register_best,
    registry_ops,
    train,
    train_openaq,
)
from src.models.backtest import split_test
from src.models.openaq import predict_interval, predict_point
from src.models.station import StationForecaster

EXPERIMENT = "PM25-Jakarta-XGBoost-Corrected"
MODEL = "pm25-xgboost"


def call(module, *args):
    """Panggil CLI modul seperti dari terminal."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "argv", [module.__name__, *map(str, args)])
        module.main()


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    """Dua run terlatih: `kecil` (sedikit pohon) dan `besar` (validation RMSE lebih baik)."""
    root = tmp_path_factory.mktemp("mlflow")
    uri = f"sqlite:///{root / 'mlflow.db'}"
    previous = mlflow.get_tracking_uri()
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        mlflow.set_tracking_uri(uri)
        client = MlflowClient()
        for name in (EXPERIMENT, "PM25-Jakarta-OpenAQ"):
            client.create_experiment(name, artifact_location=(root / name).as_uri())
        for name, trees in (("kecil", 5), ("besar", 60)):
            call(train, "--tracking_uri", uri, "--run_name", name, "--n_estimators", trees)
            call(registry_ops, "--tracking_uri", uri, "register", "--run_name", name)
        yield SimpleNamespace(uri=uri, root=root, client=client)
    mlflow.set_tracking_uri(previous)


@pytest.fixture
def production(store):
    call(registry_ops, "--tracking_uri", store.uri, "promote", "--best", "--stage", "Production")
    return store


def thresholds(tmp_path, **limits):
    path = tmp_path / "thresholds.yaml"
    path.write_text(yaml.safe_dump(limits))
    return path


def test_gate_passes_and_writes_summary(store, tmp_path, monkeypatch, capsys):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    limits = thresholds(tmp_path, mae_max=1000)
    call(evaluate_model, "--tracking_uri", store.uri, "--run_name", "besar", "--thresholds", limits)
    assert "LOLOS" in capsys.readouterr().out
    assert "**Hasil: LOLOS**" in summary.read_text()


def test_gate_exits_nonzero_on_violation(store, tmp_path, capsys):
    limits = thresholds(tmp_path, mae_max=0.001)
    with pytest.raises(SystemExit) as error:
        call(evaluate_model, "--tracking_uri", store.uri, "--thresholds", limits)
    assert error.value.code == 1
    assert "**Hasil: GAGAL**" in capsys.readouterr().out


@pytest.mark.parametrize(
    "option", [("--run_name", "tidak-ada"), ("--experiment_name", "tidak-ada")]
)
def test_gate_rejects_unknown_run_or_experiment(store, option):
    with pytest.raises(SystemExit, match="GAGAL"):
        call(evaluate_model, "--tracking_uri", store.uri, *option)


def test_gate_rejects_unfinished_run(store):
    experiment = store.client.get_experiment_by_name(EXPERIMENT).experiment_id
    run = store.client.create_run(experiment, run_name="terputus")
    with pytest.raises(SystemExit, match="FINISHED"):
        call(evaluate_model, "--tracking_uri", store.uri, "--run_name", "terputus")
    with pytest.raises(SystemExit, match="FINISHED"):
        call(registry_ops, "--tracking_uri", store.uri, "register", "--run_name", "terputus")
    store.client.delete_run(run.info.run_id)


def test_best_version_is_selected_by_validation_rmse(production):
    runs = {
        v.version: production.client.get_run(v.run_id)
        for v in production.client.search_model_versions(f"name='{MODEL}'")
    }
    best = min(runs, key=lambda version: runs[version].data.metrics["val_rmse"])
    active = production.client.get_model_version_by_alias(MODEL, "production")
    assert str(active.version) == str(best) and active.current_stage == "Production"
    assert runs[active.version].info.run_name == "besar"


def test_promotion_is_refused_when_gate_fails(store, monkeypatch):
    monkeypatch.setattr(evaluate_model, "check_thresholds", lambda *_: ["mae terlalu besar"])
    with pytest.raises(SystemExit, match="mae terlalu besar"):
        call(registry_ops, "--tracking_uri", store.uri, "promote", "--best", "--stage", "Staging")


def test_promotion_is_refused_for_other_data_version(store, monkeypatch):
    monkeypatch.setattr(registry_ops, "get_dvc_md5", lambda *_: "versi-lain")
    with pytest.raises(SystemExit, match="Promosi ditolak"):
        call(
            registry_ops,
            "--tracking_uri",
            store.uri,
            "promote",
            "--version",
            1,
            "--stage",
            "Staging",
        )
    with pytest.raises(SystemExit, match="Tidak ada versi"):
        call(registry_ops, "--tracking_uri", store.uri, "promote", "--best", "--stage", "Staging")


def test_list_and_export_describe_production(production, tmp_path, capsys):
    call(registry_ops, "--tracking_uri", production.uri, "list")
    assert "production" in capsys.readouterr().out
    output = tmp_path / "reference.yaml"
    call(registry_ops, "--tracking_uri", production.uri, "export", "--output", output)
    reference = yaml.safe_load(output.read_text())
    assert reference["stage"] == "Production" and reference["run_name"] == "besar"
    assert reference["data_source"] == "simulation"


def test_inference_check_loads_production(production, capsys):
    call(inference_check, "--tracking_uri", production.uri)
    assert "[OK]" in capsys.readouterr().out


def test_api_reuses_valid_production_model(production, monkeypatch):
    monkeypatch.setattr(serving, "TRACKING_URI", production.uri)
    monkeypatch.setattr(
        serving.subprocess, "run", lambda *a, **k: pytest.fail("model tidak perlu dilatih ulang")
    )
    model, version = serving.initialize_model()
    assert version.run_id == model.metadata.run_id


def test_api_retrains_when_data_version_changes(production, monkeypatch):
    commands = []
    monkeypatch.setattr(serving, "TRACKING_URI", production.uri)
    monkeypatch.setattr(serving, "verify_data_version", lambda *_: "versi-lain")
    monkeypatch.setattr(serving.subprocess, "run", lambda cmd, check: commands.append(cmd[2]))
    serving.initialize_model()
    assert commands[:2] == ["src.models.train", "src.models.evaluate_model"]
    assert commands[2:] == ["src.models.registry_ops"] * 3


def test_register_best_writes_metadata(store, tmp_path):
    output = tmp_path / "metadata.md"
    call(register_best, "--tracking_uri", store.uri, "--output", output)
    assert "`besar`" in output.read_text() and "`simulation`" in output.read_text()


@pytest.fixture(scope="module")
def station(store):
    """Model stasiun dilatih sekali lalu dipromosikan, seperti saat API pertama kali menyala."""
    config = train_openaq.load_config()
    report = store.root / "report.json"
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("MLFLOW_TRACKING_URI", store.uri)
        call(train_openaq, "--report", report, "--promote")
    return SimpleNamespace(name=config["model_name"], report=json.loads(report.read_text()))


def test_real_model_reproduces_published_report(station):
    """Angka pada model card harus dapat dihasilkan ulang dari kode dan data terversi."""
    published = json.loads(Path(train_openaq.REPORT_FILE).read_text())
    for name in ("model", "persistence", "hourly_mean"):
        actual = station.report["test"]["overall"]["metrics"][name]
        assert actual == pytest.approx(published["test"]["overall"]["metrics"][name], abs=0.02)
    assert station.report["gate"]["passed"]


def walk_trees(trees, row):
    """Cara menelusuri pohon yang sama dengan dashboard/model.js."""
    sums, root = list(trees["base"]), 0
    for size, output in zip(trees["sizes"], trees["output"], strict=True):
        node = root
        while trees["left"][node] >= 0:
            value = row[trees["feature"][node]]
            limit = np.float32(trees["value"][node])
            go_left = trees["missing_left"][node] if np.isnan(value) else value < limit
            node = root + trees["left"][node] + (0 if go_left else 1)
        sums[output] += trees["value"][node]
        root += size
    return sums


def test_dashboard_shows_the_evaluated_predictions(store, station, tmp_path):
    """Angka di halaman publik berasal dari model yang dinilai dan pengukuran asli."""
    reference_file = tmp_path / "reference.json"
    dashboard.build(tmp_path, store.uri, reference_file)
    data = json.loads((tmp_path / "data.json").read_text())
    published = json.loads(Path(train_openaq.REPORT_FILE).read_text())
    assert (tmp_path / "index.html").exists()
    assert data["test"] == published["test"]

    rows = published["test"]["overall"]["rows"]
    assert {len(data[name]) for name in ("h", "y", "p", "lo", "hi", "now")} == {rows}
    parts = zip(*data["contributions"].values(), strict=True)
    for values, predicted in zip(parts, data["p"], strict=True):
        # Pembulatan satu desimal pada enam angka; prediksi negatif dipotong menjadi nol.
        assert max(0, data["base"] + sum(values)) == pytest.approx(predicted, abs=0.36)

    # Pohon yang dikirim ke browser menghasilkan prediksi yang sama dengan modelnya.
    exported = json.loads((tmp_path / "model.json").read_text())
    reference = json.loads(reference_file.read_text())
    assert reference["hours"] == data["h"]
    assert len(reference["edits"]) == len(reference["edits_expected"])
    _, test, _ = dashboard.load_test(dashboard.load_config())
    rows = test[exported["features"]].iloc[::100].to_numpy(dtype=np.float32)
    for row, expected in zip(rows, reference["expected"][::100], strict=True):
        low, high = sorted(walk_trees(exported["interval"], row))
        point = walk_trees(exported["point"], row)[0]
        result = [max(0, point), max(0, low - exported["margin"]), high + exported["margin"]]
        assert result == pytest.approx(expected, abs=0.001)

    readings = dict(zip(data["readings"]["h"], data["readings"]["v"], strict=True))
    assert all(readings[h + 3] == y for h, y in zip(data["h"], data["y"], strict=True))
    assert all(readings[data["h"][i]] == data["now"][i] for i in data["quiz"])
    assert set(data["events"]) == {"miss", "caught", "drop", "false"}
    # Pernyataan pada halaman Keandalan dan model card.
    at_limit = data["alarm"]["thresholds"].index(data["spikes"]["limit"])
    assert data["alarm"]["model"]["new"][at_limit] == data["spikes"]["model"]["new"]
    savings = {entry["cost"]: entry for entry in data["savings"]}
    assert savings[1]["saving"] < 0 < savings[10]["low"]
    assert savings[5]["low"] < 0 < savings[5]["high"]
    assert all(level["model"] < level["persistence"] for level in data["by_forecast"])
    better = [level["model"] < level["persistence"] for level in data["by_outcome"]]
    assert better == [False, True, True, False]


def test_api_forecast_equals_evaluated_prediction(store, station, monkeypatch):
    """Pembacaan mentah lewat API harus memberi angka yang sama dengan evaluasi data uji."""
    monkeypatch.setattr(serving, "TRACKING_URI", store.uri)
    monkeypatch.setattr(
        serving.subprocess, "run", lambda *a, **k: pytest.fail("model tidak perlu dilatih ulang")
    )
    name, forecaster = serving.initialize_station()
    assert name == station.name

    config = train_openaq.load_config()
    frame, dataset = train_openaq.load_experiment_frame(config["dataset"])
    _, test = split_test(frame, config["test_start"])
    observations = clean_observations(pd.read_csv(dataset.raw), dataset)[0].dropna()
    columns = forecaster.point.get_booster().feature_names
    # Baris terisi: jam terakhir terukur dan riwayat cukup, seperti syarat API.
    usable = test[
        test["timestamp"].isin(observations["timestamp"]) & test["pm2_5_mean_24h"].notna()
    ]
    rows = usable.sample(150, random_state=0)
    point = predict_point(forecaster.point, rows[columns])
    low, high = predict_interval(forecaster.interval, rows[columns], forecaster.margin)
    for i, latest in enumerate(rows["timestamp"]):
        age = latest - observations["timestamp"]
        recent = observations[(age >= pd.Timedelta(0)) & (age <= pd.Timedelta(hours=24))]
        result = forecaster.forecast(recent[["timestamp", "pm2_5"]])
        assert result["pm2_5"] == pytest.approx(point[i], abs=1e-4)
        assert result["interval_90"] == pytest.approx([low[i], high[i]], abs=1e-4)


def test_candidate_does_not_replace_the_served_model(store, station):
    served = store.client.get_model_version_by_alias(station.name, "production")
    train_openaq.register(station.name, served.run_id, {"interval_margin": 1.0}, "candidate")
    candidate = store.client.get_model_version_by_alias(station.name, "candidate")
    assert candidate.version != served.version and candidate.tags["interval_margin"] == "1.0"
    after = store.client.get_model_version_by_alias(station.name, "production")
    assert after.version == served.version


def test_api_retrains_station_model_when_config_changes(store, station, monkeypatch):
    commands = []
    monkeypatch.setattr(serving, "TRACKING_URI", store.uri)
    monkeypatch.setattr(serving, "config_md5", lambda: "konfigurasi-lain")
    monkeypatch.setattr(serving.subprocess, "run", lambda cmd, **k: commands.append(cmd))
    serving.initialize_station()
    assert "src.models.train_openaq" in commands[0] and "--promote" in commands[0]


def test_serving_snapshot_matches_production(store, station, tmp_path):
    """Image replika membungkus versi stasiun yang sama dengan yang dilayani `/forecast`."""
    prepare_serving.prepare(store.uri, tmp_path)
    reference = json.loads((tmp_path / "model_reference.json").read_text())
    active = store.client.get_model_version_by_alias(station.name, "production")
    assert reference["run_id"] == active.run_id
    assert reference["data_source"] == "openaq_historical"

    split = json.loads((tmp_path / "request.json").read_text())["dataframe_split"]
    model = mlflow.pyfunc.load_model(str(tmp_path / "model"))
    assert split["columns"] == model.metadata.get_input_schema().input_names()
    assert None in split["data"][-1] and None not in split["data"][0]
    frame = pd.DataFrame(split["data"], columns=split["columns"], dtype=float)
    point = StationForecaster.load(station.name).point
    assert model.predict(frame) == pytest.approx(point.predict(frame))

    replay = pd.read_csv(tmp_path / "replay.csv", parse_dates=["timestamp"])
    assert replay["timestamp"].min() >= pd.Timestamp("2022-01-01", tz="UTC")
    assert len(replay) == station.report["test"]["overall"]["rows"]
