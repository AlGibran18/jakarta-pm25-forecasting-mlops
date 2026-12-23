import json
import traceback
from datetime import UTC, datetime
from types import SimpleNamespace

import pandas as pd
import pytest
from prometheus_client.parser import text_string_to_metric_families

from src.data import ingest_openmeteo, ingest_owm
from src.data.ingest_data import generate_simulation
from src.features.schema import POLLUTANTS
from src.monitoring.exporter import render
from src.monitoring.live import load_config, retrain_reasons, run, summarize
from src.monitoring.store import ModelStore, decide_promotion

NOW = datetime(2026, 12, 1, tzinfo=UTC)
KEY = "private-test-key"
LIMITS = {"mae_max": 15.0, "mae_skill_min": 0.05}


class FakeModel:
    def save_model(self, path):
        path.write_text("model")


@pytest.fixture
def store(tmp_path):
    return ModelStore(tmp_path)


def add(store, keep=5):
    return store.promote(FakeModel(), {"metrics": {}}, "2026-01-01", "tes", keep)


def active(store):
    return json.loads(store.champion_file.read_text())["version"]


@pytest.mark.parametrize(
    ("champion", "challenger", "violations", "expected"),
    [
        (10.0, 9.4, [], True),
        (10.0, 9.5, [], False),  # tepat 5% belum cukup: harus LEBIH dari 5%
        (10.0, 9.6, [], False),
        (10.0, 11.0, [], False),
        (10.0, 5.0, ["mae_skill"], False),
        (None, 9.0, [], True),
        (None, 9.0, ["mae"], False),
    ],
)
def test_promotion_rule(champion, challenger, violations, expected):
    promoted, reason = decide_promotion(champion, challenger, violations, 0.05)
    assert promoted is expected and reason


def test_every_promotion_and_rollback_is_logged(store):
    assert [add(store), add(store)] == [1, 2]
    assert store.rollback("2026-01-02", "galat naik") == 1
    assert active(store) == 1
    last = store.log()[-1]
    assert (last["action"], last["from"], last["to"]) == ("rollback", 2, 1)
    assert last["reason"] == "galat naik"
    with pytest.raises(ValueError, match="rollback"):
        store.rollback("2026-01-03", "lagi")


def test_version_numbers_are_never_reused(store):
    add(store), add(store)
    store.rollback("2026-01-02", "x")
    assert add(store) == 3
    assert store.rollback("2026-01-03", "x") == 1


def test_pruning_keeps_active_and_previous(store):
    for _ in range(6):
        add(store, keep=2)
    kept = {p.name for p in (store.root / "models").iterdir()}
    assert kept == {"v5", "v6"} and store.rollback("t", "x") == 5


def test_rollback_without_history_fails(store):
    with pytest.raises(ValueError, match="rollback"):
        store.rollback("t", "x")


def test_retrain_triggers():
    stable, drifted = {"drifted": []}, {"drifted": ["pm2_5"]}
    good, bad = {"mae": 5.0, "mae_skill": 0.2}, {"mae": 16.0, "mae_skill": 0.2}
    assert retrain_reasons(stable, good, LIMITS) == []
    assert "pm2_5" in retrain_reasons(drifted, good, LIMITS)[0]
    assert "mae" in retrain_reasons(stable, bad, LIMITS)[0]
    assert retrain_reasons(stable, None, LIMITS) and retrain_reasons(stable, good, LIMITS, True)


@pytest.fixture(scope="module")
def simulated():
    config = load_config()
    config.update(dataset="simulation", history_days=500)
    config["params"] = {"n_estimators": 30, "learning_rate": 0.2, "max_depth": 3}
    return config, generate_simulation("2025-07-01", 24 * 500)


def test_full_cycle_trains_once_then_stays_quiet(simulated, tmp_path):
    config, raw = simulated
    first = run(raw, tmp_path, config, NOW)
    assert first["decision"]["promoted"] and first["decision"]["version"] == 1
    metadata = ModelStore(tmp_path).champion()[0]
    assert pd.Timestamp(metadata["trained_until"]) <= pd.Timestamp(first["window"]["start"])

    second = run(raw, tmp_path, config, NOW)
    assert second["retrain_reasons"] == [] and second["decision"] is None
    assert second["champion"]["metrics"] == first["challenger"]["metrics"]

    # Penantang identik tidak memperbaiki MAE, jadi model aktif tidak berubah.
    forced = run(raw, tmp_path, config, NOW, force=True)
    assert not forced["decision"]["promoted"] and active(ModelStore(tmp_path)) == 1
    assert len((tmp_path / "history.jsonl").read_text().splitlines()) == 3
    assert "DATA SIMULASI" in summarize(forced)

    families = {f.name: f for f in text_string_to_metric_families(render(tmp_path / "report.json"))}
    assert families["pm25_live_active_model_version"].samples[0].value == 1
    assert {s.labels["feature"] for s in families["pm25_drift_psi"].samples} == set(POLLUTANTS)
    assert {s.labels["source"] for s in families["pm25_drift_psi"].samples} == {"simulation"}


