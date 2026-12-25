import pandas as pd
import pytest

from src.data.datasets import get_dataset, load_datasets, validate_source
from src.data.ingest_data import append_records, generate_simulation


def test_registry_keeps_simulation_and_real_data_apart():
    datasets = load_datasets()
    assert set(datasets) == {
        "simulation",
        "openaq_historical",
        "openaq_jakarta_south",
        "openmeteo_live",
        "owm_live",
    }
    assert all(name == d.source for name, d in datasets.items())
    assert datasets["openaq_historical"].pollutants == ["pm2_5"]


def test_shared_path_between_datasets_rejected(tmp_path):
    entry = (
        "{source: %s, raw: same.csv, features: %s.csv, pollutants: [pm2_5], "
        "max_valid: null, negative: reject, versioned: false}"
    )
    path = tmp_path / "datasets.yaml"
    path.write_text(f"a: {entry % ('a', 'a')}\nb: {entry % ('b', 'b')}\n")
    with pytest.raises(ValueError, match="raw"):
        load_datasets(path)


def test_unknown_dataset_rejected():
    with pytest.raises(ValueError, match="tidak dikenal"):
        get_dataset("lainnya")


@pytest.mark.parametrize("sources", [["tidak_dikenal"], ["simulation", "owm_live"], [None]])
def test_unknown_or_mixed_source_rejected(sources):
    with pytest.raises(ValueError, match="Sumber"):
        validate_source(pd.Series(sources))


def test_simulation_cannot_be_written_to_real_dataset():
    data = generate_simulation("2026-09-01", 2)
    with pytest.raises(ValueError, match="openaq_historical"):
        append_records(data, get_dataset("openaq_historical").raw)
