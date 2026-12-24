"""Hitungan dan halaman dashboard publik. Kecocokan dengan model diuji di test_registry_flow."""

import re

import pandas as pd
import pytest

from src.dashboard import build


@pytest.fixture
def frame():
    """Empat jam: lonjakan terlewat, lonjakan tertangkap, tetap tinggi, dan alarm salah."""
    return pd.DataFrame(
        {
            "now": [20.0, 40.0, 60.0, 50.0],
            "p": [30.0, 56.0, 40.0, 58.0],
            "y": [90.0, 55.0, 70.0, 30.0],
            "lo": [10.0, 40.0, 20.0, 40.0],
            "hi": [60.0, 80.0, 50.0, 90.0],
            "complete": [True] * 4,
        }
    )


def test_spike_report_counts_new_spikes_and_false_alarms(frame):
    report = build.spike_report(frame)
    assert (report["high"], report["new"]) == (3, 2)
    assert report["model"] == {"alarms": 2, "hit": 1, "false": 1, "new": 1}
    assert report["upper"] == {"alarms": 3, "hit": 2, "false": 1, "new": 2}
    # Persistence tidak mungkin menangkap lonjakan baru: nilainya sekarang masih rendah.
    assert report["persistence"] == {"alarms": 1, "hit": 1, "false": 0, "new": 0}


def test_direction_ignores_small_predicted_changes(frame):
    small = pd.DataFrame({"now": [20.0], "p": [24.0], "y": [10.0]})
    result = build.direction_accuracy(pd.concat([frame, small]))
    assert result["rows"] == 4
    assert result["accuracy"] == 0.5


def test_error_levels_cover_every_row_once(frame):
    levels = build.error_by_level(build.OUTCOME_LEVELS[2:], frame["y"], frame)
    assert [level["n"] for level in levels] == [0, 3]
    assert levels[-1]["to"] is None
    assert levels[-1]["model"] == pytest.approx((60 + 1 + 30) / 3, abs=0.01)
    assert levels[-1]["coverage"] == pytest.approx(1 / 3, abs=0.001)


def test_events_include_the_worst_miss(frame):
    events = build.notable_events(frame)
    assert events == {"miss": 0, "caught": 1, "false": 3}


def test_build_stops_when_predictions_differ_from_published_report(frame):
    def published(model_mae):
        metrics = {"model": {"mae": model_mae}, "persistence": {"mae": 28.75}}
        return {"test": {"overall": {"rows": 4, "metrics": metrics}}}

    actual = float((frame["y"] - frame["p"]).abs().mean())
    build.check_published(frame, published(actual))
    with pytest.raises(SystemExit, match="MAE model"):
        build.check_published(frame, published(actual - 1))
    with pytest.raises(SystemExit, match="Jumlah baris"):
        build.check_published(frame.head(3), published(actual))


def test_page_has_every_element_used_by_the_scripts():
    page = (build.PAGE / "index.html").read_text(encoding="utf-8")
    ids = re.findall(r'\bid="([\w-]+)"', page)
    assert len(ids) == len(set(ids))
    scripts = "".join(path.read_text(encoding="utf-8") for path in build.PAGE.glob("*.js"))
    assert set(re.findall(r'\$\("([\w-]+)"\)', scripts)) <= set(ids)


def test_page_labels_replayed_data_and_sources():
    page = (build.PAGE / "index.html").read_text(encoding="utf-8")
    assert page.count("bukan kondisi saat ini") == 2
    assert "Estimasi Open-Meteo, bukan pengukuran" in page
    assert "Ilustrasi:" in page and "OpenAQ" in page and "CC BY 4.0" in page