def test_drift_triggers_retraining(simulated, tmp_path):
    config, raw = simulated
    run(raw, tmp_path, config, NOW)
    shifted = raw.copy()
    recent = shifted["timestamp"] > shifted["timestamp"].max() - pd.Timedelta(days=30)
    shifted.loc[recent, POLLUTANTS] *= 2
    report = run(shifted, tmp_path, config, NOW)
    assert "pm2_5" in report["drift"]["drifted"]
    assert any("drift" in reason for reason in report["retrain_reasons"])
    assert report["decision"] is not None


def test_active_model_from_another_source_is_refused(simulated, tmp_path):
    config, raw = simulated
    run(raw, tmp_path, config, NOW)
    live = raw.assign(source="openmeteo_live")
    with pytest.raises(ValueError, match="folder status yang terpisah"):
        run(live, tmp_path, {**config, "dataset": "openmeteo_live"}, NOW)


def test_exporter_without_report(tmp_path):
    assert "pm25_live_report_available 0" in render(tmp_path / "tidak_ada.json")


def fake_records(start, end):
    hours = range(int(start.timestamp()), int(end.timestamp()) + 1, 3600)
    return [{"dt": t, "components": dict.fromkeys(POLLUTANTS, 1.0)} for t in hours]


def test_owm_history_joins_chunks_without_duplicates(monkeypatch):
    monkeypatch.setattr(ingest_owm, "request_chunk", lambda key, s, e: fake_records(s, e))
    start, end = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2024-07-01", tz="UTC")
    df = ingest_owm.fetch_history("k", start, end)
    assert len(df) == 24 * 182 + 1 and not df["timestamp"].duplicated().any()
    assert set(df["source"]) == {"owm_live"}


@pytest.fixture
def owm(monkeypatch):
    """Ganti jaringan dengan daftar jawaban; kembalikan pemanggil dan jumlah permintaan."""

    def prepare(*answers):
        calls = []

        def get(*args, **kwargs):
            calls.append(kwargs)
            answer = answers[min(len(calls), len(answers)) - 1]
            if isinstance(answer, Exception):
                raise answer
            return SimpleNamespace(status_code=answer, json=lambda: {"list": ["data"]})

        monkeypatch.setattr(ingest_owm.requests, "get", get)
        monkeypatch.setattr(ingest_owm.time, "sleep", lambda seconds: None)
        start = pd.Timestamp("2024-01-01", tz="UTC")
        return calls, lambda: ingest_owm.request_chunk(KEY, start, start)

    return prepare


def test_owm_temporary_failures_are_retried(owm):
    calls, request = owm(ingest_owm.requests.ReadTimeout("lambat"), 503, 429, 200)
    assert request() == ["data"] and len(calls) == 4


def test_owm_rejected_key_is_not_retried(owm):
    calls, request = owm(401)
    with pytest.raises(RuntimeError, match="1 percobaan: HTTP 401"):
        request()
    assert len(calls) == 1


def test_owm_errors_never_expose_key(owm):
    calls, request = owm(ingest_owm.requests.ConnectionError(f"https://x/?appid={KEY}"))
    with pytest.raises(RuntimeError, match="4 percobaan: ConnectionError") as error:
        request()
    text = "".join(traceback.format_exception(error.value))
    assert KEY not in text and len(calls) == 4


def test_owm_requires_key():
    start = pd.Timestamp("2024-01-01", tz="UTC")
    with pytest.raises(ValueError, match="OWM_API_KEY"):
        ingest_owm.fetch_history("", start, start)


def test_owm_check_reports_each_case_without_key(owm, capsys):
    owm(401, 200, ingest_owm.requests.ReadTimeout(KEY), 200)
    results = ingest_owm.check_api(KEY, pd.Timestamp("2026-01-01", tz="UTC"))
    assert list(results.values())[:3] == ["HTTP 401", "HTTP 200, 1 baris", "ReadTimeout"]
    assert KEY not in capsys.readouterr().out


def openmeteo_answer(hours, start="2026-01-01"):
    times = pd.date_range(start, periods=hours, freq="h").strftime("%Y-%m-%dT%H:%M").tolist()
    values = [None, *range(1, hours)]
    return {"hourly": {"time": times, **dict.fromkeys(ingest_openmeteo.VARIABLES.values(), values)}}


def test_openmeteo_drops_forecast_hours_and_keeps_gaps(monkeypatch):
    monkeypatch.setattr(ingest_openmeteo, "get_json", lambda *a: openmeteo_answer(24))
    start = pd.Timestamp("2026-01-01", tz="UTC")
    df = ingest_openmeteo.fetch_history(start, start + pd.Timedelta(hours=10))
    assert len(df) == 11 and df["timestamp"].max() == start + pd.Timedelta(hours=10)
    assert df[POLLUTANTS].iloc[0].isna().all() and df["co"].iloc[10] == 10
    assert set(df["source"]) == {"openmeteo_live"}


def test_openmeteo_rejects_incomplete_or_empty_answers(monkeypatch):
    start = pd.Timestamp("2026-01-01", tz="UTC")
    answer = openmeteo_answer(1)
    monkeypatch.setattr(ingest_openmeteo, "get_json", lambda *a: answer)
    with pytest.raises(ValueError, match="tidak mengembalikan data"):
        ingest_openmeteo.fetch_history(start, start)
    del answer["hourly"]["carbon_monoxide"]
    with pytest.raises(ValueError, match="polutan wajib"):
        ingest_openmeteo.fetch_history(start, start)
