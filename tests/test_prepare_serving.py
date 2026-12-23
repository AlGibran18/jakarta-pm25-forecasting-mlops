from types import SimpleNamespace as NS

import pytest

from src.models.prepare_serving import validate_production

EXPECTED = {
    "data_version_md5": "features",
    "raw_data_version_md5": "raw",
    "evaluation_protocol": "protokol",
    "config_md5": "konfigurasi",
    "data_source": "openaq_historical",
}
LIMITS = {"mae_max": 15, "mae_skill_min": 0.05}


def candidate():
    tags = dict(EXPECTED)
    return NS(tags={"config_md5": tags.pop("config_md5")}), NS(
        info=NS(status="FINISHED"),
        data=NS(tags=tags, metrics={"mae": 9.0, "mae_skill": 0.1, "cv_mae": 10.0}),
    )


def test_reject_unfinished_run_even_when_selected_by_production_alias():
    version, run = candidate()
    run.info.status = "FAILED"
    with pytest.raises(ValueError, match="FINISHED"):
        validate_production(version, run, EXPECTED, LIMITS)


@pytest.mark.parametrize("tag", EXPECTED)
def test_reject_model_from_different_lineage(tag):
    version, run = candidate()
    (version.tags if tag in version.tags else run.data.tags)[tag] = "stale"
    with pytest.raises(ValueError, match="Lineage"):
        validate_production(version, run, EXPECTED, LIMITS)


@pytest.mark.parametrize(("metric", "value"), [("mae", 20), ("mae_skill", 0.01)])
def test_reject_model_that_fails_quality_gate(metric, value):
    version, run = candidate()
    run.data.metrics[metric] = value
    with pytest.raises(ValueError, match="gerbang kualitas"):
        validate_production(version, run, EXPECTED, LIMITS)


def test_reject_model_without_validation_score():
    version, run = candidate()
    del run.data.metrics["cv_mae"]
    with pytest.raises(ValueError, match="MAE validasi"):
        validate_production(version, run, EXPECTED, LIMITS)


def test_accept_finished_production_with_current_lineage():
    version, run = candidate()
    validate_production(version, run, EXPECTED, LIMITS)
