"""Registri dataset: jalur berkas, polutan, dan provenance dari configs/datasets.yaml."""

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = ROOT / "configs/datasets.yaml"
DEFAULT_DATASET = "simulation"


@dataclass(frozen=True)
class Dataset:
    name: str
    source: str
    raw: str
    features: str
    pollutants: list[str]
    max_valid: float | None
    negative: str
    versioned: bool


def load_datasets(path=CONFIG_FILE):
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    datasets = {name: Dataset(name=name, **values) for name, values in config.items()}
    for field in ("source", "raw", "features"):
        values = [getattr(d, field) for d in datasets.values()]
        if len(set(values)) != len(values):
            raise ValueError(f"Dataset harus terpisah: nilai `{field}` dipakai lebih dari sekali")
    for d in datasets.values():
        if d.negative not in {"reject", "missing"}:
            raise ValueError(f"{d.name}: negative harus 'reject' atau 'missing'")
    return datasets


def get_dataset(name):
    datasets = load_datasets()
    if name not in datasets:
        raise ValueError(f"Dataset '{name}' tidak dikenal; pilihan: {sorted(datasets)}")
    return datasets[name]


def validate_source(sources, path=None):
    """Pastikan sumber dikenal, tunggal, dan sesuai dengan berkas dataset yang dituju."""
    sources = set(sources)
    datasets = load_datasets().values()
    known = {d.source for d in datasets}
    if len(sources) != 1 or not sources <= known:
        raise ValueError(f"Sumber harus tunggal dan salah satu dari {sorted(known)}: {sources}")
    source = sources.pop()
    if path is not None:
        target = Path(path).resolve()
        for d in datasets:
            if target == (ROOT / d.raw).resolve() and d.source != source:
                raise ValueError(f"Sumber '{source}' tidak boleh ditulis ke dataset '{d.name}'")
    return source
