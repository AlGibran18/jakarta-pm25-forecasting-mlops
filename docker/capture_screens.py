"""Ambil tangkapan layar Grafana dan MLflow dari layanan Compose yang sedang berjalan.

Dipakai oleh CI saat dijalankan manual dengan opsi `screenshots`. Data serving dan drift pada
tangkapan layar berasal dari simulasi; run `pm25-openaq` berasal dari data stasiun nyata.
"""

import argparse
import base64
import os
from pathlib import Path

from mlflow import MlflowClient
from playwright.sync_api import sync_playwright

GRAFANA, MLFLOW = "http://127.0.0.1:3000", "http://127.0.0.1:5000"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="build/screens")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    client = MlflowClient(MLFLOW)
    version = client.get_model_version_by_alias("pm25-openaq", "candidate")
    experiment = client.get_run(version.run_id).info.experiment_id
    pages = {
        "grafana-serving": (f"{GRAFANA}/d/pm25-serving?kiosk&from=now-5m&to=now", 1180),
        "grafana-drift": (f"{GRAFANA}/d/pm25-drift?kiosk&from=now-5m&to=now", 860),
        "mlflow-run": (f"{MLFLOW}/#/experiments/{experiment}/runs/{version.run_id}", 1100),
        "mlflow-registry": (f"{MLFLOW}/#/models", 620),
    }
    user = os.getenv("GRAFANA_ADMIN_USER", "admin")
    password = os.getenv("GRAFANA_ADMIN_PASSWORD", "admin")
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for name, (url, height) in pages.items():
            headers = {"Authorization": f"Basic {token}"} if url.startswith(GRAFANA) else {}
            context = browser.new_context(
                viewport={"width": 1440, "height": height},
                device_scale_factor=2,
                extra_http_headers=headers,
                timezone_id="Asia/Jakarta",
            )
            page = context.new_page()
            page.goto(url, wait_until="load", timeout=60000)
            page.wait_for_timeout(12000)  # grafik digambar setelah data diterima
            page.screenshot(path=output / f"{name}.png")
            print(f"[OK] {name}: {page.title()}")
            context.close()
        browser.close()


if __name__ == "__main__":
    main()
