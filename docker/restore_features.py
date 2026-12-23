"""Pulihkan raw dan fitur dari cache Git/DVC, tanpa memalsukan versi data."""

import hashlib
import shutil
from pathlib import Path

import yaml

POINTERS = [
    "data/raw/air_quality_raw.csv.dvc",
    "data/processed/features.csv.dvc",
    "data/raw/openaq_jakarta_central.csv.dvc",
    "data/processed/features_openaq.csv.dvc",
]

for pointer in map(Path, POINTERS):
    metadata = yaml.safe_load(pointer.read_text())["outs"][0]
    checksum = metadata["md5"]
    source = Path("dvc_ci_store/files/md5") / checksum[:2] / checksum[2:]
    if hashlib.md5(source.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Checksum snapshot tidak cocok: {pointer}")
    shutil.copyfile(source, pointer.parent / metadata["path"])
