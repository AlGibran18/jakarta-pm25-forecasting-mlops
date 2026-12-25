"""Unduh riwayat PM2.5 per jam dari arsip publik OpenAQ (S3, tanpa kunci API).

Nilai disimpan persis seperti di arsip, termasuk kode galat seperti -999. Pembersihan
dilakukan terpisah di src/features/preprocess.py agar keputusannya dapat ditelusuri.
"""

import argparse
import gzip
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.data.datasets import get_dataset, validate_source

ARCHIVE_URL = "https://openaq-data-archive.s3.amazonaws.com"
S3_NAMESPACE = "{http://s3.amazonaws.com/doc/2006-03-01/}"
STATIONS = {"openaq_historical": 8637, "openaq_jakarta_south": 8320}  # dataset: lokasi OpenAQ
PARAMETER, UNIT = "pm25", "µg/m³"


def create_session(workers):
    session = requests.Session()
    retry = Retry(total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=workers))
    return session


def list_keys(session, location_id, year):
    """Daftar seluruh berkas harian satu tahun, mengikuti paginasi S3."""
    params = {
        "list-type": "2",
        "prefix": f"records/csv.gz/locationid={location_id}/year={year}/",
    }
    keys = []
    while True:
        response = session.get(ARCHIVE_URL + "/", params=params, timeout=30)
        response.raise_for_status()
        tree = ElementTree.fromstring(response.content)
        keys += [node.text for node in tree.iter(f"{S3_NAMESPACE}Key")]
        token = tree.findtext(f"{S3_NAMESPACE}NextContinuationToken")
        if not token:
            return keys
        params["continuation-token"] = token


def parse_day(content, location_id):
    """Ambil PM2.5 dari satu berkas harian dan ubah waktunya ke UTC."""
    df = pd.read_csv(io.BytesIO(gzip.decompress(content)))
    if set(df["location_id"].unique()) != {location_id}:
        raise ValueError(f"Berkas arsip bukan milik lokasi {location_id}")
    df = df[df["parameter"] == PARAMETER]
    if not set(df["units"].unique()) <= {UNIT}:
        raise ValueError(f"Satuan PM2.5 tidak dikenal: {df['units'].unique()}")
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime(df["datetime"], utc=True),
            "pm2_5": pd.to_numeric(df["value"], errors="raise").astype(float),
        }
    )


def fetch_history(location_id, start_year, end_year, workers=16):
    session = create_session(workers)

    def download(key):
        response = session.get(f"{ARCHIVE_URL}/{key}", timeout=30)
        response.raise_for_status()
        return parse_day(response.content, location_id)

    with ThreadPoolExecutor(workers) as pool:
        years = range(start_year, end_year + 1)
        keys = [
            k
            for found in pool.map(lambda y: list_keys(session, location_id, y), years)
            for k in found
        ]
        if not keys:
            raise ValueError(f"Arsip OpenAQ tidak memuat lokasi {location_id} pada periode ini")
        frames = list(pool.map(download, keys))
    return pd.concat(frames, ignore_index=True).sort_values("timestamp", ignore_index=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", choices=sorted(STATIONS), default="openaq_historical")
    p.add_argument("--start-year", type=int, default=2016)
    p.add_argument("--end-year", type=int, default=2025)
    p.add_argument("--output", default=None)
    args = p.parse_args()
    dataset = get_dataset(args.dataset)
    path = Path(args.output or dataset.raw)
    data = fetch_history(STATIONS[args.dataset], args.start_year, args.end_year)
    data["source"] = dataset.source
    validate_source(data["source"], path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    data.to_csv(temporary, index=False)
    temporary.replace(path)
    first, last = data["timestamp"].iloc[0], data["timestamp"].iloc[-1]
    print(f"[OK] {len(data)} baris ({first} s.d. {last}) -> {path}")


if __name__ == "__main__":
    main()
