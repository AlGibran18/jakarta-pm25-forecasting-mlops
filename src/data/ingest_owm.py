"""Tarik riwayat polusi udara OpenWeatherMap untuk satu koordinat.

Nilainya adalah estimasi model OpenWeatherMap, bukan pengukuran stasiun.
"""

import argparse
import os
from datetime import timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from src.data.datasets import get_dataset
from src.features.schema import POLLUTANTS

HISTORY_URL = "https://api.openweathermap.org/data/2.5/air_pollution/history"
# Koordinat stasiun OpenAQ, agar kedua sumber dapat dibandingkan pada lokasi yang sama.
LATITUDE, LONGITUDE = -6.182536, 106.834236
CHUNK = timedelta(days=90)


def request_chunk(api_key, start, end):
    params = {
        "lat": LATITUDE,
        "lon": LONGITUDE,
        "start": int(start.timestamp()),
        "end": int(end.timestamp()),
        "appid": api_key,
    }
    try:
        response = requests.get(HISTORY_URL, params=params, timeout=60)
    except requests.RequestException:
        # Pesan asli memuat URL beserta API key.
        raise RuntimeError("Koneksi OpenWeatherMap gagal") from None
    if response.status_code != 200:
        raise RuntimeError(f"OpenWeatherMap gagal: HTTP {response.status_code}")
    return response.json().get("list", [])


def parse_records(records):
    rows = []
    for record in records:
        components = record.get("components", {})
        if any(column not in components for column in POLLUTANTS):
            raise ValueError("Respons OpenWeatherMap tidak memuat seluruh polutan wajib")
        rows.append({"timestamp": record["dt"], **{c: float(components[c]) for c in POLLUTANTS}})
    df = pd.DataFrame(rows, columns=["timestamp", *POLLUTANTS])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
    if (df["timestamp"] != df["timestamp"].dt.floor("h")).any():
        raise ValueError("Riwayat OpenWeatherMap tidak berada pada grid per jam")
    return df


def fetch_history(api_key, start, end):
    if not api_key:
        raise ValueError("OWM_API_KEY belum diisi")
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    frames = []
    while start < end:
        stop = min(start + CHUNK, end)
        frames.append(parse_records(request_chunk(api_key, start, stop)))
        start = stop
    if not frames or all(frame.empty for frame in frames):
        raise ValueError("OpenWeatherMap tidak mengembalikan data pada periode ini")
    # Batas antarpotongan dikembalikan dua kali oleh API.
    df = pd.concat(frames).drop_duplicates().sort_values("timestamp", ignore_index=True)
    df["source"] = get_dataset("owm_live").source
    return df


def main():
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", required=True)
    p.add_argument("--end", default=None, help="kosong = sekarang")
    p.add_argument("--output", default=get_dataset("owm_live").raw)
    args = p.parse_args()
    end = pd.Timestamp(args.end, tz="UTC") if args.end else pd.Timestamp.now("UTC").floor("h")
    df = fetch_history(os.getenv("OWM_API_KEY", ""), pd.Timestamp(args.start, tz="UTC"), end)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"[OK] {len(df)} baris -> {path}")


if __name__ == "__main__":
    main()
