"""Tarik riwayat polusi udara OpenWeatherMap untuk satu koordinat.

Nilainya adalah estimasi model OpenWeatherMap, bukan pengukuran stasiun. Jalur hidup memakai
Open-Meteo karena API ini hanya menjawab riwayat sekitar 3 hari terakhir (Desember 2026).
"""

import argparse
import os
import time
from datetime import timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from src.data.datasets import get_dataset
from src.data.http import TIMEOUT, get_json
from src.features.schema import POLLUTANTS

HISTORY_URL = "https://api.openweathermap.org/data/2.5/air_pollution/history"
# Koordinat stasiun OpenAQ, agar kedua sumber dapat dibandingkan pada lokasi yang sama.
LATITUDE, LONGITUDE = -6.182536, 106.834236
CHUNK = timedelta(days=30)


def request_chunk(api_key, start, end):
    params = {
        "lat": LATITUDE,
        "lon": LONGITUDE,
        "start": int(start.timestamp()),
        "end": int(end.timestamp()),
        "appid": api_key,
    }
    label = f"OpenWeatherMap pada {start:%Y-%m-%d}"
    return get_json(HISTORY_URL, params, label).get("list", [])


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


def check_api(api_key, now):
    """Uji beberapa permintaan kecil dan laporkan status serta waktunya, tanpa kunci."""
    base = HISTORY_URL.removesuffix("/history")
    place = {"lat": LATITUDE, "lon": LONGITUDE}

    def history(days, ago=0):
        end = now - pd.Timedelta(days=ago)
        start = end - pd.Timedelta(days=days)
        return {**place, "start": int(start.timestamp()), "end": int(end.timestamp())}

    cases = {
        "kunci sengaja salah": (base, place, "bukan-kunci"),
        "data saat ini": (base, place, api_key),
        "riwayat 1 hari terakhir": (HISTORY_URL, history(1), api_key),
        "riwayat 3 hari terakhir": (HISTORY_URL, history(3), api_key),
        **{
            f"riwayat 1 hari, {ago} hari lalu": (HISTORY_URL, history(1, ago), api_key)
            for ago in (3, 7, 30, 365)
        },
    }
    results = {}
    for name, (url, params, key) in cases.items():
        started = time.monotonic()
        try:
            response = requests.get(url, params={**params, "appid": key}, timeout=TIMEOUT)
            outcome = f"HTTP {response.status_code}"
            if response.status_code == 200:
                outcome += f", {len(response.json().get('list', []))} baris"
        except requests.RequestException as error:
            outcome = type(error).__name__
        results[name] = outcome
        print(f"- {name}: {outcome} ({time.monotonic() - started:.1f} detik)")
    return results


def main():
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--start", help="awal riwayat, misalnya 2024-01-01")
    mode.add_argument("--check", action="store_true", help="hanya periksa apakah API menjawab")
    p.add_argument("--end", default=None, help="kosong = sekarang")
    p.add_argument("--output", default=get_dataset("owm_live").raw)
    args = p.parse_args()
    if args.check:
        check_api(os.getenv("OWM_API_KEY", ""), pd.Timestamp.now("UTC").floor("h"))
        return
    end = pd.Timestamp(args.end, tz="UTC") if args.end else pd.Timestamp.now("UTC").floor("h")
    df = fetch_history(os.getenv("OWM_API_KEY", ""), pd.Timestamp(args.start, tz="UTC"), end)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"[OK] {len(df)} baris -> {path}")


if __name__ == "__main__":
    main()
