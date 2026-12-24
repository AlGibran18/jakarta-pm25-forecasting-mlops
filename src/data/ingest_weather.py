"""Unduh cuaca historis ERA5 lewat Open-Meteo untuk koordinat stasiun, tanpa kunci API.

ERA5 adalah analisis ulang pada sel grid sekitar 25 km, bukan pengukuran di stasiun, dan baru
tersedia beberapa hari kemudian. Datanya untuk eksperimen, bukan untuk prakiraan langsung.
"""

import argparse
from pathlib import Path

import pandas as pd
import yaml

from src.data.datasets import ROOT
from src.data.http import get_json

API_URL = "https://archive-api.open-meteo.com/v1/archive"
CONFIG_FILE = ROOT / "configs/weather.yaml"


def load_weather_config(path=CONFIG_FILE):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def expected_hours(config):
    """Seluruh jam UTC pada periode dataset, termasuk jam terakhir hari penutup."""
    end = pd.Timestamp(config["end"], tz="UTC") + pd.Timedelta(hours=23)
    return pd.date_range(pd.Timestamp(config["start"], tz="UTC"), end, freq="h")


def validate_weather(df, config):
    """Tolak data yang berlubang, ganda, tercampur, di luar batas, atau kosong tanpa penjelasan."""
    if set(df["source"]) != {config["source"]}:
        raise ValueError(f"Sumber cuaca harus '{config['source']}'")
    expected = expected_hours(config)
    if len(df) != len(expected) or not (df["timestamp"].to_numpy() == expected.to_numpy()).all():
        raise ValueError("Jam cuaca harus lengkap, berurutan, dan tidak ganda")
    for name, rule in config["variables"].items():
        values = df[name]
        if not values.dropna().between(rule["min"], rule["max"]).all():
            raise ValueError(f"{name}: nilai di luar {rule['min']}–{rule['max']} {rule['unit']}")
        gap = config["known_gaps"].get(name)
        known = df["timestamp"].between(*map(pd.Timestamp, gap)) if gap else False
        if (values.isna() & ~pd.Series(known, index=df.index)).any():
            raise ValueError(f"{name}: ada jam kosong di luar celah yang sudah diketahui")
    return df


def parse_weather(response, config):
    """Ubah respons API menjadi tabel dan pastikan satuannya sesuai konfigurasi."""
    hourly, units = response.get("hourly", {}), response.get("hourly_units", {})
    for name, rule in config["variables"].items():
        if name not in hourly:
            raise ValueError(f"Respons cuaca tidak memuat {name}")
        if units.get(name) != rule["unit"]:
            raise ValueError(f"Satuan {name} bukan {rule['unit']}: {units.get(name)}")
    return pd.DataFrame(
        {
            "timestamp": pd.to_datetime(hourly["time"], utc=True),
            **{name: pd.Series(hourly[name], dtype=float) for name in config["variables"]},
            "source": config["source"],
        }
    )


def fetch_weather(config):
    """Ambil per tahun agar satu jawaban tidak terlalu besar."""
    start, end = pd.Timestamp(config["start"]), pd.Timestamp(config["end"])
    frames = []
    for year in range(start.year, end.year + 1):
        params = {
            "latitude": config["latitude"],
            "longitude": config["longitude"],
            "start_date": f"{max(start, pd.Timestamp(year, 1, 1)):%Y-%m-%d}",
            "end_date": f"{min(end, pd.Timestamp(year, 12, 31)):%Y-%m-%d}",
            "hourly": ",".join(config["variables"]),
            "models": config["model"],
            "timezone": "GMT",
        }
        frames.append(parse_weather(get_json(API_URL, params, "Arsip cuaca Open-Meteo"), config))
    return validate_weather(pd.concat(frames, ignore_index=True), config)


def load_weather(config=None):
    """Baca dataset terversi dan periksa ulang kontraknya."""
    config = config or load_weather_config()
    df = pd.read_csv(ROOT / config["raw"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return validate_weather(df, config)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", default=None)
    args = p.parse_args()
    config = load_weather_config()
    path = Path(args.output or ROOT / config["raw"])
    data = fetch_weather(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    data.to_csv(temporary, index=False)
    temporary.replace(path)
    empty = data[list(config["variables"])].isna().sum()
    print(f"[OK] {len(data)} jam -> {path}; kosong: {empty[empty > 0].to_dict()}")


if __name__ == "__main__":
    main()
