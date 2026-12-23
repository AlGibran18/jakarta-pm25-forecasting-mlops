"""Ukur selisih estimasi jalur hidup terhadap pengukuran stasiun pada jam yang sama."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.datasets import get_dataset
from src.features.preprocess import clean_observations
from src.monitoring.live import load_config

MIN_HOURS = 24 * 30


def compare_sources(station, estimate):
    """Bias positif berarti estimasi lebih tinggi daripada stasiun."""
    pair = pd.merge(
        station[["timestamp", "pm2_5"]],
        estimate[["timestamp", "pm2_5"]],
        on="timestamp",
        suffixes=("_station", "_estimate"),
    ).dropna()
    if len(pair) < MIN_HOURS:
        raise ValueError(f"Hanya {len(pair)} jam yang sama; minimal {MIN_HOURS}")

    def describe(rows):
        station, estimate = rows["pm2_5_station"], rows["pm2_5_estimate"]
        error = estimate - station
        return {
            "hours": len(rows),
            "station_mean": round(float(station.mean()), 3),
            "estimate_mean": round(float(estimate.mean()), 3),
            "bias": round(float(error.mean()), 3),
            "mae": round(float(error.abs().mean()), 3),
            "rmse": round(float(np.sqrt((error**2).mean())), 3),
            "correlation": round(float(station.corr(estimate)), 3),
        }

    years = pair["timestamp"].dt.tz_convert("Asia/Jakarta").dt.year
    return {
        "overall": describe(pair),
        "by_year": {str(year): describe(rows) for year, rows in pair.groupby(years)},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--estimate", default=load_config()["dataset"])
    p.add_argument("--output", default="source_comparison.json")
    args = p.parse_args()
    frames = []
    for name in ("openaq_historical", args.estimate):
        dataset = get_dataset(name)
        frames.append(clean_observations(pd.read_csv(dataset.raw), dataset)[0])
    text = json.dumps({"estimate": args.estimate, **compare_sources(*frames)}, indent=2)
    Path(args.output).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
