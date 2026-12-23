"""Tarik riwayat polusi udara Open-Meteo untuk koordinat stasiun, tanpa API key.

Nilainya adalah estimasi model CAMS pada sel grid yang luas, bukan pengukuran stasiun.
"""

import argparse
from pathlib import Path

import pandas as pd

from src.data.datasets import get_dataset
from src.data.http import get_json
from src.data.ingest_owm import LATITUDE, LONGITUDE

API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
FIRST_DAY = "2022-08-04"  # data untuk Jakarta kosong sebelum tanggal ini
VARIABLES = {
    "pm2_5": "pm2_5",
    "pm10": "pm10",
    "no2": "nitrogen_dioxide",
    "so2": "sulphur_dioxide",
    "co": "carbon_monoxide",
}


def fetch_history(start, end):
    """Riwayat per jam dari `start` sampai `end` (UTC); nilai kosong tetap kosong."""
    start = max(pd.Timestamp(start), pd.Timestamp(FIRST_DAY, tz="UTC"))
    end = pd.Timestamp(end)
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": f"{start:%Y-%m-%d}",
        "end_date": f"{end:%Y-%m-%d}",
        "hourly": ",".join(VARIABLES.values()),
        "timezone": "GMT",
    }
    hourly = get_json(API_URL, params, "Open-Meteo").get("hourly", {})
    if any(name not in hourly for name in ("time", *VARIABLES.values())):
        raise ValueError("Respons Open-Meteo tidak memuat seluruh polutan wajib")
    df = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(hourly["time"], utc=True),
            **{column: pd.Series(hourly[v], dtype=float) for column, v in VARIABLES.items()},
        }
    )
    # API mengisi sisa hari ini dengan prakiraan; jam yang belum terjadi harus dibuang.
    df = df[df["timestamp"].between(start, end)].reset_index(drop=True)
    if df["pm2_5"].notna().sum() == 0:
        raise ValueError("Open-Meteo tidak mengembalikan data pada periode ini")
    df["source"] = get_dataset("openmeteo_live").source
    return df


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", default=FIRST_DAY)
    p.add_argument("--end", default=None, help="kosong = sekarang")
    p.add_argument("--output", default=get_dataset("openmeteo_live").raw)
    args = p.parse_args()
    end = pd.Timestamp(args.end, tz="UTC") if args.end else pd.Timestamp.now("UTC").floor("h")
    df = fetch_history(pd.Timestamp(args.start, tz="UTC"), end)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"[OK] {len(df)} baris, {df['timestamp'].min()} s.d. {df['timestamp'].max()} -> {path}")


if __name__ == "__main__":
    main()
